"""Блок 0.9 (P5, DEBT-101): reconcile подвисших слотов."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest

from griga.config import Config, SessionConfig
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.resources import ResourceManager
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from scripts import reconcile_slots

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _seed():
    storage = MemoryStorage()
    a, b = uuid.uuid4(), uuid.uuid4()
    storage.save_user(a, "a")
    storage.save_user(b, "b")
    for owner, sid, slots, disk in ((a, "sa", 1, 10.0), (b, "sb", 2, 20.0)):
        storage.save_session(
            SessionMeta(
                user_id=owner,
                session_id=sid,
                channel=Channel.CLI,
                timestamp=NOW,
                budget=SessionBudget(
                    slots_limit=4,
                    slots_used=slots,
                    disk_limit_mb=100.0,
                    disk_used_mb=disk,
                ),
            )
        )
    storage.save_quota(
        a, slots_limit=4, slots_used=3, disk_limit_mb=100.0, disk_used_mb=50.0
    )
    storage.save_quota(
        b, slots_limit=4, slots_used=2, disk_limit_mb=100.0, disk_used_mb=20.0
    )
    storage.sync_pool("global", 16, 4096.0)
    storage.reserve_pool("global", 5, 50.0)
    manager = ResourceManager(
        storage,
        Config(sessions=SessionConfig(default_slots_limit=4)),
        FakeTimeProvider(NOW),
    )
    return storage, manager, a, b


def test_reconcile_dry_run_does_not_change_state():
    storage, manager, a, b = _seed()
    report = manager.reconcile(dry_run=True)
    assert report.dry_run is True
    assert report.slots_released == 2
    assert report.disk_released_mb == pytest.approx(40.0)
    assert report.pool_slots_released == 2
    assert report.pool_disk_released_mb == pytest.approx(20.0)
    assert storage.load_quota(a)["slots_used"] == 3
    assert storage.load_pool("global")["slots_used"] == 5
    assert storage.load_quota(b)["slots_used"] == 2


def test_reconcile_apply_releases_hung_slots_and_is_idempotent():
    storage, manager, a, b = _seed()
    report = manager.reconcile(dry_run=False)
    assert report.dry_run is False
    assert report.changes > 0
    quota_a = storage.load_quota(a)
    assert quota_a["slots_used"] == 1
    assert quota_a["disk_used_mb"] == pytest.approx(10.0)
    quota_b = storage.load_quota(b)
    assert quota_b["slots_used"] == 2
    assert quota_b["disk_used_mb"] == pytest.approx(20.0)
    pool = storage.load_pool("global")
    assert pool["slots_used"] == 3  # 1 + 2 (чужая квота не сломана)
    assert pool["disk_used_mb"] == pytest.approx(30.0)
    again = manager.reconcile(dry_run=False)
    assert again.slots_released == 0
    assert again.pool_slots_released == 0
    assert again.changes == 0


def test_reconcile_no_negative_and_no_open_sessions():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    storage.save_user(owner, "solo")
    storage.save_quota(
        owner, slots_limit=4, slots_used=0, disk_limit_mb=10.0, disk_used_mb=0.0
    )
    storage.sync_pool("global", 16, 4096.0)
    storage.save_quota(
        owner, slots_limit=4, slots_used=2, disk_limit_mb=10.0, disk_used_mb=5.0
    )
    manager = ResourceManager(
        storage, Config(), FakeTimeProvider(NOW)
    )
    report = manager.reconcile(dry_run=False)
    assert report.slots_released == 2
    quota = storage.load_quota(owner)
    assert quota["slots_used"] == 0 and quota["disk_used_mb"] == pytest.approx(0.0)
    assert quota["slots_used"] >= 0


def test_reconcile_script_dry_run_and_apply(capsys):
    storage, manager, a, b = _seed()
    args = reconcile_slots.build_parser().parse_args(
        ["--storage", "memory", "--json"]
    )
    rc = reconcile_slots.run(args, storage=storage)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "dry-run"
    assert payload["slots_released"] == 2
    assert storage.load_quota(a)["slots_used"] == 3

    # D-09-04: --dry-run имеет приоритет над --apply.
    args_both = reconcile_slots.build_parser().parse_args(
        ["--storage", "memory", "--apply", "--dry-run", "--json"]
    )
    rc = reconcile_slots.run(args_both, storage=storage)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "dry-run"
    assert payload["slots_released"] == 2
    assert storage.load_quota(a)["slots_used"] == 3

    args_apply = reconcile_slots.build_parser().parse_args(
        ["--storage", "memory", "--apply", "--json"]
    )
    rc = reconcile_slots.run(args_apply, storage=storage)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "apply"
    assert storage.load_quota(a)["slots_used"] == 1
