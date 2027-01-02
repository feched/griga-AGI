"""M20: причинно-следственные связи и ответ на «Почему?».

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище; часы парсера подменены фиксированной датой.
"""

from datetime import datetime

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage


NOW = datetime(2026, 12, 3, 12, 0)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False)),
        clock=lambda: NOW,
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


def causes_statements(result):
    return [
        statement
        for statement in result.statements
        if statement.relation is RelationType.CAUSES
    ]


def cause_edges(graph):
    return [
        edge
        for edge in graph.edges.values()
        if edge.relation_type is RelationType.CAUSES
    ]


# --- 1. онтология ------------------------------------------------------


def test_relation_type_causes_exists():
    assert RelationType.CAUSES.value == "causes"
    assert RelationType.CAUSES.label_ru == "вызывает"


# --- 2. парсер находит причину ----------------------------------------


def test_parser_links_cause_to_consequence(parser):
    result = parser.parse(
        "я опоздал, потому что автобус застрял в пробке"
    )

    causes = causes_statements(result)
    assert len(causes) == 1
    statement = causes[0]
    assert statement.subject.lemma.startswith("автобус_застрял")
    assert statement.object.lemma.startswith("опоздал")
    assert "автобус застрял в пробке" in statement.subject.features["phrase"]


def test_parser_understands_tak_kak(parser):
    result = parser.parse(
        "я опоздал, так как автобус застрял в пробке"
    )

    assert len(causes_statements(result)) == 1


def test_parser_understands_iz_za(parser):
    result = parser.parse("я не пошел гулять из-за дождя")

    causes = causes_statements(result)
    assert len(causes) == 1
    assert causes[0].subject.lemma.startswith("дождь")


# --- 3. причина хранится в графе --------------------------------------


def test_cause_edge_and_phrase_in_graph(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn(
        "я пошел в военкомат, потому что мне нужна справка"
    )

    edges = cause_edges(graph)
    assert len(edges) == 1
    cause = graph.nodes[edges[0].source_id]
    effect = graph.nodes[edges[0].target_id]
    assert cause.node_type is NodeType.EVENT
    assert cause.metadata.get("phrase") == "тебе нужна справка"
    assert effect.metadata.get("action") == "пойти"
    assert effect.metadata.get("date") == "2026-12-03"


# --- 4. ответ на «Почему?» --------------------------------------------


def test_why_question_answers_with_cause(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn(
        "я пошел в военкомат, потому что мне нужна справка"
    )

    turn = dialogue.turn("Почему я пошел в военкомат?")

    assert turn.intent == "answer_why"
    assert turn.response == "Потому что тебе нужна справка."


def test_why_question_iz_za_chego(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn(
        "я пошел в военкомат, потому что мне нужна справка"
    )

    turn = dialogue.turn("Из-за чего я пошел в военкомат?")

    assert turn.intent == "answer_why"
    assert turn.response == "Из-за того, что тебе нужна справка."


def test_why_question_without_cause_admits_ignorance(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я поел суп")

    turn = dialogue.turn("Почему я поел суп?")

    assert turn.intent == "answer_why"
    assert turn.response == "Я не знаю, почему это произошло."


def test_why_question_about_unknown_event_admits_ignorance(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Почему я пошел в военкомат?")

    assert turn.intent == "answer_why"
    assert turn.response == "Я не знаю, почему это произошло."
