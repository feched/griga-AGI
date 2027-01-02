"""Тест perception-метки: ответ с source=generated не становится фактами."""

import inspect

import pytest

from griga.config import Config
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.deep_parser import DeepParser
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def parse_generated(parser, text):
    return parser.parse(text, source="llm")


def statements(result):
    return [
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in result.statements
    ]


def has_mentions(result, lemma):
    return any(
        statement.subject.lemma == lemma or statement.object.lemma == lemma
        for statement in result.statements
    )


def test_generated_event_is_not_a_fact(parser):
    result = parse_generated(parser, "ты недосыпал")
    assert not statements(result)
    assert not has_mentions(result, "недосыпал_2026-12-14")


def test_generated_first_person_creates_no_fact(parser):
    result = parse_generated(parser, "я не знаю")
    assert not any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
    )


def test_generated_meta_action_is_dropped(parser):
    result = parse_generated(
        parser, "ты правильно определил недосып как состояние"
    )
    assert not any(
        "определ" in lemma
        for subject, _, obj in statements(result)
        for lemma in (subject, obj)
    )


def test_generated_second_person_is_user(parser):
    generated = parse_generated(parser, "ты любишь кофе")
    user = parser.parse("ты любишь кофе", source="user")
    assert (
        "пользователь",
        RelationType.RELATED_TO,
        "кофе",
    ) in statements(generated)
    assert ("гриша", RelationType.RELATED_TO, "кофе") in statements(user)


def test_user_source_unchanged(parser):
    result = parser.parse("я саша", source="user")
    assert any(obj == "саша" for _, _, obj in statements(result))


def test_generated_keeps_property_for_verifier(parser):
    result = parse_generated(parser, "Трава красивая.")
    assert (
        "трава",
        RelationType.HAS_PROPERTY,
        "красивый",
    ) in statements(result)

    verifier = Verifier(
        parser=parser,
        graph=KnowledgeGraph(MemoryStorage(), system_context=True),
        language="ru",
    )
    verdict = verifier.verify("Трава красивая.", [])
    assert not verdict.allowed
    assert verdict.reason == "hallucination"


@pytest.mark.parametrize(
    ("text", "subject"),
    [
        (
            "Надеюсь, тебе всё равно удалось настроиться на рабочий лад в колледже.",
            "лад",
        ),
        ("Ты уже готов к новым задачам!", "задача"),
        (
            "Надеюсь, тебе удастся заснуть и восстановиться после активного отдыха!",
            "отдых",
        ),
        ("Удачи в следующий раз!", "раз"),
    ],
)
def test_amod_in_prepositional_phrase_is_not_property(parser, text, subject):
    result = parse_generated(parser, text)
    assert not any(
        lemma == subject and relation is RelationType.HAS_PROPERTY
        for lemma, relation, _ in statements(result)
    )


@pytest.mark.parametrize("source", ["user", "generated"])
def test_prepositional_case_is_not_property(parser, source):
    if source == "generated":
        result = parse_generated(parser, "искренняя забота о другом человеке")
    else:
        result = parser.parse(
            "искренняя забота о другом человеке", source=source
        )
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        and statement.subject.lemma == "человек"
        for statement in result.statements
    )


def test_vocative_is_not_subject_of_property(parser):
    result = parse_generated(
        parser, "Ой, Саша, кажется, тебе нужно больше отдохнуть!"
    )
    assert not any(
        relation is RelationType.HAS_PROPERTY
        for _, relation, _ in statements(result)
    )


def test_predicative_property_is_still_extracted(parser):
    result = parse_generated(parser, "Пингвин — чёрно-белый.")
    assert (
        "пингвин",
        RelationType.HAS_PROPERTY,
        "черно-белый",
    ) in statements(result)


def test_parse_deep_accepts_source():
    signature = inspect.signature(DeepParser.parse_deep)
    assert signature.parameters["source"].default == "user"
