"""M47.6: `strip_fillers` разделён на эмпатию и служебные слова (ADR-047)."""

import pytest

from griga.config import Config
from griga.perception.parser import PerceptionParser
from griga.speech.preprocessor import (
    strip_discourse_markers,
    strip_empathy_clauses,
    strip_fillers,
)
from griga.speech.verifier import Verifier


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


def test_verifier_keeps_empathy_and_allowed_fact():
    parser = PerceptionParser(Config())
    allowed = parser.parse("Вулкан — это гора.").statements
    verifier = Verifier(parser)
    raw = "Рад, что ты спрашиваешь! Вулкан — это гора."
    result = verifier.verify(raw, allowed_facts=allowed)
    assert result.allowed
    assert result.text == raw
