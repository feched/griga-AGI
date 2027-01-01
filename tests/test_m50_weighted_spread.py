"""M50.2, M50.5 (ADR-050): взвешенная волна, порог, глубина и хук."""

from __future__ import annotations

import math
import uuid

import pytest

from griga.config import ActivationConfig
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def add_node(graph: KnowledgeGraph, name: str) -> Node:
    return graph.add_node(Node(name=name))


def link(
    graph: KnowledgeGraph,
    source: Node,
    target: Node,
    weight: float = 1.0,
    *,
    metadata: dict | None = None,
) -> Edge:
    return graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            weight=weight,
            metadata=dict(metadata or {}),
        )
    )


def chain(
    graph: KnowledgeGraph,
    prefix: str,
    length: int,
    start: Node | None = None,
) -> list[Node]:
    nodes = [add_node(graph, f"{prefix}{index}") for index in range(length)]
    for left, right in zip(nodes, nodes[1:]):
        link(graph, left, right, weight=1.0)
    return [start, *nodes] if start is not None else nodes


def node_named(graph: KnowledgeGraph, name: str) -> Node:
    for node in graph.nodes.values():
        if node.name == name:
            return node
    raise AssertionError(f"node {name!r} not found")


def test_step_transfer_is_proportional_to_edge_weight():
    graph = make_graph()
    root = add_node(graph, "root")
    heavy = add_node(graph, "heavy")
    light = add_node(graph, "light")
    link(graph, root, heavy, weight=1.0)
    link(graph, root, light, weight=0.5)
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])

    # root: degree 2 -> fan = max(2, ln(3)) = 2.
    assert state[heavy.id] == pytest.approx(1.0 * 1.0 * 0.85 / 2.0)
    assert state[light.id] == pytest.approx(1.0 * 0.5 * 0.85 / 2.0)
    assert state[heavy.id] > state[light.id]


def test_step_uses_fan_factor_and_can_disable_it():
    graph = make_graph()
    hub = add_node(graph, "hub")
    leaves = [add_node(graph, f"leaf{index}") for index in range(10)]
    for leaf in leaves:
        link(graph, hub, leaf, weight=1.0)

    with_fan = Spreader(graph, ActivationConfig())
    state = with_fan.step([hub])
    assert state[leaves[0].id] == pytest.approx(
        1.0 * 1.0 * 0.85 / math.log1p(10)
    )

    without_fan = Spreader(graph, ActivationConfig(fan_effect=False))
    plain = without_fan.step([hub])
    assert plain[leaves[0].id] == pytest.approx(0.85)


def test_threshold_stops_wave_before_depth_cap():
    graph = make_graph()
    nodes = chain(graph, "n", 10)
    config = ActivationConfig(lingering_threshold=0.05)
    spreader = Spreader(graph, config)

    state = spreader.step([nodes[0]])

    # 0.425 ** 3 ~= 0.077 >= 0.05, 0.425 ** 4 ~= 0.033 < 0.05.
    assert nodes[0].id in state
    assert nodes[1].id in state
    assert nodes[2].id in state
    assert nodes[3].id in state
    assert nodes[4].id not in state

    capped = spreader.step([nodes[0]], max_depth=2)
    assert nodes[2].id in capped
    assert nodes[3].id not in capped


def test_weak_branch_does_not_travel_as_far_as_strong_branch():
    graph = make_graph()
    root = add_node(graph, "root")
    strong = chain(graph, "strong", 5)
    weak = chain(graph, "weak", 5)
    link(graph, root, strong[0], weight=1.0)
    link(graph, root, weak[0], weight=0.5)
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])

    strong_names = {
        graph.nodes[node_id].name
        for node_id in state
        if graph.nodes[node_id].name.startswith("strong")
    }
    weak_names = {
        graph.nodes[node_id].name
        for node_id in state
        if graph.nodes[node_id].name.startswith("weak")
    }
    assert {"strong0", "strong1", "strong2", "strong3"} <= strong_names
    assert "strong4" not in strong_names
    assert {"weak0", "weak1", "weak2"} <= weak_names
    assert "weak3" not in weak_names
    assert len(strong_names) > len(weak_names)


def test_max_depth_remains_safety_cap_when_threshold_is_low():
    graph = make_graph()
    nodes = chain(graph, "n", 15)
    config = ActivationConfig(
        lingering_threshold=1e-5,
        lingering_max_depth=8,
    )
    spreader = Spreader(graph, config)

    state = spreader.step([nodes[0]])
    reached = {
        graph.nodes[node_id].name
        for node_id in state
        if graph.nodes[node_id].name.startswith("n")
    }
    assert reached == {f"n{index}" for index in range(9)}

    shallow = spreader.step([nodes[0]], max_depth=3)
    shallow_names = {
        graph.nodes[node_id].name
        for node_id in shallow
        if graph.nodes[node_id].name.startswith("n")
    }
    assert shallow_names == {"n0", "n1", "n2", "n3"}


