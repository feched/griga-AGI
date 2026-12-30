"""Блок 0.3: тесты ResourceManager, user_quotas и resource_pool."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from griga.config import Config, SessionConfig
from griga.session.models import Channel, SessionBudget
from griga.session.resources import QuotaExceededError, ResourceManager
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage

START = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _manager(storage, **overrides):
    session = SessionConfig(**overrides)
    return ResourceManager(
        storage, Config(sessions=session), FakeTimeProvider(START)
    )


def _user(storage, metadata=None) -> uuid.UUID:
    owner = uuid.uuid4()
    storage.save_user(owner, f"u_{owner.hex[:8]}", metadata)
    return owner


def test_acquire_and_release_counters():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(storage)
    budget = manager.acquire(owner, Channel.CLI, slots=1, disk_mb=0.0)
    assert isinstance(budget, SessionBudget)
    assert budget.slots_limit == 4
    assert budget.slots_used == 1
    assert budget.slots_free == 3
    assert budget.disk_limit_mb == 512.0
    assert manager.pool().slots_used == 1
    released = manager.release(owner, slots=1, disk_mb=0.0)
    assert released.slots_used == 0
    assert released.slots_free == 4
    assert manager.pool().slots_used == 0


def test_limit_and_used_are_separate():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(storage, default_slots_limit=5, default_disk_limit_mb=100.0)
    manager.acquire(owner, Channel.CLI, slots=2, disk_mb=10.5)
    available = manager.available(owner)
    assert available.slots_limit == 5 and available.slots_used == 2
    assert available.disk_limit_mb == 100.0
    assert available.disk_used_mb == pytest.approx(10.5)
    assert available.slots_free == 3
    assert available.disk_free_mb == pytest.approx(89.5)


def test_user_slots_refusal_does_not_change_counters():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(storage, default_slots_limit=1, global_slots_limit=4)
    manager.acquire(owner, Channel.CLI, slots=1)
    with pytest.raises(QuotaExceededError) as exc_info:
        manager.acquire(owner, Channel.CLI, slots=1)
    assert exc_info.value.resource == "user:slots"
    quota = manager.available(owner)
    assert quota.slots_used == 1
    assert manager.pool().slots_used == 1


def test_user_disk_refusal():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(
        storage,
        default_slots_limit=4,
        default_disk_limit_mb=10.0,
        global_disk_limit_mb=50.0,
    )
    manager.acquire(owner, Channel.CLI, slots=1, disk_mb=8.0)
    with pytest.raises(QuotaExceededError) as exc_info:
        manager.acquire(owner, Channel.CLI, slots=1, disk_mb=5.0)
    assert exc_info.value.resource == "user:disk"
    assert manager.available(owner).slots_used == 1


def test_global_pool_refusal_compensates_user_quota():
    storage = MemoryStorage()
    first = _user(storage)
    second = _user(storage)
    manager = _manager(
        storage,
        default_slots_limit=4,
        global_slots_limit=1,
        default_disk_limit_mb=100.0,
        global_disk_limit_mb=100.0,
    )
    manager.acquire(first, Channel.CLI, slots=1)
    with pytest.raises(QuotaExceededError) as exc_info:
        manager.acquire(second, Channel.CLI, slots=1)
    assert exc_info.value.resource == "global:slots"
    # Компенсация: персональная квота второго не списана.
    assert manager.available(second).slots_used == 0
    assert manager.pool().slots_used == 1


def test_children_global_disk_refusal_compensates():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(
        storage,
        default_slots_limit=4,
        default_disk_limit_mb=100.0,
        global_slots_limit=4,
        global_disk_limit_mb=5.0,
    )
    manager.acquire(owner, Channel.CLI, slots=1, disk_mb=4.0)
    with pytest.raises(QuotaExceededError) as exc_info:
        manager.acquire(owner, Channel.CLI, slots=1, disk_mb=2.0)
    assert exc_info.value.resource == "global:disk"
    quota = manager.available(owner)
    assert quota.slots_used == 1
    assert quota.disk_used_mb == pytest.approx(4.0)


def test_backfill_from_user_metadata_and_defaults():
    storage = MemoryStorage()
    custom = _user(storage, {"slots_limit": 7, "disk_limit_mb": 123.5})
    plain = _user(storage)
    manager = _manager(storage)
    manager.ensure_quota(custom)
    manager.ensure_quota(plain)
    quota_custom = storage.load_quota(custom)
    assert quota_custom["slots_limit"] == 7
    assert quota_custom["disk_limit_mb"] == pytest.approx(123.5)
    quota_plain = storage.load_quota(plain)
    assert quota_plain["slots_limit"] == 4
    assert quota_plain["disk_limit_mb"] == pytest.approx(512.0)


def test_ensure_quota_unknown_user_raises():
    storage = MemoryStorage()
    manager = _manager(storage)
    with pytest.raises(KeyError):
        manager.ensure_quota(uuid.uuid4())


def test_release_clamps_at_zero():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(storage)
    manager.acquire(owner, Channel.CLI, slots=1)
    manager.release(owner, slots=1)
    again = manager.release(owner, slots=1)
    assert again.slots_used == 0
    assert manager.pool().slots_used == 0


def test_budget_snapshot_is_not_release_amount():
    storage = MemoryStorage()
    owner = _user(storage)
    manager = _manager(storage)
    manager.acquire(owner, Channel.CLI, slots=1)
    budget = manager.available(owner)
    released = manager.release(owner, slots=1, budget=budget)
    assert released.slots_used == 0


def test_pool_limits_synced_from_config_without_reset_usage():
    storage = MemoryStorage()
    manager = _manager(storage, global_slots_limit=8)
    manager.ensure_pool()
    assert manager.pool().slots_limit == 8
    assert manager.pool().slots_used == 0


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


@pytest.mark.pg
def test_pg_atomic_reserve_to_limit_and_release():
    storage = _pg_storage()
    owner = uuid.uuid4()
    manager = _manager(
        storage,
        default_slots_limit=2,
        default_disk_limit_mb=100.0,
        global_slots_limit=16,
        global_disk_limit_mb=4096.0,
    )
    try:
        storage.save_user(owner, f"pg03_{uuid.uuid4().hex}")
        manager.acquire(owner, Channel.CLI, slots=1)
        manager.acquire(owner, Channel.CLI, slots=1)
        with pytest.raises(QuotaExceededError) as exc_info:
            manager.acquire(owner, Channel.CLI, slots=1)
        assert exc_info.value.resource == "user:slots"
        quota = manager.available(owner)
        assert quota.slots_used == 2
        released = manager.release(owner, slots=2)
        assert released.slots_used == 0
    finally:
        with storage._cursor() as cur:
            cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner,))
            cur.execute("DELETE FROM users WHERE id = %s", (owner,))
        storage.close()
