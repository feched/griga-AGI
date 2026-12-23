"""M50 (ADR-050): scope=shared и фильтрация scope=user в Spreader."""

from __future__ import annotations

import uuid

from griga.config import (
    ActivationConfig,
    Config,
    MemoryConfig,
    PerceptionConfig,
)
from griga.dialogue import Dialogue
from griga.graph.edge import (
    SCOPE_GLOBAL,
    SCOPE_SESSION,
    SCOPE_SHARED,
    SCOPE_USER,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader

MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(MemoryStorage())


def add_node(graph: KnowledgeGraph, name: str) -> Node:
    return graph.add_node(Node(name=name))


def link(
    graph: KnowledgeGraph,
    source: Node,
    target: Node,
    weight: float = 1.0,
    *,
    owner_id: uuid.UUID | None = None,
    metadata: dict | None = None,
) -> Edge:
    return graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            weight=weight,
            owner_id=owner_id,
            metadata=dict(metadata or {}),
        )
    )


def names(graph: KnowledgeGraph, state: dict) -> set[str]:
    return {graph.nodes[node_id].name for node_id in state}


def test_shared_scope_constant_is_distinct():
    assert SCOPE_SHARED == "shared"
    assert len(
        {SCOPE_GLOBAL, SCOPE_USER, SCOPE_SESSION, SCOPE_SHARED}
    ) == 4


def test_spreader_filters_user_scope_by_current_user():
    graph = make_graph()
    root = add_node(graph, "root")
    alice = add_node(graph, "alice")
    bob = add_node(graph, "bob")
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    link(
        graph,
        root,
        alice,
        owner_id=user_a,
        metadata={"scope": SCOPE_USER, "user_id": str(user_a)},
    )
    link(
        graph,
        root,
        bob,
        owner_id=user_b,
        metadata={"scope": SCOPE_USER, "user_id": str(user_b)},
    )
    spreader = Spreader(graph, ActivationConfig())

    state_a = spreader.step([root], user_id=user_a)
    assert names(graph, state_a) == {"root", "alice"}

    state_b = spreader.step([root], user_id=user_b)
    assert names(graph, state_b) == {"root", "bob"}

    state_none = spreader.step([root])
    assert names(graph, state_none) == {"root", "alice", "bob"}


def test_spreader_user_scope_matches_metadata_user_id():
    graph = make_graph()
    root = add_node(graph, "root")
    by_meta = add_node(graph, "by_meta")
    by_owner = add_node(graph, "by_owner")
    foreign = add_node(graph, "foreign")
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    link(
        graph,
        root,
        by_meta,
        owner_id=None,
        metadata={"scope": SCOPE_USER, "user_id": str(user_a)},
    )
    link(
        graph,
        root,
        by_owner,
        owner_id=user_a,
        metadata={"scope": SCOPE_USER},
    )
    link(
        graph,
        root,
        foreign,
        owner_id=None,
        metadata={"scope": SCOPE_USER, "user_id": str(user_b)},
    )
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root], user_id=user_a)

    assert names(graph, state) == {"root", "by_meta", "by_owner"}


def test_spreader_user_scope_uses_graph_owner_when_user_id_omitted():
    graph = make_graph()
    root = add_node(graph, "root")
    own = add_node(graph, "own")
    other = add_node(graph, "other")
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    link(
        graph,
        root,
        own,
        owner_id=user_a,
        metadata={"scope": SCOPE_USER, "user_id": str(user_a)},
    )
    link(
        graph,
        root,
        other,
        owner_id=user_b,
        metadata={"scope": SCOPE_USER, "user_id": str(user_b)},
    )
    graph.owner_id = user_a
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])

    assert names(graph, state) == {"root", "own"}


def test_shared_scope_is_visible_to_any_user_and_session():
    graph = make_graph()
    root = add_node(graph, "root")
    shared = add_node(graph, "shared")
    link(
        graph,
        root,
        shared,
        metadata={"scope": SCOPE_SHARED},
    )
    spreader = Spreader(graph, ActivationConfig())

    for user_id, session_id in (
        (uuid.uuid4(), "s1"),
        (uuid.uuid4(), "s2"),
        (None, None),
    ):
        state = spreader.step(
            [root], user_id=user_id, session_id=session_id
        )
        assert names(graph, state) == {"root", "shared"}


