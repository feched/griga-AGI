"""M47.1 (ADR-047): belief-ядро — статусы рёбер, auto-confirm, answer_belief."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_NEGATED,
    STATUS_RETRACTED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.materialize import apply_parse
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import (
    REASON_HALLUCINATION,
    REASON_STALE_REFERENCE,
    Verifier,
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def make_dialogue() -> Dialogue:
    return Dialogue(KnowledgeGraph(MemoryStorage(), system_context=True), Config(), learning=False)


def edge_to(graph: KnowledgeGraph, target_name: str) -> Edge | None:
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def add_edge_without_status(graph: KnowledgeGraph) -> Edge:
    source = graph.add_node(Node("трава", NodeType.CONCEPT))
    target = graph.add_node(Node("зеленый", NodeType.PROPERTY))
    return graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.HAS_PROPERTY,
            weight=0.8,
        )
    )


# --- 1. статусы и API графа ---------------------------------------------


def test_edge_without_status_reads_as_asserted():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = add_edge_without_status(graph)

    assert edge.status == STATUS_ASSERTED
    assert edge.is_active is True
    assert edge.is_negated is False
    assert edge.is_retracted is False
    assert graph.get_status(edge.id) == STATUS_ASSERTED
    assert graph.is_active(edge.id) is True


def test_graph_set_status_updates_weight_and_activation():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = add_edge_without_status(graph)

    graph.set_status(edge.id, STATUS_RETRACTED)
    assert graph.get_status(edge.id) == STATUS_RETRACTED
    assert graph.is_active(edge.id) is False
    assert edge.is_retracted is True
    assert edge.is_negated is True
    assert edge.weight == Edge.MIN_WEIGHT

    graph.set_status(edge.id, STATUS_ASSERTED)
    assert graph.is_active(edge.id) is True
    assert edge.weight > Edge.MIN_WEIGHT

    graph.set_status(edge.id, STATUS_NEGATED)
    assert graph.is_active(edge.id) is False
    assert edge.weight == Edge.MIN_WEIGHT

    with pytest.raises(ValueError):
        graph.set_status(edge.id, "unknown-status")
    with pytest.raises(KeyError):
        graph.get_status("00000000-0000-0000-0000-000000000000")


# --- 2. auto-confirm asserted → confirmed -------------------------------


def test_auto_confirm_on_repeat_in_next_turn():
    dialogue = make_dialogue()

    dialogue.turn("я твой создатель")
    edge = edge_to(dialogue.graph, "создатель")
    assert edge is not None
    assert edge.status == STATUS_ASSERTED
    assert edge.metadata["asserted_by"] == "user"
    assert edge.metadata["asserted_turn"] == 0
    assert "confirmed_turn" not in edge.metadata

    dialogue.turn("я твой создатель")
    assert edge.status == STATUS_CONFIRMED
    assert edge.metadata["confirmed_turn"] == 1
    assert edge.metadata["confirmed_by"] == "user"
    assert edge.metadata["asserted_turn"] == 0


def test_repeat_within_same_turn_stays_asserted(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    for _ in range(2):
        apply_parse(
            parser.parse("трава зеленая"), graph, turn_index=3
        )
    edge = edge_to(graph, "зеленый")
    assert edge is not None
    assert edge.status == STATUS_ASSERTED
    assert edge.metadata["asserted_turn"] == 3


def test_negated_edge_is_restored_to_asserted_not_confirmed(parser):
    # M47.2 (DEBT-316): положительное повторное утверждение чинит negated
    # через restore_edge в asserted, но не перескакивает в confirmed.
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(parser.parse("трава синяя"), graph, turn_index=0)
    edge = edge_to(graph, "синий")
    assert edge is not None
    graph.set_status(edge.id, STATUS_NEGATED)

    apply_parse(parser.parse("трава синяя"), graph, turn_index=1)
    assert graph.get_status(edge.id) == STATUS_ASSERTED
    assert edge.weight > Edge.MIN_WEIGHT
    assert edge.metadata.get("asserted_turn") == 1
    assert "negated_by" not in edge.metadata


def test_confirmed_edge_keeps_first_confirmation_turn(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    for turn in (0, 1, 2):
        apply_parse(parser.parse("яблоко красное"), graph, turn_index=turn)
    edge = edge_to(graph, "красный")
    assert edge is not None
    assert edge.status == STATUS_CONFIRMED
    assert edge.metadata["confirmed_turn"] == 1


def test_apply_parse_stamps_ingest_origin(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(
        parser.parse("трава зеленая"),
        graph,
        turn_index=0,
        asserted_by="ingest",
    )
    edge = edge_to(graph, "зеленый")
    assert edge is not None
    assert edge.metadata["asserted_by"] == "ingest"


# --- 3. Верификатор читает статусы --------------------------------------


def test_verifier_reports_stale_reference_for_retracted(parser):
    verifier = Verifier(
        parser=parser,
        graph=KnowledgeGraph(MemoryStorage(), system_context=True),
        language="ru",
    )
    fact = list(parser.parse("трава зеленая").facts())[0]
    fact.metadata["status"] = STATUS_RETRACTED

    stale = verifier.verify_facts(
        "Трава зеленая.", [fact], stale_facts=[fact]
    )
    assert stale.allowed is False
    assert stale.reason == REASON_STALE_REFERENCE

    hidden = verifier.verify_facts("Трава зеленая.", [fact])
    assert hidden.allowed is False
    assert hidden.reason == REASON_HALLUCINATION


def test_verifier_allows_asserted_confirmed_and_legacy_facts(parser):
    verifier = Verifier(
        parser=parser,
        graph=KnowledgeGraph(MemoryStorage(), system_context=True),
        language="ru",
    )
    for status in (None, STATUS_ASSERTED, STATUS_CONFIRMED):
        fact = list(parser.parse("трава зеленая").facts())[0]
        if status is not None:
            fact.metadata["status"] = status
        result = verifier.verify_facts("Трава зеленая.", [fact])
        assert result.allowed is True, (status, result.violations)


# --- 4. Интент answer_belief --------------------------------------------


def test_belief_question_unknown():
    dialogue = make_dialogue()
    turn = dialogue.turn("ты веришь, что я программист?")

    assert turn.intent == "answer_belief"
    assert turn.response == "Я такого не помню."


def test_belief_question_asserted_then_confirmed():
    dialogue = make_dialogue()
    dialogue.turn("я программист")

    asserted = dialogue.turn("ты веришь, что я программист?")
    assert asserted.intent == "answer_belief"
    assert asserted.response == (
        "Ты так говорил, но подтверждения у меня нет."
    )

    dialogue.turn("я программист")
    edge = edge_to(dialogue.graph, "программист")
    assert edge is not None and edge.status == STATUS_CONFIRMED

    confirmed = dialogue.turn("ты веришь, что я программист?")
    assert confirmed.intent == "answer_belief"
    assert confirmed.response == "Да, я это знаю."


def test_answer_belief_knows_about_me_and_what_told():
    dialogue = make_dialogue()
    dialogue.turn("я твой создатель")

    knows = dialogue.turn("что ты знаешь обо мне?")
    assert knows.intent == "answer_belief"
    assert knows.response == "Я помню то, что ты говорил один раз."

    told = dialogue.turn("что я тебе говорил?")
    assert told.intent == "answer_belief"
    assert told.response == "Я помню то, что ты мне рассказывал."


def test_answer_belief_source_and_sure():
    dialogue = make_dialogue()

    source = dialogue.turn("откуда ты знаешь?")
    assert source.intent == "answer_belief"
    assert "неоткуда" in source.response

    sure = dialogue.turn("ты уверен?")
    assert sure.intent == "answer_belief"
    assert sure.response == (
        "Я не уверен: ты мне об этом ещё не говорил."
    )


def test_answer_belief_does_not_write_edges():
    dialogue = make_dialogue()
    before = len(dialogue.graph.edges)

    turn = dialogue.turn("ты веришь, что я космонавт?")

    assert turn.intent == "answer_belief"
    assert len(dialogue.graph.edges) == before


def test_answer_belief_does_not_break_existing_intents():
    belief = make_dialogue()
    assert belief.turn("ты в это веришь?").intent == "ответить_прямо"

    creator = make_dialogue()
    creator.turn("я твой создатель")
    assert (
        creator.turn("ты веришь в то, что я твой создатель?").intent
        == "confirm_creator"
    )

    identity = make_dialogue()
    identity.turn("я саша")
    turn = identity.turn("кто я такой?")
    assert turn.intent == "answer_identity"
    assert turn.response == "Ты — Саша."
