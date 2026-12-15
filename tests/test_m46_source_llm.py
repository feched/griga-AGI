"""M46.1: source-aware perception — ответ LLM не становится фактами."""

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


def test_llm_event_is_not_a_fact(parser):
    """«ты недосыпал» в ответе LLM — не событие пользователя."""
    result = parser.parse("ты недосыпал", source="llm")
    assert not statements(result)
    assert not has_mentions(result, "недосыпал_2026-12-14")


def test_llm_first_person_creates_no_fact(parser):
    """«я не знаю» стилиста — не факт о пользователе."""
    result = parser.parse("я не знаю", source="llm")
    assert not any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
    )


def test_llm_meta_action_is_dropped(parser):
    """«ты правильно определил» — речевой акт, а не факт."""
    result = parser.parse(
        "ты правильно определил недосып как состояние", source="llm"
    )
    assert not any(
        "определ" in lemma
        for subject, _, obj in statements(result)
        for lemma in (subject, obj)
    )


def test_llm_second_person_is_user(parser):
    """«ты» в ответе LLM — пользователь, а не Гриша."""
    llm = parser.parse("ты любишь кофе", source="llm")
    user = parser.parse("ты любишь кофе", source="user")
    assert ("пользователь", RelationType.RELATED_TO, "кофе") in statements(llm)
    assert ("гриша", RelationType.RELATED_TO, "кофе") in statements(user)


def test_user_source_unchanged(parser):
    """Дефолт source="user" не меняется."""
    result = parser.parse("я саша", source="user")
    assert any(obj == "саша" for _, _, obj in statements(result))


def test_llm_keeps_property_for_verifier(parser):
    """Свойства из LLM остаются: их сверяет Верификатор.

    Вырезать HAS_PROPERTY целиком нельзя — тогда «Трава красная» на
    пустом графе проходит как факт (M29/M39/M40/M45).
    """
    result = parser.parse("Трава красивая.", source="llm")
    assert (
        "трава",
        RelationType.HAS_PROPERTY,
        "красивый",
    ) in statements(result)

    # Свойство не вырезано — Верификатор видит галлюцинацию на пустом графе.
    verifier = Verifier(
        parser=parser,
        graph=KnowledgeGraph(MemoryStorage()),
        language="ru",
    )
    verdict = verifier.verify("Трава красивая.", [])
    assert not verdict.allowed
    assert verdict.reason == "hallucination"


# --- извлечение свойств: определения в оборотах с предлогом ------------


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
    """«на рабочий лад», «к новым задачам» — обстоятельство, не свойство."""
    result = parser.parse(text, source="llm")
    assert not any(
        lemma == subject and relation is RelationType.HAS_PROPERTY
        for lemma, relation, _ in statements(result)
    )


@pytest.mark.parametrize("source", ["user", "llm"])
def test_prepositional_case_is_not_property(parser, source):
    """«о другом человеке» — обстоятельство, а не «человек другой»."""
    result = parser.parse(
        "искренняя забота о другом человеке", source=source
    )
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        and statement.subject.lemma == "человек"
        for statement in result.statements
    )


def test_vocative_is_not_subject_of_property(parser):
    """«Ой, Саша, кажется, тебе нужно отдохнуть» — не «саша нужно»."""
    result = parser.parse(
        "Ой, Саша, кажется, тебе нужно больше отдохнуть!", source="llm"
    )
    assert not any(
        relation is RelationType.HAS_PROPERTY
        for _, relation, _ in statements(result)
    )


def test_predicative_property_is_still_extracted(parser):
    """Настоящее сказуемое-прилагательное не теряется."""
    result = parser.parse("Пингвин — чёрно-белый.", source="llm")
    assert (
        "пингвин",
        RelationType.HAS_PROPERTY,
        "черно-белый",
    ) in statements(result)


def test_parse_deep_accepts_source():
    """DeepParser протягивает source в PerceptionParser.parse."""
    signature = inspect.signature(DeepParser.parse_deep)
    assert signature.parameters["source"].default == "user"
