"""M50.3 (ADR-050): история ходов сессии и «все те же»."""

from __future__ import annotations

import uuid

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue, TurnSnapshot
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.speech.intents import is_restore_request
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
SMALL = Config(
    memory=MemoryConfig(top_k=2),
    perception=PerceptionConfig(udpipe_model=MODEL),
)

INGEST_TEXT = (
    "Сон — это физиологическое состояние. Сон длится около восьми "
    "часов. Мелатонин — это гормон, который регулирует сон. "
    "Яркий свет мешает засыпанию. Кофеин мешает сну. "
    "Нарколепсия — это болезнь сна."
)


def make_dialogue(
    config: Config = CONFIG,
    graph: KnowledgeGraph | None = None,
) -> Dialogue:
    return Dialogue(
        graph if graph is not None else KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        learning=False,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Все те же",
        "Всё те же",
        "Те же",
        "А все те же",
        "Ну те же самые",
        "все те же!",
    ],
)
def test_restore_request_recognizes_phrases(text):
    assert is_restore_request(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Те же студенты",
        "Все те же вопросы",
        "Кто те же?",
        "Не те же",
        "Те же, но другие",
    ],
)
def test_restore_request_rejects_other_phrases(text):
    assert not is_restore_request(text)


def test_restore_without_history_returns_restore_construction():
    dialogue = make_dialogue()

    turn = dialogue.turn("Все те же")

    assert turn.intent == "restore_context"
    assert turn.construction_id == "restore_context"
    assert turn.response == "Как и раньше."


def test_turn_snapshot_records_active_nodes_and_responses():
    dialogue = make_dialogue()

    turn = dialogue.turn("На экзамене студенты сдают ЕГЭ")

    assert len(dialogue.session_history) == 1
    snapshot = dialogue.session_history[-1]
    assert isinstance(snapshot, TurnSnapshot)
    assert snapshot.turn_index == 0
    assert snapshot.user_text == "На экзамене студенты сдают ЕГЭ"
    assert snapshot.active_node_ids == tuple(turn.memory.node_ids())
    assert snapshot.active_node_names == tuple(turn.memory.names())
    assert snapshot.active_nodes == tuple(turn.memory.names())
    assert snapshot.activation == dialogue.activation_state
    assert snapshot.symbolic_response == turn.response
    assert snapshot.final_response == turn.response
    assert snapshot.response == turn.response
    assert snapshot.intent == turn.intent
    assert snapshot.construction_id == turn.construction_id


def test_snapshot_stores_top_k_nodes_and_full_activation_state():
    dialogue = make_dialogue(SMALL)

    turn = dialogue.turn("На экзамене студенты сдают ЕГЭ")

    snapshot = dialogue.session_history[-1]
    assert len(snapshot.active_node_ids) == 2
    assert snapshot.active_node_ids == tuple(turn.memory.node_ids())
    assert len(snapshot.activation) > len(snapshot.active_node_ids)
    assert snapshot.activation == dialogue.activation_state


def test_restore_returns_previous_turn_response_and_active_nodes():
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")
    asked = dialogue.turn("Кто?")
    assert asked.intent == "answer_personal_subgraph"

    restored = dialogue.turn("Все те же")

    assert restored.intent == "restore_context"
    assert restored.construction_id == "restore_context"
    assert restored.response == asked.response
    assert restored.memory.names() == asked.memory.names()
    assert "студент" in restored.memory.names()


def test_restore_skips_restore_snapshots():
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")
    asked = dialogue.turn("Кто?")

    first = dialogue.turn("Все те же")
    second = dialogue.turn("Всё те же")
    third = dialogue.turn("Те же")

    for turn in (first, second, third):
        assert turn.intent == "restore_context"
        assert turn.response == asked.response
        assert turn.memory.names() == asked.memory.names()
    assert [item.intent for item in dialogue.session_history[-3:]] == [
        "restore_context",
        "restore_context",
        "restore_context",
    ]


def test_restore_uses_snapshot_final_response_without_realize():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = make_dialogue(graph=graph)
    node = graph.add_node(Node("A"))
    dialogue.session_history.append(
        TurnSnapshot(
            turn_index=0,
            user_text="старый ход",
            active_node_ids=(node.id,),
            active_node_names=("A",),
            activation={node.id: 0.8},
            symbolic_response="Символический ответ",
            final_response="Финальный ответ",
            intent="answer_directly",
            construction_id="some_construction",
        )
    )

    def boom(*args, **kwargs):
        raise AssertionError("restore must not call realizer")

    dialogue.realizer.realize = boom
    restored = dialogue.turn("Все те же")

    assert restored.intent == "restore_context"
    assert restored.response == "Финальный ответ"
    assert restored.memory.names() == ["A"]
    assert dialogue.activation_state[node.id] == pytest.approx(0.8)


def test_restore_activation_clamps_and_falls_back_for_missing_levels():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = make_dialogue(graph=graph)
    node = graph.add_node(Node("A"))
    missing = graph.add_node(Node("B"))
    unknown = uuid.uuid4()
    snapshot = TurnSnapshot(
        turn_index=0,
        user_text="x",
        active_node_ids=(node.id, missing.id, unknown),
        active_node_names=("A", "B"),
        activation={node.id: 2.0, unknown: 0.5},
        symbolic_response="s",
        final_response="f",
    )

    restored = dialogue._restore_activation(snapshot)

    assert restored[node.id] == pytest.approx(1.0)
    fallback = max(
        dialogue.config.activation.threshold,
        dialogue.config.activation.clamp
        * dialogue.config.activation.lingering_decay,
    )
    assert fallback == pytest.approx(0.5)
    assert restored[missing.id] == pytest.approx(fallback)
    assert unknown not in restored


def test_ingest_turn_records_session_snapshot():
    dialogue = make_dialogue()

    turn = dialogue.turn(INGEST_TEXT)

    assert turn.intent == "ingest"
    assert len(dialogue.session_history) == 1
    snapshot = dialogue.session_history[-1]
    assert snapshot.intent == "ingest"
    assert snapshot.construction_id == "ingest"
    assert snapshot.user_text == INGEST_TEXT
    assert snapshot.active_node_ids == tuple(turn.memory.node_ids())
    assert snapshot.symbolic_response == turn.response
    assert snapshot.final_response == turn.response
    assert snapshot.activation == dialogue.activation_state
