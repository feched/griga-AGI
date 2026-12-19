"""M45: морфология и парсер без ложных фактов."""

import pytest

from griga.config import Config
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.morphology import Morphology


@pytest.fixture(scope="module")
def morph():
    return Morphology()


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def facts(result):
    return [
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in result.facts()
    ]


def test_confident_unknown_word_is_not_typo(morph):
    assert morph.correct_typo("биошок") is None
    assert morph.normal_form("биошок") == "биошок"


def test_latin_is_not_lemmatized(morph, parser):
    assert morph.normal_form("bioshock") == "bioshock"
    result = parser.parse("что такое bioshock?")
    assert "bioshock" in {mention.lemma for mention in result.nodes}
    assert "биоток" not in {mention.lemma for mention in result.nodes}


def test_pos_aware_normal_form(morph):
    assert morph.normal_form("приколов", "NOUN") == "прикол"
    assert morph.normal_form("улей", "NOUN") == "улей"
    # «может» — модальный глагол, а не союз «может».
    assert morph.normal_form("может") == "мочь"


def test_name_is_name_but_uley_is_common(morph):
    assert morph.is_name_word("саша")
    assert morph.is_name_word("Саша")
    assert not morph.is_name_word("улей")


def test_ulya_keeps_name_lemma(parser):
    result = parser.parse("Уля пришла")
    lemmas = {mention.lemma for mention in result.nodes}
    assert "уля" in lemmas
    assert "уль" not in lemmas


def test_prikolov_is_noun_in_parse(parser):
    result = parser.parse("приколов")
    assert "прикол" in {mention.lemma for mention in result.nodes}


def test_self_name_is_related_edge(parser):
    result = parser.parse("я саша")
    relations = [
        (statement.relation, statement.label, statement.object.lemma)
        for statement in result.facts()
    ]
    assert (RelationType.RELATED_TO, "имя", "саша") in relations


def test_fragment_identity_is_not_fact(parser):
    """M48: «я — улей/ночь» разбирается как кандидат is_a.

    Парсер больше не скрывает такие фразы как no_fact: он отдаёт
    ``is_a пользователь → X``, а type check при записи помечает ребро
    ``strange`` (см. test_m48_type_check.py).
    """
    for text in ("я — улей", "я улей", "я — ночь", "я ночь"):
        result = parser.parse(text)
        facts = result.facts()
        assert facts, text
        assert all(
            statement.relation is RelationType.IS_A
            and statement.subject.lemma == "пользователь"
            for statement in facts
        ), (text, facts(result))


def test_creator_role_is_fact(parser):
    result = parser.parse("я твой создатель")
    assert any(
        statement.label == "создатель"
        and statement.object.lemma == "создатель"
        for statement in result.facts()
    )


def test_possession_with_identity(parser):
    result = parser.parse("у тебя есть создатель, и это я")
    pairs = {
        (statement.subject.lemma, statement.object.lemma, statement.label)
        for statement in result.facts()
    }
    assert ("создатель", "гриша", "есть_у") in pairs
    assert ("пользователь", "создатель", "создатель") in pairs


def test_definition_with_comma(parser):
    result = parser.parse(
        "Создатель, это человек, который что то создает, в данном случае тебя"
    )
    assert (
        "создатель",
        RelationType.IS_A,
        "человек",
    ) in facts(result)
    assert all(
        statement.object.lemma not in {"случай", "данный"}
        for statement in result.facts()
    )


def test_evaluative_state_is_not_property(parser):
    result = parser.parse("мне сложно")
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        for statement in result.facts()
    )


def test_modal_property_still_works(parser):
    result = parser.parse("Сущность может быть уникальной")
    properties = [
        statement
        for statement in result.facts()
        if statement.relation is RelationType.HAS_PROPERTY
    ]
    assert len(properties) == 1
    assert properties[0].object.lemma == "уникальный"
