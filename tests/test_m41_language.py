"""M41: язык — параметр сессии (ADR-041), после P4 без внешних моделей."""

import uuid

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.memory.users import User, _as_user
from griga.perception import PerceptionParser
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    detect_language,
    language_name,
)
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage


def make_dialogue(language="ru"):
    config = Config(memory=MemoryConfig(top_k=5))
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        parser=PerceptionParser(config),
        learning=False,
        language=language,
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Привет, как дела?", "ru"),
        ("Привет, как дела? локально", "ru"),
        ("Hello, how are you?", "en"),
        ("火山 — это гора", "zh"),
        ("12345 !!!", "unknown"),
        ("", "unknown"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


def test_default_language_is_russian():
    assert DEFAULT_LANGUAGE == "ru"
    assert language_name("ru") == "русском"
    assert language_name("en") == "английском"
    assert language_name("zh") == "китайском"


def test_user_defaults_to_russian():
    user = User(id=uuid.uuid4(), name="Аня", metadata={})

    assert user.language == "ru"


def test_user_language_comes_from_profile_metadata():
    user = _as_user(
        {
            "id": uuid.uuid4(),
            "name": "Ann",
            "metadata": {"language": "en"},
        }
    )

    assert user.language == "en"


def test_verifier_blocks_foreign_language_by_default():
    result = Verifier().verify("火山 — это гора", [])

    assert result.allowed is False
    assert result.reason == "language"


def test_verifier_accepts_session_language_english():
    result = Verifier(language="en").verify("I am Giga.", [])

    assert result.allowed is True, result.message


def test_verifier_accepts_session_language_chinese():
    result = Verifier(language="zh").verify("火山 — 是山。", [])

    assert result.allowed is True, result.message


def test_verifier_blocks_russian_in_english_session():
    result = Verifier(language="en").verify("Я Гриша.", [])

    assert result.allowed is False
    assert result.reason == "language"


def test_dialogue_passes_language_to_verifier():
    dialogue = make_dialogue(language="en")

    assert dialogue.language == "en"
    assert dialogue.verifier is not None
    assert dialogue.verifier.language == "en"
    dialogue.language = "zh"
    assert dialogue.verifier.language == "zh"
