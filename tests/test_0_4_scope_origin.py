"""Блок 0.4: scope/origin не NULL во всех точках создания (P4)."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from griga.config import Config, PerceptionConfig
from griga.graph.azbuka import load_azbuka
from griga.graph.edge import (
    ORIGIN_INFERRED,
    ORIGIN_LEGACY,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_USER,
    VALID_ORIGINS,
    Edge,
    ScopeViolationError,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.learning.episode import SessionEpisode, TurnRecord, save_episode
from griga.learning.reflection import Reflection
from griga.memory.users import UserDirectory
from griga.perception.materialize import apply_parse
from griga.perception.parser import PerceptionParser
from griga.storage.memory import MemoryStorage


NODE_SCOPES = {"global", "user", "self", "quarantine"}
EDGE_SCOPES = {"global", "user", "session", "self", "quarantine"}


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def assert_invariant(storage: MemoryStorage) -> None:
    for node in storage.nodes.values():
        assert node.scope is not None, f"node {node.name}: scope is None"
        assert node.origin is not None, f"node {node.name}: origin is None"
        assert node.scope in NODE_SCOPES, (node.name, node.scope)
        assert node.origin in VALID_ORIGINS, (node.name, node.origin)
    for edge in storage.edges.values():
        assert edge.scope is not None, f"edge {edge.id}: scope is None"
        assert edge.origin is not None, f"edge {edge.id}: origin is None"
        assert edge.scope in EDGE_SCOPES, (edge.id, edge.scope)
        assert edge.origin in VALID_ORIGINS, (edge.id, edge.origin)


def test_user_dialogue_and_quarantine_layers(parser):
    storage = MemoryStorage()
    owner = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id="s1")
    personal = parser.parse("я люблю кофе")
    apply_parse(personal, graph, owner_id=owner, session_id="s1")
    world = parser.parse("трава зеленая")
    apply_parse(world, graph, owner_id=owner, session_id="s1")

    assert_invariant(storage)
    quarantined = [
        node
        for node in storage.nodes.values()
        if node.effective_scope == SCOPE_QUARANTINE
    ]
    assert quarantined
    assert all(
        node.origin == ORIGIN_USER for node in quarantined
    )
    world_edges = [
        edge
        for edge in storage.edges.values()
        if edge.effective_scope == SCOPE_QUARANTINE
    ]
    assert world_edges
    assert all(edge.owner_id is None for edge in world_edges)
    assert all(edge.origin == ORIGIN_USER for edge in world_edges)


def test_legacy_ingest_layers(parser):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    apply_parse(
        parser.parse("трава зеленая"),
        graph,
        owner_id=None,
        session_id=None,
    )
    assert_invariant(storage)
    assert storage.nodes
    assert all(
        node.scope == SCOPE_GLOBAL and node.origin == ORIGIN_LEGACY
        for node in storage.nodes.values()
    )
    assert all(
        edge.scope == SCOPE_GLOBAL and edge.origin == ORIGIN_LEGACY
        for edge in storage.edges.values()
    )


def test_episode_and_reflection_layers():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    episode = SessionEpisode(session_id="s2", owner_id=owner)
    episode.turns.append(
        TurnRecord(turn_id=1, user_text="привет", assistant_text="привет")
    )
    graph = KnowledgeGraph(storage, system_context=True)
    node = save_episode(graph, episode)
    assert node.scope == SCOPE_USER
    assert node.origin == ORIGIN_INFERRED

    report = Reflection(graph).run(episode)
    assert report.event_id is not None
    reflection_node = storage.nodes[report.event_id]
    assert reflection_node.scope == SCOPE_USER
    assert reflection_node.origin == ORIGIN_INFERRED
    assert_invariant(storage)

    storage2 = MemoryStorage()
    episode_global = SessionEpisode(session_id="s3", owner_id=None)
    node2 = save_episode(KnowledgeGraph(storage2, system_context=True), episode_global)
    assert node2.scope == SCOPE_GLOBAL
    assert node2.origin == ORIGIN_INFERRED
    assert_invariant(storage2)


def test_user_directory_and_merge_edge_layers():
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("Тест04")
    assert_invariant(storage)
    user_nodes = [
        node
        for node in storage.nodes.values()
        if node.node_type is NodeType.USER and node.owner_id == user.id
    ]
    assert user_nodes
    canonical = user_nodes[0]
    assert canonical.scope == SCOPE_USER
    assert canonical.origin == ORIGIN_SYSTEM

    duplicate = Node(
        name="дубль пользователя",
        node_type=NodeType.USER,
        owner_id=user.id,
        scope=SCOPE_USER,
        origin=ORIGIN_SYSTEM,
    )
    storage.save_node(duplicate)
    target = Node(
        name="цель",
        owner_id=user.id,
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    storage.save_node(target)
    legacy_edge = Edge(
        source_id=duplicate.id,
        target_id=target.id,
        relation_type=RelationType.RELATED_TO,
        owner_id=user.id,
        metadata={"scope": SCOPE_USER, "origin": ORIGIN_USER},
        scope=None,
        origin=None,
    )
    storage.save_edge(legacy_edge)

    directory._merge_node(duplicate, canonical)
    assert duplicate.id not in storage.nodes
    copied = [
        edge
        for edge in storage.edges.values()
        if edge.source_id == canonical.id and edge.target_id == target.id
    ]
    assert copied
    assert copied[0].scope == SCOPE_USER
    assert copied[0].origin == ORIGIN_USER
    assert_invariant(storage)


def test_azbuka_layers():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    load_azbuka(graph)
    assert_invariant(storage)
    azbuka_nodes = [
        node for node in storage.nodes.values() if node.metadata.get("azbuka")
    ]
    azbuka_edges = [
        edge for edge in storage.edges.values() if edge.metadata.get("azbuka")
    ]
    assert azbuka_nodes and azbuka_edges
    assert all(
        node.scope == SCOPE_GLOBAL and node.origin == ORIGIN_SYSTEM
        for node in azbuka_nodes
    )
    assert all(
        edge.scope == SCOPE_GLOBAL and edge.origin == ORIGIN_SYSTEM
        for edge in azbuka_edges
    )


def test_graph_add_node_and_edge_defaults():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    first = graph.add_node(Node("а"))
    second = graph.add_node(Node("б"))
    edge = graph.add_edge(
        Edge(first.id, second.id, RelationType.RELATED_TO)
    )
    assert first.scope == SCOPE_GLOBAL and first.origin == ORIGIN_LEGACY
    assert edge.scope == SCOPE_GLOBAL and edge.origin == ORIGIN_LEGACY
    assert_invariant(storage)

    storage_user = MemoryStorage()
    owner = uuid.uuid4()
    graph_user = KnowledgeGraph(storage_user, owner_id=owner)
    one = graph_user.add_node(Node("в", owner_id=owner))
    two = graph_user.add_node(Node("г", owner_id=owner))
    user_edge = graph_user.add_edge(
        Edge(one.id, two.id, RelationType.RELATED_TO, owner_id=owner)
    )
    assert one.scope == SCOPE_USER and one.origin == ORIGIN_USER
    assert user_edge.scope == SCOPE_USER and user_edge.origin == ORIGIN_USER
    assert_invariant(storage_user)

    with pytest.raises(ScopeViolationError):
        graph_user.add_node(
            Node(
                "общий",
                owner_id=None,
                scope=SCOPE_GLOBAL,
                origin=ORIGIN_USER,
            )
        )


def test_scope_origin_module_helpers():
    from griga.graph.layers import default_edge_layer, default_node_layer

    system_node = Node("Гриша", NodeType.SELF, metadata={"seed": "self_model"})
    assert default_node_layer(system_node) == ("global", "system")

    owner = uuid.uuid4()
    user_node = Node("кошка", owner_id=owner)
    assert default_node_layer(user_node) == ("user", "user")

    edge = Edge(
        uuid.uuid4(),
        uuid.uuid4(),
        RelationType.RELATED_TO,
        owner_id=owner,
    )
    assert default_edge_layer(edge) == ("user", "user")


# --- [pg] ---------------------------------------------------------------


def _pg_storage():
    from griga.env import load_dotenv
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    dsn = os.environ.get("GRIGA_TEST_DATABASE_URL") or os.environ.get(
        "GRIGA_DATABASE_URL"
    )
    if not dsn:
        pytest.skip("GRIGA_TEST_DATABASE_URL / GRIGA_DATABASE_URL is not set")
    try:
        storage = PostgresStorage(dsn)
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - tests must skip on no DB
        pytest.skip(f"PostgreSQL is not available: {exc}")
    return storage


def _cleanup_pg_user(storage, owner: uuid.UUID, node_ids, edge_ids) -> None:
    with storage._cursor() as cur:
        for edge_id in edge_ids:
            cur.execute("DELETE FROM edges WHERE id = %s", (edge_id,))
        for node_id in node_ids:
            cur.execute("DELETE FROM nodes WHERE id = %s", (node_id,))
        cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner,))
        cur.execute("DELETE FROM users WHERE id = %s", (owner,))


@pytest.mark.pg
def test_pg_new_node_and_edge_columns_not_null():
    storage = _pg_storage()
    owner = uuid.uuid4()
    node_ids = []
    edge_ids = []
    try:
        storage.save_user(owner, f"tmp04_{uuid.uuid4().hex[:12]}")
        graph = KnowledgeGraph(storage, owner_id=owner, session_id="pg04-s1")
        first = graph.add_node(Node("временный факт", owner_id=owner))
        second = graph.add_node(Node("временная связь", owner_id=owner))
        edge = graph.add_edge(
            Edge(
                first.id,
                second.id,
                RelationType.RELATED_TO,
                owner_id=owner,
                scope="user",
                origin="user",
            ),
            session_id="pg04-s1",
        )
        node_ids = [first.id, second.id]
        edge_ids = [edge.id]

        loaded = {node.id: node for node in storage.load_all_nodes(owner)}
        assert loaded[first.id].scope == SCOPE_USER
        assert loaded[first.id].origin == ORIGIN_USER
        loaded_edges = {
            item.id: item
            for item in storage.load_all_edges(owner, include_global=True)
        }
        assert loaded_edges[edge.id].scope == "user"
        assert loaded_edges[edge.id].origin == ORIGIN_USER
    finally:
        _cleanup_pg_user(storage, owner, node_ids, edge_ids)
        storage.close()
