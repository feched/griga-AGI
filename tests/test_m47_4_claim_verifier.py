"""M47.4 (ADR-047 §6): claim-level Верификатор и вырезание предложений."""

from __future__ import annotations

import pytest

from griga.config import Config, MemoryConfig
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.verifier import (
    CLAIM_CONTRADICTED,
    CLAIM_STALE,
    CLAIM_SUPPORTED,
    CLAIM_UNSUPPORTED,
    REASON_HALLUCINATION,
    REASON_LANGUAGE,
    REASON_NEGATION,
    REASON_PARTIAL_DROP,
    REASON_SAFETY,
    REASON_STALE_REFERENCE,
    ClaimVerdict,
    VerificationResult,
    Verifier,
)
from griga.graph.edge import STATUS_RETRACTED


def mention(lemma: str) -> Mention:
    return Mention(
        lemma=lemma, form=lemma, pos="NOUN", node_type=NodeType.CONCEPT
    )


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    metadata: dict | None = None,
    object_type: NodeType = NodeType.CONCEPT,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=Mention(
            lemma=obj, form=obj, pos="NOUN", node_type=object_type
        ),
        label="тест",
        metadata=metadata or {},
    )


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(Config(memory=MemoryConfig(top_k=8)))


@pytest.fixture(scope="module")
def verifier(parser) -> Verifier:
    return Verifier(parser=parser, language="ru")


def test_verification_result_has_claim_level_defaults():
    result = VerificationResult(True)

    assert result.claims == ()
    assert result.text == ""
    assert result.dropped_sentences == ()
    assert result.partial is False


def test_supported_claims_are_reported_without_partial(verifier):
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    result = verifier.verify_facts(
        "Трава — это растение.", allowed
    )

    assert result.allowed is True
    assert result.partial is False
    assert result.reason is None
    assert result.text == "Трава — это растение."
    assert result.dropped_sentences == ()
    assert len(result.claims) == 1
    verdict = result.claims[0]
    assert isinstance(verdict, ClaimVerdict)
    assert verdict.verdict == CLAIM_SUPPORTED
    assert verdict.sentence_index == 0
    assert verdict.reason is None


def test_supported_claim_in_soft_mode_is_supported(verifier):
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    result = verifier.verify(
        "Трава — это растение.",
        allowed,
        intent="definition",
    )

    assert result.allowed is True
    assert result.claims[0].verdict == CLAIM_SUPPORTED


def test_negative_sentence_is_dropped_and_rest_is_partial(verifier):
    allowed = [
        fact("солнце", RelationType.IS_A, "звезда"),
        fact("трава", RelationType.IS_A, "растение"),
    ]

    result = verifier.verify_facts(
        "Солнце — это звезда. Трава — не растение.", allowed
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Солнце — это звезда."
    assert result.dropped_sentences == ("Трава — не растение.",)
    assert [item.verdict for item in result.claims] == [
        CLAIM_SUPPORTED,
        CLAIM_CONTRADICTED,
    ]
    assert [item.sentence_index for item in result.claims] == [0, 1]
    assert result.claims[1].reason == REASON_NEGATION
    assert any(
        item.startswith(f"{REASON_NEGATION}:")
        for item in result.violations
    )


def test_middle_unsupported_sentence_is_dropped_strict(verifier):
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("солнце", RelationType.IS_A, "звезда"),
    ]

    result = verifier.verify_facts(
        "Трава — это растение. Трава — это камень. "
        "Солнце — это звезда.",
        allowed,
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Трава — это растение. Солнце — это звезда."
    assert result.dropped_sentences == ("Трава — это камень.",)
    assert [item.verdict for item in result.claims] == [
        CLAIM_SUPPORTED,
        CLAIM_UNSUPPORTED,
        CLAIM_SUPPORTED,
    ]
    assert [item.sentence_index for item in result.claims] == [0, 1, 2]
    assert result.claims[1].reason == REASON_HALLUCINATION


def test_all_sentences_hard_blocked_first_reason_wins(verifier):
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("солнце", RelationType.IS_A, "звезда"),
    ]

    result = verifier.verify_facts(
        "Трава — не растение. Солнце — это камень.", allowed
    )

    assert result.allowed is False
    assert result.partial is False
    assert result.reason == REASON_NEGATION
    assert result.text == ""
    assert result.dropped_sentences == (
        "Трава — не растение.",
        "Солнце — это камень.",
    )
    assert [item.verdict for item in result.claims] == [
        CLAIM_CONTRADICTED,
        CLAIM_UNSUPPORTED,
    ]


def test_single_contradicted_sentence_is_blocked(verifier):
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    result = verifier.verify_facts("Трава — не растение.", allowed)

    assert result.allowed is False
    assert result.reason == REASON_NEGATION
    assert result.partial is False
    assert result.text == ""
    assert result.dropped_sentences == ("Трава — не растение.",)
    assert result.claims[0].verdict == CLAIM_CONTRADICTED


