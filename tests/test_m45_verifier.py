"""M45: Верификатор не блокирует речевые акты и пересказ от «ты»."""

import pytest

from griga.config import Config
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.perception.models import Statement
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import Verifier


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


@pytest.fixture()
def verifier(parser):
    return Verifier(parser=parser, graph=KnowledgeGraph(MemoryStorage()), language="ru")


def test_speech_act_is_not_hallucination(verifier):
    for text in (
        "Понял, спасибо.",
        "Гриша прочитал текст.",
        "Я слушаю тебя.",
        "Запомнил: тебя зовут Саша.",
    ):
        result = verifier.verify(text, [])
        assert result.allowed, (text, result.violations)


def test_ingest_summary_is_not_hallucination(verifier):
    result = verifier.verify(
        "Я прочитал этот текст. Узнал 6 новых фактов. "
        "Главная тема: Обзор.",
        [],
    )
    assert result.allowed, result.violations


def test_second_person_restates_user_fact(verifier, parser):
    facts = list(parser.parse("я честен").facts())
    assert facts
    result = verifier.verify(
        "Понял: ты — честный.",
        facts,
        intent="запомнить_факт",
    )
    assert result.allowed, result.violations


def test_creator_role_ack_is_allowed(verifier, parser):
    facts = list(parser.parse("я твой создатель").facts())
    result = verifier.verify(
        "Понял: ты говоришь, что ты — мой создатель.",
        facts,
        intent="запомнить_факт",
    )
    assert result.allowed, result.violations


def test_possession_ack_is_allowed(verifier, parser):
    facts = list(parser.parse("у тебя есть создатель").facts())
    result = verifier.verify(
        "У Гриши есть создатель.",
        facts,
        intent="запомнить_факт",
    )
    assert result.allowed, result.violations


def test_dialogue_meta_is_soft_mode(verifier):
    result = verifier.verify(
        "Понял. Давай продолжим разговор по существу.",
        [],
        intent="dialogue_meta",
    )
    assert result.allowed


def test_real_hallucination_is_still_blocked(verifier):
    result = verifier.verify("Трава красная.", [])
    assert not result.allowed
    assert result.violations
