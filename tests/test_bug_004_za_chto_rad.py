"""BUG-004: «за что ты рад?» — честный ответ, а не справка о себе."""

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.speech.intents import Intent, choose_intent
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import WorkingMemory

PHRASE = "за что ты рад?"
BAD_INVENTION = "Я рад, что могу помогать людям в общении!"
ALLOWED_INTENTS = {
    Intent.ANSWER_WHY,
    Intent.ADMIT_IGNORANCE,
    Intent.CLARIFY,
}
HONEST_MARKERS = (
    "не говорил",
    "не знаю",
    "уточни",
    "не понял",
    "о чём",
    "о чем",
)


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(parser) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        parser=parser,
        learning=False,
        language="ru",
    )


def assert_honest(response: str) -> None:
    lowered = response.casefold()
    assert BAD_INVENTION.casefold() not in lowered
    assert "я рад" not in lowered
    assert "помогать людям" not in lowered
    assert any(marker in lowered for marker in HONEST_MARKERS), response


def test_parse_marks_why_question(parser):
    result = parser.parse(PHRASE)

    assert result.markers.is_question is True
    assert result.markers.why_question is True
    assert result.markers.why_kind in {"why", "reason", "za_chto"}


def test_choose_intent_is_not_answer_self(parser):
    result = parser.parse(PHRASE)
    graph = make_dialogue(parser).graph
    memory = WorkingMemory((), 0.0, 5)

    decision = choose_intent(result, graph, memory)

    assert decision.intent is not Intent.ANSWER_SELF
    assert decision.intent in ALLOWED_INTENTS


def test_dialogue_does_not_answer_self(parser):
    turn = make_dialogue(parser).turn(PHRASE)

    assert turn.intent != Intent.ANSWER_SELF.value
    assert turn.intent in {intent.value for intent in ALLOWED_INTENTS}
    assert turn.plan is not None
    assert_honest(turn.response)


def test_two_turn_dialogue_second_turn_is_honest(parser):
    """Ход 2 после обычного хода: Гриша «рад» не говорил."""
    dialogue = make_dialogue(parser)

    first = dialogue.turn("Привет")
    second = dialogue.turn(PHRASE)

    assert "рад" not in first.response.casefold()
    assert second.intent != Intent.ANSWER_SELF.value
    assert second.response != BAD_INVENTION
    assert_honest(second.response)


def test_plain_why_question_still_answer_why(parser):
    """Регрессия: обычное «Почему ты рад?» остаётся ANSWER_WHY."""
    turn = make_dialogue(parser).turn("Почему ты рад?")

    assert turn.intent == Intent.ANSWER_WHY.value
