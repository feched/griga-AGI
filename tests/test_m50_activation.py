"""M50.1 (ADR-050): остаточная активация между ходами."""

from __future__ import annotations

from pathlib import Path

import pytest

from griga.config import (
    ActivationConfig,
    Config,
    MemoryConfig,
    PerceptionConfig,
    load_config,
)
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def add_node(graph: KnowledgeGraph, name: str) -> Node:
    return graph.add_node(Node(name=name))


def link(
    graph: KnowledgeGraph,
    source: Node,
    target: Node,
    weight: float = 1.0,
) -> Edge:
    return graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            weight=weight,
        )
    )


def node_named(graph: KnowledgeGraph, name: str) -> Node:
    for node in graph.nodes.values():
        if node.name == name:
            return node
    raise AssertionError(f"node {name!r} not found")


def test_lingering_defaults_are_configured():
    cfg = load_config(Path(__file__).resolve().parents[1] / "config.toml")
    assert cfg.activation.lingering_decay == 0.5
    assert cfg.activation.lingering_threshold == 0.02
    assert cfg.activation.lingering_max_depth == 8

    defaults = ActivationConfig()
    assert defaults.lingering_decay == 0.5
    assert defaults.lingering_threshold == 0.02
    assert defaults.lingering_max_depth == 8


def test_invalid_lingering_values_are_rejected(tmp_path):
    cases = [
        ("[activation]\nlingering_decay = 0.0\n", "lingering_decay"),
        ("[activation]\nlingering_decay = 1.5\n", "lingering_decay"),
        ("[activation]\nlingering_threshold = 0.0\n", "lingering_threshold"),
        ("[activation]\nlingering_max_depth = 0\n", "lingering_max_depth"),
    ]
    for index, (text, match) in enumerate(cases):
        path = tmp_path / f"config_{index}.toml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match=match):
            load_config(path)


def test_step_seeds_at_clamp_and_exposes_state_and_memory():
    graph = make_graph()
    node = add_node(graph, "A")
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([node])

    assert state == {node.id: 1.0}
    assert spreader.last_activation == state
    assert spreader.last_memory is not None
    assert spreader.last_memory.names() == ["A"]


def test_prior_state_decays_by_half_each_turn():
    graph = make_graph()
    node = add_node(graph, "A")
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([node])
    state = spreader.step([], prior_state=state)
    assert state[node.id] == pytest.approx(0.5)

    state = spreader.step([], prior_state=state)
    assert state[node.id] == pytest.approx(0.25)

    state = spreader.step([], prior_state=state)
    assert state[node.id] == pytest.approx(0.125)


def test_fresh_seed_merges_with_decayed_state_at_clamp():
    graph = make_graph()
    seed = add_node(graph, "seed")
    old = add_node(graph, "old")
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step(
        [seed],
        prior_state={seed.id: 0.9, old.id: 0.8},
    )

    # 0.9 * 0.5 + 1.0 = 1.45 -> clamp 1.0 (не 1.45).
    assert state[seed.id] == pytest.approx(1.0)
    assert state[old.id] == pytest.approx(0.4)
    assert max(state.values()) <= 1.0


def test_nodes_below_lingering_threshold_are_evicted():
    graph = make_graph()
    low = add_node(graph, "low")
    keep = add_node(graph, "keep")
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step(
        [],
        prior_state={low.id: 0.05, keep.id: 0.1},
    )
    assert low.id in state
    assert state[low.id] == pytest.approx(0.025)
    assert state[keep.id] == pytest.approx(0.05)

    state = spreader.step([], prior_state=state)
    assert low.id not in state
    assert state[keep.id] == pytest.approx(0.025)


def test_natural_decay_window_depends_on_decay_not_fixed_turn_count():
    graph = make_graph()
    node = add_node(graph, "A")

    fast = Spreader(graph, ActivationConfig(lingering_decay=0.5))
    state = fast.step([node])
    for _ in range(5):
        assert state
        state = fast.step([], prior_state=state)
    assert state
    state = fast.step([], prior_state=state)
    assert state == {}

    slow = Spreader(graph, ActivationConfig(lingering_decay=0.8))
    state = slow.step([node])
    for _ in range(10):
        state = slow.step([], prior_state=state)
    # 0.8 ** 10 ~= 0.107: окно заметно длиннее, чем у 0.5.
    assert node.id in state
    for _ in range(8):
        state = slow.step([], prior_state=state)
    # 0.8 ** 18 ~= 0.018 < 0.02 — естественное вытеснение.
    assert state == {}


def test_custom_lingering_threshold_shortens_window():
    graph = make_graph()
    node = add_node(graph, "A")
    strict = Spreader(
        graph,
        ActivationConfig(lingering_decay=0.25, lingering_threshold=0.1),
    )

    state = strict.step([node])
    state = strict.step([], prior_state=state)
    assert state[node.id] == pytest.approx(0.25)
    state = strict.step([], prior_state=state)
    assert state == {}


def test_lingering_activation_does_not_sustain_cycles_without_seeds():
    graph = make_graph()
    a = add_node(graph, "A")
    b = add_node(graph, "B")
    link(graph, a, b, weight=1.0)
    link(graph, b, a, weight=1.0)
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([a])
    assert a.id in state and b.id in state

    for _ in range(6):
        state = spreader.step([], prior_state=state)

    assert state == {}


def test_dialogue_activation_state_persists_and_decays_between_turns():
    graph = make_graph()
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        
    )

    first = dialogue.turn("На экзамене студенты сдают ЕГЭ")
    student = node_named(graph, "студент")
    assert student.id in dialogue.activation_state
    assert dialogue.activation_state[student.id] == pytest.approx(1.0)
    assert first.memory.names()

    dialogue.turn("Привет")
    assert student.id in dialogue.activation_state
    assert dialogue.activation_state[student.id] == pytest.approx(0.5)


def test_dialogue_old_nodes_leave_memory_after_natural_window():
    graph = make_graph()
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        
    )
    dialogue.turn("На экзамене студенты сдают ЕГЭ")
    assert set(dialogue.activation_state)

    neutral = ["Привет", "Как дела?", "Хорошо", "Спасибо", "Пока", "Да"]
    memories = []
    for text in neutral:
        turn = dialogue.turn(text)
        memories.append(set(turn.memory.names()))

    # После 5-10 нейтральных ходов старые узлы не всплывают.
    for names in memories[4:]:
        assert "студент" not in names
        assert "экзамен" not in names
        assert "ЕГЭ" not in names
    assert dialogue.activation_state == {}


def test_dialogue_sessions_keep_independent_activation_state():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    graph2 = KnowledgeGraph(storage, system_context=True)
    first = Dialogue(
        graph1,
        CONFIG,
        learning=False,
        
        session_id="s1",
    )
    second = Dialogue(
        graph2,
        CONFIG,
        learning=False,
        
        session_id="s2",
    )

    first.turn("На экзамене студенты сдают ЕГЭ")
    first_state = dict(first.activation_state)
    assert first_state

    second.turn("Привет")
    assert not (set(second.activation_state) & set(first_state))
    assert first.activation_state == first_state