def test_session_scope_is_filtered_by_session_id():
    graph = make_graph()
    root = add_node(graph, "root")
    first = add_node(graph, "first")
    second = add_node(graph, "second")
    link(
        graph,
        root,
        first,
        metadata={"scope": SCOPE_SESSION, "session_id": "s1"},
    )
    link(
        graph,
        root,
        second,
        metadata={"scope": SCOPE_SESSION, "session_id": "s2"},
    )
    spreader = Spreader(graph, ActivationConfig())

    state_s1 = spreader.step([root], session_id="s1")
    assert names(graph, state_s1) == {"root", "first"}

    state_s2 = spreader.step([root], session_id="s2")
    assert names(graph, state_s2) == {"root", "second"}

    legacy = spreader.step([root])
    assert names(graph, legacy) == {"root", "first", "second"}


def test_shared_scope_without_filters_keeps_all_legacy_edges():
    graph = make_graph()
    root = add_node(graph, "root")
    user_node = add_node(graph, "user_scope")
    session_node = add_node(graph, "session_scope")
    shared_node = add_node(graph, "shared_scope")
    user_id = uuid.uuid4()
    link(
        graph,
        root,
        user_node,
        owner_id=user_id,
        metadata={"scope": SCOPE_USER, "user_id": str(user_id)},
    )
    link(
        graph,
        root,
        session_node,
        metadata={"scope": SCOPE_SESSION, "session_id": "s1"},
    )
    link(
        graph,
        root,
        shared_node,
        metadata={"scope": SCOPE_SHARED},
    )
    spreader = Spreader(graph, ActivationConfig())

    state = spreader.step([root])

    assert names(graph, state) == {
        "root",
        "user_scope",
        "session_scope",
        "shared_scope",
    }


def test_user_scope_without_identity_is_hidden_when_user_known():
    graph = make_graph()
    root = add_node(graph, "root")
    ambiguous = add_node(graph, "ambiguous")
    link(
        graph,
        root,
        ambiguous,
        metadata={"scope": SCOPE_USER},
    )
    spreader = Spreader(graph, ActivationConfig())
    user_id = uuid.uuid4()

    with_user = spreader.step([root], user_id=user_id)
    legacy = spreader.step([root])

    assert names(graph, with_user) == {"root"}
    assert names(graph, legacy) == {"root", "ambiguous"}


def test_session_scoped_facts_and_activation_do_not_leak_between_sessions():
    storage = MemoryStorage()
    user_id = uuid.uuid4()

    graph1 = KnowledgeGraph(storage, owner_id=user_id)
    first = Dialogue(
        graph1,
        CONFIG,
        owner_id=user_id,
        session_id="s1",
        learning=False,
        use_llm_stylist=False,
    )
    turn1 = first.turn("Я усталый")
    assert "усталый" in turn1.memory.names()
    assert first.activation_state
    state1 = set(first.activation_state)

    graph2 = KnowledgeGraph(storage, owner_id=user_id)
    second = Dialogue(
        graph2,
        CONFIG,
        owner_id=user_id,
        session_id="s2",
        learning=False,
        use_llm_stylist=False,
    )
    assert second.activation_state == {}
    second.turn("Привет")

    assert not (set(second.activation_state) & state1)
    activation_names = {
        graph2.nodes[node_id].name for node_id in second.activation_state
    }
    assert "усталый" not in activation_names
    leaked_edges = [
        edge
        for edge in graph2.edges.values()
        if graph2.nodes[edge.target_id].name == "усталый"
        or graph2.nodes[edge.source_id].name == "усталый"
    ]
    assert leaked_edges == []


def test_user_scoped_facts_do_not_leak_between_users():
    storage = MemoryStorage()
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    graph_a = KnowledgeGraph(storage, owner_id=user_a)
    dialogue_a = Dialogue(
        graph_a,
        CONFIG,
        owner_id=user_a,
        session_id="s1",
        learning=False,
        use_llm_stylist=False,
    )
    dialogue_a.turn("Я люблю кофе")
    coffee_edges = [
        edge
        for edge in storage.edges.values()
        if storage.nodes[edge.target_id].name == "кофе"
    ]
    assert coffee_edges
    assert all(edge.owner_id == user_a for edge in coffee_edges)
    assert all(
        edge.metadata.get("scope") == SCOPE_USER for edge in coffee_edges
    )

    graph_b = KnowledgeGraph(storage, owner_id=user_b)
    dialogue_b = Dialogue(
        graph_b,
        CONFIG,
        owner_id=user_b,
        session_id="s2",
        learning=False,
        use_llm_stylist=False,
    )
    visible_coffee = [
        edge
        for edge in graph_b.edges.values()
        if graph_b.nodes[edge.target_id].name == "кофе"
        or graph_b.nodes[edge.source_id].name == "кофе"
    ]
    assert visible_coffee == []

    asked = dialogue_b.turn("Что я люблю?")
    assert "кофе" not in asked.response.casefold()
