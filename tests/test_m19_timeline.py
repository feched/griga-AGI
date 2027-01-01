"""M19: абсолютные даты, уникальные события и вопросы по времени.

Часы парсера подменены фиксированной датой, поэтому тесты не зависят
от дня запуска.
"""

from datetime import datetime

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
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


def event_nodes(graph):
    return [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
    ]


# --- 1. относительные даты становятся абсолютными ---------------------


def test_yesterday_becomes_absolute_date(parser):
    result = parser.parse("я вчера поел суп")

    assert len(result.events) == 1
    event = result.events[0]
    assert event.date == "2026-12-02"
    assert event.date_label == "вчера"


def test_event_without_date_defaults_to_today(parser):
    result = parser.parse("я поел суп")

    assert result.events[0].date == "2026-12-03"
    assert result.events[0].date_label is None


# --- 2. у события уникальное имя и метаданные -------------------------


def test_event_node_name_contains_date(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")

    event = event_nodes(graph)[0]
    assert event.name == "поел_2026-12-02"
    assert event.metadata.get("date") == "2026-12-02"
    assert event.metadata.get("date_label") == "вчера"
    assert event.metadata.get("action") == "поесть"
    assert event.metadata.get("action_form") == "поел"


def test_event_node_name_contains_clock(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп в 12:00")

    event = event_nodes(graph)[0]
    assert event.name == "поел_2026-12-02_12:00"
    assert event.metadata.get("time") == "12:00"


def test_event_object_has_semantic_property(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")

    event = event_nodes(graph)[0]
    labels = {
        edge.metadata.get("label")
        for edge in graph.get_out_edges(event.id)
    }
    assert "еда" in labels


def test_same_action_on_different_days_is_not_overwritten(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")
    dialogue.turn("я сегодня поел суп")

    names = {node.name for node in event_nodes(graph)}
    assert names == {"поел_2026-12-02", "поел_2026-12-03"}


# --- 3. вопрос фильтрует события по дате ------------------------------


def test_question_about_yesterday_answers_with_date(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")
    dialogue.turn("я сегодня зашел в магазин")

    turn = dialogue.turn("Что я ел вчера?")

    assert turn.intent == "answer_personal_fact"
    assert turn.response == "Вчера ты поел суп."


def test_question_about_today_filters_out_yesterday(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")
    dialogue.turn("я сегодня поел суп")

    turn = dialogue.turn("Что я ел сегодня?")

    assert turn.intent == "answer_personal_fact"
    assert turn.response == "Сегодня ты поел суп."


def test_question_about_day_without_events_admits_ignorance(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")

    turn = dialogue.turn("Что я ел позавчера?")

    assert turn.intent == "признать_незнание"


def test_question_with_absolute_date(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я вчера поел суп")

    turn = dialogue.turn("Что я ел 2026-12-02?")

    assert turn.intent == "answer_personal_fact"
    assert turn.response == "2026-12-02 ты поел суп."
