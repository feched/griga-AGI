"""M50.1 (v0.9.1): роутер — длинная эмоциональная реплика остаётся диалогом."""

from __future__ import annotations

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)

SLOT_MONOLOGUE = (
    "поговори со мной, я очень люблю группу слот, ну хоть убей, но люблю, "
    "они со мной уже может быть и 10 лет, ну вот наступает 24 год, "
    "нуки уходит из слотов и становиться тупой либерахой..."
)
LONG_FACTUAL = (
    "Москва — столица России. Санкт-Петербург — второй по величине город. "
    "Волга — самая длинная река Европы. Байкал — самое глубокое озеро мира. "
    "Урал — горная система между Европой и Азией."
)
LONG_PADDING = "Это длинный текст. " * 20


@pytest.fixture()
def dialogue():
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        CONFIG,
        learning=False,
        
    )


def test_long_emotional_monologue_is_dialogue(dialogue):
    assert dialogue._is_learning_text(SLOT_MONOLOGUE) is False


class RecordingLogger:
    def __init__(self):
        self.entries = []

    def log(self, step, data):
        self.entries.append((step, data))


def test_long_emotional_monologue_traces_dialogue_mode():
    logger = RecordingLogger()
    traced = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        CONFIG,
        learning=False,
        
        trace_logger=logger,
    )
    turn = traced.turn(SLOT_MONOLOGUE + " " + "Я очень переживаю за них. " * 8)

    assert turn.mode == "chat"
    assert ("TURN_MODE", "dialogue") in logger.entries
    assert ("TURN_MODE", "ingest") not in logger.entries


def test_long_emotional_monologue_turn_stays_chat(dialogue):
    text = (
        SLOT_MONOLOGUE
        + " Я очень переживаю за них каждый день. "
        + "Они для меня много значат. " * 2
    )
    assert len(text) > 200

    turn = dialogue.turn(text)

    assert turn.mode == "chat"
    assert turn.intent != "ingest"
    assert "прочитал этот текст" not in turn.response.casefold()


def test_dialogue_request_is_dialogue(dialogue):
    text = "поговори со мной. " + LONG_PADDING
    assert len(text) > 200
    assert dialogue._is_learning_text(text) is False


def test_long_dialogue_request_with_anecdote_is_dialogue(dialogue):
    text = (
        "Поговори со мной, расскажи анекдот. "
        + "Мне сегодня хочется просто поболтать. " * 8
    )
    assert len(text) > 200
    assert dialogue._is_learning_text(text) is False


@pytest.mark.parametrize(
    "marker",
    [
        "поболтаем",
        "обсудим",
        "выслушай меня",
        "поддержи меня",
        "мне грустно",
        "я чувствую",
        "я думаю",
        "мне кажется",
        "что ты думаешь",
    ],
)
def test_explicit_dialogue_markers_beat_length(dialogue, marker):
    text = f"{marker}. " + LONG_PADDING
    assert len(text) > 200
    assert dialogue._is_learning_text(text) is False


def test_emotion_word_is_dialogue(dialogue):
    text = "Мне обидно. " + LONG_PADDING
    assert dialogue._is_learning_text(text) is False


@pytest.mark.parametrize(
    "emotion",
    [
        "Я очень люблю это.",
        "Ненавижу понедельники.",
        "Хочется плакать.",
        "Мне больно об этом думать.",
        "Это бесит.",
        "У меня противоречивые чувства.",
    ],
)
def test_emotional_markers_beat_length(dialogue, emotion):
    text = emotion + " " + LONG_PADDING
    assert len(text) > 200
    assert dialogue._is_learning_text(text) is False


def test_emotion_lexicon_word_is_dialogue(dialogue):
    text = "Мне страшно. " + LONG_PADDING
    assert len(text) > 200
    assert dialogue._is_learning_text(text) is False


def test_long_factual_text_is_ingest(dialogue):
    assert dialogue._is_learning_text(LONG_FACTUAL) is True


def test_long_factual_text_turn_is_ingest(dialogue):
    turn = dialogue.turn(LONG_FACTUAL)

    assert turn.mode == "ingest"
    assert turn.intent == "ingest"
    assert turn.response.startswith("Я прочитал этот текст")


def test_short_reply_is_dialogue(dialogue):
    assert dialogue._is_learning_text("я саша") is False


def test_short_emotional_reply_is_dialogue(dialogue):
    assert dialogue._is_learning_text("ой спасибо") is False
