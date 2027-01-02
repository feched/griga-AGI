"""M50 (ADR-050): диалоговые сценарии и регрессии контекста/активации."""

from __future__ import annotations

import uuid

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)

OLD_TOPIC = {"студент", "экзамен", "ЕГЭ", "база", "профильный математика"}


def make_dialogue(
    graph: KnowledgeGraph | None = None,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> Dialogue:
    return Dialogue(
        graph if graph is not None else KnowledgeGraph(MemoryStorage(), system_context=True),
        CONFIG,
        owner_id=owner_id,
        session_id=session_id,
        learning=False,
        
    )


def test_exam_who_restore_scenario():
    dialogue = make_dialogue()
    first = dialogue.turn("На экзамене студенты сдают ЕГЭ")
    assert "студент" in first.memory.names()

    who = dialogue.turn("Кто?")
    assert who.intent == "answer_personal_subgraph"
    assert who.construction_id == "answer_personal_subgraph"
    assert "студент" in who.response.casefold()
    assert "студент" in who.memory.names()

    restored = dialogue.turn("Все те же")
    assert restored.intent == "restore_context"
    assert restored.construction_id == "restore_context"
    assert restored.response == who.response
    assert restored.memory.names() == who.memory.names()
    assert "студент" in restored.memory.names()


def test_ege_context_activation_scenario():
    dialogue = make_dialogue()

    turn = dialogue.turn("ЕГЭ?")

    names = set(turn.memory.names())
    assert {"ЕГЭ", "профильный математика", "база"} <= names
    assert "высокий математика" not in names


def test_old_nodes_do_not_surface_after_natural_window():
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turns = [
        dialogue.turn(text)
        for text in (
            "Привет",
            "Как дела?",
            "Хорошо",
            "Спасибо",
            "Пока",
            "Да",
            "Ладно",
        )
    ]

    for turn in turns[4:]:
        assert not (set(turn.memory.names()) & OLD_TOPIC)
    assert "студент" not in turns[-1].memory.names()
    assert "экзамен" not in turns[-1].memory.names()
    assert dialogue.activation_state == {}


def test_kind_question_event_clarifies_after_lingering():
    dialogue = make_dialogue()
    dialogue.turn("Я пошел в колледж")
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turn = dialogue.turn("Какая пара?")

    assert turn.intent == "clarify_event"
    assert turn.construction_id == "clarify_event_property"
    assert "событие" in turn.response.casefold()
    assert "колледж" in turn.response.casefold()


def test_session_name_does_not_leak_to_another_session():
    storage = MemoryStorage()
    first = make_dialogue(
        KnowledgeGraph(storage, system_context=True),
        session_id="s1",
    )
    first.turn("я саша")
    assert "саша" in first.turn("кто я?").response.casefold()

    second = make_dialogue(
        KnowledgeGraph(storage, system_context=True),
        session_id="s2",
    )
    answer = second.turn("кто я?").response.casefold()
    assert "саша" not in answer


def test_user_fact_visible_in_new_session_of_same_user():
    storage = MemoryStorage()
    user_id = uuid.uuid4()
    first = make_dialogue(
        KnowledgeGraph(storage, owner_id=user_id),
        owner_id=user_id,
        session_id="s1",
    )
    first.turn("Я люблю кофе")

    second = make_dialogue(
        KnowledgeGraph(storage, owner_id=user_id),
        owner_id=user_id,
        session_id="s2",
    )
    turn = second.turn("Что я люблю?")

    assert "кофе" in turn.response.casefold()


def test_user_fact_does_not_leak_to_another_user():
    storage = MemoryStorage()
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    first = make_dialogue(
        KnowledgeGraph(storage, owner_id=user_a),
        owner_id=user_a,
        session_id="s1",
    )
    first.turn("Я люблю кофе")

    second = make_dialogue(
        KnowledgeGraph(storage, owner_id=user_b),
        owner_id=user_b,
        session_id="s2",
    )
    turn = second.turn("Что я люблю?")

    assert "кофе" not in turn.response.casefold()
