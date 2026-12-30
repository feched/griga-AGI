"""Блок 0.3: тесты контракта SessionMeta/SessionBudget/Channel."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import datetime, timezone

import pytest

from griga.session.models import (
    CHANNEL_VALUES,
    Channel,
    SessionBudget,
    SessionMeta,
    legacy_session_meta,
)

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _meta(**overrides) -> SessionMeta:
    data = dict(
        user_id=None,
        session_id="s1",
        channel=Channel.CLI,
        timestamp=NOW,
    )
    data.update(overrides)
    return SessionMeta(**data)


def test_channel_values_and_unknown_rejected():
    assert [item.value for item in Channel] == list(CHANNEL_VALUES)
    assert Channel("cli") is Channel.CLI
    assert isinstance(Channel.CLI, str)
    with pytest.raises(ValueError, match="unknown channel"):
        Channel("other")
    with pytest.raises(ValueError, match="unknown channel"):
        _meta(channel="other")


def test_budget_fields_free_computed_and_validation():
    budget = SessionBudget(
        slots_limit=4, slots_used=1, disk_limit_mb=512.0, disk_used_mb=12.5
    )
    assert budget.slots_free == 3
    assert budget.disk_free_mb == pytest.approx(499.5)
    assert not hasattr(SessionBudget, "slots_free") or isinstance(
        getattr(SessionBudget, "slots_free"), property
    )
    with pytest.raises(ValueError):
        SessionBudget(slots_limit=-1)
    with pytest.raises(ValueError):
        SessionBudget(slots_limit=1, slots_used=2)
    with pytest.raises(ValueError):
        SessionBudget(slots_limit=1, disk_limit_mb=-1.0)
    with pytest.raises(ValueError):
        SessionBudget(slots_limit=1, disk_limit_mb=1.0, disk_used_mb=2.0)
    updated = budget.with_usage(slots_used=2, disk_used_mb=20.0)
    assert updated.slots_free == 2 and updated.disk_free_mb == pytest.approx(492.0)
    assert SessionBudget.from_dict(budget.to_dict()) == budget
    with pytest.raises(dataclasses.FrozenInstanceError):
        budget.slots_used = 2  # type: ignore[misc]


def test_meta_defaults_and_computed_is_idle_not_field():
    meta = _meta()
    assert meta.language == "ru"
    assert meta.budget == SessionBudget(0, 0, 0.0, 0.0)
    assert meta.last_activity_at is None
    assert meta.idle_threshold_seconds == 1800.0
    field_names = {field.name for field in dataclasses.fields(SessionMeta)}
    assert "is_idle" not in field_names
    assert "is_idle_at" not in field_names
    assert "slots_free" not in {f.name for f in dataclasses.fields(SessionBudget)}
    assert meta.is_idle is False


def test_meta_is_idle_at_threshold():
    meta = _meta(
        timestamp=NOW,
        last_activity_at=datetime(2026, 1, 1, 11, 0, tzinfo=timezone.utc),
    )
    assert meta.is_idle is True  # 12:00 - 11:00 > 1800 c
    later = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert meta.is_idle_at(later) is True
    close = datetime(2026, 1, 1, 11, 30, tzinfo=timezone.utc)
    assert meta.is_idle_at(close) is False
    no_activity = _meta(last_activity_at=None)
    assert no_activity.is_idle_at(later) is False


def test_meta_validation():
    with pytest.raises(ValueError):
        _meta(session_id="")
    with pytest.raises(ValueError):
        _meta(timestamp=datetime(2026, 1, 1, 12, 0))
    with pytest.raises(ValueError):
        _meta(
            last_activity_at=datetime(2026, 1, 1, 11, 0)
        )
    with pytest.raises(ValueError):
        _meta(idle_threshold_seconds=0.0)
    with pytest.raises(ValueError):
        _meta(user_id="not-a-uuid")


def test_meta_updates_are_frozen_copies():
    meta = _meta(user_id=uuid.uuid4())
    budget = SessionBudget(4, 0, 512.0, 0.0)
    updated = meta.with_budget(budget)
    assert updated.budget == budget and meta.budget != budget
    later = datetime(2026, 1, 1, 13, 0, tzinfo=timezone.utc)
    assert meta.with_timestamp(later).timestamp == later
    touched = meta.touched(later)
    assert touched.timestamp == later
    assert touched.last_activity_at == later
    with pytest.raises(dataclasses.FrozenInstanceError):
        meta.language = "en"  # type: ignore[misc]


def test_legacy_session_meta_time_from_clock():
    clock = type(
        "Clock",
        (),
        {"now": staticmethod(lambda: NOW)},
    )()
    meta = legacy_session_meta(
        owner_id=None, session_id="legacy", clock=clock
    )
    assert meta.channel is Channel.TEST
    assert meta.timestamp == NOW
    assert meta.last_activity_at is None
    assert meta.budget == SessionBudget(0, 0, 0.0, 0.0)
    assert meta.is_idle is False
