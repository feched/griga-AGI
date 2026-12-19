"""M48 P0.1/P0.5/P1.4: парсерные фиксы длинных и мета-реплик."""

from __future__ import annotations

import pytest

from griga.config import Config
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def test_voobshche_to_is_stripped_before_parse(parser):
    result = parser.parse("вообще-то я обзор")

    assert result.error is None
    assert result.text.strip() == "я обзор"
    facts = list(result.facts())
    assert facts
    assert facts[0].subject.lemma == "пользователь"
    assert facts[0].relation is RelationType.IS_A
    assert facts[0].object.lemma == "обзор"


def test_voobshche_to_does_not_leave_hyphen_part_in_topic(parser):
    result = parser.parse("вообще-то я обзор")

    assert all("-" not in mention.lemma for mention in result.nodes)
    assert {mention.lemma for mention in result.nodes} == {
        "пользователь",
        "обзор",
    }


def test_meta_phrase_po_tvoemu_soobshcheniyu_is_removed(parser):
    result = parser.parse("по твоему сообщению я устал")

    assert all("сообщ" not in mention.lemma for mention in result.nodes)
    assert all(
        "сообщ" not in statement.subject.lemma
        and "сообщ" not in statement.object.lemma
        for statement in result.statements
    )
    assert any(
        statement.subject.lemma == "пользователь"
        and statement.is_fact
        for statement in result.statements
    )
    assert result.unknown_words == ()


def test_meta_phrase_po_soobshcheniyu_is_removed(parser):
    result = parser.parse("по сообщению саша студент")

    assert all(mention.lemma != "сообщение" for mention in result.nodes)
    assert all(
        statement.object.lemma != "сообщение"
        and statement.subject.lemma != "сообщение"
        for statement in result.statements
    )


def test_modal_meta_word_keeps_uncertainty_marker(parser):
    result = parser.parse("наверное саша студент")

    assert result.markers.modality == "наверное"
    assert all(mention.lemma != "наверное" for mention in result.nodes)
    assert not list(result.facts())


def test_modal_meta_words_do_not_become_nodes(parser):
    for word in ("кажется", "наверное", "вероятно", "по-моему", "по-твоему"):
        result = parser.parse(f"{word} саша студент")
        assert all(
            mention.lemma != word.replace("ё", "е")
            for mention in result.nodes
        ), word
        assert all(
            statement.object.lemma != word.replace("ё", "е")
            for statement in result.statements
        ), word


def test_known_meta_does_not_produce_has_property(parser):
    result = parser.parse("известно, что саша человек")

    assert all(
        statement.object.lemma != "известно"
        for statement in result.statements
    )
    assert all(
        statement.relation is not RelationType.HAS_PROPERTY
        for statement in result.statements
    )
    assert all(mention.lemma != "известно" for mention in result.nodes)
    assert result.unknown_words == ()


def test_long_utterance_keeps_facts_with_one_unknown(parser):
    text = (
        "блин, я не программист, просто фиксил баги в файлах, "
        "но на это ушёл весь вечер, и устал как собака"
    )
    result = parser.parse(text)

    assert result.error is None
    assert result.unknown_words == ("фиксил",)
    facts = list(result.facts())
    assert len(facts) >= 4
    objects = {statement.object.lemma for statement in facts}
    assert "баги" in objects
    assert "файл" in objects
    assert any(
        statement.subject.lemma == "пользователь"
        and statement.object.lemma.startswith("ушёл")
        for statement in facts
    )
    assert any(
        statement.subject.lemma == "пользователь"
        and statement.object.lemma.startswith("устал")
        for statement in facts
    )


def test_long_utterance_with_friend_keeps_facts(parser):
    text = "мой друг работает врачом в колледже и у него есть ребенок"
    result = parser.parse(text)

    assert result.unknown_words == ()
    facts = list(result.facts())
    assert any(
        statement.subject.lemma == "друг"
        and statement.object.lemma == "врач"
        for statement in facts
    )
    assert any(
        statement.subject.lemma == "друг"
        and statement.object.lemma == "колледж"
        for statement in facts
    )


def test_long_turn_about_po_does_not_create_po_has_property(parser):
    text = (
        "сегодня у меня выходной, сижу дома и делаю программу "
        "по распсианию, это будет ПО для автоматизации"
    )
    result = parser.parse(text)

    facts = list(result.facts())
    assert not any(
        statement.subject.lemma == "по"
        and statement.relation is RelationType.HAS_PROPERTY
        for statement in facts
    )
    assert any(
        mention.lemma == "ПО" for mention in result.nodes
    )
    assert any(
        mention.lemma == "расписание" for mention in result.nodes
    )
