"""M48 / v0.6.2: регрессии по логу 2026-12-19.

Четыре исправления:
1. «чего ты перепутал» — вопрос-уточнение, а не statement/событие.
2. «мне 21 год» / «в 21 год» → факт о возрасте, «сколько мне лет?» → «21».
3. «Привет, я саша» — и приветствие, и имя пользователя.
4. «ПО это программное обеспечение» — сокращение сохраняет регистр.
"""

from __future__ import annotations

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import STATUS_STRANGE
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import SpeechAct
from griga.storage.memory import MemoryStorage

AGE_INGEST = (
    "я тебе совсем не рассказывал про гражданку, у меня появилась квартира, "
    "в 21 год, да да, при помощи родителей, и я делаю там сейчаас ремонт. "
    "А так как сегодня суббота и выходной сегодня еду туда заниматься делами. "
    "Гражданкой мы ее называем из за того что, она находиться на "
    "гражданском проспекте"
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def make_dialogue() -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(),
        learning=False,
        use_llm_stylist=False,
    )


# --- 1. «чего ты перепутал» --------------------------------------------


def test_chego_ty_pereputal_is_question_not_statement(parser):
    result = parser.parse("чего ты перепутал")

    assert result.markers.speech_act is SpeechAct.QUESTION
    assert result.markers.is_question
    assert result.markers.question_word == "чего"
    assert result.events == ()


def test_chego_ty_pereputal_clarifies_without_event_or_fact():
    dialogue = make_dialogue()

    turn = dialogue.turn("чего ты перепутал")

    assert turn.intent == "уточнить"
    assert turn.construction_id.startswith("clarify_")
    assert "перепутал" not in turn.response.casefold()
    assert not any(
        node.node_type is NodeType.EVENT for node in dialogue.graph.nodes.values()
    )
    assert not any(
        edge.metadata.get("label") == "перепутать"
        for edge in dialogue.graph.edges.values()
    )


def test_chego_ty_pereputal_with_question_mark_same_clarify():
    dialogue = make_dialogue()

    turn = dialogue.turn("чего ты перепутал?")

    assert turn.intent == "уточнить"
    assert turn.construction_id == "clarify_confused"


def test_chego_ty_hochesh_stays_self_question():
    dialogue = make_dialogue()

    turn = dialogue.turn("чего ты хочешь?")

    assert turn.intent == "ответить_о_себе"


def test_chego_eto_meta_phrase_stays_dialogue_meta():
    dialogue = make_dialogue()

    turn = dialogue.turn("а чего это ты на вы перешел?")

    assert turn.intent == "dialogue_meta"


def test_chego_to_is_not_a_bare_question(parser):
    result = parser.parse("чего-то не хватает")

    assert not result.markers.is_question
    assert result.markers.speech_act is SpeechAct.STATEMENT


# --- 2. возраст ---------------------------------------------------------


def test_age_from_v_21_god(parser):
    result = parser.parse("в 21 год")

    facts = [statement for statement in result.facts()]
    assert any(
        statement.subject.lemma == "пользователь"
        and statement.relation is RelationType.RELATED_TO
        and statement.object.lemma == "21"
        and statement.label == "возраст"
        for statement in facts
    )


def test_age_question_answers_21_after_direct_fact():
    dialogue = make_dialogue()

    first = dialogue.turn("мне 21 год")
    assert first.intent == "запомнить_факт"

    user = dialogue.graph.find_user_node()
    assert user is not None
    assert any(
        edge.metadata.get("label") == "возраст"
        and dialogue.graph.nodes[edge.target_id].name == "21"
        for edge in dialogue.graph.get_out_edges(user.id)
    )

    second = dialogue.turn("сколько мне лет?")
    assert second.intent == "answer_age"
    assert second.construction_id == "answer_age_known"
    assert "21" in second.response


def test_age_in_ingest_survives_and_answers_later():
    dialogue = make_dialogue()

    ingest = dialogue.turn(AGE_INGEST)
    assert ingest.intent == "ingest"

    user = dialogue.graph.find_user_node()
    assert user is not None
    age_edges = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if edge.metadata.get("label") == "возраст"
    ]
    assert any(
        dialogue.graph.nodes[edge.target_id].name == "21"
        for edge in age_edges
    )

    answer = dialogue.turn("сколько мне лет?")
    assert answer.intent == "answer_age"
    assert answer.construction_id == "answer_age_known"
    assert "21" in answer.response


# --- 3. «Привет, я саша» ------------------------------------------------


def test_greeting_with_name_records_name_and_greets():
    dialogue = make_dialogue()

    turn = dialogue.turn("Привет, я саша")

    assert turn.intent == "поздороваться"
    assert turn.construction_id == "greet_named"
    assert "Саша" in turn.response
    user = dialogue.graph.find_user_node()
    assert user is not None
    name_edges = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if edge.metadata.get("label") == "имя"
        and edge.is_active
    ]
    assert any(
        dialogue.graph.nodes[edge.target_id].name.casefold() == "саша"
        for edge in name_edges
    )


def test_greeting_with_events_still_acknowledged_as_story():
    dialogue = make_dialogue()

    turn = dialogue.turn("Привет, я поел и поспал")

    assert turn.intent == "ack_story"
    assert turn.construction_id == "ack_story_with_greeting"


# --- 4. «ПО это программное обеспечение» -------------------------------


def test_abbreviation_definition_keeps_uppercase_in_reply(parser):
    result = parser.parse("ПО это программное обеспечение")
    facts = [statement for statement in result.facts()]
    assert any(
        statement.subject.lemma == "ПО"
        and statement.subject.form == "ПО"
        and statement.object.lemma == "обеспечение"
        for statement in facts
    )

    dialogue = make_dialogue()
    turn = dialogue.turn("ПО это программное обеспечение")

    assert turn.intent == "запомнить_факт"
    assert "ПО — это обеспечение" in turn.response
    assert "по — это обеспечение" not in turn.response


# --- Дополнительная проверка: «я улей» ----------------------------------


def test_ya_uley_does_not_produce_ulya():
    dialogue = make_dialogue()

    turn = dialogue.turn("я улей")

    assert "уля" not in turn.response.casefold()
    user = dialogue.graph.find_user_node()
    assert user is not None
    uley_edges = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if dialogue.graph.nodes[edge.target_id].name.casefold() == "улей"
    ]
    assert uley_edges
    assert all(edge.status == STATUS_STRANGE for edge in uley_edges)
    assert all(not edge.is_active for edge in uley_edges)
