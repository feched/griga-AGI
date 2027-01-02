"""M50.2 (ADR-050): типизированные контекстные отношения и данные азбуки."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from griga.config import ActivationConfig, Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.azbuka import AZBUKA_SOURCE, load_azbuka
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import BASE_RELATION_TYPES, RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader

ROOT = Path(__file__).resolve().parents[1]
MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    perception=PerceptionConfig(udpipe_model=MODEL),
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def node_named(graph: KnowledgeGraph, name: str) -> Node:
    for node in graph.nodes.values():
        if node.name == name:
            return node
    raise AssertionError(f"node {name!r} not found")


def test_includes_and_excludes_relation_types_and_labels():
    assert RelationType.INCLUDES.value == "includes"
    assert RelationType.EXCLUDES.value == "excludes"
    assert RelationType.INCLUDES.label_ru == "включает"
    assert RelationType.EXCLUDES.label_ru == "исключает"
    assert RelationType.INCLUDES in BASE_RELATION_TYPES
    assert RelationType.EXCLUDES in BASE_RELATION_TYPES


def test_azbuka_json_context_section_has_three_facts():
    data = json.loads(
        (ROOT / "data" / "azbuka.json").read_text(encoding="utf-8")
    )
    context = data["context"]

    assert len(context) == 3
    assert {item["subject"] for item in context} == {"ЕГЭ"}
    assert {item["relation"] for item in context} == {
        "includes",
        "excludes",
    }
    assert {
        (item["relation"], item["object"]) for item in context
    } == {
        ("includes", "профильный математика"),
        ("includes", "база"),
        ("excludes", "высокий математика"),
    }


def test_load_azbuka_creates_typed_context_edges():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)

    result = load_azbuka(graph)

    assert result.facts_total == 100
    assert result.edges_created == 100
    assert result.edges_skipped == 0

    context_edges = [
        edge
        for edge in graph.edges.values()
        if edge.metadata.get("azbuka_section") == "context"
    ]
    assert len(context_edges) == 3

    triples = {
        (
            graph.nodes[edge.source_id].name,
            edge.relation_type,
            graph.nodes[edge.target_id].name,
        )
        for edge in context_edges
    }
    assert triples == {
        ("ЕГЭ", RelationType.INCLUDES, "профильный математика"),
        ("ЕГЭ", RelationType.INCLUDES, "база"),
        ("ЕГЭ", RelationType.EXCLUDES, "высокий математика"),
    }

    ege = node_named(graph, "ЕГЭ")
    assert ege.node_type is NodeType.PROPERTY
    for edge in context_edges:
        target = graph.nodes[edge.target_id]
        assert target.node_type is NodeType.CONCEPT
        assert edge.metadata["source"] == AZBUKA_SOURCE
        assert edge.metadata["asserted_by"] == AZBUKA_SOURCE
        assert edge.metadata["status"] == "confirmed"
        assert edge.metadata["azbuka"] is True
        assert edge.metadata["context_relation"] == edge.relation_type.value
        assert edge.metadata["label"] == edge.relation_type.label_ru


def test_azbuka_context_edges_are_includes_only_and_excludes_blocked():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    spreader = Spreader(graph, ActivationConfig())
    ege = node_named(graph, "ЕГЭ")
    student = node_named(graph, "студент")

    state = spreader.step([ege])
    names = {graph.nodes[node_id].name for node_id in state}

    assert names == {"ЕГЭ", "профильный математика", "база"}
    assert "высокий математика" not in names

    # Обычные is_a-рёбра азбуки волну не проводят.
    student_state = spreader.step([student])
    assert {
        graph.nodes[node_id].name for node_id in student_state
    } == {"студент"}


def test_excludes_relation_never_propagates_without_azbuka_flag():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    root = graph.add_node(Node("root"))
    blocked = graph.add_node(Node("blocked"))
    included = graph.add_node(Node("included"))
    graph.add_edge(
        Edge(root.id, blocked.id, RelationType.EXCLUDES, weight=1.0)
    )
    graph.add_edge(
        Edge(root.id, included.id, RelationType.INCLUDES, weight=1.0)
    )
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])
    names = {graph.nodes[node_id].name for node_id in state}

    assert names == {"root", "included"}
    assert "blocked" not in names


def test_parser_includes_verb_builds_includes_fact(parser):
    result = parser.parse("ЕГЭ включает профильную математику")
    facts = result.facts()

    assert len(facts) == 1
    fact = facts[0]
    assert fact.relation is RelationType.INCLUDES
    assert fact.subject.lemma == "ЕГЭ"
    assert fact.subject.node_type is NodeType.PROPERTY
    assert fact.object.lemma == "профильный математика"
    assert fact.object.node_type is NodeType.CONCEPT
    assert fact.label == "включает"
    assert fact.is_fact is True
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        for statement in result.statements
    )


def test_parser_excludes_verb_builds_excludes_fact(parser):
    result = parser.parse("ЕГЭ исключает высшую математику")
    facts = result.facts()

    assert len(facts) == 1
    fact = facts[0]
    assert fact.relation is RelationType.EXCLUDES
    assert fact.subject.lemma == "ЕГЭ"
    assert fact.object.lemma == "высокий математика"
    assert fact.label == "исключает"
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        for statement in result.statements
    )


def test_parser_context_coordination_splits_objects(parser):
    result = parser.parse("ЕГЭ включает профильную математику и базу")
    facts = result.facts()

    assert len(facts) == 2
    assert {fact.relation for fact in facts} == {RelationType.INCLUDES}
    assert {fact.object.lemma for fact in facts} == {
        "профильный математика",
        "база",
    }


def test_apply_parse_materializes_typed_context_edge(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    applied = apply_parse(
        parser.parse("ЕГЭ включает профильную математику"),
        graph,
        turn_index=0,
    )

    assert applied.edge_count == 1
    ege = node_named(graph, "ЕГЭ")
    profile = node_named(graph, "профильный математика")
    edge = graph.find_edge(ege.id, profile.id, RelationType.INCLUDES)
    assert edge is not None
    assert edge.metadata["label"] == "включает"


def test_dialogue_seeding_ege_activates_includes_not_excludes():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        
    )

    turn = dialogue.turn("ЕГЭ?")

    names = set(turn.memory.names())
    assert {"ЕГЭ", "профильный математика", "база"} <= names
    assert "высокий математика" not in names


def test_dialogue_acknowledges_context_relations():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        
    )

    included = dialogue.turn("ЕГЭ включает профильную математику")
    assert included.intent == "запомнить_факт"
    assert included.construction_id == "ack_includes"
    assert "включает" in included.response.casefold()
    assert "профильный математика" in included.memory.names()
    assert "база" in included.memory.names()
    assert "высокий математика" not in included.memory.names()

    excluded = dialogue.turn("ЕГЭ исключает высшую математику")
    assert excluded.intent == "запомнить_факт"
    assert excluded.construction_id == "ack_excludes"
    assert "исключает" in excluded.response.casefold()
