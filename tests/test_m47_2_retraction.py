"""M47.2: ретракция пользовательской идентичности (ADR-047 §4)."""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_NEGATED,
    STATUS_RETRACTED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.materialize import apply_parse
from griga.perception.models import Polarity
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def edge_to(graph: KnowledgeGraph, target_name: str) -> Edge | None:
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def seed_user_edge(
    graph: KnowledgeGraph,
    target: str,
    relation: RelationType,
    *,
    label: str,
    weight: float = 1.0,
) -> Edge:
    user = graph.add_node(Node("пользователь", NodeType.USER))
    obj = graph.add_node(Node(target, NodeType.CONCEPT))
    return graph.add_edge(
        Edge(
            user.id,
            obj.id,
            relation,
            weight=weight,
            metadata={"label": label, "status": STATUS_ASSERTED},
        )
    )


# --- 1. парсер -----------------------------------------------------------


def test_parse_negated_nonhuman_is_retraction(parser):
    result = parser.parse("я не обзор")

    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.relation is RelationType.IS_A
    assert statement.subject.lemma == "пользователь"
    assert statement.object.lemma == "обзор"
    assert statement.polarity is Polarity.NEGATED
    assert statement.retraction is True


def test_parse_negated_profession_is_retraction(parser):
    statement = parser.parse("я не преподаватель").statements[0]
    assert statement.relation is RelationType.WORKS_AS
    assert statement.object.lemma == "преподаватель"
    assert statement.retraction is True


def test_parse_retraction_clause_keeps_second_clause(parser):
    result = parser.parse("я не обзор, я саша")
    by_relation = {s.relation: s for s in result.statements}

    assert by_relation[RelationType.IS_A].object.lemma == "обзор"
    assert by_relation[RelationType.IS_A].retraction is True
    assert by_relation[RelationType.RELATED_TO].object.lemma == "саша"
    assert by_relation[RelationType.RELATED_TO].label == "имя"
    assert by_relation[RelationType.RELATED_TO].retraction is False


def test_parse_retraction_clause_does_not_split_unrelated_comma(parser):
    result = parser.parse("я не рассказывал, я саша")
    assert [
        (s.relation, s.object.lemma) for s in result.statements
    ] == [(RelationType.RELATED_TO, "саша")]


# --- 2. materialize / статусы -------------------------------------------


def test_apply_parse_retracts_user_identity_without_deleting(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "обзор", RelationType.IS_A, label="это"
    )
    before = len(graph.edges)

    applied = apply_parse(
        parser.parse("я не обзор"), graph, turn_index=4
    )

    assert edge.status == STATUS_RETRACTED
    assert edge.weight == Edge.MIN_WEIGHT
    assert edge.metadata["retracted_by"] == "я не обзор"
    assert edge.metadata["retracted_turn"] == 4
    assert edge in applied.retracted_edges
    assert len(graph.edges) == before


def test_apply_parse_world_negation_uses_negate_not_retract(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(parser.parse("трава синяя"), graph, turn_index=0)
    edge = edge_to(graph, "синий")
    assert edge is not None

    apply_parse(parser.parse("не синяя трава"), graph, turn_index=1)

    assert edge.status == STATUS_NEGATED
    assert edge.is_retracted is False
    actions = [event["action"] for event in graph.storage.events]
    assert "negate" in actions
    assert "retract" not in actions


def test_retract_edge_sets_fields_and_audit():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "преподаватель", RelationType.WORKS_AS, label="работает"
    )

    graph.retract_edge(edge, source="я не преподаватель", turn=3)

    assert edge.status == STATUS_RETRACTED
    assert edge.weight == Edge.MIN_WEIGHT
    assert edge.metadata["retracted_by"] == "я не преподаватель"
    assert edge.metadata["retracted_turn"] == 3
    assert edge.metadata["label"] == "работает"
    last = graph.storage.load_events(limit=1)[0]
    assert last["action"] == "retract"
    assert last["after"]["status"] == STATUS_RETRACTED


def test_retract_edge_is_idempotent():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "преподаватель", RelationType.WORKS_AS, label="работает"
    )
    graph.retract_edge(edge, source="я не преподаватель", turn=1)
    events_after_first = len(graph.storage.events)

    graph.retract_edge(edge, source="я не преподаватель", turn=2)

    assert edge.status == STATUS_RETRACTED
    assert edge.metadata["retracted_turn"] == 1
    assert len(graph.storage.events) == events_after_first