def test_step_clamps_accumulated_activation():
    graph = make_graph()
    parents = [add_node(graph, f"p{index}") for index in range(3)]
    target = add_node(graph, "target")
    for parent in parents:
        link(graph, parent, target, weight=1.0)
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step(parents)

    # 3 * (0.85 / 2) = 1.275 -> clamp 1.0.
    assert state[target.id] == pytest.approx(1.0)
    assert max(state.values()) <= 1.0


def test_step_rejects_negative_max_depth():
    graph = make_graph()
    node = add_node(graph, "A")
    spreader = Spreader(graph, ActivationConfig())

    with pytest.raises(ValueError):
        spreader.step([node], max_depth=-1)


def test_step_does_not_propagate_from_lingering_nodes():
    graph = make_graph()
    a = add_node(graph, "A")
    b = add_node(graph, "B")
    link(graph, a, b, weight=1.0)
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([], prior_state={a.id: 0.8})

    assert state[a.id] == pytest.approx(0.4)
    assert b.id not in state


def test_legacy_spread_and_activate_remain_compatible():
    graph = make_graph()
    a = add_node(graph, "A")
    b = add_node(graph, "B")
    link(graph, a, b, weight=1.0)
    config = ActivationConfig(
        decay=0.85,
        threshold=0.1,
        max_depth=3,
        clamp=1.0,
        fan_effect=True,
    )
    spreader = Spreader(graph, config)

    activation = spreader.spread([a], max_depth=1)
    assert activation[a.id] == pytest.approx(1.0)
    assert activation[b.id] == pytest.approx(0.425)

    memory = spreader.activate([a], max_depth=1)
    assert memory.names() == ["A", "B"]
    assert memory[1].activation == pytest.approx(0.425)


def test_step_skips_self_model_seed_edges():
    graph = make_graph()
    root = add_node(graph, "root")
    normal = add_node(graph, "normal")
    self_model = add_node(graph, "self_model_target")
    link(graph, root, normal, weight=1.0)
    link(
        graph,
        root,
        self_model,
        weight=1.0,
        metadata={"seed": "self_model"},
    )
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])

    assert normal.id in state
    assert self_model.id not in state


def test_default_on_activate_is_noop():
    graph = make_graph()
    node = add_node(graph, "A")
    spreader = Spreader(graph, ActivationConfig())

    assert spreader.on_activate(node, {"probe": True}) is None
    assert spreader.step([node]) == {node.id: 1.0}


def test_on_activate_hook_receives_node_source_and_context():
    graph = make_graph()
    root = add_node(graph, "root")
    child = add_node(graph, "child")
    old = add_node(graph, "old")
    link(graph, root, child, weight=1.0)
    calls: list[tuple[str, dict]] = []
    spreader = Spreader(
        graph,
        ActivationConfig(),
        on_activate=lambda node, context: calls.append(
            (node.name, dict(context))
        ),
    )
    user_id = uuid.uuid4()

    spreader.step(
        [root],
        prior_state={old.id: 0.5},
        turn_index=7,
        user_id=user_id,
        session_id="s1",
        context={"trace_id": "abc"},
    )

    by_name = {name: context for name, context in calls}
    assert set(by_name) == {"root", "child", "old"}
    assert by_name["root"]["source"] == "fresh"
    assert by_name["child"]["source"] == "spread"
    assert by_name["old"]["source"] == "lingering"
    for name, context in by_name.items():
        assert context["node_id"] == node_named(graph, name).id
        assert context["turn_index"] == 7
        assert context["user_id"] == user_id
        assert context["session_id"] == "s1"
        assert context["trace_id"] == "abc"
        assert context["activation"] == round(
            spreader.last_activation[context["node_id"]], 4
        )


def test_on_activate_skips_nodes_below_activation_threshold():
    graph = make_graph()
    root = add_node(graph, "root")
    first = add_node(graph, "first")
    second = add_node(graph, "second")
    link(graph, root, first, weight=1.0)
    link(graph, first, second, weight=1.0)
    seen: list[str] = []
    spreader = Spreader(
        graph,
        ActivationConfig(threshold=0.3),
        on_activate=lambda node, ctx: seen.append(node.name),
    )

    state = spreader.step([root])

    assert second.id in state
    assert state[second.id] < 0.3
    assert seen == ["root", "first"]
