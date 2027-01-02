"""M45: маршрутизация диалога — ingest, понимание, личность, роль."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import Verifier


@pytest.fixture()
def dialogue():
    return Dialogue(KnowledgeGraph(MemoryStorage(), system_context=True), Config(), learning=False)


def test_short_unknown_word_sets_honest_understanding(dialogue):
    dialogue.turn("фывапролд")
    turn = dialogue.turn("а тебе всё понятно?")
    assert turn.intent == "check_understanding"
    assert "фывапролд" in turn.response
    assert "всё понятно" not in turn.response.lower()


def test_ingest_unknown_words_are_not_forgotten(dialogue):
    dialogue.turn(
        "нормально, сегодня проснулся в 14, позавтрокали с улей, "
        "посмотрели стаса ай как просто за завтраком. Смотрели новый "
        "обзор на nothing phone 4a. Он ему не понравился. А вообще мы "
        "всю ночь смотрели the game awords 26, и мне показалось что он "
        "на много круче чем в 25 году. Новый bioshock, the witcher 4 и "
        "даже новая часть it take too. Нам очень понравилось. Грустно "
        "только что mewgenics ничего не выиграл"
    )
    turn = dialogue.turn("а тебе точно всё понятно из этого сообщения?")
    assert turn.intent == "check_understanding"
    assert "всё понятно" not in turn.response.lower()
    assert "не всё" in turn.response.lower()


def test_explain_failure_uses_last_unknown_word(dialogue):
    dialogue.turn("фывапролд")
    turn = dialogue.turn("что конкретно тебе не понятно?")
    assert turn.intent == "объяснить_непонимание"
    assert "фывапролд" in turn.response
    assert "всё понятно" not in turn.response.lower()


def test_creator_confirmation_flow(dialogue):
    first = dialogue.turn("я твой создатель")
    assert first.intent == "запомнить_факт"
    turn = dialogue.turn("ты мой создатель?")
    assert turn.intent == "confirm_creator"
    assert "да" in turn.response.lower()
    assert "говорил" in turn.response.lower()

    verifier = Verifier(
        parser=dialogue.parser, graph=dialogue.graph, language="ru"
    )
    check = verifier.verify(
        turn.response, turn.parse.facts(), intent=turn.intent
    )
    assert check.allowed, check.violations


def test_name_identity_flow(dialogue):
    dialogue.turn("я саша")
    who = dialogue.turn("кто я?")
    assert who.intent == "answer_identity"
    assert who.response == "Ты — Саша."

    named = dialogue.turn("кто такой саша?")
    assert named.intent == "answer_identity"
    assert named.response in {"Ты — Саша.", "Тебя зовут Саша."}


def test_meta_discussion_is_not_ingest(dialogue):
    turn = dialogue.turn(
        "смотри, мы только что обсуждали то, что я твой создатель, ты "
        "говоришь что это не так и что ты вообще не веришь мне, это "
        "правильно, но я хочу убедить тебя в том, что я твой создатель, "
        "так как это действительно так"
    )
    assert turn.intent == "dialogue_meta"
    assert turn.intent != "ingest"


def test_occupation_is_separate_from_identity(dialogue):
    dialogue.turn("я преподаватель в колледже")
    place = dialogue.turn("где я работаю?")
    assert place.intent == "answer_occupation"
    assert "колледж" in place.response.lower()

    profession = dialogue.turn("кем я работаю?")
    assert profession.intent == "answer_identity"
    assert "преподаватель" in profession.response.lower()


def test_small_talk_after_criticism(dialogue):
    turn = dialogue.turn(
        "давай, короче, пока забьем, я тебя научу играть в биошок "
        "сильно потом, а сейчас поговорим о насущем"
    )
    assert turn.intent == "small_talk"
