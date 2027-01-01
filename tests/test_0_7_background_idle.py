"""Блок 0.7 (P3): фон is_idle без цикла/потоков/таймеров."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, ReflectionConfig, SessionConfig
from griga.dialogue import Dialogue
from griga.environment import ManualEnvironment, NoopBackgroundLoop
from griga.graph.graph import KnowledgeGraph
from griga.reflection.background import BackgroundTrigger, is_session_idle
from griga.reflection.dream import has_dream_replay
from griga.reflection.gestalt import gestalt_dedup_key, open_gestalt
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.registry import SessionRegistry
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace
from griga.tracing.service import AnswerTraceWriter

UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def _config(**kwargs) -> Config:
    import griga.config as cfg_module

    return Config(
        memory=MemoryConfig(top_k=8),
        sessions=SessionConfig(idle_threshold_seconds=60.0),
        reflection=cfg_module.ReflectionConfig(**kwargs)
        if kwargs
        else cfg_module.ReflectionConfig(),
    )


def _meta(owner, session_id, *, at=START, threshold=60.0):
    return SessionMeta(
        user_id=owner,
        session_id=session_id,
        channel=Channel.TEST,
        timestamp=at,
        budget=SessionBudget(0, 0, 0.0, 0.0),
        last_activity_at=at,
        idle_threshold_seconds=threshold,
    )


def _graph_with_gestalt_and_trace(owner, session_id="s-idle", *, open_gestalt_flag=True):
    storage = MemoryStorage()
    graph = KnowledgeGraph(
        storage, owner_id=owner, session_id=session_id
    )
    if open_gestalt_flag:
        open_gestalt(
            graph,
            owner_id=owner,
            dedup_key=gestalt_dedup_key(claim_hashes=("sha256:bg",)),
            claim_hashes=("sha256:bg",),
            session_id=session_id,
            turn_id=0,
            now=START,
            config=_config(),
        )
    clock = FakeTimeProvider(START)
    trace = AnswerTrace(
        owner_id=owner,
        session_id=session_id,
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=0,
        has_unsupported=False,
    )
    AnswerTraceWriter(graph, _config(), clock=clock).write(trace)
    return graph, storage


def test_session_meta_is_idle_at_edges_and_naive():
    meta_none = SessionMeta(
        user_id=None,
        session_id="s-none",
        channel=Channel.TEST,
        timestamp=START,
        last_activity_at=None,
        idle_threshold_seconds=60.0,
    )
    assert meta_none.is_idle_at(START + timedelta(hours=1)) is False
    meta = _meta(uuid.uuid4(), "s-idle")
    assert meta.is_idle_at(START + timedelta(seconds=60)) is False
    assert meta.is_idle_at(START + timedelta(seconds=60.001)) is True
    with pytest.raises(ValueError, match="timezone-aware"):
        meta.is_idle_at(datetime(2026, 1, 1, 12, 1))


def test_is_session_idle_delegates_and_rejects_naive():
    meta = _meta(uuid.uuid4(), "s-idle")
    assert is_session_idle(meta, now=START + timedelta(seconds=61)) is True
    assert is_session_idle(meta, now=START + timedelta(seconds=10)) is False
    with pytest.raises(ValueError, match="timezone-aware"):
        is_session_idle(meta, now=datetime(2026, 1, 1, 12, 1))
    meta_none = _meta(uuid.uuid4(), "s-none", at=START)
    object.__setattr__(meta_none, "last_activity_at", None)
    with pytest.raises(ValueError, match="timezone-aware"):
        is_session_idle(meta_none, now=datetime(2026, 1, 1, 12, 1))


def test_session_registry_idle_with_custom_threshold():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    config = _config()
    assert config.sessions.idle_threshold_seconds == 60.0
    registry = SessionRegistry(storage, config, clock)
    owner = uuid.uuid4()
    active = registry.register(
        SessionMeta(
            user_id=owner,
            session_id="s-active",
            channel=Channel.CLI,
            timestamp=START,
            budget=SessionBudget(0, 0, 0.0, 0.0),
            last_activity_at=START,
            idle_threshold_seconds=1800.0,
        )
    )
    old_moment = START - timedelta(seconds=300)
    registry.register(
        SessionMeta(
            user_id=owner,
            session_id="s-old",
            channel=Channel.CLI,
            timestamp=old_moment,
            budget=SessionBudget(0, 0, 0.0, 0.0),
            last_activity_at=old_moment,
            idle_threshold_seconds=1800.0,
        )
    )
    clock.advance(10)
    idle = registry.idle(clock.now())
    assert [meta.session_id for meta in idle] == ["s-old"]
    assert all(meta.idle_threshold_seconds == 60.0 for meta in idle)
    assert active.session_id == "s-active"


def test_background_trigger_disabled_and_no_source():
    owner = uuid.uuid4()
    graph, _ = _graph_with_gestalt_and_trace(owner)
    disabled = BackgroundTrigger(
        graph, _config(enabled=False)
    ).check(session_meta=_meta(owner, "s-idle", at=START), now=START + timedelta(seconds=100))
    assert disabled.skipped is True and disabled.reasons == ("disabled",)
    disabled_bg = BackgroundTrigger(
        graph, _config(background_enabled=False)
    ).check(session_meta=_meta(owner, "s-idle", at=START), now=START + timedelta(seconds=100))
    assert disabled_bg.skipped is True and disabled_bg.reasons == ("disabled",)
    no_source = BackgroundTrigger(graph, _config()).check()
    assert no_source.skipped is True and no_source.reasons == ("no_source",)
    active = BackgroundTrigger(graph, _config()).check(
        session_meta=_meta(owner, "s-idle", at=START),
        owner_id=owner,
        now=START + timedelta(seconds=10),
    )
    assert active.skipped is True and active.reasons == ("no_source",)


def test_background_trigger_idle_without_gestalts_or_below_threshold():
    owner = uuid.uuid4()
    meta = _meta(owner, "s-idle", at=START)
    idle_now = START + timedelta(seconds=100)
    graph_empty, _ = _graph_with_gestalt_and_trace(
        owner, "s-idle", open_gestalt_flag=False
    )
    report = BackgroundTrigger(graph_empty, _config()).check(
        session_meta=meta, owner_id=owner, now=idle_now
    )
    assert report.skipped is True
    assert "no_gestalts" in report.reasons
    graph, _ = _graph_with_gestalt_and_trace(owner, "s-idle")
    high = _config(priority_threshold=5.0, background_min_itch=5.0)
    below = BackgroundTrigger(graph, high).check(
        session_meta=meta, owner_id=owner, now=idle_now
    )
    assert below.skipped is True
    assert "below_threshold" in below.reasons
    assert has_dream_replay(graph, owner_id=owner, session_id="s-idle") is None


def test_background_trigger_replays_once_and_registry_path():
    owner = uuid.uuid4()
    meta = _meta(owner, "s-idle", at=START)
    idle_now = START + timedelta(seconds=100)
    graph, _ = _graph_with_gestalt_and_trace(owner, "s-idle")
    trigger = BackgroundTrigger(graph, _config(), clock=FakeTimeProvider(idle_now))
    report = trigger.check(session_meta=meta, owner_id=owner, now=idle_now)
    assert report.skipped is False
    assert report.checked_sessions == 1
    assert report.idle_sessions == ("s-idle",)
    assert report.replayed_sessions == ("s-idle",)
    event = has_dream_replay(graph, owner_id=owner, session_id="s-idle")
    assert event is not None and event.metadata["service"] is True
    assert event.metadata["owner_id"] == str(owner)
    nodes_before = len(graph.nodes)
    events_before = len(storage_events(graph))
    second = trigger.check(session_meta=meta, owner_id=owner, now=idle_now)
    assert second.skipped is True
    assert second.replayed_sessions == ()
    assert "already_replayed" in second.reasons
    assert len(graph.nodes) == nodes_before
    assert len(storage_events(graph)) == events_before

    # Путь через реестр: idle-сессия находится registry.idle(now).
    owner_b = uuid.uuid4()
    graph_b, storage_b = _graph_with_gestalt_and_trace(owner_b, "s-reg")
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage_b, _config(), clock)
    old = START - timedelta(seconds=300)
    registry.register(
        SessionMeta(
            user_id=owner_b,
            session_id="s-reg",
            channel=Channel.CLI,
            timestamp=old,
            budget=SessionBudget(0, 0, 0.0, 0.0),
            last_activity_at=old,
            idle_threshold_seconds=60.0,
        )
    )
    clock.advance(10)
    report_reg = BackgroundTrigger(graph_b, _config(), clock=clock).check(
        registry=registry, owner_id=owner_b
    )
    assert report_reg.replayed_sessions == ("s-reg",)
    assert has_dream_replay(
        graph_b, owner_id=owner_b, session_id="s-reg"
    ) is not None


def storage_events(graph):
    return getattr(graph.storage, "events", [])


def test_dialogue_maybe_background_reflection_and_turn_does_not_trigger():
    owner = uuid.uuid4()
    clock = FakeTimeProvider(START)
    idle_now = START + timedelta(seconds=100)
    storage = MemoryStorage()
    meta = _meta(owner, "s-dlg", at=START)
    graph = KnowledgeGraph(
        storage, owner_id=owner, session_id="s-dlg", session_meta=meta
    )
    dialogue = Dialogue(
        graph,
        _config(),
        owner_id=owner,
        session_id="s-dlg",
        session_meta=meta,
        learning=False,
    )
    open_gestalt(
        dialogue.graph,
        owner_id=owner,
        dedup_key=gestalt_dedup_key(claim_hashes=("sha256:dlg",)),
        claim_hashes=("sha256:dlg",),
        session_id="s-dlg",
        turn_id=0,
        now=START,
        config=_config(),
    )
    trace = AnswerTrace(
        owner_id=owner,
        session_id="s-dlg",
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=0,
    )
    AnswerTraceWriter(dialogue.graph, _config(), clock=clock).write(trace)
    # Обычный ход не запускает фон/сон сам по себе.
    dialogue.turn("привет")
    assert has_dream_replay(
        dialogue.graph, owner_id=owner, session_id="s-dlg"
    ) is None
    report = dialogue.maybe_background_reflection(now=idle_now)
    assert report.replayed_sessions == ("s-dlg",)
    assert has_dream_replay(
        dialogue.graph, owner_id=owner, session_id="s-dlg"
    ) is not None


def test_not_timer_clock_advance_alone_changes_nothing():
    owner = uuid.uuid4()
    meta = _meta(owner, "s-idle", at=START)
    graph, storage = _graph_with_gestalt_and_trace(owner, "s-idle")
    clock = FakeTimeProvider(START)
    trigger = BackgroundTrigger(graph, _config(), clock=clock)
    nodes_before = len(graph.nodes)
    events_before = len(storage.events)
    clock.advance(3600)
    assert len(graph.nodes) == nodes_before
    assert len(storage.events) == events_before
    assert has_dream_replay(graph, owner_id=owner, session_id="s-idle") is None
    report = trigger.check(
        session_meta=meta, owner_id=owner, now=clock.now()
    )
    assert report.replayed_sessions == ("s-idle",)


def test_no_threads_or_sleep_and_noop_loop_unchanged():
    before = threading.active_count()
    owner = uuid.uuid4()
    meta = _meta(owner, "s-idle", at=START)
    graph, _ = _graph_with_gestalt_and_trace(owner, "s-idle")
    idle_now = START + timedelta(seconds=100)
    BackgroundTrigger(graph, _config()).check(
        session_meta=meta, owner_id=owner, now=idle_now
    )
    assert threading.active_count() == before
    for path in sorted((ROOT / "griga" / "reflection").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for token in (
            "import threading",
            "import sched",
            "import asyncio",
            "import signal",
            "sleep(",
            "Timer(",
        ):
            assert token not in source, f"{path.name}: {token}"
    clock = FakeTimeProvider(START)
    environment = ManualEnvironment(clock)
    loop = NoopBackgroundLoop(environment)
    assert loop.is_running is False
    assert loop.tick(now=clock.now()).ticks == 0
    with pytest.raises(NotImplementedError):
        loop.run_forever()
    assert environment.now() == clock.now()
