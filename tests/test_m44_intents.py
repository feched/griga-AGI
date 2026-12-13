"""M44: интенты болтовни и самопрезентации."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage


def make_dialogue() -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=False,
        use_llm_stylist=False,
        language="ru",
    )


def test_invitation_to_chat_is_small_talk():
    turn = make_dialogue().turn("Давай поговорим.")

    assert turn.intent == "small_talk"
    assert turn.intent != "отказать"


def test_tell_all_is_about_self():
    assert make_dialogue().turn("Расскажи всё.").intent == "tell_about_self"
    assert (
        make_dialogue().turn("Расскажи, что знаешь.").intent
        == "tell_about_self"
    )


def test_short_reply_is_small_talk_but_unknown_word_is_not():
    assert make_dialogue().turn("Ну и ладно.").intent == "small_talk"
    assert make_dialogue().turn("Абракадабра").intent == "уточнить"
    assert (
        make_dialogue().turn("Ты пока не знаешь выходной").intent
        == "small_talk"
    )
