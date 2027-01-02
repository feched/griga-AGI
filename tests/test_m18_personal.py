"""M18: приветствие с историей, «я» в вопросах и личные факты.

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище, поэтому не зависят от UDPipe и PostgreSQL.
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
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


# --- 1. приветствие не перебивает историю -----------------------------


GREETING_STORY = (
    "Привет бро, а я уже дома, у меня сегодня было всего 2 урока, "
    "я поработал немного над сайтом и пошел домой, по пути зашел в "
    "несколько магазинов"
)


def test_long_greeting_story_is_acknowledged(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn(GREETING_STORY)

    assert len(turn.parse.text.split()) > 15
    assert turn.intent == "ack_story"
    assert turn.construction_id == "ack_story_with_greeting"
    assert turn.response.startswith("Привет!")


def test_greeting_with_several_events_is_acknowledged(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Привет, я поел и поспал")

    assert len(turn.parse.events) > 1
    assert turn.intent == "ack_story"
    assert turn.construction_id == "ack_story_with_greeting"


def test_short_greeting_stays_greeting(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Привет")

    assert turn.intent == "поздороваться"


# --- 2. «я» в вопросах — это пользователь -----------------------------


def test_question_pronoun_ya_maps_to_user(parser):
    result = parser.parse("Где я сегодня был?")

    lemmas = {mention.lemma for mention in result.nodes}
    assert "пользователь" in lemmas
    assert "я" not in lemmas
    assert any(
        mention.node_type.value == "user" for mention in result.nodes
    )


# --- 3. вопрос о личных событиях --------------------------------------


def test_where_was_i_answers_from_events(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я сегодня зашел в магазин")

    turn = dialogue.turn("Где я сегодня был?")

    assert turn.intent == "answer_personal_fact"
    assert "магазин" in turn.response


def test_what_did_i_do_answers_from_events(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я сегодня зашел в магазин")

    turn = dialogue.turn("Что я делал сегодня?")

    assert turn.intent == "answer_personal_fact"
    assert "зашел" in turn.response


def test_personal_question_without_events_admits_ignorance(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Где я был?")

    assert turn.intent == "признать_незнание"


def test_present_tense_fact_is_not_a_past_event(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я живу в Москве")

    turn = dialogue.turn("Где я живу?")

    assert turn.intent != "answer_personal_fact"
    assert "Москве" in turn.response
