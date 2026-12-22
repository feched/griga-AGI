"""M41: язык — параметр сессии (ADR-041)."""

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
from griga.speech.stylist import LLMStylist
from griga.speech.verifier import Verifier


class MemoryStorage:
    """Хранилище-заглушка: диалогу не нужен PostgreSQL."""

    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


def make_dialogue(language="ru", stylist=None):
    config = Config(memory=MemoryConfig(top_k=5))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language=language,
    )


# --- детектор -----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Привет, как дела?", "ru"),
        ("Ollama работает локально", "ru"),
        ("Hello, how are you?", "en"),
        ("LLM", "en"),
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


# --- профиль ------------------------------------------------------------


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


# --- Верификатор --------------------------------------------------------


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


# --- промпт стилиста ----------------------------------------------------


def test_stylist_prompt_uses_session_language():
    prompt = LLMStylist().build_rich_prompt(
        user_input="Tell me about volcanoes",
        facts=[],
        unknown_words=[],
        intent_hint="tell_story",
        language="en",
    )

    assert "английском языке" in prompt
    assert "русском" not in prompt


def test_stylist_prompt_includes_retry_note():
    prompt = LLMStylist().build_rich_prompt(
        user_input="Привет",
        facts=[],
        unknown_words=[],
        intent_hint="поздороваться",
        language="ru",
        retry_note="Ответь строго на русском языке.",
    )

    assert "Ответь строго на русском языке." in prompt


# --- Dialogue -----------------------------------------------------------


class FakeStylist:
    """Совместимый стилист: знает про language/retry_note и считает вызовы."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.notes = []

    def generate(
        self,
        user_text,
        facts,
        intent,
        unknown_words=None,
        *,
        language="ru",
        retry_note=None,
    ):
        self.calls.append(language)
        self.notes.append(retry_note)
        if self.replies:
            return self.replies.pop(0)
        return None


def test_dialogue_passes_language_to_verifier():
    stylist = FakeStylist(["I don't know the answer."])
    dialogue = make_dialogue(language="en", stylist=stylist)

    dialogue.turn("Что такое вулкан?")

    assert dialogue.language == "en"
    assert dialogue.verifier is not None
    assert dialogue.verifier.language == "en"
    assert stylist.calls == ["en"]


def test_dialogue_retries_once_on_language_failure():
    stylist = FakeStylist(["火山 — это гора", "Я не знаю ответа, спасибо за вопрос."])
    dialogue = make_dialogue(language="ru", stylist=stylist)

    turn = dialogue.turn("Что такое вулкан?")

    assert len(stylist.calls) == 2
    assert stylist.notes[0] is None
    assert stylist.notes[1] is not None
    assert "русском" in stylist.notes[1]
    assert turn.response == "Я не знаю ответа, спасибо за вопрос."
    assert "火山" not in turn.response


def test_dialogue_falls_back_after_second_language_failure():
    stylist = FakeStylist(["火山 — это гора", "火山 — это гора"])
    dialogue = make_dialogue(language="ru", stylist=stylist)

    turn = dialogue.turn("Что такое вулкан?")

    assert len(stylist.calls) == 2
    assert "火山" not in turn.response
    assert turn.response  # символический Fallback, а не пустая строка
    assert dialogue.last_llm_verification is not None
    assert dialogue.last_llm_verification.reason == "language"
