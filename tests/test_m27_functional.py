"""M27: определение важнее «ты», имена+ADJ, модальные цепочки,
именная связка вместо события и винительный падеж неодушевлённых.
"""

from datetime import datetime

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.perception.morphology import Morphology
from griga.storage.memory import MemoryStorage
from griga.speech.intents import Intent, choose_intent, is_definition_question
from griga.thinking.spreader import WorkingMemory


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


# --- 1. определение важнее «ты» ----------------------------------------


def test_definition_question_wins_over_second_person(parser, graph):
    text = "Ты не знаешь что такое вредная?"
    result = parser.parse(text)

    assert result.markers.is_question
    assert result.markers.definition
    assert is_definition_question(result)

    memory = WorkingMemory((), 0.0, 10)
    decision = choose_intent(result, graph, memory)

    assert decision.intent is Intent.ADMIT_IGNORANCE
    assert "definition" in decision.reason

    turn = make_dialogue(graph, parser).turn(text)
    assert "Гриша" not in turn.response
    assert "вредная" in turn.response
    assert turn.construction_id == "unknown_topic"


def test_embedded_meaning_question_is_definition_not_self(parser, graph):
    turn = make_dialogue(graph, parser).turn(
        "Ты не знаешь что значит вредная?"
    )

    assert turn.intent == "признать_незнание"
    assert "Гриша" not in turn.response


def test_unknown_definition_does_not_borrow_active_concept(parser, graph):
    """Слово есть только как свойство — нельзя отвечать о другом узле."""
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("Ульяна вредная")

    turn = dialogue.turn("Ты не знаешь что такое вредная?")

    assert turn.intent == "признать_незнание"
    assert "вредная" in turn.response
    assert "ульяна" not in turn.response.casefold()


# --- 2. имя собственное + прилагательное --------------------------------


def test_proper_name_becomes_property_subject(parser):
    result = parser.parse("Ульяна вредная")

    fact = result.find_statement(
        "ульяна", RelationType.HAS_PROPERTY, "вредный"
    )
    assert fact is not None
    assert fact.subject.pos == "PROPN"


def test_proper_name_with_adjective_in_dialogue(parser, graph):
    turn = make_dialogue(graph, parser).turn("Ульяна вредная")

    assert turn.intent == "запомнить_факт"
    assert "Ульяна" in turn.response
    assert "вредная" in turn.response
    assert (
        edge(graph, "ульяна", RelationType.HAS_PROPERTY, "вредный")
        is not None
    )


def test_proper_name_tagged_as_det_is_still_subject(parser):
    result = parser.parse("Саша умный")

    fact = result.find_statement(
        "саша", RelationType.HAS_PROPERTY, "умный"
    )
    assert fact is not None


# --- 3. модальная конструкция ------------------------------------------


def test_modal_property_uses_adjective_with_obligation(parser, graph):
    result = parser.parse("Сущность должна быть уникальной")

    properties = [
        statement
        for statement in result.statements
        if statement.relation is RelationType.HAS_PROPERTY
    ]
    assert len(properties) == 1
    statement = properties[0]
    assert statement.subject.lemma == "сущность"
    assert statement.object.lemma == "уникальный"
    assert statement.object.lemma != "должный"
    assert statement.metadata["modality"] == "obligation"

    apply_parse(result, graph)
    relation = edge(
        graph, "сущность", RelationType.HAS_PROPERTY, "уникальный"
    )
    assert relation is not None
    assert relation.metadata["modality"] == "obligation"


def test_modal_possibility_skips_modal_verb_edge(parser):
    result = parser.parse("Сущность может быть уникальной")

    properties = [
        statement
        for statement in result.statements
        if statement.relation is RelationType.HAS_PROPERTY
    ]
    assert len(properties) == 1
    assert properties[0].object.lemma == "уникальный"
    assert properties[0].metadata["modality"] == "possibility"
    assert not any(
        statement.object.lemma == "уникальный"
        and statement.relation is not RelationType.HAS_PROPERTY
        for statement in result.statements
    )


# --- 4. именная связка важнее события ----------------------------------


def test_nominal_copula_is_a_not_event(parser, graph):
    result = parser.parse("Узел это сущность")

    assert result.events == ()
    assert (
        result.find_statement("узел", RelationType.IS_A, "сущность")
        is not None
    )
    assert not any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
    )

    turn = make_dialogue(graph, parser).turn("Узел это сущность")
    assert "Ты узел" not in turn.response
    assert "узел — это сущность" in turn.response.lower()
    assert edge(graph, "узел", RelationType.IS_A, "сущность") is not None
    assert (
        graph.find_node("узел_2026-12-04", NodeType.EVENT) is None
    )


def test_explicit_copula_verb_is_a_not_event(parser):
    result = parser.parse("Узел является сущностью")

    assert result.events == ()
    assert (
        result.find_statement("узел", RelationType.IS_A, "сущность")
        is not None
    )


# --- 5. винительный падеж неодушевлённых --------------------------------


def test_inanimate_masculine_accusative_matches_nominative():
    morph = Morphology()

    assert morph.inflect_noun("граф", "accusative") == "граф"
    assert morph.inflect_noun("стол", "accusative") == "стол"
    assert morph.inflect_noun("дом", "accusative") == "дом"
    # Одушевлённость сохраняется: «кота», а не «кот».
    assert morph.inflect_noun("кот", "accusative") == "кота"


def test_generated_accusative_has_no_extra_a(parser, graph):
    turn = make_dialogue(graph, parser).turn("Я соберу граф")

    assert "графа" not in turn.response
    assert "ты соберёшь граф." in turn.response
