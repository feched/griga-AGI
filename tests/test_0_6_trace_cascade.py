"""Блок 0.6 (P3): каскад, retention, graph_events и delete_node."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from griga.config import Config, MemoryConfig, SessionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace
from griga.tracing.service import (
    AnswerTraceWriter,
    list_answer_traces,
    latest_answer_trace_node,
    load_answer_trace,
    purge_answer_traces,
    purge_answer_traces_for_user,
    purge_expired_answer_traces,
)

UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _config() -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        sessions=SessionConfig(idle_threshold_seconds=1800.0),
    )


def _trace(owner_id, session_id, turn_id=0):
    return AnswerTrace(
        owner_id=owner_id,
        session_id=session_id,
        scope="user",
        turn_id=turn_id,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=0,
    )


def _write_trace(graph, owner_id, session_id, turn_id=0, clock=None):
    writer = AnswerTraceWriter(graph, _config(), clock=clock)
    node = writer.write(_trace(owner_id, session_id, turn_id))
    assert node is not None
    return node


def _trace_nodes(graph):
    return [
        node
        for node in graph.nodes.values()
        if node.metadata.get("kind") == "answer_trace"
    ]


def test_purge_by_owner_deletes_only_owner_traces_and_events():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    trace_a1 = _write_trace(graph, owner_a, "s-a1", 0)
    trace_a2 = _write_trace(graph, owner_a, "s-a2", 0)
    trace_b = _write_trace(graph, owner_b, "s-b1", 0)
    plain_a = graph.add_node(
        Node("обычный", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_a)
    )
    graph.add_node(
        Node("чужой", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_b)
    )
    assert len(storage.events) >= 4

    removed = purge_answer_traces(graph, owner_id=owner_a)
    assert removed == 2
    remaining_trace_names = {node.name for node in _trace_nodes(graph)}
    assert trace_b.name in remaining_trace_names
    assert trace_a1.name not in remaining_trace_names
    assert trace_a2.name not in remaining_trace_names
    assert graph.nodes.get(plain_a.id) is not None

    event_entities = {str(event["entity_id"]) for event in storage.events}
    assert str(trace_a1.id) not in event_entities
    assert str(trace_a2.id) not in event_entities
    assert str(trace_b.id) in event_entities
    assert str(plain_a.id) in event_entities
    assert not any(
        event.get("owner_id") == owner_a and event.get("source") == "answer_trace"
        for event in storage.events
    )
    # Прочие события владельца A (обычный узел) не тронуты.
    assert any(
        str(event["entity_id"]) == str(plain_a.id) for event in storage.events
    )
    assert purge_answer_traces(graph, owner_id=owner_a) == 0


def test_purge_for_user_hook_and_by_session():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    s1 = _write_trace(graph, owner_a, "s-1", 0)
    s2 = _write_trace(graph, owner_a, "s-2", 0)
    b1 = _write_trace(graph, owner_b, "s-3", 0)

    assert purge_answer_traces(graph, session_id="s-1") == 1
    assert graph.nodes.get(s1.id) is None
    assert graph.nodes.get(s2.id) is not None
    assert graph.nodes.get(b1.id) is not None
    assert not any(str(event["entity_id"]) == str(s1.id) for event in storage.events)
    # События s2/b1 живы.
    assert any(str(event["entity_id"]) == str(s2.id) for event in storage.events)
    assert any(str(event["entity_id"]) == str(b1.id) for event in storage.events)

    assert purge_answer_traces_for_user(graph, owner_a) == 1
    assert graph.nodes.get(s2.id) is None
    assert graph.nodes.get(b1.id) is not None

    assert purge_answer_traces_for_user(graph, owner_b) == 1
    assert _trace_nodes(graph) == []
    assert storage.events == [] or all(
        event.get("source") != "answer_trace" for event in storage.events
    )


def test_list_latest_load_answer_trace():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner = uuid.uuid4()
    other = uuid.uuid4()
    clock = FakeTimeProvider(START)
    first = _write_trace(graph, owner, "s-list", 0, clock=clock)
    clock.advance(10)
    second = _write_trace(graph, owner, "s-list", 1, clock=clock)
    clock.advance(10)
    _write_trace(graph, owner, "s-other", 0, clock=clock)
    _write_trace(graph, other, "s-list", 2, clock=clock)

    listed = list_answer_traces(graph, owner_id=owner)
    assert len(listed) == 3
    session_listed = list_answer_traces(
        graph, owner_id=owner, session_id="s-list"
    )
    assert [node.id for node in session_listed] == [first.id, second.id]
    latest = latest_answer_trace_node(graph, owner_id=owner, session_id="s-list")
    assert latest is not None and latest.id == second.id
    loaded = load_answer_trace(latest)
    assert loaded.turn_id == 1
    assert loaded.session_id == "s-list"


def test_node_without_created_at_is_removed_by_retention():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner = uuid.uuid4()
    now = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
    old = _write_trace(
        graph,
        owner,
        "s-ret",
        0,
        clock=FakeTimeProvider(now - timedelta(days=8)),
    )
    fresh = _write_trace(
        graph,
        owner,
        "s-ret",
        1,
        clock=FakeTimeProvider(now - timedelta(days=6)),
    )
    no_created = graph.add_node(
        Node(
            "answer_trace_s-ret_9",
            NodeType.EVENT,
            metadata={"kind": "answer_trace", "session_id": "s-ret"},
            owner_id=owner,
            scope="user",
            origin="inferred",
        )
    )
    bad_created = graph.add_node(
        Node(
            "answer_trace_s-ret_10",
            NodeType.EVENT,
            metadata={
                "kind": "answer_trace",
                "session_id": "s-ret",
                "created_at": "not-a-date",
            },
            owner_id=owner,
            scope="user",
            origin="inferred",
        )
    )
    assert purge_expired_answer_traces(
        graph, now=now, retention_days=7, owner_id=owner
    ) == 3
    assert graph.nodes.get(old.id) is None
    assert graph.nodes.get(no_created.id) is None
    assert graph.nodes.get(bad_created.id) is None
    assert graph.nodes.get(fresh.id) is not None
    assert any(str(event["entity_id"]) == str(fresh.id) for event in storage.events)
    assert not any(str(event["entity_id"]) == str(old.id) for event in storage.events)


def _dialogue_with_session(storage, owner_id, session_id, clock):
    cfg = _config()
    meta = SessionMeta(
        user_id=owner_id,
        session_id=session_id,
        channel=Channel.CLI,
        timestamp=clock.now(),
        budget=SessionBudget(4, 1, 512.0, 0.0),
        last_activity_at=clock.now(),
        idle_threshold_seconds=1800.0,
    )
    graph = KnowledgeGraph(
        storage, owner_id=owner_id, session_id=session_id, session_meta=meta
    )
    dialogue = Dialogue(
        graph,
        cfg,
        owner_id=owner_id,
        session_id=session_id,
        session_meta=meta,
        learning=False,
    )
    return dialogue, graph


def test_close_session_purges_session_traces_after_reflection():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    other = uuid.uuid4()
    dialogue, graph = _dialogue_with_session(
        storage, owner, "s-close", clock
    )
    turn = dialogue.turn("трава — это растение")
    assert turn.answer_trace is not None
    own_nodes = _trace_nodes(graph)
    assert len(own_nodes) == 1
    own_id = own_nodes[0].id

    # Трасса другой сессии того же владельца и другого владельца.
    other_session = _write_trace(graph, owner, "s-other", 0, clock=clock)
    graph_b = KnowledgeGraph(storage, owner_id=other, session_id="s-b")
    other_owner_node = _write_trace(graph_b, other, "s-b", 0, clock=clock)

    report = dialogue.close_session()
    assert report is not None
    assert dialogue.answer_traces == []
    assert dialogue.last_answer_trace is None
    assert graph.nodes.get(own_id) is None
    assert not any(str(event["entity_id"]) == str(own_id) for event in storage.events)
    assert graph.nodes.get(other_session.id) is not None
    assert storage.nodes.get(other_owner_node.id) is not None
    assert any(
        str(event["entity_id"]) == str(other_owner_node.id)
        for event in storage.events
    )
    # Повторный close_session идемпотентен и не падает.
    second = dialogue.close_session()
    assert second is report
    assert graph.nodes.get(other_session.id) is not None


def test_graph_delete_node_and_storage_delete_graph_events():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner = uuid.uuid4()
    first = graph.add_node(
        Node("узел1", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner)
    )
    second = graph.add_node(
        Node("узел2", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner)
    )
    edge = graph.add_edge(
        Edge(
            first.id,
            second.id,
            RelationType.IS_A,
            weight=0.5,
            metadata={"scope": "user"},
            scope="user",
            origin="user",
            owner_id=owner,
        )
    )
    graph.delete_node(first.id)
    assert graph.nodes.get(first.id) is None
    assert graph.find_node("узел1", NodeType.CONCEPT, owner) is None
    assert edge.id not in graph.edges
    assert edge.id not in graph._all_edges
    assert edge.id not in {
        item.id for item in graph.get_out_edges(second.id)
        + graph.get_in_edges(second.id)
    }
    assert storage.nodes.get(first.id) is None
    assert storage.edges.get(edge.id) is None
    assert graph.nodes.get(second.id) is not None
    # Повторный вызов — no-op.
    graph.delete_node(first.id)
    graph.delete_node(uuid.uuid4())

    # delete_graph_events: фильтры и счётчик.
    s = MemoryStorage()
    u1 = uuid.uuid4()
    u2 = uuid.uuid4()
    e1 = uuid.uuid4()
    e2 = uuid.uuid4()
    s.log_event("node", e1, "create", source="answer_trace", owner_id=u1)
    s.log_event("node", e1, "update", source="other", owner_id=u1)
    s.log_event("node", e2, "create", source="answer_trace", owner_id=u2)
    assert s.delete_graph_events() == 0
    assert s.delete_graph_events(entity_ids=[]) == 0
    assert s.delete_graph_events(entity_ids=[e1], source="answer_trace") == 1
    assert len(s.events) == 2
    assert s.delete_graph_events(owner_id=u2) == 1
    assert len(s.events) == 1
    assert s.delete_graph_events(entity_ids=[e1], owner_id=u1, source="other") == 1
    assert s.events == []
