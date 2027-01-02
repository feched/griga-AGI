"""Блок 0.2: тест DEBT-260 (D-01) — рефлексия не отбрасывает факты диалога.

Минимальная часть DEBT-260: при наличии событий в контексте рефлексия
о диалоге (`reflect_on_dialogue` в ``Generator._reflection_topic``)
учитывает и факты того же диалога, а не только события.
"""

from __future__ import annotations

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception.parser import PerceptionParser
from griga.storage.memory import MemoryStorage


def _dialogue() -> Dialogue:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    return Dialogue(graph, learning=False, parser=PerceptionParser(Config()))


def test_debt_260_reflection_keeps_same_dialogue_facts_with_events():
    """DEBT-260: событие в контексте не вытесняет факт того же диалога."""
    dialogue = _dialogue()
    dialogue.turn("я люблю кофе")
    dialogue.turn("я поел суп")
    dialogue.turn("я люблю кофе")

    # В контексте есть событие («поел суп»), но тема фактов диалога
    # «кофе» повторена дважды и должна победить «суп».
    assert dialogue.recent_events
    assert any(event.object == "суп" for event in dialogue.recent_events)
    assert any(
        statement.object.lemma == "кофе"
        for statement in dialogue.recent_facts
    )

    turn = dialogue.turn("Что ты думаешь о нашем разговоре?")

    assert turn.intent == "reflect_on_dialogue"
    assert turn.construction_id == "reflect_topic"
    assert "кофе" in turn.response
    assert "суп" not in turn.response


def test_debt_260_same_turn_event_and_fact_not_double_counted():
    """DEBT-260: тема события и факта одного хода считается один раз."""
    dialogue = _dialogue()
    dialogue.turn("я поел суп")

    turn = dialogue.turn("Что ты думаешь о нашем разговоре?")

    assert turn.intent == "reflect_on_dialogue"
    assert turn.construction_id == "reflect_single"
    assert "суп" in turn.response
