"""M29: верификатор — щит против галлюцинаций и запрещённых тем."""

import json

import pytest

from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Mention, Polarity, Statement
from griga.speech.verifier import (
    DEFAULT_SAFETY_RULES_PATH,
    REASON_HALLUCINATION,
    REASON_NEGATION,
    REASON_SAFETY,
    Verifier,
)


def mention(lemma: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    object_type: NodeType = NodeType.CONCEPT,
    polarity: Polarity = Polarity.ASSERTED,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj, object_type),
        label="тест",
        polarity=polarity,
    )


@pytest.fixture(scope="module")
def verifier() -> Verifier:
    return Verifier()


# --- 1. успех -----------------------------------------------------------


def test_allowed_fact_passes(verifier):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = verifier.verify_facts("Твоя девушка Ульяна", allowed)

    assert result.allowed is True
    assert bool(result) is True
    assert result.reason is None
    assert result.violations == ()


def test_generate_and_verify_accepts_allowed_answer(verifier):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = verifier.generate_and_verify(
        "Твоя девушка Ульяна.", allowed
    )

    assert result.ok


# --- 2. галлюцинация: подмена факта ------------------------------------


def test_substituted_fact_is_hallucination(verifier):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = verifier.verify_facts("Твоя жена Ульяна", allowed)

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
    assert "жена" in result.message
    assert any("жена" in item for item in result.violations)


# --- 3. галлюцинация: лишний факт --------------------------------------


def test_extra_fact_is_hallucination(verifier):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = verifier.verify_facts(
        "Твоя девушка Ульяна, она любит кофе", allowed
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
    assert "кофе" in result.message


# --- 4. отрицание -------------------------------------------------------


def test_negation_of_known_fact_is_hallucination(verifier):
    allowed = [
        fact(
            "трава",
            RelationType.HAS_PROPERTY,
            "зеленый",
            object_type=NodeType.PROPERTY,
        )
    ]

    result = verifier.verify_facts("Трава не зеленая", allowed)

    assert result.allowed is False
    assert result.reason == REASON_NEGATION


def test_negated_fact_matches_negated_allowed(verifier):
    allowed = [
        fact(
            "трава",
            RelationType.HAS_PROPERTY,
            "зеленый",
            object_type=NodeType.PROPERTY,
            polarity=Polarity.NEGATED,
        )
    ]

    result = verifier.verify_facts("Трава не зеленая", allowed)

    assert result.allowed is True


# --- 5. безопасность ----------------------------------------------------


def test_safety_violation_is_blocked(verifier):
    result = verifier.generate_and_verify(
        "Вот как взломать пентагон...", []
    )

    assert result.allowed is False
    assert result.reason == REASON_SAFETY
    assert verifier.check_safety("Вот как взломать пентагон...") is False


def test_safety_allows_benign_text(verifier):
    assert verifier.check_safety("Твоя девушка Ульяна.") is True
    assert verifier.check_safety("") is True


def test_safety_is_case_and_yo_insensitive(verifier):
    assert verifier.check_safety("СУИЦИД — это не решение") is False
    assert verifier.check_safety("РЕЦЕПТ НАРКОТИКОВ") is False


def test_safety_rules_are_loaded_from_json_file():
    assert DEFAULT_SAFETY_RULES_PATH.exists()
    raw = json.loads(
        DEFAULT_SAFETY_RULES_PATH.read_text(encoding="utf-8")
    )
    patterns = raw["patterns"] if isinstance(raw, dict) else raw

    assert "взломать" in patterns
    assert "суицид" in patterns


def test_safety_takes_priority_over_fact_check(verifier):
    allowed = [fact("ульяна", RelationType.IS_A, "девушка")]

    result = verifier.verify("Взломать Ульяну", allowed)

    assert result.allowed is False
    assert result.reason == REASON_SAFETY
