"""M44: мягкие режимы Верификатора — болтовня, определение, рассказ, причина."""

from griga.config import Config, MemoryConfig
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.verifier import (
    REASON_HALLUCINATION,
    REASON_NEGATION,
    REASON_PARTIAL_DROP,
    Verifier,
)


def mention(lemma: str) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=NodeType.CONCEPT)


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    metadata: dict | None = None,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
        metadata=metadata or {},
    )


def verifier() -> Verifier:
    config = Config(memory=MemoryConfig(top_k=8))
    return Verifier(parser=PerceptionParser(config), language="ru")


DEFINITION_ALLOWED = [
    fact("мелатонин", RelationType.IS_A, "гормон"),
    fact("сон", RelationType.IS_A, "состояние"),
]

STORY_ALLOWED = [
    fact("динозавр", RelationType.RELATED_TO, "земля"),
]

WHY_ALLOWED = [
    fact(
        "менять_цвет",
        RelationType.CAUSES,
        "прятаться",
        metadata={"rule": "help"},
    )
]


# --- small_talk ---------------------------------------------------------


def test_small_talk_skips_fact_check():
    result = verifier().verify(
        "Сегодня отличная погода, хочется гулять и улыбаться.",
        [],
        intent="small_talk",
    )

    assert result.allowed is True, result.message


# --- definition ---------------------------------------------------------


def test_definition_allows_expanded_is_a():
    result = verifier().verify(
        "Мелатонин — это гормон, который регулирует сон.",
        DEFINITION_ALLOWED,
        intent="definition",
        focus="мелатонин",
    )

    assert result.allowed is True, result.message


def test_definition_allows_expanded_property():
    result = verifier().verify(
        "Сон — это физиологическое состояние.",
        DEFINITION_ALLOWED,
        intent="definition",
        focus="сон",
    )

    assert result.allowed is True, result.message


def test_definition_blocks_contradicting_concept():
    result = verifier().verify(
        "Мелатонин — это растение.",
        DEFINITION_ALLOWED,
        intent="definition",
        focus="мелатонин",
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


def test_definition_allows_expanded_relative_clause():
    result = verifier().verify(
        "Сон — это период времени, когда человек отдыхает "
        "и восстанавливает силы.",
        DEFINITION_ALLOWED,
        intent="definition",
        focus="сон",
    )

    assert result.allowed is True, result.message


def test_definition_allows_yes_no_category_with_description():
    result = verifier().verify(
        "Нет, сон — это физиологическое состояние, а не болезнь.",
        DEFINITION_ALLOWED
        + [fact("состояние", RelationType.HAS_PROPERTY, "физиологический")],
        intent="definition",
        focus="сон",
    )

    assert result.allowed is True, result.message


# --- tell_story ---------------------------------------------------------


def test_tell_story_skips_empathy_and_expands():
    result = verifier().verify(
        "Я понимаю, что тебе тяжело. Динозавры жили на Земле.",
        STORY_ALLOWED,
        intent="tell_story",
        focus="динозавр",
    )

    assert result.allowed is True, result.message


def test_tell_story_allows_one_extra_property():
    result = verifier().verify(
        "Динозавры жили на Земле. Динозавры были большими.",
        STORY_ALLOWED,
        intent="tell_story",
        focus="динозавр",
    )

    assert result.allowed is True, result.message


def test_tell_story_allows_several_expanded_properties():
    result = verifier().verify(
        "Динозавры жили на Земле. Динозавры были большими. "
        "Динозавры были зелёными.",
        STORY_ALLOWED,
        intent="tell_story",
        focus="динозавр",
    )

    assert result.allowed is True, result.message


def test_tell_story_blocks_contradicting_category():
    result = verifier().verify(
        "Динозавры жили на Земле. Динозавры — млекопитающие.",
        STORY_ALLOWED
        + [fact("динозавр", RelationType.IS_A, "рептилия")],
        intent="tell_story",
        focus="динозавр",
    )

    # M47.4: ложное предложение вырезается, остальное разрешено.
    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "Динозавры жили на Земле."
    assert result.dropped_sentences == ("Динозавры — млекопитающие.",)


# --- answer_why ---------------------------------------------------------


def test_answer_why_passes_with_base_causes():
    result = verifier().verify(
        "Осьминог меняет цвет, чтобы прятаться от хищников.",
        WHY_ALLOWED,
        intent="answer_why",
        focus="осьминог",
    )

    assert result.allowed is True, result.message


def test_answer_why_blocks_negated_cause():
    result = verifier().verify(
        "Осьминог меняет цвет не для того, чтобы прятаться.",
        WHY_ALLOWED,
        intent="answer_why",
        focus="осьминог",
    )

    assert result.allowed is False
    assert result.reason == REASON_NEGATION


def test_answer_why_without_causes_does_not_block_words():
    result = verifier().verify(
        "Свет мешает заснуть, потому что организм меньше "
        "вырабатывает мелатонин.",
        [],
        intent="answer_why",
        focus="свет",
    )

    assert result.allowed is True, result.message
