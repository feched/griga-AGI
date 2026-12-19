"""M48 P0.2/P0.4: служебные слова, междометия и сокращения из азбуки."""

from __future__ import annotations

import pytest

from griga.config import Config
from griga.graph.azbuka import (
    azbuka_abbreviations,
    azbuka_interjections,
    azbuka_meta_phrases,
    azbuka_service_class,
    azbuka_service_classes,
    azbuka_service_words,
    is_azbuka_meta,
    is_azbuka_service_term,
)
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def test_azbuka_lists_service_words_and_interjections():
    words = azbuka_service_words()
    classes = azbuka_service_classes()
    interjections = azbuka_interjections()
    abbreviations = azbuka_abbreviations()

    assert {"по", "в", "на", "и", "но", "блин", "ой"} <= words
    assert {"предлог", "союз", "междометие", "сокращение"} <= classes
    assert {"блин", "ой", "эх"} <= interjections
    assert {"ПО", "МГУ", "РФ"} <= abbreviations


def test_abbreviation_is_case_sensitive_not_preposition(parser):
    result = parser.parse("ПО - это сокращение")

    facts = list(result.facts())
    assert len(facts) == 1
    fact = facts[0]
    assert fact.relation is RelationType.IS_A
    assert fact.subject.lemma == "ПО"
    assert fact.subject.node_type is NodeType.PROPERTY
    assert fact.subject.features.get("abbreviation") == "true"
    assert fact.subject.features.get("case_sensitive") == "true"
    assert fact.object.lemma == "сокращение"
    assert result.unknown_words == ()


def test_capital_abbreviation_without_dash_parses(parser):
    result = parser.parse("МГУ это университет")

    facts = list(result.facts())
    assert facts
    fact = facts[0]
    assert fact.subject.lemma == "МГУ"
    assert fact.subject.node_type is NodeType.PROPERTY
    assert fact.relation is RelationType.IS_A
    assert fact.object.lemma == "университет"
    assert result.unknown_words == ()


def test_lowercase_preposition_definition_is_is_a(parser):
    result = parser.parse("по - предлог")

    facts = list(result.facts())
    assert len(facts) == 1
    fact = facts[0]
    assert fact.subject.lemma == "по"
    assert fact.subject.node_type is NodeType.CONCEPT
    assert fact.relation is RelationType.IS_A
    assert fact.object.lemma == "предлог"
    assert result.unknown_words == ()
    assert result.events == ()


def test_abbreviation_preposition_definition_keeps_case(parser):
    result = parser.parse("ПО - предлог")

    facts = list(result.facts())
    assert len(facts) == 1
    fact = facts[0]
    assert fact.subject.lemma == "ПО"
    assert fact.subject.node_type is NodeType.PROPERTY
    assert fact.relation is RelationType.IS_A
    assert fact.object.lemma == "предлог"
    assert result.unknown_words == ()


def test_service_word_definition_question_has_concept_node(parser):
    result = parser.parse("что такое по?")

    assert result.unknown_words == ()
    assert any(
        node.lemma == "по" and node.node_type is NodeType.CONCEPT
        for node in result.nodes
    )


def test_interjection_is_not_unknown_or_node(parser):
    result = parser.parse("ой, я устал")

    assert result.unknown_words == ()
    assert all(node.lemma not in {"ой", "блин"} for node in result.nodes)
    assert any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
        if statement.is_fact
    )


def test_interjection_does_not_become_subject_of_fact(parser):
    text = (
        "блин, я не программист, просто фиксил баги в файлах, "
        "но на это ушёл весь вечер, и устал как собака"
    )
    result = parser.parse(text)

    assert "блин" not in result.unknown_words
    assert "ой" not in result.unknown_words
    assert all(node.lemma != "блин" for node in result.nodes)
    facts = list(result.facts())
    assert facts
    assert all(statement.subject.lemma != "блин" for statement in facts)
    assert all(statement.label != "блин" for statement in facts)
    assert any(
        statement.subject.lemma == "пользователь"
        and statement.object.lemma == "баги"
        for statement in facts
    )


def test_azbuka_meta_words_are_recognized_as_service_terms():
    assert is_azbuka_meta("известно")
    assert is_azbuka_meta("по-моему")
    assert azbuka_meta_phrases() == ("по сообщению", "по твоему сообщению")
    assert is_azbuka_service_term("известно")
    assert is_azbuka_service_term("сокращение")
    assert is_azbuka_service_term("ПО")
    assert not is_azbuka_service_term("мелено")
    assert azbuka_service_class("ПО") == "сокращение"
    assert azbuka_service_class("по") == "предлог"
