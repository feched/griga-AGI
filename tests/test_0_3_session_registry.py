"""Блок 0.3: тесты SessionRegistry (MemoryStorage + [pg])."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from griga.config import Config, SessionConfig
from griga.session.models import Channel, SessionMeta
from griga.session.registry import SessionRegistry
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage

START = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _config(**overrides) -> Config:
    session = SessionConfig(**overrides)
    return Config(sessions=session)


def _meta(session_id: str = "s1", **overrides) -> SessionMeta:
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


def test_register_idempotent_and_cache_get():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    meta = registry.register(_meta())
    assert meta.session_id == "s1"
    assert registry.get("s1") is meta
    again = registry.register(_meta())
    assert again.session_id == "s1"
    assert len(storage.sessions) == 1
    assert registry.get("missing") is None


def test_get_cache_and_refresh_from_storage():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    registry.register(_meta())
    # Другой экземпляр реестра видит сессию из storage (промах кэша).
    other = SessionRegistry(storage, _config(), clock)
    assert other.get("s1") is not None
    # Изменение в storage не видно из кэша без refresh.
    newer = datetime(2026, 1, 1, 12, 5, tzinfo=timezone.utc)
    storage.touch_session("s1", newer)
    assert registry.get("s1").last_activity_at == START
    refreshed = registry.get("s1", refresh=True)
    assert refreshed.last_activity_at == newer


def test_list_filters_owner_and_status():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    owner = uuid.uuid4()
    registry.register(_meta("a", user_id=owner))
    registry.register(_meta("b", user_id=owner))
    registry.register(_meta("c"))
    registry.close("b", at=datetime(2026, 1, 1, 12, 1, tzinfo=timezone.utc))
    assert {m.session_id for m in registry.list(owner_id=owner)} == {"a", "b"}
    assert {m.session_id for m in registry.list(owner_id=owner, status="open")} == {
        "a"
    }
    closed = registry.list(status="closed")
    assert [m.session_id for m in closed] == ["b"]
    assert len(registry.list(limit=2)) == 2


def test_touch_updates_activity_and_unknown_raises():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    registry.register(_meta())
    clock.advance(30)
    touched = registry.touch("s1")
    assert touched.last_activity_at == clock.now()
    assert registry.get("s1").last_activity_at == clock.now()
    with pytest.raises(KeyError):
        registry.touch("missing")


def test_close_idempotent_and_touch_after_close_fails():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    registry.register(_meta())
    close_at = datetime(2026, 1, 1, 12, 10, tzinfo=timezone.utc)
    first = registry.close("s1", at=close_at)
    second = registry.close("s1", at=datetime(2026, 1, 1, 12, 20, tzinfo=timezone.utc))
    assert storage.sessions["s1"]["closed_at"] == close_at
    assert storage.sessions["s1"]["status"] == "closed"
    assert first.session_id == second.session_id
    with pytest.raises(KeyError):
        registry.touch("s1")


def test_idle_uses_threshold_from_config_and_provider():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(
        storage, _config(idle_threshold_seconds=60.0), clock
    )
    registry.register(_meta("fresh"))
    registry.register(_meta("old"))
    clock.advance(120)
    registry.touch("fresh")
    idle = registry.idle()
    assert [m.session_id for m in idle] == ["old"]
    clock.advance(61)
    assert {m.session_id for m in registry.idle()} == {"old", "fresh"}


def test_new_session_and_no_activity_are_not_idle():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(
        storage, _config(idle_threshold_seconds=10.0), clock
    )
    registry.register(_meta("new"))
    assert registry.idle() == []
    manual = _meta("manual", last_activity_at=None)
    assert manual.is_idle_at(clock.now()) is False


def test_session_survives_registry_restart_memory():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    first = SessionRegistry(storage, _config(), clock)
    first.register(_meta("persist"))
    restarted = SessionRegistry(storage, _config(), clock)
    loaded = restarted.get("persist")
    assert loaded is not None
    assert loaded.session_id == "persist"
    assert loaded.channel is Channel.CLI


def test_is_idle_not_stored_and_no_idle_status():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    registry.register(_meta())
    row = storage.sessions["s1"]
    assert "is_idle" not in row
    assert row["status"] in {"open", "closed"}
    assert row["status"] != "idle"


def test_invalidate_cache():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _config(), clock)
    registry.register(_meta())
    registry.invalidate("s1")
    assert registry._cache == {}
    registry.get("s1")
    registry.invalidate()
    assert registry._cache == {}


# --- [pg] ---------------------------------------------------------------


def _pg_storage():
    from griga.env import load_dotenv
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    dsn = os.environ.get("GRIGA_TEST_DATABASE_URL") or os.environ.get(
        "GRIGA_DATABASE_URL"
    )
    if not dsn:
        pytest.skip("GRIGA_TEST_DATABASE_URL / GRIGA_DATABASE_URL is not set")
    try:
        storage = PostgresStorage(dsn)
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - tests must skip on no DB
        pytest.skip(f"PostgreSQL is not available: {exc}")
    return storage


def _cleanup_pg_session(storage, session_id: str, owner_id: uuid.UUID) -> None:
    with storage._cursor() as cur:
        cur.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
        cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner_id,))
        cur.execute("DELETE FROM users WHERE id = %s", (owner_id,))


@pytest.mark.pg
def test_pg_schema_idempotent_and_session_survives_restart():
    storage = _pg_storage()
    owner = uuid.uuid4()
    session_id = f"pg03-{uuid.uuid4().hex}"
    try:
        storage.init_schema()  # повторное применение DDL идемпотентно
        storage.save_user(owner, f"pg03_{uuid.uuid4().hex}")
        clock = FakeTimeProvider(START)
        registry = SessionRegistry(storage, _config(), clock)
        registry.register(_meta(session_id, user_id=owner))

        # Новое соединение и новый экземпляр реестра (перезапуск процесса).
        dsn = storage.dsn
        from griga.storage.postgres import PostgresStorage

        fresh = PostgresStorage(dsn)
        try:
            registry2 = SessionRegistry(fresh, _config(), clock)
            loaded = registry2.get(session_id)
            assert loaded is not None
            assert loaded.user_id == owner
            assert loaded.channel is Channel.CLI
            clock.advance(15)
            touched = registry2.touch(session_id)
            assert touched.last_activity_at == clock.now()
            closed = registry2.close(session_id)
            assert closed.session_id == session_id
            assert fresh.load_session(session_id) is not None
        finally:
            fresh.close()
    finally:
        _cleanup_pg_session(storage, session_id, owner)
        storage.close()
