"""M24: мета-вопросы, профессии, прилагательные и придаточные.

Тесты идут через полный конвейер «парсер → граф → диалог» и
используют синтаксический разбор по умолчанию (``use_syntax=True``).
"""

from datetime import datetime

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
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


# --- M24.1 мета-вопрос ------------------------------------------------


def test_meta_question_answers_about_politeness(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn(
        "Зачем ты каждый раз говоришь мне что ты Гриша?"
    )

    assert turn.intent == "meta_question"
    assert turn.construction_id.startswith("meta_question")
    assert "вежлив" in turn.response.casefold() or "представля" in (
        turn.response.casefold()
    )


def test_meta_question_does_not_need_graph(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Почему ты называешь себя Гришей?")

    assert turn.intent == "meta_question"
    assert turn.construction_id.startswith("meta_question")
    assert "не знаю" not in turn.response.casefold()


# --- M24.2 профессия и место работы -----------------------------------


def test_profession_and_workplace_are_remembered(graph, parser):
    apply_parse(parser.parse("Я преподаватель в колледже."), graph)

    assert edge(graph, "пользователь", RelationType.WORKS_AS, "преподаватель")
    assert edge(graph, "пользователь", RelationType.WORKS_IN, "колледж")


def test_profession_requires_explicit_pronoun(parser):
    result = parser.parse("Это моя фамилия.")

    assert not any(
        statement.relation is RelationType.WORKS_AS
        for statement in result.statements
    )


# --- M24.3 прилагательное в определении -------------------------------


def test_adjective_stays_in_definition(graph, parser):
    apply_parse(parser.parse("Работа это оплачиваемое занятие."), graph)

    assert edge(
        graph, "работа", RelationType.IS_A, "оплачиваемое занятие"
    )
    assert edge(graph, "занятие", RelationType.HAS_PROPERTY, "оплачивать")


# --- M24.4 приоритет свойств ------------------------------------------


def test_what_kind_question_prefers_property(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Работа это оплачиваемое занятие.")

    turn = dialogue.turn("Какое занятие?")

    assert turn.intent == "ответить_прямо"
    assert turn.construction_id == "answer_what_kind"
    assert turn.response == "Оплачиваемое."


# --- M24.5 придаточное «который» --------------------------------------


def test_relative_clause_keeps_verb_relation(graph, parser):
    apply_parse(
        parser.parse(
            "Преподаватель — это специалист, который передаёт "
            "знания студентам."
        ),
        graph,
    )

    assert edge(graph, "преподаватель", RelationType.IS_A, "специалист")
    relation = edge(
        graph, "специалист", RelationType.RELATED_TO, "знание"
    )
    assert relation is not None
    assert relation.metadata.get("label") == "передавать"
