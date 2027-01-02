"""M16: несколько событий, время в метаданных, контекст и грамматика.

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище, поэтому не зависят от UDPipe и PostgreSQL.
"""

from datetime import datetime, timezone

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage
from griga.visualization import build_snapshot


FIXED_NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False)),
        clock=lambda: FIXED_NOW,
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


# --- 1. несколько событий в одном предложении -------------------------


def test_coordinated_verbs_produce_two_events(parser):
    result = parser.parse("я сегодня и поспал и поел")

    assert [event.action_form for event in result.events] == [
        "поспал",
        "поел",
    ]
    assert all(event.time == "сегодня" for event in result.events)


def test_coordinated_events_are_written_for_user(graph, parser):
    dialogue = make_dialogue(graph, parser)
    turn = dialogue.turn("я сегодня и поспал и поел")

    assert turn.intent == "запомнить_событие"
    events = {
        node.metadata.get("action_form"): node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
    }
    user = graph.find_node("пользователь", NodeType.USER)
    assert set(events) == {"поспал", "поел"}
    assert user is not None


# --- 2. время — метаданные события, а не узел -------------------------


def test_event_time_is_metadata_not_graph_node(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я сегодня проснулся в 07:00")

    event = next(
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
    )
    assert event.name.startswith("проснулся_")
    assert event.metadata.get("date") == FIXED_NOW.date().isoformat()
    assert event.metadata.get("date_label") == "сегодня"
    assert event.metadata.get("time") == "07:00"
    assert graph.find_node("сегодня в 07:00", NodeType.CONCEPT) is None


def test_snapshot_exposes_event_time_for_tooltip(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я сегодня проснулся в 07:00")

    snapshot = build_snapshot(graph)
    event = next(
        node for node in snapshot.nodes if node.type == "event"
    )
    metadata = dict(event.metadata)
    assert metadata.get("date") == FIXED_NOW.date().isoformat()
    assert metadata.get("date_label") == "сегодня"
    assert metadata.get("time") == "07:00"


# --- 3. пересказ контекста --------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "о чем мы говорили?",
        "о чём мы говорили?",
        "что мы обсуждали?",
        "что я рассказывал?",
    ],
)
def test_context_question_is_summary(graph, parser, question):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я сегодня и поспал и поел")

    turn = dialogue.turn(question)

    assert turn.intent == "summarize_context"
    assert "поспал" in turn.response
    assert "поел" in turn.response
    assert "говорили" in turn.response.casefold()


def test_summary_without_history_is_honest(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("о чем мы говорили?")

    assert turn.intent == "summarize_context"
    assert "не говорили" in turn.response.casefold()


# --- 4. честная граница про грамматику --------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "что такое глагол?",
        "что такое наречие?",
        "какой падеж у слова стол?",
    ],
)
def test_grammar_question_is_linguistic_limit(graph, parser, question):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn(question)

    assert turn.intent == "linguistic_limit"
    assert "не разбираюсь в грамматике" in turn.response.casefold()
