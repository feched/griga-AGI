"""M26: цепочки действий, эллипсис, границы отрицания и притяжательные.

Тесты идут через полный конвейер «парсер → граф → диалог» и
используют синтаксический разбор по умолчанию (``use_syntax=True``).
"""

from datetime import datetime

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import (
    PerceptionParser,
    Polarity,
    apply_parse,
)
from griga.storage.memory import MemoryStorage


NOW = datetime(2026, 12, 4, 12, 0)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config(), clock=lambda: NOW)


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


def edge(graph, source: str, relation: RelationType, target: str):
    for item in graph.edges.values():
        if (
            graph.nodes[item.source_id].name == source
            and item.relation_type is relation
            and graph.nodes[item.target_id].name == target
        ):
            return item
    return None


# --- 1. цепочка действий ----------------------------------------------


def test_action_chain_creates_two_events_with_inherited_subject(parser):
    result = parser.parse("Я проснулся, приготовил завтрак")

    assert [event.action for event in result.events] == [
        "проснуться",
        "приготовить",
    ]
    assert result.events[1].object == "завтрак"

    event_facts = [
        statement
        for statement in result.statements
        if statement.label == "совершил"
    ]
    assert len(event_facts) == 2
    assert {statement.subject.lemma for statement in event_facts} == {
        "пользователь"
    }


def test_parataxis_chain_inherits_subject(parser):
    result = parser.parse("Я проснулся, приготовил")

    assert [event.action for event in result.events] == [
        "проснуться",
        "приготовить",
    ]


# --- 2. эллипсис подлежащего ------------------------------------------


def test_elliptical_past_verb_gets_user_subject(parser):
    result = parser.parse("Сделал завтрак")

    assert result.error is None
    assert [event.action for event in result.events] == ["сделать"]
    assert result.events[0].object == "завтрак"

    fact = next(
        statement
        for statement in result.statements
        if statement.label == "сделать"
    )
    assert fact.subject.lemma == "пользователь"
    assert fact.object.lemma == "завтрак"


# --- 3. границы отрицания ---------------------------------------------


def test_negation_stops_at_its_own_verb(parser):
    result = parser.parse(
        "Я не рассказывал про Ульяну, это моя девушка, я её люблю"
    )

    speech = next(
        statement
        for statement in result.statements
        if statement.label == "рассказывать_про"
    )
    assert speech.polarity is Polarity.NEGATED

    is_a = next(
        statement
        for statement in result.statements
        if statement.relation is RelationType.IS_A
    )
    assert is_a.subject.lemma == "ульяна"
    assert is_a.object.lemma == "девушка"
    assert is_a.polarity is Polarity.ASSERTED

    love = next(
        statement
        for statement in result.statements
        if statement.label == "любить"
    )
    assert love.subject.lemma == "пользователь"
    assert love.object.lemma == "ульяна"
    assert love.polarity is Polarity.ASSERTED


def test_negated_speech_fact_is_not_written_but_relationship_is(graph, parser):
    apply_parse(
        parser.parse(
            "Я не рассказывал про Ульяну, это моя девушка, я её люблю"
        ),
        graph,
    )

    assert (
        edge(
            graph,
            "пользователь",
            RelationType.RELATED_TO,
            "ульяна",
        )
        is not None
    )
    relationship = edge(
        graph, "ульяна", RelationType.IS_A, "девушка"
    )
    assert relationship is not None
    assert not relationship.is_negated


# --- 4. инверсия притяжательных ---------------------------------------


def test_possessive_inversion_answers_from_name(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Ульяна моя девушка")

    assert turn.intent == "запомнить_факт"
    assert turn.construction_id == "ack_possessive"
    assert turn.response == "Ульяна — твоя девушка."

    relationship = edge(
        graph, "ульяна", RelationType.IS_A, "девушка"
    )
    assert relationship is not None
    assert not relationship.is_negated


# --- 5. чистое приветствие --------------------------------------------


def test_pure_greeting_adds_no_nodes(graph, parser):
    dialogue = make_dialogue(graph, parser)
    before = len(graph.nodes)

    turn = dialogue.turn("Доброе утро")

    assert turn.intent == "поздороваться"
    assert turn.response.startswith("Привет")
    assert len(graph.nodes) == before
    assert graph.find_node("утро", NodeType.CONCEPT) is None
    assert graph.find_node("добрый", NodeType.PROPERTY) is None


# --- 6. консольный сценарий M26 ---------------------------------------


def test_m26_console_scenario(graph, parser):
    dialogue = make_dialogue(graph, parser)
    replies = [
        "Доброе утро",
        "Я проснулся, приготовил завтрак",
        "Сделал завтрак",
        "Я не рассказывал про Ульяну, это моя девушка, я её люблю",
        "Ульяна моя девушка",
    ]

    responses = [dialogue.turn(reply).response for reply in replies]

    assert responses == [
        "Привет! Я Гриша. Что расскажешь?",
        "Ты проснулся. А что было дальше?",
        "Ты сделал завтрак. А что было дальше?",
        "Ульяна — твоя девушка.",
        "Ульяна — твоя девушка.",
    ]
    assert graph.find_node("утро", NodeType.CONCEPT) is None
    assert (
        edge(graph, "ульяна", RelationType.IS_A, "девушка")
        is not None
    )
