"""Блок 0.9 (P5, DEBT-014): критерий перехода в долговременную память (ADR-005)."""

from __future__ import annotations

from griga.config import Config, PerceptionConfig
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.perception.models import Mention, Polarity, Statement
from griga.storage.memory import MemoryStorage


def _parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def _graph(storage):
    return KnowledgeGraph(storage, system_context=True)


def test_is_fact_criterion_asserted_vs_question():
    subject = Mention(lemma="трава", form="трава", pos="NOUN")
    obj = Mention(lemma="растение", form="растение", pos="NOUN")
    fact = Statement(
        subject=subject,
        relation=RelationType.IS_A,
        object=obj,
        label="это",
        polarity=Polarity.ASSERTED,
        is_question=False,
    )
    question = Statement(
        subject=subject,
        relation=RelationType.IS_A,
        object=obj,
        label="это",
        polarity=Polarity.ASSERTED,
        is_question=True,
    )
    negative = Statement(
        subject=subject,
        relation=RelationType.IS_A,
        object=obj,
        label="это",
        polarity=Polarity.NEGATED,
        is_question=False,
    )
    assert fact.is_fact is True
    assert question.is_fact is False
    assert negative.is_fact is False


def test_asserted_fact_reaches_durable_graph():
    parser = _parser()
    storage = MemoryStorage()
    graph = _graph(storage)
    result = parser.parse("Трава — это растение.")
    facts = result.facts()
    assert facts and all(statement.is_fact for statement in facts)
    apply_parse(result, graph)
    grass = graph.find_node("трава", NodeType.CONCEPT)
    plant = graph.find_node("растение", NodeType.CONCEPT)
    assert grass is not None and plant is not None
    edge = graph.find_edge(grass.id, plant.id, RelationType.IS_A)
    assert edge is not None and edge.is_active


def test_question_and_emotion_do_not_write_facts():
    parser = _parser()
    storage = MemoryStorage()
    graph = _graph(storage)

    question = parser.parse("что такое трава?")
    assert not question.facts()
    apply_parse(question, graph)
    assert not graph.edges

    emotion = parser.parse("я рад")
    assert not emotion.facts()
    assert emotion.markers.emotion is not None
    apply_parse(emotion, graph)
    assert not graph.edges
