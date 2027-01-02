"""M22: ФИО, дискурсивные императивы, рассказ, порядковые и «это».

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище; часы парсера подменены фиксированной датой.
"""

from datetime import datetime

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import SpeechAct
from griga.perception.morphology import Morphology
from griga.storage.memory import MemoryStorage


NOW = datetime(2026, 12, 4, 12, 0)
FIO = "васильев александр ильич"


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False)),
        clock=lambda: NOW,
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


# --- 1. склейка ФИО ----------------------------------------------------


def test_name_with_patronymic_is_one_node(parser):
    result = parser.parse("Меня зовут Васильев Александр Ильич.")

    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, FIO
    )
    assert statement is not None
    assert statement.label == "имя"
    assert [node.lemma for node in result.nodes] == ["пользователь", FIO]


def test_name_through_noun_imya_is_one_node(parser):
    result = parser.parse("Моё имя Васильев Александр Ильич.")

    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, FIO
    )
    assert statement is not None
    assert statement.label == "имя"
    assert any(node.lemma == FIO for node in result.nodes)


def test_name_run_stops_at_clause_boundary(parser):
    result = parser.parse("Меня зовут Саша и я живу в Москве.")

    assert result.find_statement(
        "пользователь", RelationType.RELATED_TO, "саша"
    )
    assert not any(node.lemma == "саша москва" for node in result.nodes)


def test_full_name_is_written_to_graph(graph, parser):
    dialogue = make_dialogue(graph, parser)

    dialogue.turn("Меня зовут Васильев Александр Ильич.")

    assert graph.find_visible_node(FIO) is not None
    assert graph.find_visible_node("васильев") is None


# --- 2. императивы восприятия -----------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Смотри, я поел суп.",
        "Слушай, трава зелёная.",
        "Представь, я пошёл в кино.",
        "Гляди, Москва — город.",
    ],
)
def test_discourse_marker_is_not_a_command(parser, text):
    result = parser.parse(text)

    assert result.markers.speech_act is not SpeechAct.COMMAND
    assert result.statements


def test_discourse_marker_does_not_trigger_refusal(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Смотри, я поел суп.")

    assert turn.intent != "отказать"
    assert turn.intent == "запомнить_событие"


# --- 3. «Расскажу» — начало рассказа ----------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Расскажу, как прошёл день.",
        "Я расскажу о поездке.",
        "Поведаю о встрече.",
        "Поделюсь, как прошло утро.",
    ],
)
def test_future_speech_verb_starts_narrative(parser, text):
    result = parser.parse(text)

    assert result.markers.narrative_start
    assert not result.statements


def test_future_speech_verb_intent(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Я расскажу о поездке.")

    assert turn.intent == "начать_рассказ"


# --- 4. порядковое числительное + существительное ---------------------


def test_ordinal_and_noun_form_composite_node(parser):
    result = parser.parse("Второе имя — Александр.")

    statement = result.find_statement(
        "второе имя", RelationType.IS_A, "александр"
    )
    assert statement is not None
    assert any(node.lemma == "второе имя" for node in result.nodes)
    assert not any(node.lemma == "второе" for node in result.nodes)


def test_ordinal_does_not_become_property(parser):
    result = parser.parse("Первый день — понедельник.")

    assert result.find_statement(
        "первый день", RelationType.IS_A, "понедельник"
    )
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        for statement in result.statements
    )


# --- 5. опечатки в именах ---------------------------------------------


def test_misspelled_proper_name_is_corrected(parser):
    result = parser.parse("Меня зовут Алеександр.")

    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, "александр"
    )
    assert statement is not None


def test_unknown_proper_name_uses_extended_distance(parser):
    result = parser.parse("Меня зовут Алексасндр.")

    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, "александр"
    )
    assert statement is not None


def test_proper_name_correction_does_not_touch_ordinary_words():
    morph = Morphology()

    assert morph.correct_typo("Александр") is None
    assert morph.correct_typo("Анна") is None
    assert morph.correct_typo("Филипп") is None
    assert morph.correct_typo("пппрошло") == "прошло"


# --- 6. кореференция «это» при коррекции ------------------------------


def test_correction_this_links_to_previous_object(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Меня зовут Васильев Александр Ильич.")

    dialogue.turn("Нет, это моя фамилия.")

    source = graph.find_visible_node(FIO)
    target = graph.find_visible_node("фамилия")
    assert source is not None and target is not None
    edge = graph.find_edge(
        source.id, target.id, RelationType.IS_A
    )
    assert edge is not None
    assert edge.metadata["label"] == RelationType.IS_A.label_ru


def test_correction_this_without_previous_object_is_safe(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Нет, это моя фамилия.")

    assert turn.intent == "уточнить" or turn.response
    assert graph.find_visible_node("фамилия") is None
