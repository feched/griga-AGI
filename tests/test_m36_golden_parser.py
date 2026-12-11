"""M36: хирургическая точность парсера на эталонном абзаце.

Абзац про Марс собран так, чтобы проверить сразу три правила DeepParser:
предлоги не склеиваются с ``is_a``, «оксид железа» — один узел, а
«поэтому» даёт причинную связь. Тест требует ровно 12 фактов и никаких
мусорных узлов.
"""

from pathlib import Path

import pytest

from griga.config import Config
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.deep_parser import DeepParser
from griga.speech.verifier import Verifier

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def parser():
    return DeepParser(Config())


@pytest.fixture(scope="module")
def golden_text():
    return (FIXTURES / "golden_paragraph.txt").read_text(encoding="utf-8")


# 12 фактов, которые обязана дать эталонная миниатюра. Порядок не важен:
# сравниваем множество троек «субъект — связь — объект».
EXPECTED_FACTS = {
    ("марс", RelationType.RELATED_TO, "солнце"),
    ("марс", RelationType.IS_A, "планета"),
    ("марс", RelationType.RELATED_TO, "оксид железа"),
    ("оксид железа", RelationType.RELATED_TO, "поверхность"),
    ("марс", RelationType.HAS_PROPERTY, "красный"),
    ("спутник", RelationType.RELATED_TO, "марс"),
    ("фобос", RelationType.IS_A, "спутник"),
    ("деймос", RelationType.IS_A, "спутник"),
    ("надеяться", RelationType.CAUSES, "исследовать"),
    ("ученый", RelationType.RELATED_TO, "марс"),
    ("атмосфера", RelationType.CAUSES, "падать"),
    ("атмосфера", RelationType.RELATED_TO, "марс"),
}

EXPECTED_NODES = {
    "марс",
    "планета",
    "солнце",
    "красный",
    "поверхность",
    "оксид железа",
    "спутник",
    "фобос",
    "деймос",
    "надеяться",
    "исследовать",
    "ученый",
    "атмосфера",
    "падать",
}


def test_golden_paragraph_has_exactly_12_clean_facts(parser, golden_text):
    result = parser.parse_deep(golden_text)
    facts = [
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in result.statements
    ]

    assert len(facts) == 12, facts
    assert set(facts) == EXPECTED_FACTS, set(facts) ^ EXPECTED_FACTS
    assert all(statement.is_fact for statement in result.statements)


def test_golden_paragraph_has_no_junk_nodes(parser, golden_text):
    result = parser.parse_deep(golden_text)

    assert {mention.lemma for mention in result.nodes} == EXPECTED_NODES
    # «Фобос» уже стал узлом-спутником, поэтому не считается непонятым.
    assert result.unknown_words == ()


def test_preposition_does_not_glue_into_is_a(parser, golden_text):
    result = parser.parse_deep(golden_text)

    assert any(
        statement.subject.lemma == "марс"
        and statement.relation is RelationType.IS_A
        and statement.object.lemma == "планета"
        for statement in result.statements
    )
    assert any(
        statement.subject.lemma == "марс"
        and statement.relation is RelationType.RELATED_TO
        and statement.object.lemma == "солнце"
        for statement in result.statements
    )


def test_compound_term_is_one_node(parser, golden_text):
    result = parser.parse_deep(golden_text)

    assert "оксид железа" in {mention.lemma for mention in result.nodes}
    assert "оксид" not in {mention.lemma for mention in result.nodes}
    assert "железо" not in {mention.lemma for mention in result.nodes}


def test_poytomu_builds_causal_edge(parser, golden_text):
    result = parser.parse_deep(golden_text)

    assert any(
        statement.subject.lemma == "атмосфера"
        and statement.relation is RelationType.CAUSES
        and statement.object.lemma == "падать"
        for statement in result.statements
    )


def test_participle_typo_is_not_an_event():
    """«ты мелено» — не событие «молить/мелить», а непонятое слово."""
    result = PerceptionParser(Config()).parse("ты мелено")

    assert result.events == ()
    assert result.statements == ()
    assert "мелено" in result.unknown_words


def test_service_phrases_are_stripped_not_forgiven():
    """M40: вежливость вырезается, но факты проверяются строго."""
    verifier = Verifier()

    # Понимаю/Извини — служебные обороты, после очистки фактов нет.
    assert verifier.verify_facts("Понимаю, что тебе тяжело.", []).allowed is True
    assert (
        verifier.verify_facts("Извини, я не хотел тебя обидеть.", []).allowed
        is True
    )
    # А вот утверждение о мире остаётся и требует факта в графе.
    assert (
        verifier.verify_facts("Слушай, трава — это растение.", []).allowed
        is False
    )
