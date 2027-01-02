"""M13: узел [Гриша], извлечение событий и чистка дублей USER.

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище, поэтому не зависят от UDPipe и PostgreSQL.
"""

from datetime import datetime, timezone

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.memory.users import UserDirectory
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage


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


# --- 1. «ты» → [Гриша] -------------------------------------------------


def test_node_types_include_self_and_event():
    assert NodeType.SELF.value == "self"
    assert NodeType.EVENT.value == "event"


def test_second_person_maps_to_self_node(parser):
    result = parser.parse("Что ты хочешь?")

    self_nodes = [
        mention for mention in result.nodes
        if mention.node_type is NodeType.SELF
    ]
    assert [mention.lemma for mention in self_nodes] == ["гриша"]


def test_first_person_still_maps_to_user(parser):
    result = parser.parse("Я люблю кофе.")

    user_mentions = [
        mention
        for mention in result.nodes
        if mention.node_type is NodeType.USER
    ]
    assert [mention.lemma for mention in user_mentions] == ["пользователь"]
    assert all(
        mention.node_type is not NodeType.SELF
        for mention in result.nodes
    )


# --- 2. начало рассказа только для глаголов речи -----------------------


def test_modal_action_is_a_fact_not_narrative_start(parser):
    result = parser.parse("я собираюсь устроить генеральную уборку")

    assert result.markers.narrative_start is False
    assert (
        result.find_statement(
            "пользователь", RelationType.RELATED_TO, "уборка"
        )
        is not None
    )


def test_modal_speech_verb_is_narrative_start(parser):
    result = parser.parse("хочу рассказать как прошел мой день")

    assert result.markers.narrative_start is True


# --- 3. извлечение событий --------------------------------------------


def test_past_event_extracts_time_and_object(parser):
    result = parser.parse("я вчера поел суп")

    assert len(result.events) == 1
    event = result.events[0]
    assert event.action == "поесть"
    assert event.action_form == "поел"
    assert event.object == "суп"
    assert event.time == "вчера"

    event_lemma = next(
        mention.lemma
        for mention in result.nodes
        if mention.node_type is NodeType.EVENT
    )
    # M19: имя события составное — «поел_2026-12-02».
    assert event_lemma.startswith("поел_")
    assert (
        result.find_statement(
            "пользователь", RelationType.RELATED_TO, event_lemma
        )
        is not None
    )
    # M16: время события не создаёт отдельный узел и ребро.
    assert (
        result.find_statement(
            event_lemma, RelationType.RELATED_TO, "вчера"
        )
        is None
    )
    assert (
        result.find_statement(event_lemma, RelationType.RELATED_TO, "суп")
        is not None
    )


def test_event_extracts_clock_time(parser):
    result = parser.parse("я сегодня проснулся в 12")

    assert len(result.events) == 1
    assert result.events[0].time == "сегодня в 12:00"


def test_present_tense_is_not_an_event(parser):
    result = parser.parse("я люблю кофе")

    assert result.events == ()


def test_event_turn_is_acknowledged_as_story(graph, parser):
    dialogue = Dialogue(graph, learning=False, parser=parser)
    turn = dialogue.turn("я сегодня проснулся в 12")

    assert turn.intent == "запомнить_событие"
    assert "проснулся" in turn.response.casefold()
    assert "12:00" in turn.response

    event = next(
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
    )
    assert event.name.startswith("проснулся_")
    assert event.metadata.get("time") == "12:00"
    assert event.metadata.get("date") == FIXED_NOW.date().isoformat()
    assert event.metadata.get("date_label") == "сегодня"
    assert graph.find_node("сегодня в 12:00", NodeType.CONCEPT) is None
    user = graph.find_node("пользователь", NodeType.USER)
    assert user is not None
    assert graph.find_edge(user.id, event.id, RelationType.RELATED_TO)


# --- 4. вопросы о Грише ------------------------------------------------


def test_question_about_self_is_answered(graph):
    dialogue = Dialogue(graph, learning=False)
    turn = dialogue.turn("что такое ты?")

    assert turn.intent == "ответить_о_себе"
    assert "гриша" in turn.response.casefold()
    assert dialogue.last_error is None


def test_unknown_topic_is_not_confused_with_self(graph):
    dialogue = Dialogue(graph, learning=False)
    turn = dialogue.turn("ты знаешь что такое утро?")

    assert turn.intent == "признать_незнание"
    assert "ты" not in turn.response.casefold()


# --- 5. чистка дублей USER --------------------------------------------


def test_cleanup_merges_duplicate_user_node():
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("пользователь")

    canonical = next(
        node
        for node in storage.load_all_nodes(user.id, include_global=False)
        if node.node_type is NodeType.USER
    )
    duplicate = Node(
        "пользователь пользователь",
        NodeType.USER,
        owner_id=user.id,
    )
    storage.save_node(duplicate)

    target = Node("кофе", NodeType.CONCEPT, owner_id=user.id)
    storage.save_node(target)
    storage.save_edge(
        Edge(
            source_id=duplicate.id,
            target_id=target.id,
            relation_type=RelationType.RELATED_TO,
            owner_id=user.id,
            metadata={"label": "любить"},
        )
    )

    removed = directory.cleanup_user_nodes(user)

    assert removed == 1
    remaining = [
        node
        for node in storage.load_all_nodes(user.id, include_global=False)
        if node.node_type is NodeType.USER
    ]
    assert [node.id for node in remaining] == [canonical.id]
    assert storage.load_all_nodes(user.id, include_global=False)
    assert any(
        edge.source_id == canonical.id
        and edge.target_id == target.id
        for edge in storage.load_all_edges(user.id, include_global=False)
    )


def test_cleanup_is_idempotent():
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("пользователь")

    assert directory.cleanup_user_nodes(user) == 0
    assert directory.cleanup_user_nodes(user) == 0
