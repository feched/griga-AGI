"""Блок 0.9 (P3, D-05): ACL по умолчанию, запрет general без owner."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from griga.config import Config, PerceptionConfig
from griga.graph.edge import Edge, ScopeViolationError
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parents[1]


def _parser():
    return PerceptionParser(Config(perception=PerceptionConfig(use_syntax=False)))


def test_world_graph_without_owner_rejects_general_user_node():
    graph = KnowledgeGraph(MemoryStorage())
    with pytest.raises(ScopeViolationError):
        graph.add_node(Node("X", NodeType.CONCEPT, scope="global", origin="user"))


def test_world_graph_rejects_default_global_write():
    graph = KnowledgeGraph(MemoryStorage())
    with pytest.raises(ScopeViolationError):
        graph.add_node(Node("Y", NodeType.CONCEPT))


def test_world_graph_rejects_general_edge():
    storage = MemoryStorage()
    system = KnowledgeGraph(storage, system_context=True)
    a = system.add_node(Node("A", scope="global", origin="system"))
    b = system.add_node(Node("B", scope="global", origin="system"))
    plain = KnowledgeGraph(storage)
    with pytest.raises(ScopeViolationError):
        plain.add_edge(
            Edge(
                source_id=a.id,
                target_id=b.id,
                relation_type=RelationType.IS_A,
                weight=0.5,
                scope="global",
                origin="user",
            )
        )


def test_metadata_scope_origin_is_checked():
    graph = KnowledgeGraph(MemoryStorage())
    with pytest.raises(ScopeViolationError):
        graph.add_node(
            Node(
                "Z",
                NodeType.CONCEPT,
                metadata={"scope": "global", "origin": "user"},
            )
        )
    with pytest.raises(ScopeViolationError):
        graph.add_node(
            Node(
                "Z2",
                NodeType.CONCEPT,
                metadata={"scope": "global", "origin": "legacy"},
            )
        )


def test_system_context_and_system_origin_are_allowed():
    graph = KnowledgeGraph(MemoryStorage())
    allowed = graph.add_node(
        Node("S", NodeType.CONCEPT, scope="global", origin="system")
    )
    assert allowed.scope == "global"
    system = KnowledgeGraph(MemoryStorage(), system_context=True)
    node = system.add_node(
        Node("U", NodeType.CONCEPT, scope="global", origin="user")
    )
    assert node.owner_id is None and node.scope == "global"


def test_system_context_with_owner_is_rejected():
    with pytest.raises(ValueError):
        KnowledgeGraph(MemoryStorage(), owner_id=uuid.uuid4(), system_context=True)


def test_owner_graph_still_blocks_general_but_allows_user_and_quarantine():
    owner = uuid.uuid4()
    graph = KnowledgeGraph(MemoryStorage(), owner_id=owner)
    with pytest.raises(ScopeViolationError):
        graph.add_node(
            Node("bad", NodeType.CONCEPT, scope="global", origin="user", owner_id=owner)
        )
    user_node = graph.add_node(
        Node("ok_user", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner)
    )
    assert user_node.owner_id == owner
    quarantine = graph.add_node(
        Node(
            "ok_q",
            NodeType.CONCEPT,
            scope="quarantine",
            origin="user",
            owner_id=owner,
        )
    )
    assert quarantine.effective_scope == "quarantine"


def test_materialize_without_owner_requires_system_context():
    parser = _parser()
    storage = MemoryStorage()
    plain = KnowledgeGraph(storage)
    with pytest.raises(ScopeViolationError):
        apply_parse(parser.parse("Трава — это растение."), plain)
    assert not plain.edges

    system = KnowledgeGraph(storage, system_context=True)
    apply_parse(parser.parse("Трава — это растение."), system)
    assert system.edges
    assert system.find_node("трава", NodeType.CONCEPT) is not None


def test_no_enforce_acl_escape_in_fixtures():
    needle = "enforce_acl" + "=False"
    for base in (ROOT / "griga", ROOT / "tests"):
        for path in base.rglob("*.py"):
            assert needle not in path.read_text(encoding="utf-8"), path
