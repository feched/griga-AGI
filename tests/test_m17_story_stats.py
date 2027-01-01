"""M17: дубли времени, эмпатия к длинным историям, статистика графа.

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище, поэтому не зависят от UDPipe и PostgreSQL.
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.interfaces.agent import format_trace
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


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


# --- 1. время события не дублируется ----------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("сегодня я проснулся сегодня", "сегодня"),
        (
            "я проснулся сегодня утром сегодня в 7",
            "сегодня утром в 07:00",
        ),
        ("я проснулся утром сегодня в 7:00", "утром сегодня в 7:00"),
    ],
)
def test_event_time_has_no_duplicates(parser, text, expected):
    result = parser.parse(text)

    assert len(result.events) == 1
    assert result.events[0].time == expected


def test_event_reply_does_not_repeat_date(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("сегодня я проснулся сегодня")

    assert turn.intent == "запомнить_событие"
    assert turn.response.count("сегодня") == 1


# --- 2. длинная история получает эмпатичный ответ ---------------------


LONG_STORY = (
    # M32: блок длиннее 200 символов уходит в режим обучения, поэтому
    # история для проверки эмпатии держится чуть ниже порога.
    "вчера я проснулся рано утром и пошёл на кухню приготовил завтрак "
    "собрал детей в школу поехал на работу там было много встреч и "
    "разговоров вернулся домой приготовил ужин"
)


def test_long_event_story_gets_story_intent(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn(LONG_STORY)

    assert len(turn.parse.text.split()) > 25
    assert turn.parse.events
    assert turn.intent == "ack_story"
    assert turn.response


def test_short_event_is_still_acknowledged_as_event(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("я сегодня поспал и поел")

    assert turn.intent == "запомнить_событие"


# --- 3. статистика графа в трассе -------------------------------------


def test_turn_stats_record_graph_changes(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("трава зелёная")

    assert set(turn.stats) == {
        "nodes_added",
        "edges_added",
        "nodes_activated",
    }
    assert turn.stats["nodes_added"] >= 1
    assert turn.stats["edges_added"] == 1
    assert turn.stats["nodes_activated"] >= 1


def test_format_trace_includes_graph_stats(graph, parser):
    dialogue = make_dialogue(graph, parser)
    turn = dialogue.turn("трава зелёная")

    trace = format_trace(turn)

    assert "[граф: +" in trace
    assert "· активно:" in trace
    assert f"активно: {turn.stats['nodes_activated']}" in trace
