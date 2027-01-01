"""M25: личность, сленговые приветствия, предлоги и самопрезентация.

Тесты идут через полный конвейер «парсер → граф → диалог» и
используют синтаксический разбор по умолчанию (``use_syntax=True``).
"""

from datetime import datetime

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage


NOW = datetime(2026, 12, 4, 12, 0)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config(), clock=lambda: NOW)


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


def edge(graph, source: str, relation: RelationType, target: str):
    for item in graph.edges.values():
        if (
            graph.nodes[item.source_id].name == source
            and item.relation_type is relation
            and graph.nodes[item.target_id].name == target
        ):
            return item
    return None


# --- 1. вопросы о личности --------------------------------------------


def test_identity_work_question(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Я преподаватель в колледже.")

    turn = dialogue.turn("Кем я работаю?")

    assert turn.intent == "answer_identity"
    assert turn.construction_id == "answer_identity_work"
    assert turn.response == "Ты работаешь преподаватель."


def test_identity_who_question(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Я человек.")

    turn = dialogue.turn("Кто я такой?")

    assert turn.intent == "answer_identity"
    assert turn.construction_id == "answer_identity_who"
    assert turn.response == "Ты — человек."


def test_identity_question_without_fact_admits_ignorance(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Кем я работаю?")

    assert turn.intent == "признать_незнание"


# --- 2. сленговые приветствия -----------------------------------------


@pytest.mark.parametrize(
    "text",
    ["Здарова", "Здаров", "Здорово", "Хай", "Ку"],
)
def test_slang_greetings_are_recognized(graph, parser, text):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn(text)

    assert turn.intent == "поздороваться"
    assert turn.response.startswith("Привет")


def test_greeting_discards_junk_without_fact(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Здарова, пизда у ккоровы")

    assert turn.intent == "поздороваться"
    assert graph.find_node("пизда", NodeType.CONCEPT) is None
    assert graph.find_node("корова", NodeType.CONCEPT) is None


def test_greeting_keeps_explicit_name_fact(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Привет, меня зовут Саша.")

    assert turn.intent == "поздороваться"
    assert turn.response.startswith("Привет, Саша!")


# --- 3. предлог в событии ---------------------------------------------


def test_event_keeps_preposition_in_parse(parser):
    result = parser.parse("Я пошел в колледж.")

    assert result.events
    assert result.events[0].object == "колледж"
    assert result.events[0].preposition == "в"


def test_event_ack_keeps_preposition(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Я пошел в колледж.")

    assert turn.intent == "запомнить_событие"
    assert turn.response == "Ты пошел в колледж. А что было дальше?"


def test_event_preposition_is_saved_in_graph(graph, parser):
    apply_parse(parser.parse("Я пошел в колледж."), graph)

    event = next(
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
    )
    assert event.metadata.get("preposition") == "в"
    assert edge(
        graph, "пользователь", RelationType.RELATED_TO, "колледж"
    )


# --- 4. свойства события ----------------------------------------------


def test_kind_question_about_event_clarifies(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Я пошел в колледж.")

    turn = dialogue.turn("Какая пара?")

    assert turn.intent == "clarify_event"
    assert turn.construction_id == "clarify_event_property"
    assert turn.response.startswith("Я запомнил событие:")
    assert "пошел в колледж" in turn.response
    assert "интересует" in turn.response


# --- 5. рассказ о себе ------------------------------------------------


def test_tell_about_self_uses_self_model(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Расскажи о себе")

    assert turn.intent == "tell_about_self"
    assert turn.construction_id == "tell_about_self"
    assert turn.response == (
        "Я Гриша. Я умею общаться, запоминать факты и искать причины. "
        "Я не умею ходить и писать код."
    )
    assert "Я не умею ходить и писать код." in turn.response


def test_refuse_action_has_no_version_hardcode(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Сделай что-нибудь")

    assert turn.intent == "отказать"
    assert turn.construction_id == "refuse_action"
    assert "v0.1" not in turn.response
