"""BUG-002: «давай я расскажу тебе как прошел мой день» — приглашение к рассказу.

Реплика с эмоциональным модификатором («супер подробно») и маркером
narrative_start должна получать Intent.NARRATIVE_START и ответ-приглашение,
а не эмпатию «Здорово! Рад за тебя.».
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.speech.intents import Intent, WorkingMemory, choose_intent
from griga.storage.memory import MemoryStorage

PHRASE = "давай я расскажу тебе как прошел мой день. супер подробно"
ALLOWED_RESPONSES = {"Расскажи, я слушаю.", "Давай, расскажи подробнее."}


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(parser):
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        learning=False,
        parser=parser,
    )


def test_phrase_marks_narrative_start(parser):
    result = parser.parse(PHRASE)

    assert result.markers.narrative_start is True


def test_choose_intent_is_narrative_start(parser):
    result = parser.parse(PHRASE)
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    memory = WorkingMemory((), 0.0, 5)

    assert choose_intent(result, graph, memory).intent is Intent.NARRATIVE_START


def test_dialogue_invites_to_tell_narrative(parser):
    turn = make_dialogue(parser).turn(PHRASE)

    assert turn.intent == Intent.NARRATIVE_START.value
    assert turn.response in ALLOWED_RESPONSES
    assert turn.response != "Здорово! Рад за тебя."


def test_true_empathy_still_works(parser):
    """Правка не ломает подлинную эмпатию."""
    turn = make_dialogue(parser).turn("Мне очень грустно.")

    assert turn.intent == Intent.EMPATHIZE.value
