"""Блок 0.3: тесты TimeProvider (System/Fake/Protocol)."""

from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from griga.session.models import Channel, SessionMeta, legacy_session_meta
from griga.session.time_provider import (
    FakeTimeProvider,
    SystemTimeProvider,
    TimeProvider,
)


def test_system_time_provider_aware_utc():
    moment = SystemTimeProvider().now()
    assert moment.tzinfo is not None
    assert moment.utcoffset().total_seconds() == 0
    assert isinstance(SystemTimeProvider(), TimeProvider)


def test_fake_time_provider_start_advance_set():
    start = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
    fake = FakeTimeProvider(start)
    assert fake.now() == start
    assert fake.advance(90) == datetime(
        2026, 5, 1, 10, 1, 30, tzinfo=timezone.utc
    )
    with pytest.raises(ValueError):
        fake.advance(-1)
    target = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
    fake.set(target)
    assert fake.now() == target
    with pytest.raises(ValueError):
        FakeTimeProvider(datetime(2026, 1, 1, 0, 0))
    with pytest.raises(ValueError):
        fake.set(datetime(2026, 1, 1, 0, 0))
    assert isinstance(fake, TimeProvider)


def test_session_timestamp_comes_from_provider_not_time_time(monkeypatch):
    fake = FakeTimeProvider(
        datetime(2026, 2, 2, 9, 0, tzinfo=timezone.utc)
    )

    def fail(*args, **kwargs):
        raise AssertionError("time.time must not be called")

    monkeypatch.setattr(time, "time", fail)
    meta = SessionMeta(
        user_id=None,
        session_id="s1",
        channel=Channel.TEST,
        timestamp=fake.now(),
    )
    assert meta.timestamp == fake.now()
    legacy = legacy_session_meta(
        owner_id=None, session_id="s2", clock=fake
    )
    assert legacy.timestamp == fake.now()
