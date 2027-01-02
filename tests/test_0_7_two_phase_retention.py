"""Блок 0.7 (P2/P4): двухфазность, чтение answer_trace до purge, retention."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import griga.dialogue as dialogue_module
import griga.tracing.service as tracing_service
from griga.config import Config, MemoryConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.reflection.dream import has_dream_replay
from griga.reflection.gestalt import list_gestalts
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace
from griga.tracing.service import AnswerTraceWriter, list_answer_traces

UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def _config() -> Config:
    return Config(memory=MemoryConfig(top_k=8))


def _nodes_by_kind(graph, kind):
    return [
        node
        for node in graph.nodes.values()
        if (node.metadata or {}).get("kind") == kind
    ]


def _write_plain_trace(graph, owner, session_id, clock, turn_id=0):
    writer = AnswerTraceWriter(graph, _config(), clock=clock)
    trace = AnswerTrace(
        owner_id=owner,
        session_id=session_id,
        scope="user",
        turn_id=turn_id,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=0,
        has_unsupported=False,
    )
    node = writer.write(trace)
    assert node is not None
    return node


def _make_dialogue(storage, owner, session_id, clock):
    if owner is None:
        graph = KnowledgeGraph(storage, session_id=None, system_context=True)
        return Dialogue(
            graph,
            _config(),
            owner_id=None,
            session_id=session_id,
            learning=False,
        ), graph
    meta = SessionMeta(
        user_id=owner,
        session_id=session_id,
        channel=Channel.CLI,
        timestamp=clock.now(),
        budget=SessionBudget(4, 1, 512.0, 0.0),
        last_activity_at=clock.now(),
        idle_threshold_seconds=1800.0,
    )
    graph = KnowledgeGraph(
        storage, owner_id=owner, session_id=session_id, session_meta=meta
    )
    dialogue = Dialogue(
        graph,
        _config(),
        owner_id=owner,
        session_id=session_id,
        session_meta=meta,
        learning=False,
    )
    return dialogue, graph


def test_close_session_order_reads_traces_before_purge_and_keeps_new_nodes(monkeypatch):
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    other = uuid.uuid4()
    dialogue, graph = _make_dialogue(storage, owner, "s-close", clock)

    turn = dialogue.turn("трава — это растение")
    assert turn.answer_trace is not None
    traces = _nodes_by_kind(graph, "answer_trace")
    assert len(traces) == 1
    own_trace_id = traces[0].id
    gestures = _nodes_by_kind(graph, "gestalt")
    assert len(gestures) == 1
    gesture_id = gestures[0].id

    # Трасса другой сессии того же владельца и трасса другого владельца.
    other_session = _write_plain_trace(
        graph, owner, "s-other", clock, turn_id=0
    )
    other_graph = KnowledgeGraph(
        storage, owner_id=other, session_id="s-b"
    )
    other_owner = _write_plain_trace(
        other_graph, other, "s-b", clock, turn_id=0
    )

    order: list[str] = []
    orig_reflection = dialogue_module.Reflection

    class _SpyReflection:
        def __init__(self, g):
            self._orig = orig_reflection(g)

        def run(self, episode):
            order.append("m51")
            return self._orig.run(episode)

    orig_list = dialogue_module.list_answer_traces

    def spy_list(g, **kwargs):
        result = orig_list(g, **kwargs)
        if kwargs.get("session_id") == "s-close":
            order.append(f"list:{len(result)}")
        return result

    orig_dream = dialogue_module.DreamReplay

    class _SpyDream:
        def __init__(self, g, c, clock=None):
            self._orig = orig_dream(g, c, clock=clock)

        def run(self, **kwargs):
            order.append("dream")
            return self._orig.run(**kwargs)

    orig_purge = dialogue_module.purge_answer_traces

    def spy_purge(g, **kwargs):
        order.append("purge")
        return orig_purge(g, **kwargs)

    expired_calls = {"count": 0}
    orig_expired = tracing_service.purge_expired_answer_traces

    def spy_expired(*args, **kwargs):
        expired_calls["count"] += 1
        return orig_expired(*args, **kwargs)

    monkeypatch.setattr(dialogue_module, "Reflection", _SpyReflection)
    monkeypatch.setattr(dialogue_module, "list_answer_traces", spy_list)
    monkeypatch.setattr(dialogue_module, "DreamReplay", _SpyDream)
    monkeypatch.setattr(dialogue_module, "purge_answer_traces", spy_purge)
    monkeypatch.setattr(
        tracing_service, "purge_expired_answer_traces", spy_expired
    )

    report = dialogue.close_session()
    assert report is not None
    assert order == ["m51", "list:1", "dream", "purge"]
    assert expired_calls["count"] == 0
    # 0.6: трассы сессии удалены после purge, сессия очищена.
    assert dialogue.answer_traces == []
    assert dialogue.last_answer_trace is None
    assert graph.nodes.get(own_trace_id) is None
    assert storage.nodes.get(own_trace_id) is None
    assert not any(
        str(event.get("entity_id")) == str(own_trace_id)
        for event in storage.events
    )
    # Гештальт и событие dream_replay живы после close.
    assert graph.nodes.get(gesture_id) is not None
    assert len(list_gestalts(graph, owner_id=owner)) == 1
    dream_nodes = _nodes_by_kind(graph, "dream_replay")
    assert len(dream_nodes) == 1
    assert dream_nodes[0].metadata["service"] is True
    assert dream_nodes[0].metadata["owner_id"] == str(owner)
    assert dream_nodes[0].metadata["session_id"] == "s-close"
    assert storage.nodes.get(dream_nodes[0].id) is not None
    assert (
        has_dream_replay(graph, owner_id=owner, session_id="s-close")
        is not None
    )
    # Чужие трассы живы.
    assert graph.nodes.get(other_session.id) is not None
    assert storage.nodes.get(other_owner.id) is not None

    # Повторный close_session идемпотентен и не плодит узлы/события.
    nodes_before = len(graph.nodes)
    storage_nodes_before = len(storage.nodes)
    events_before = len(storage.events)
    second = dialogue.close_session()
    assert second is report
    assert len(graph.nodes) == nodes_before
    assert len(storage.nodes) == storage_nodes_before
    assert len(storage.events) == events_before
    assert order == ["m51", "list:1", "dream", "purge"]


def test_retention_days_unchanged_and_no_automatic_sweep(monkeypatch):
    assert Config().tracing.retention_days == 7
    assert load_config().tracing.retention_days == 7
    raw = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert "retention_days = 7" in raw

    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    calls = {"count": 0}

    def spy_expired(*args, **kwargs):
        calls["count"] += 1
        return 0

    monkeypatch.setattr(
        tracing_service, "purge_expired_answer_traces", spy_expired
    )
    dialogue, graph = _make_dialogue(storage, owner, "s-ret", clock)
    dialogue.turn("трава — это растение")
    dialogue.close_session()
    assert calls["count"] == 0
    # Явный вызов остаётся доступным и работает.
    from griga.tracing.service import purge_expired_answer_traces

    assert (
        purge_expired_answer_traces(
            graph, now=START, retention_days=7, owner_id=owner
        )
        == 0
    )


def test_legacy_close_session_without_owner_behaves_like_0_6():
    storage = MemoryStorage()
    dialogue, graph = _make_dialogue(storage, None, "s-legacy", FakeTimeProvider(START))
    turn = dialogue.turn("трава — это растение")
    assert turn.response
    report = dialogue.close_session()
    assert report is not None
    assert dialogue.answer_traces == []
    assert dialogue.last_answer_trace is None
    assert _nodes_by_kind(graph, "gestalt") == []
    assert _nodes_by_kind(graph, "dream_replay") == []
    assert _nodes_by_kind(graph, "answer_trace") == []
    assert list_answer_traces(graph) == []
