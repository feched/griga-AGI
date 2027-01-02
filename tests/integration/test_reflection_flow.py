"""M51 (ADR-051): интеграционные тесты Reflection v0 на реальном парсере."""

from __future__ import annotations

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import STATUS_CONFIRMED, Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.interfaces.cli import _run_reflect, build_parser
from griga.learning.episode import load_episode
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[2]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(perception=PerceptionConfig(udpipe_model=MODEL))


def make_dialogue(
    graph: KnowledgeGraph, session_id: str
) -> Dialogue:
    return Dialogue(
        graph,
        CONFIG,
        learning=False,
        session_id=session_id,
        
    )


def find_edge_by_target(
    graph: KnowledgeGraph, target_name: str
) -> Edge | None:
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def test_session_reflection_visible_in_next_turn_memory():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    dialogue = make_dialogue(graph, "s-reflection")
    dialogue.turn("я люблю кофе")
    dialogue.turn("я люблю кофе")
    closing = dialogue.turn("пока")

    assert closing.reflection is not None
    assert closing.reflection.operations["repeat"] == 1
    coffee_edge = find_edge_by_target(graph, "кофе")
    assert coffee_edge is not None
    assert coffee_edge.weight == pytest.approx(0.55 * 1.10)
    assert coffee_edge.status == STATUS_CONFIRMED

    # Следующий ход — в новой сессии на том же хранилище (как новый процесс).
    graph2 = KnowledgeGraph(storage, system_context=True)
    next_dialogue = make_dialogue(graph2, "s-next")
    result = next_dialogue.turn("что я люблю?")

    memory_names = [item.node.name for item in result.memory.items]
    assert "кофе" in memory_names
    assert "кофе" in result.response.casefold()
    # Сиды рефлексии одноразовые: после хода событие уже потреблено.
    assert next_dialogue._pending_reflection_event is None


def test_reflection_event_and_episode_persisted():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    dialogue = make_dialogue(graph, "s-persist")
    dialogue.turn("я живу в Москве")
    dialogue.turn("я живу в Питере")
    report = dialogue.close_session()

    nodes = storage.load_all_nodes()
    episode_nodes = [
        node
        for node in nodes
        if node.node_type is NodeType.EVENT
        and node.metadata.get("kind") == "session_episode"
    ]
    assert len(episode_nodes) == 1
    episode = load_episode(graph, "s-persist")
    assert episode is not None
    assert episode.ended_at is not None
    assert len(episode.turns) == 2
    assert [turn.user_text for turn in episode.turns] == [
        "я живу в Москве",
        "я живу в Питере",
    ]

    event_nodes = [
        node
        for node in nodes
        if node.node_type is NodeType.EVENT
        and node.metadata.get("kind") == "reflection"
    ]
    assert len(event_nodes) == 1
    event = event_nodes[0]
    assert event.id == report.event_id
    for key in (
        "kind",
        "episode_id",
        "operations",
        "modified_edge_ids",
        "created_edge_ids",
        "timestamp",
    ):
        assert key in event.metadata
    assert event.metadata["episode_id"] == episode.episode_id
    assert event.metadata["operations"]["conflict_triple"] == 2
    assert len(event.metadata["modified_edge_ids"]) == 2
    assert event.metadata["created_edge_ids"] == []
    assert event.metadata["timestamp"]

    for target_name in ("Москва", "питер"):
        edge = find_edge_by_target(graph, target_name)
        assert edge is not None
        assert edge.metadata.get("validation") == "conflict"
        assert edge.weight == pytest.approx(0.55 * 0.95)
    assert any(edge.id in graph.edges for edge in storage.load_all_edges())
    persisted = {node.id for node in storage.load_all_nodes()}
    assert event.id in persisted


def test_cli_reflect_command(capsys):
    args = build_parser().parse_args(["reflect", "--session", "s-cli"])
    assert args.command == "reflect"
    assert args.session == "s-cli"

    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    dialogue = make_dialogue(graph, "s-cli")
    dialogue.turn("я живу в Москве")
    dialogue.turn("я живу в Питере")
    dialogue.close_session()

    # Повторный запуск по сохранённому эпизоду идемпотентен и печатает отчёт.
    code = _run_reflect(CONFIG, "s-cli", storage=storage)
    out = capsys.readouterr().out
    assert code == 0
    assert "ReflectionReport" in out
    assert "conflict_triple=2" in out
    assert "изменено рёбер: 2" in out

    assert _run_reflect(CONFIG, "unknown-session", storage=storage) == 1
    assert "не найден" in capsys.readouterr().out
    assert _run_reflect(CONFIG, None, storage=storage) == 2
    assert "--session" in capsys.readouterr().out
