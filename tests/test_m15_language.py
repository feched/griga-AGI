"""M15: структурные правила для синонимов, мета-слов и вопросов о мнении.

Все тесты используют ``use_syntax=False`` и in-memory хранилище, поэтому
не зависят от UDPipe и PostgreSQL. Проверяются именно правила разбора и
выбора намерения, а не списки конкретных фраз.
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def _dialogue(parser, graph):
    return Dialogue(graph, learning=False, parser=parser)


# --- 1. синоним при разных частях речи --------------------------------


def test_mixed_pos_dash_is_synonym(parser):
    result = parser.parse("опять - повторение")

    statement = result.find_statement(
        "опять", RelationType.SYNONYM, "повторение"
    )
    assert statement is not None
    assert statement.is_fact
    assert result.error is None


def test_mixed_pos_copula_is_synonym(parser):
    result = parser.parse("опять это повторение")

    assert (
        result.find_statement(
            "опять", RelationType.SYNONYM, "повторение"
        )
        is not None
    )
    assert (
        result.find_statement(
            "опять", RelationType.IS_A, "повторение"
        )
        is None
    )


def test_noun_copula_stays_is_a(parser):
    result = parser.parse("Трава — это растение")

    assert (
        result.find_statement(
            "трава", RelationType.IS_A, "растение"
        )
        is not None
    )


# --- 2. сочинительные связки = два факта -------------------------------


def test_coordinated_copulas_give_two_facts(parser):
    result = parser.parse("снова это опять, а опять это повторение")

    assert (
        result.find_statement("снова", RelationType.SYNONYM, "опять")
        is not None
    )
    assert (
        result.find_statement(
            "опять", RelationType.SYNONYM, "повторение"
        )
        is not None
    )


def test_coordinated_copulas_without_comma(parser):
    result = parser.parse("снова это опять и опять это повторение")

    assert (
        result.find_statement("снова", RelationType.SYNONYM, "опять")
        is not None
    )
    assert (
        result.find_statement(
            "опять", RelationType.SYNONYM, "повторение"
        )
        is not None
    )


# --- 3. «слово X обозначает Y» -----------------------------------------


def test_meta_word_definition_is_is_a(parser, graph):
    dialogue = _dialogue(parser, graph)

    turn = dialogue.turn("слово опять обозначает повторение")

    assert turn.intent == "запомнить_факт"
    statement = turn.parse.find_statement(
        "опять", RelationType.IS_A, "повторение"
    )
    assert statement is not None
    assert statement.is_fact


@pytest.mark.parametrize(
    "text",
    [
        "слово «опять» обозначает повторение",
        "«опять» обозначает повторение",
        "опять обозначает повторение",
    ],
)
def test_meta_meaning_phrasings(parser, text):
    result = parser.parse(text)

    assert (
        result.find_statement(
            "опять", RelationType.IS_A, "повторение"
        )
        is not None
    )
    is_a = [
        statement
        for statement in result.statements
        if statement.relation is RelationType.IS_A
    ]
    assert len(is_a) == 1


# --- 4. мета-вопросы об определении ------------------------------------


def test_meta_definition_question_is_not_yes_no(parser, graph):
    dialogue = _dialogue(parser, graph)
    dialogue.turn("я люблю яблоки")

    turn = dialogue.turn("что значит я снова поел яблок?")

    assert turn.parse.markers.definition
    assert turn.intent in {"уточнить", "признать_незнание"}
    assert not turn.response.casefold().startswith("да")


def test_meta_definition_uses_known_synonym(parser, graph):
    dialogue = _dialogue(parser, graph)
    dialogue.turn("снова это заново")

    turn = dialogue.turn("что значит снова?")

    assert turn.intent == "ответить_прямо"
    assert "заново" in turn.response.casefold()


# --- 5. вопросы о вере и мнении ----------------------------------------


def test_belief_question_is_not_answer_about_self(parser, graph):
    turn = _dialogue(parser, graph).turn("ты в это веришь?")

    assert turn.intent == "ответить_прямо"
    assert turn.intent != "ответить_о_себе"
    assert "верой" in turn.response.casefold()


def test_belief_verb_does_not_route_to_self(parser, graph):
    turn = _dialogue(parser, graph).turn("что ты думаешь?")

    assert turn.intent != "ответить_о_себе"
    assert turn.intent in {"ответить_прямо", "уточнить", "признать_незнание"}
