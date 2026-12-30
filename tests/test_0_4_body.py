"""Блок 0.4: Body / BodyStub — фасад над ResourceManager (P3)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.body import Body, BodyStub
from griga.config import Config, SessionConfig
from griga.environment import ManualEnvironment
from griga.session.models import Channel
from griga.session.resources import QuotaExceededError, ResourceManager
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage


UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parent.parent


def _manager(storage, clock):
    return ResourceManager(storage, Config(sessions=SessionConfig()), clock)


def test_body_stub_protocol_and_delegation():
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    storage_a = MemoryStorage()
    storage_b = MemoryStorage()
    storage_a.save_user(owner, "u")
    storage_b.save_user(owner, "u")
    resources = _manager(storage_a, clock)
    other = _manager(storage_b, clock)
    env = ManualEnvironment(clock)
    body = BodyStub(resources, env)

    assert isinstance(body, Body)
    assert body.resources is resources
    assert body.environment is env
    assert body.supports_threads is False
    assert body.supports_disk is False

    budget = body.acquire(owner, Channel.CLI, slots=1)
    expected = other.acquire(owner, Channel.CLI, slots=1)
    assert budget == expected
    assert body.available(owner) == other.available(owner)
    assert body.pool() == other.pool()

    released = body.release(owner, slots=1, disk_mb=0.0)
    expected_released = other.release(owner, slots=1, disk_mb=0.0)
    assert released == expected_released
    assert released.slots_used == 0


def test_body_stub_threads_and_disk_not_implemented():
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    storage = MemoryStorage()
    storage.save_user(owner, "u")
    body = BodyStub(_manager(storage, clock))
    with pytest.raises(NotImplementedError, match="Phase 4"):
        body.spawn_thread(owner, name="t")
    with pytest.raises(NotImplementedError, match="Phase 4"):
        body.allocate_disk(owner, mb=10.0)


def test_body_stub_propagates_quota_exceeded():
    clock = FakeTimeProvider(START)
    owner = uuid.uuid4()
    storage = MemoryStorage()
    storage.save_user(owner, "u")
    cfg = Config(sessions=SessionConfig(default_slots_limit=1))
    body = BodyStub(ResourceManager(storage, cfg, clock))
    body.acquire(owner, Channel.CLI, slots=1)
    with pytest.raises(QuotaExceededError):
        body.acquire(owner, Channel.CLI, slots=1)


def test_body_stub_has_no_storage_or_ddl():
    source = (ROOT / "griga" / "body" / "body.py").read_text(encoding="utf-8")
    for forbidden in ("storage", "execute", "CREATE TABLE"):
        assert forbidden not in source


def test_body_stub_wired_into_entry_points():
    cli_source = (ROOT / "griga" / "interfaces" / "cli.py").read_text(
        encoding="utf-8"
    )
    agent_source = (ROOT / "griga" / "interfaces" / "agent.py").read_text(
        encoding="utf-8"
    )
    for source in (cli_source, agent_source):
        assert "BodyStub" in source
        assert "body.acquire" in source
        assert "body.release" in source