def test_restore_edge_retracted_to_asserted():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "преподаватель", RelationType.WORKS_AS, label="работает"
    )
    graph.retract_edge(edge, source="я не преподаватель", turn=1)

    graph.restore_edge(
        edge, source="я преподаватель", turn=5, weight=Edge.MIN_WEIGHT
    )

    assert edge.status == STATUS_ASSERTED
    assert edge.weight == 0.5
    assert "retracted_by" not in edge.metadata
    assert "retracted_turn" not in edge.metadata
    assert edge.metadata["asserted_turn"] == 5
    assert edge.metadata["source"] == "я преподаватель"
    last = graph.storage.load_events(limit=1)[0]
    assert last["action"] == "restore"
    assert last["after"]["status"] == STATUS_ASSERTED


def test_restore_edge_negated_to_asserted_debt316():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "синий", RelationType.HAS_PROPERTY, label="свойство"
    )
    graph.negate_edge(edge, source="трава не синяя")

    graph.restore_edge(edge, source="трава синяя", turn=7, weight=0.8)

    assert edge.status == STATUS_ASSERTED
    assert edge.weight == 0.8
    assert "negated_by" not in edge.metadata
    assert edge.metadata["asserted_turn"] == 7
    assert graph.storage.load_events(limit=1)[0]["action"] == "restore"


def test_restore_edge_does_not_touch_active_edge():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph, "преподаватель", RelationType.WORKS_AS, label="работает",
        weight=0.7,
    )
    events_before = len(graph.storage.events)

    result = graph.restore_edge(edge, source="я преподаватель", turn=2)

    assert result is edge
    assert edge.status == STATUS_ASSERTED
    assert edge.weight == 0.7
    assert edge.metadata.get("asserted_turn") is None
    assert len(graph.storage.events) == events_before


def test_repeated_assertion_restores_retracted_identity(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(parser.parse("я преподаватель"), graph, turn_index=0)
    apply_parse(parser.parse("я не преподаватель"), graph, turn_index=1)
    edge = edge_to(graph, "преподаватель")
    assert edge is not None and edge.status == STATUS_RETRACTED

    apply_parse(parser.parse("я преподаватель"), graph, turn_index=2)

    assert edge.status == STATUS_ASSERTED
    assert edge.weight >= 0.5
    assert "retracted_by" not in edge.metadata
    assert edge.metadata["asserted_turn"] == 2


def test_world_correction_cycle_restores_world_edge(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(parser.parse("трава синяя"), graph, turn_index=0)
    apply_parse(parser.parse("нет, трава зелёная"), graph, turn_index=1)
    apply_parse(parser.parse("трава синяя"), graph, turn_index=2)

    edge = edge_to(graph, "синий")
    assert edge is not None
    assert edge.status == STATUS_ASSERTED
    assert edge.is_active is True
    assert edge.weight >= 0.5
    assert edge.metadata.get("asserted_turn") == 2
    assert "negated_by" not in edge.metadata


# --- 3. диалог -----------------------------------------------------------


def test_dialogue_acknowledges_retraction_instrumental():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(perception=PerceptionConfig(udpipe_model=MODEL)),
        learning=False,
    )
    dialogue.turn("я преподаватель")

    turn = dialogue.turn("я не преподаватель")

    assert turn.intent == "запомнить_факт"
    assert turn.construction_id == "ack_retraction"
    assert turn.response == (
        "Понял, больше не считаю тебя преподавателем."
    )
    edge = edge_to(dialogue.graph, "преподаватель")
    assert edge is not None and edge.status == STATUS_RETRACTED


def test_dialogue_acknowledges_retraction_obzor():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(perception=PerceptionConfig(udpipe_model=MODEL)),
        learning=False,
    )
    seed_user_edge(
        dialogue.graph, "обзор", RelationType.IS_A, label="это"
    )

    turn = dialogue.turn("я не обзор")

    assert turn.construction_id == "ack_retraction"
    assert turn.response == "Понял, больше не считаю тебя обзором."
    edge = edge_to(dialogue.graph, "обзор")
    assert edge is not None and edge.status == STATUS_RETRACTED
