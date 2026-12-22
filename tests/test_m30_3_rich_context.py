"""M30.3: богатый промпт, неизвестные слова и мягкий Верификатор."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Mention, Statement
from griga.perception.parser import PerceptionParser
from griga.speech.intents import describe_markers
from griga.speech.stylist import LLMStylist
from griga.speech.verifier import (
    REASON_HALLUCINATION,
    REASON_LANGUAGE,
    Verifier,
)


class MemoryStorage:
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


class RecordingStylist:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def generate(self, user_text, facts, intent, unknown_words=None):
        self.calls.append(
            {
                "user_text": user_text,
                "facts": list(facts),
                "intent": intent,
                "unknown_words": list(unknown_words or ()),
            }
        )
        return self.text


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(Config())


def make_dialogue(parser, *, stylist=None):
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph,
        Config(),
        parser=parser,
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
    )
    return dialogue, graph


def fact(subject, relation, obj, *, subject_type=NodeType.CONCEPT,
         object_type=NodeType.CONCEPT):
    return Statement(
        subject=Mention(subject, subject, "NOUN", subject_type),
        relation=relation,
        object=Mention(obj, obj, "NOUN", object_type),
        label="тест",
    )


# --- Rich prompt ---------------------------------------------------------


def test_rich_prompt_contains_all_sections():
    prompt = LLMStylist().build_rich_prompt(
        user_input="Привет, устал пиздец",
        facts=["пользователь — устал", "пользователь — работает_в — колледж"],
        unknown_words=["пиздец"],
        intent_hint=(
            "поздороваться (пользователь поздоровался; "
            "эмоция: усталость)"
        ),
    )

    assert "СИТУАЦИЯ" in prompt
    assert "Привет, устал пиздец" in prompt
    assert "БАЗОВОЕ НАМЕРЕНИЕ" in prompt
    assert "поздороваться" in prompt
    assert "- пользователь — устал" in prompt
    assert "пиздец" in prompt
    assert "НЕ ДОБАВЛЯЙ" in prompt
    assert "эмоцию" in prompt
    # M41: язык — параметр сессии, по умолчанию русский.
    assert "ТОЛЬКО на русском языке" in prompt


def test_rich_prompt_handles_empty_context():
    prompt = LLMStylist().build_rich_prompt(
        user_input="Привет",
        facts=[],
        unknown_words=[],
        intent_hint="поздороваться",
    )

    assert "Нет известных фактов." in prompt
    assert "Все слова знакомы." in prompt


def test_build_messages_uses_rich_prompt():
    messages = LLMStylist().build_messages(
        user_text="Привет",
        facts=["трава — это растение"],
        intent="поздороваться",
        unknown_words=["фырпыж"],
    )

    system = messages[0]["content"]
    assert "фырпыж" in system
    assert "трава — это растение" in system
    assert messages[1]["content"] == "Привет"


# --- Unknown words -------------------------------------------------------


def test_parser_collects_oov_words(parser):
    result = parser.parse("Фырпыж случился.")

    assert "фырпыж" in {word.casefold() for word in result.unknown_words}


def test_dialogue_unknown_words_skip_fact_lemmas(parser):
    dialogue, _ = make_dialogue(parser)
    parse = parser.parse(
        "Привет, Гриш. Устал пиздец, день тяжелый был. "
        "Как думаешь, что мне поможет?"
    )

    unknown = dialogue._unknown_words_for_prompt(parse)

    assert "пиздец" in unknown
    assert "день" not in unknown
    assert "тяжелый" not in unknown
    assert "гриша" not in unknown
    assert "пользователь" not in unknown


def test_dialogue_unknown_words_skip_adjectives(parser):
    dialogue, _ = make_dialogue(parser)
    parse = parser.parse(
        "Привет, я очень устал на работе, расскажи что-нибудь интересное"
    )

    unknown = dialogue._unknown_words_for_prompt(parse)

    assert "интересное" not in unknown
    assert "интересный" not in unknown


def test_dialogue_passes_unknown_words_and_markers_to_stylist(parser):
    stylist = RecordingStylist("Привет! Рад тебя видеть. Что значит «фырпыж»?")
    dialogue, _ = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn("Привет, фырпыж")

    assert turn.response == "Привет! Рад тебя видеть. Что значит «фырпыж»?"
    call = stylist.calls[0]
    assert "фырпыж" in call["unknown_words"]
    assert "поздоровался" in call["intent"]


def test_intent_hint_keeps_greeting_and_emotion(parser):
    dialogue, _ = make_dialogue(parser)
    parse = parser.parse("Привет, я устал")

    hint = dialogue._intent_hint("поздороваться", parse)

    assert "поздороваться" in hint
    assert "поздоровался" in hint
    assert "усталость" in hint


def test_describe_markers_returns_both_signals(parser):
    parse = parser.parse("Привет, я устал")

    note = describe_markers(parse.markers)

    assert "поздоровался" in note
    assert "эмоция: усталость" in note


# --- Мягкий Верификатор --------------------------------------------------


def test_verifier_allows_empathy_about_known_event(parser):
    allowed = list(parser.parse("Привет, я устал").statements)
    assert allowed

    result = Verifier(parser).verify("Сочувствую, что ты устал.", allowed)

    assert result.allowed is True


def test_verifier_skips_subjective_evaluation(parser):
    result = Verifier(parser).verify(
        "Понимаю, что день был тяжелым.", []
    )

    assert result.allowed is True


def test_verifier_still_blocks_substituted_person_fact(parser):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = Verifier(parser).verify("Твоя жена Ульяна.", allowed)

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


def test_verifier_still_blocks_unknown_object(parser):
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    result = Verifier(parser).verify("Трава — это камень.", allowed)

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


def test_verifier_rejects_foreign_script(parser):
    text = (
        "Привет! Мне жаль, что работа утомляет тебя. "
        "整个对话翻译如下：\n用户：你好，我工作很累。"
    )

    result = Verifier(parser).verify(text, [])

    assert result.allowed is False
    assert result.reason == REASON_LANGUAGE


def test_verifier_rejects_non_russian_text(parser):
    result = Verifier(parser).verify("Hello! I am Grisha, nice to meet you.", [])

    assert result.allowed is False
    assert result.reason == REASON_LANGUAGE


def test_verifier_allows_russian_answer_with_latin_name(parser):
    result = Verifier(parser).verify(
        "Привет! Я Гриша, работаю с Ollama.", []
    )

    assert result.allowed is True
