"""M12 фаза 5: опечатки, намерения из структуры и составные термины.

Тесты используют эвристический разбор (``use_syntax=False``), поэтому
не зависят от наличия модели UDPipe.
"""

import uuid

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.memory.users import User
from griga.perception import PerceptionParser
from griga.perception.morphology import Morphology
from griga.storage.memory import MemoryStorage
from griga.visualization import build_snapshot


@pytest.fixture(scope="module")
def morph():
    return Morphology()


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


# --- 1. опечатки и начало рассказа ------------------------------------


def test_typo_is_corrected_by_dictionary(morph):
    assert morph.correct_typo("рассказтть") == "рассказать"
    assert (
        morph.correct_words("хочу рассказтть как прошел мой день")
        == "хочу рассказать как прошел мой день"
    )


def test_gibberish_is_not_corrected(morph):
    assert morph.correct_typo("фывапролд") is None
    assert morph.correct_typo("ксщзъ") is None


def test_modal_infinitive_marks_narrative_start(parser):
    for text in (
        "хочу рассказтть как прошел мой день",
        "так вот, я хочу рассказать тебе как прошел мой день",
    ):
        result = parser.parse(text)

        assert result.markers.narrative_start
        assert result.error is None
        assert result.statements == ()


def test_modal_with_object_is_not_narrative_start(parser):
    result = parser.parse("Я хочу чай.")

    assert not result.markers.narrative_start


def test_narrative_start_dialogue_does_not_fail(graph):
    dialogue = Dialogue(graph, learning=False)

    for text in (
        "хочу рассказтть как прошел мой день",
        "так вот, я хочу рассказать тебе как прошел мой день",
    ):
        turn = dialogue.turn(text)

        assert turn.intent == "начать_рассказ"
        assert "Не понял" not in turn.response


# --- 2. объяснение непонимания ----------------------------------------


def test_unknown_word_is_explained(graph):
    dialogue = Dialogue(graph, learning=False)
    first = dialogue.turn("фывапролд")

    assert first.parse.error is not None
    assert first.parse.error.reason == "unknown_word"
    assert first.parse.error.word == "фывапролд"

    for question in (
        "Что конкретно тебе не понятно?",
        "что ты не понял?",
    ):
        turn = dialogue.turn(question)

        assert turn.intent == "объяснить_непонимание"
        assert "фывапролд" in turn.response


def test_known_word_without_fact_is_explained(graph):
    dialogue = Dialogue(graph, learning=False)
    first = dialogue.turn("Абракадабра")

    assert first.parse.error is not None
    assert first.parse.error.reason == "no_fact"

    turn = dialogue.turn("Что тебе не понятно?")

    assert turn.intent == "объяснить_непонимание"
    assert "факта" in turn.response


def test_explain_after_success_says_all_clear(graph):
    dialogue = Dialogue(graph, learning=False)
    dialogue.turn("Трава — это растение.")

    turn = dialogue.turn("Что тебе не понятно?")

    assert turn.intent == "объяснить_непонимание"
    assert turn.construction_id == "explain_all_clear"
    assert "понятно" in turn.response.lower()


# --- 3–4. составные термины в определении -----------------------------


def test_compound_definition_merges_head_and_genitive(parser):
    result = parser.parse(
        "День это промежуток времени от восхода до захода солнца."
    )

    statement = result.find_statement(
        "день", RelationType.IS_A, "промежуток времени"
    )
    assert statement is not None
    assert result.find_statement("день", RelationType.IS_A, "время") is None
    assert result.find_statement("день", RelationType.IS_A, "солнце") is None

    mention = next(
        item for item in result.nodes if item.lemma == "промежуток времени"
    )
    assert "от восхода" in mention.features["description"]


def test_compound_noun_decomposes_into_property_and_part(parser):
    result = parser.parse("День это конкретный промежуток времени")

    assert result.find_statement("день", RelationType.IS_A, "промежуток")
    assert result.find_statement(
        "промежуток", RelationType.HAS_PROPERTY, "конкретный"
    )
    assert result.find_statement(
        "промежуток", RelationType.PART_OF, "время"
    )
    mention = next(item for item in result.nodes if item.lemma == "промежуток")
    assert "конкретный" in mention.features["description"]


def test_compound_noun_is_written_to_graph(graph):
    dialogue = Dialogue(graph, learning=False)
    turn = dialogue.turn("День это конкретный промежуток времени")

    assert turn.intent == "запомнить_факт"
    day = graph.find_visible_node("день", NodeType.CONCEPT)
    span = graph.find_visible_node("промежуток", NodeType.CONCEPT)
    time = graph.find_visible_node("время", NodeType.CONCEPT)
    assert day is not None and span is not None and time is not None
    assert graph.find_edge(day.id, span.id, RelationType.IS_A) is not None
    assert graph.find_edge(span.id, time.id, RelationType.PART_OF) is not None


# --- 5. визуализатор ---------------------------------------------------


def test_default_user_node_name_is_not_duplicated():
    user = User(id=uuid.uuid4(), name="пользователь", metadata={})

    assert user.node_name == "пользователь"


def test_named_user_node_keeps_prefix():
    user = User(id=uuid.uuid4(), name="Саша", metadata={})

    assert user.node_name == "пользователь Саша"


def test_snapshot_payload_has_label_and_group():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    graph.add_node(Node("пользователь", NodeType.USER))
    graph.add_node(Node("трава", NodeType.CONCEPT))

    payload = build_snapshot(graph).to_dict()
    by_label = {node["label"]: node for node in payload["nodes"]}

    assert "пользователь пользователь" not in by_label
    for node in payload["nodes"]:
        assert node["label"] == node["name"]
        assert node["group"] == node["type"]
    assert by_label["пользователь"]["group"] == "user"
    assert by_label["трава"]["group"] == "concept"
