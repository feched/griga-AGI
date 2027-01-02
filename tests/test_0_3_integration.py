"""Блок 0.3: интеграционные тесты прокидывания SessionMeta."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.config import Config, SessionConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception.deep_parser import DeepParser
from griga.perception.parser import PerceptionParser
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.registry import SessionRegistry
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader

ROOT = Path(__file__).resolve().parent.parent
START = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _meta(session_id: str, **overrides) -> SessionMeta:
    data = dict(
        user_id=None,
        session_id=session_id,
        channel=Channel.CLI,
        timestamp=START,
        last_activity_at=START,
        idle_threshold_seconds=1800.0,
    )
    data.update(overrides)
    return SessionMeta(**data)


def _dialogue_with_session(storage=None, session_id="s1", channel=Channel.CLI):
    storage = storage or MemoryStorage()
    clock = FakeTimeProvider(START)
    cfg = Config(sessions=SessionConfig(idle_threshold_seconds=60.0))
    registry = SessionRegistry(storage, cfg, clock)
    meta = registry.register(
        _meta(session_id, channel=channel, idle_threshold_seconds=60.0)
    )
    graph = KnowledgeGraph(storage, session_meta=meta, system_context=True)
    dialogue = Dialogue(
        graph,
        cfg,
        session_meta=meta,
        registry=registry,
    )
    return dialogue, registry, clock, storage


def test_dialogue_without_meta_works_legacl():
    storage = MemoryStorage()
    cfg = Config()
    graph = KnowledgeGraph(storage, system_context=True)
    dialogue = Dialogue(graph, cfg, session_id="legacy-1")
    assert dialogue.session_meta is not None
    assert dialogue.session_meta.channel is Channel.TEST
    assert dialogue.session_meta.session_id == "legacy-1"
    assert dialogue.session_meta.budget == SessionBudget(0, 0, 0.0, 0.0)
    assert dialogue.session_meta.last_activity_at is None
    assert dialogue.session_meta.user_id is None


def test_dialogue_touch_updates_last_activity_at():
    dialogue, registry, clock, storage = _dialogue_with_session()
    clock.advance(30)
    dialogue.turn("я люблю яблоки")
    assert dialogue.session_meta.last_activity_at == clock.now()
    assert registry.get("s1").last_activity_at == clock.now()
    assert dialogue.session_meta.is_idle_at(clock.now()) is False


def test_dialogue_close_session_closes_registry():
    dialogue, registry, clock, storage = _dialogue_with_session()
    dialogue.turn("я люблю яблоки")
    dialogue.close_session()
    assert storage.sessions["s1"]["status"] == "closed"
    assert storage.sessions["s1"]["closed_at"] is not None


def test_dialogue_does_not_touch_quotas():
    dialogue, registry, clock, storage = _dialogue_with_session()
    called = {"reserve": 0, "release": 0}

    def fail_reserve(*args, **kwargs):
        called["reserve"] += 1
        raise AssertionError("Dialogue must not acquire")

    def fail_release(*args, **kwargs):
        called["release"] += 1
        raise AssertionError("Dialogue must not release")

    storage.reserve_quota = fail_reserve
    storage.reserve_pool = fail_reserve
    storage.release_quota = fail_release
    storage.release_pool = fail_release
    dialogue.turn("я люблю яблоки")
    dialogue.close_session()
    assert called == {"reserve": 0, "release": 0}


def test_two_dialogues_do_not_overwrite_each_other():
    storage = MemoryStorage()
    first, registry, clock, _ = _dialogue_with_session(storage, "one")
    second_meta = registry.register(
        _meta("two", channel=Channel.AGENT, idle_threshold_seconds=60.0)
    )
    second = Dialogue(
        KnowledgeGraph(storage, session_meta=second_meta, system_context=True),
        Config(sessions=SessionConfig(idle_threshold_seconds=60.0)),
        session_meta=second_meta,
        registry=registry,
    )
    clock.advance(5)
    first.turn("я люблю яблоки")
    assert second.session_meta.session_id == "two"
    assert second.session_meta.channel is Channel.AGENT
    assert second.session_meta.last_activity_at == START
    assert registry.get("one").last_activity_at == clock.now()


def test_session_id_and_owner_id_mismatch_raise():
    storage = MemoryStorage()
    cfg = Config()
    meta = _meta("meta-id", user_id=uuid.uuid4())
    with pytest.raises(ValueError, match="session_id mismatch"):
        Dialogue(
            KnowledgeGraph(storage, system_context=True),
            cfg,
            session_id="other-id",
            session_meta=meta,
        )
    with pytest.raises(ValueError, match="owner_id mismatch"):
        Dialogue(
            KnowledgeGraph(storage, system_context=True),
            cfg,
            owner_id=uuid.uuid4(),
            session_meta=meta,
        )
    # session_meta задаёт владельца, если owner_id не передан.
    dialogue = Dialogue(KnowledgeGraph(storage, system_context=True), cfg, session_meta=meta)
    assert dialogue.owner_id == meta.user_id
    assert dialogue.session_id == "meta-id"


def test_graph_spreader_parser_accept_session_meta():
    storage = MemoryStorage()
    meta = _meta("s1")
    graph = KnowledgeGraph(storage, session_meta=meta, system_context=True)
    assert graph.session_meta is meta
    spreader = Spreader(graph, session_meta=meta)
    assert spreader.session_meta is meta
    parser = PerceptionParser(session_meta=meta)
    assert parser.session_meta is meta
    deep = DeepParser(session_meta=meta)
    assert deep.session_meta is meta
    # Без меты конструкторы работают как раньше.
    assert KnowledgeGraph(storage, system_context=True).session_meta is None
    assert Spreader(graph).session_meta is None
    assert PerceptionParser().session_meta is None


def test_entry_points_declare_channels_in_source():
    cli_source = (ROOT / "griga" / "interfaces" / "cli.py").read_text(
        encoding="utf-8"
    )
    agent_source = (ROOT / "griga" / "interfaces" / "agent.py").read_text(
        encoding="utf-8"
    )
    assert "Channel.CLI" in cli_source
    assert "Channel.AGENT" in agent_source
    assert "SystemTimeProvider" in cli_source
    assert "SystemTimeProvider" in agent_source
    # Блок 0.4: точки входа освобождают слот через BodyStub (фасад
    # ResourceManager); смысл проверки — освобождение слота при выходе.
    assert "body.release" in cli_source
    assert "body.release" in agent_source


def test_config_has_sessions_section_without_breaking_loader():
    cfg = load_config()
    assert cfg.sessions.default_slots_limit >= 1


def test_episode_started_at_uses_session_meta_timestamp():
    dialogue, registry, clock, storage = _dialogue_with_session()
    assert dialogue.episode_journal.episode.started_at == START
