"""M47.6: `strip_fillers` разделён на эмпатию и служебные слова (ADR-047)."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception.materialize import apply_parse
from griga.perception.parser import PerceptionParser
from griga.speech.preprocessor import (
    strip_discourse_markers,
    strip_empathy_clauses,
    strip_fillers,
)
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage


class FakeStylist:
    """Один заранее записанный ответ LLM."""

    def __init__(self, output: str) -> None:
        self.output = output
        self.last_model_name = "replay"

    def generate(self, **kwargs):
        return self.output


def test_discourse_markers_do_not_touch_empathy():
    assert (
        strip_discourse_markers("Слушай, трава — растение.")
        == "трава — растение."
    )
    assert (
        strip_discourse_markers("Понимаю, что тебе тяжело.")
        == "Понимаю, что тебе тяжело."
    )


def test_empathy_clauses_do_not_touch_discourse():
    assert strip_empathy_clauses("Рад, что ты спрашиваешь.") == ""
    assert (
        strip_empathy_clauses("Слушай, трава — растение.")
        == "Слушай, трава — растение."
    )


def test_empathy_contrast_keeps_main_clause():
    assert (
        strip_empathy_clauses("Понимаю, что тяжело, но трава — растение.")
        == "трава — растение."
    )


@pytest.mark.parametrize(
    "text",
    [
        "Вулкан — это гора. Объясни подробнее.",
        "Слушай, вулкан — это гора.",
        "К сожалению, вулкан — это гора.",
        "Понимаю, что тебе тяжело.",
        "Рад, что ты спрашиваешь! Вулкан — это гора.",
        "Извини, не понял, что такое вулкан.",
        "Объясни подробнее.",
    ],
)
def test_strip_fillers_is_composition(text):
    """Совместимая обёртка — ровно эмпатия, затем дискурс."""
    assert strip_fillers(text) == strip_discourse_markers(
        strip_empathy_clauses(text)
    )


def test_verifier_ignores_empathy_without_blocking():
    parser = PerceptionParser(Config())
    allowed = parser.parse("Трава — растение.").statements
    verifier = Verifier(parser)

    result = verifier.verify_facts(
        "Рад, что ты спрашиваешь! Трава — растение.",
        allowed_facts=allowed,
        intent="ответить_прямо",
    )

    assert result.allowed
    assert result.violations == ()


def test_dialogue_keeps_empathy_in_final_text():
    """Эмпатия — не филлер: финальный текст LLM уходит пользователю как есть."""
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(),
        learning=False,
        use_llm_stylist=True,
        stylist=FakeStylist("Рад, что ты спрашиваешь! Вулкан — это гора."),
    )
    apply_parse(dialogue.parser.parse("Вулкан — это гора."), dialogue.graph)

    raw = "Рад, что ты спрашиваешь! Вулкан — это гора."
    result = dialogue.turn("Вулкан — это гора?")

    assert dialogue.last_llm_verification is not None
    assert dialogue.last_llm_verification.allowed
    assert result.response == raw
