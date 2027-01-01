"""Блок 0.5 (P1): construction-узлы и изоляция системного графа."""

from __future__ import annotations

import copy
import json

import pytest

from griga.config import Config, GeneratorConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.speech.construction_nodes import (
    CONSTRUCTION_BANK_VERSION,
    CONSTRUCTION_METADATA_KEYS,
    CONSTRUCTION_SOURCE,
    ConstructionSyncReport,
    construction_from_node,
    construction_to_metadata,
    load_construction_graph,
    load_constructions_from_graph,
    sync_construction_nodes,
)
from griga.speech.constructions import load_constructions
from griga.storage.memory import MemoryStorage


def test_load_construction_graph_has_175_nodes():
    graph = load_construction_graph()
    nodes = list(graph.nodes.values())
    assert len(nodes) == 175
    assert all(node.node_type is NodeType.CONSTRUCTION for node in nodes)
    assert all(node.owner_id is None for node in nodes)
    assert all(node.effective_scope == "global" for node in nodes)
    assert all(node.origin == "system" for node in nodes)
    assert len({node.name for node in nodes}) == 175
    intents = {node.metadata["intent"] for node in nodes}
    # В банке constructions.json фактически 36 уникальных intent
    # (контракт упоминает 37 — расхождение зафиксировано в отчёте 20).
    assert len(intents) == 36
    for node in nodes:
        for key in CONSTRUCTION_METADATA_KEYS:
            assert key in node.metadata
        assert node.metadata["bank_version"] == CONSTRUCTION_BANK_VERSION
        assert node.metadata["source"] == CONSTRUCTION_SOURCE
        assert isinstance(node.metadata["graph_pattern"], dict)
        assert isinstance(node.metadata["slots"], dict)
        assert isinstance(node.metadata["order"], int)


def test_load_constructions_from_graph_equals_json_bank():
    graph = load_construction_graph()
    assert load_constructions_from_graph(graph) == load_constructions()


def test_sync_construction_nodes_is_idempotent():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    first = sync_construction_nodes(graph)
    assert first == ConstructionSyncReport(
        created=175, updated=0, unchanged=0, total=175
    )
    second = sync_construction_nodes(graph)
    assert second == ConstructionSyncReport(
        created=0, updated=0, unchanged=175, total=175
    )
    assert len(graph.nodes) == 175


def test_construction_metadata_roundtrip():
    constructions = load_constructions()
    construction = constructions[0]
    metadata = construction_to_metadata(construction, order=0)
    assert metadata["intent"] == construction.intent.value
    assert metadata["template"] == construction.template
    assert metadata["order"] == 0
    node = Node(
        name=construction.id,
        node_type=NodeType.CONSTRUCTION,
        scope="global",
        origin="system",
        owner_id=None,
        metadata=metadata,
    )
    assert construction_from_node(node) == construction


def test_construction_from_node_validation_errors(tmp_path):
    graph = load_construction_graph()
    node = next(iter(graph.nodes.values()))

    def broken(**changes):
        broken_node = copy.deepcopy(node)
        broken_node.metadata = dict(broken_node.metadata)
        broken_node.metadata.update(changes)
        return broken_node

    with pytest.raises(ValueError):
        construction_from_node(broken(intent="нет_такого_интента"))
    with pytest.raises(ValueError):
        construction_from_node(broken(template=""))
    with pytest.raises(ValueError):
        construction_from_node(broken(template="Привет {X}"))
    with pytest.raises(ValueError):
        construction_from_node(
            broken(
                template="Привет {X}",
                slots={"Y": {"pos": "noun", "case": "nominative"}},
            )
        )
    with pytest.raises(ValueError):
        construction_from_node(
            broken(
                template="Привет {X}",
                slots={"X": {"pos": "verb", "case": "nominative"}},
            )
        )
    with pytest.raises(ValueError):
        construction_from_node(
            broken(
                template="Привет {X}",
                slots={"X": {"pos": "noun", "case": "locative"}},
            )
        )
    with pytest.raises(ValueError):
        construction_from_node(
            broken(graph_pattern={"relation": "nope", "direction": "forward"})
        )
    with pytest.raises(ValueError):
        construction_from_node(
            broken(graph_pattern={"relation": None, "direction": "sideways"})
        )
    not_construction = Node(
        "x", NodeType.CONCEPT, metadata=dict(node.metadata)
    )
    with pytest.raises(ValueError):
        construction_from_node(not_construction)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_construction_graph(bad_json)

    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"constructions": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_construction_graph(empty)

    with pytest.raises(ValueError):
        load_constructions_from_graph(KnowledgeGraph(MemoryStorage(), system_context=True))


def test_dialogue_does_not_write_constructions_into_user_graph():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    cfg = Config(generator=GeneratorConfig(backend="realizer"))
    dialogue = Dialogue(graph, cfg, learning=False)
    dialogue.turn("привет")
    constructions = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.CONSTRUCTION
    ]
    assert constructions == []
    assert not any(
        node.name == "greet_hello" for node in graph.nodes.values()
    )


def test_autoritative_node_type_construction_exists():
    from griga.graph.node import NodeType as NT

    assert NT.CONSTRUCTION.value == "construction"
