"""M48 P0.5: мета-лексика и служебные слова не блокируют ответы."""

from __future__ import annotations

import pytest

from griga.config import Config
from griga.graph.azbuka import load_azbuka
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.speech.verifier import REASON_PARTIAL_DROP, Verifier
from griga.storage.memory import MemoryStorage


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


@pytest.fixture(scope="module")
def verifier(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    return Verifier(parser=parser, graph=graph, language="ru")


@pytest.fixture(scope="module")
def name_facts(parser):
    return list(parser.parse("я саша").facts())


def test_known_meta_claim_is_not_fact(verifier, name_facts):
    result = verifier.verify(
        "Мне известно, что ты саша потому, что ты сам это сказал.",
        name_facts,
    )

    assert result.allowed, result.violations
    assert not any("известно" in item for item in result.violations)


def test_known_meta_claim_allowed_even_without_white_list(verifier):
    result = verifier.verify("Мне известно, что ты саша.", [])

    assert result.allowed, result.violations
    assert result.reason is None


def test_meta_message_phrase_is_not_blocked(verifier, name_facts):
    result = verifier.verify(
        "По твоему сообщению, ты - Саша.",
        name_facts,
    )

    assert result.allowed, result.violations
    assert not any("сообщен" in item for item in result.violations)


def test_meta_message_phrase_single_po_soobshcheniyu(verifier, name_facts):
    result = verifier.verify("По сообщению, ты - Саша.", name_facts)

    assert result.allowed, result.violations
    assert not any("сообщен" in item for item in result.violations)


@pytest.mark.parametrize(
    "prefix",
    ["Кажется", "Наверное", "Вероятно", "По-моему", "По-твоему"],
)
def test_modal_meta_word_does_not_block(verifier, name_facts, prefix):
    result = verifier.verify(f"{prefix}, ты Саша.", name_facts)

    assert result.allowed, (prefix, result.violations)


def test_abbreviation_definition_is_allowed(verifier):
    result = verifier.verify("ПО — это сокращение.", [])

    assert result.allowed, result.violations


def test_preposition_definition_is_allowed(verifier):
    result = verifier.verify("По — это предлог.", [])

    assert result.allowed, result.violations


def test_real_unresolved_fact_is_still_blocked_with_meta(verifier):
    result = verifier.verify("ПО — это сокращение. Кошка — это город.", [])

    # M47.4: предложение с выдумкой вырезано, первое осталось.
    assert result.allowed is True
    assert result.partial is True
    assert result.reason == REASON_PARTIAL_DROP
    assert result.text == "ПО — это сокращение."
    assert result.dropped_sentences == ("Кошка — это город.",)
    assert any(
        "кошка is_a город" in item for item in result.violations
    )


def test_meta_known_does_not_hide_unresolved_fact(verifier):
    result = verifier.verify("Мне известно, что кошка — это город.", [])

    assert not result.allowed
    assert result.reason == "hallucination"
