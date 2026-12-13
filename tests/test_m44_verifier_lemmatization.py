"""M44: Верификатор сравнивает леммы, а не падежные формы."""

from griga.config import Config, MemoryConfig
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.verifier import REASON_HALLUCINATION, Verifier


def mention(lemma: str) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=NodeType.CONCEPT)


def fact(subject: str, relation: RelationType, obj: str) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
    )


def verifier() -> Verifier:
    config = Config(memory=MemoryConfig(top_k=8))
    return Verifier(parser=PerceptionParser(config), language="ru")


def test_nominative_and_genitive_forms_match():
    """«Мелатонин» в ответе и «мелатонина» в графе — одна сущность."""
    result = verifier().verify_facts(
        "Мелатонин — это гормон.",
        [fact("мелатонина", RelationType.IS_A, "гормон")],
    )

    assert result.allowed is True, result.message


def test_lemma_normalization_works_both_ways():
    """Обратный случай: падежная форма в объекте ответа."""
    result = verifier().verify_facts(
        "Сон регулируется мелатонином.",
        [fact("сон", RelationType.RELATED_TO, "мелатонина")],
    )

    assert result.allowed is True, result.message


def test_different_lemma_still_blocked():
    """Лемматизация не должна прощать подмену понятия."""
    result = verifier().verify_facts(
        "Мелатонин — это фермент.",
        [fact("мелатонин", RelationType.IS_A, "гормон")],
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