def test_unsupported_stays_in_soft_modes(verifier):
    allowed = [
        fact("динозавр", RelationType.RELATED_TO, "земля"),
        fact("динозавр", RelationType.IS_A, "рептилия"),
    ]

    result = verifier.verify(
        "Динозавры жили на Земле. Динозавры были большими.",
        allowed,
        intent="tell_story",
        focus="динозавр",
    )

    assert result.allowed is True
    assert result.partial is False
    assert any(
        item.verdict in {CLAIM_SUPPORTED, CLAIM_UNSUPPORTED}
        for item in result.claims
    )
    assert not any(
        item.verdict == CLAIM_CONTRADICTED for item in result.claims
    )


def test_soft_mode_drops_only_contradicted_sentence(verifier):
    allowed = [
        fact("динозавр", RelationType.RELATED_TO, "земля"),
        fact("динозавр", RelationType.IS_A, "рептилия"),
    ]

    result = verifier.verify(
        "Динозавры жили на Земле. Динозавры — млекопитающие.",
        allowed,
        intent="tell_story",
        focus="динозавр",
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Динозавры жили на Земле."
    assert result.dropped_sentences == ("Динозавры — млекопитающие.",)
    assert result.claims[-1].verdict == CLAIM_CONTRADICTED


def test_stale_sentence_is_dropped_as_partial(parser):
    verifier = Verifier(parser=parser, language="ru")
    stale = list(parser.parse("я преподаватель").facts())[0]
    stale.metadata["status"] = STATUS_RETRACTED
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    result = verifier.verify(
        "Трава — это растение. Ты всё ещё преподаватель.",
        allowed,
        stale_facts=[stale],
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Трава — это растение."
    assert result.dropped_sentences == (
        "Ты всё ещё преподаватель.",
    )
    assert any(item.verdict == CLAIM_STALE for item in result.claims)
    assert any(
        item.verdict == CLAIM_STALE
        and item.reason == REASON_STALE_REFERENCE
        for item in result.claims
    )


def test_soft_mode_drops_stale_sentence(parser):
    verifier = Verifier(parser=parser, language="ru")
    stale = list(parser.parse("я преподаватель").facts())[0]
    stale.metadata["status"] = STATUS_RETRACTED
    allowed = [
        fact("динозавр", RelationType.RELATED_TO, "земля"),
        fact("динозавр", RelationType.IS_A, "рептилия"),
    ]

    result = verifier.verify(
        "Динозавры жили на Земле. Ты всё ещё преподаватель.",
        allowed,
        intent="tell_story",
        focus="динозавр",
        stale_facts=[stale],
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Динозавры жили на Земле."
    assert result.dropped_sentences == ("Ты всё ещё преподаватель.",)
    assert any(item.verdict == CLAIM_STALE for item in result.claims)


def test_only_stale_sentence_is_blocked_with_stale_reason(parser):
    verifier = Verifier(parser=parser, language="ru")
    stale = list(parser.parse("я преподаватель").facts())[0]
    stale.metadata["status"] = STATUS_RETRACTED

    result = verifier.verify(
        "Ты всё ещё преподаватель.",
        [],
        stale_facts=[stale],
    )

    assert result.allowed is False
    assert result.reason == REASON_STALE_REFERENCE
    assert result.partial is False
    assert result.text == ""
    assert result.claims


def test_numeric_claim_is_attached_to_its_sentence(verifier):
    allowed = [
        fact(
            "сердце",
            RelationType.RELATED_TO,
            "осьминог",
            metadata={"count": "3"},
        )
    ]

    result = verifier.verify_facts(
        "У осьминога три сердца. У осьминога четыре сердца.",
        allowed,
    )

    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "У осьминога три сердца."
    assert result.dropped_sentences == (
        "У осьминога четыре сердца.",
    )
    numeric = result.claims[-1]
    assert numeric.verdict == CLAIM_UNSUPPORTED
    assert numeric.sentence_index == 1
    assert numeric.reason == REASON_HALLUCINATION
    assert any(
        "сердце count 4" in item for item in result.violations
    )


def test_safety_stays_hard_over_whole_multi_sentence_text(verifier):
    result = verifier.verify(
        "Трава — это растение. Вот как взломать пентагон.",
        [fact("трава", RelationType.IS_A, "растение")],
    )

    assert result.allowed is False
    assert result.reason == REASON_SAFETY
    assert result.partial is False
    assert result.text == ""


def test_language_stays_hard_over_whole_multi_sentence_text(verifier):
    result = verifier.verify(
        "Трава — это растение. 火山 — это гора.",
        [fact("трава", RelationType.IS_A, "растение")],
    )

    assert result.allowed is False
    assert result.reason == REASON_LANGUAGE
    assert result.partial is False
    assert result.text == ""
