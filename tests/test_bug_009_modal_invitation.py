"""BUG-009: «я намерен с тобой наконец-то поговорить» — приглашение к беседе.

Модальная конструкция «намерен / собираюсь / хочу / готов + диалоговый
инфинитив» — это намерение поговорить, а не факт-свойство
«пользователь намеренный». Ответ — приглашение к разговору.
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.speech.intents import Intent, WorkingMemory, choose_intent
from griga.storage.memory import MemoryStorage

PHRASES = (
    "я намерен с тобой наконеу то поговорить",
    "я намерен с тобой наконец-то поговорить",
    "я собираюсь с тобой поговорить",
    "я хочу с тобой поговорить",
    "я готов с тобой поговорить",
)
INVITATION_VERBS = ("поговорить", "поговорим", "поболтать")
MODAL_PROPERTIES = (
    "намеренный",
    "намерен",
    "готовый",
    "готов",
)


@pytest.fixture(
    scope="module",
    params=(True, False),
    ids=("syntax", "heuristic"),
)
def parser(request):
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=request.param))
    )


def make_dialogue(parser):
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        learning=False,
        parser=parser,
    )


def has_modal_property(result):
    return any(
        statement.relation is RelationType.HAS_PROPERTY
        and statement.object.lemma in MODAL_PROPERTIES
        for statement in result.statements
    )


@pytest.mark.parametrize("phrase", PHRASES)
def test_phrase_is_dialogue_invitation(parser, phrase):
    result = parser.parse(phrase)

    assert result.markers.dialogue_invitation is True
    assert has_modal_property(result) is False
    assert any(
        mention.lemma == "поговорить" for mention in result.nodes
    )


@pytest.mark.parametrize("phrase", PHRASES)
def test_choose_intent_is_invitation_not_fact(parser, phrase):
    result = parser.parse(phrase)
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    memory = WorkingMemory((), 0.0, 5)

    decision = choose_intent(result, graph, memory)

    assert decision.intent is not Intent.ACKNOWLEDGE
    assert decision.intent is Intent.SMALL_TALK


@pytest.mark.parametrize("phrase", PHRASES)
def test_dialogue_responds_with_invitation(parser, phrase):
    turn = make_dialogue(parser).turn(phrase)

    assert turn.intent == Intent.SMALL_TALK.value
    low = turn.response.casefold()
    assert any(verb in low for verb in INVITATION_VERBS)
    assert "намеренный" not in low
    assert "готовый" not in low
    assert turn.response != "Понял: ты — намеренный."


def test_cleanup_intent_remains_action_not_invitation(parser):
    """«Собираюсь устроить уборку» — не narrative_start и не приглашение."""
    result = parser.parse("Собираюсь устроить уборку")

    assert result.markers.narrative_start is False
    assert result.markers.dialogue_invitation is False
    assert any(
        mention.lemma == "уборка" for mention in result.nodes
    )
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    decision = choose_intent(result, graph, WorkingMemory((), 0.0, 5))
    assert decision.intent not in {
        Intent.NARRATIVE_START,
        Intent.SMALL_TALK,
    }


def test_gotov_k_ekzamenu_not_suppressed(parser):
    """«Готов к экзамену» без инфинитива остаётся свойством."""
    result = parser.parse("Готов к экзамену")

    assert result.markers.dialogue_invitation is False
    assert any(mention.lemma == "готовый" for mention in result.nodes)
    assert any(mention.lemma == "экзамен" for mention in result.nodes)


def test_namerен_without_infinitive_keeps_property(parser):
    """«Я намерен» без инфинитива — по-прежнему факт-свойство."""
    result = parser.parse("Я намерен")

    assert result.markers.dialogue_invitation is False
    assert has_modal_property(result) is True


def test_true_empathy_still_works(parser):
    turn = make_dialogue(parser).turn("Мне очень грустно.")

    assert turn.intent == Intent.EMPATHIZE.value


def test_narrative_start_still_wins(parser):
    """BUG-002: «хочу рассказать, как прошёл день» — начало рассказа."""
    result = parser.parse("я хочу рассказать, как прошёл день")

    assert result.markers.narrative_start is True
    assert result.markers.dialogue_invitation is False
