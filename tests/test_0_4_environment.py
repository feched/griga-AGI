"""Блок 0.4: Environment / BackgroundLoop — заглушки без фонового цикла (P3)."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.environment import (
    BackgroundLoop,
    Environment,
    EnvironmentEvent,
    LoopReport,
    ManualEnvironment,
    NoopBackgroundLoop,
)
from griga.session.time_provider import FakeTimeProvider


UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parent.parent


def test_manual_environment_protocol_and_queue():
    clock = FakeTimeProvider(START)
    env = ManualEnvironment(clock)
    assert isinstance(env, Environment)
    assert env.clock is clock
    assert env.now() == clock.now()
    assert not env.is_stopping()

    first = EnvironmentEvent(kind="message", payload={"text": "a"})
    second = EnvironmentEvent(kind="timer", at=START)
    env.submit(first)
    env.submit(second)
    assert env.poll(limit=1) == [first]
    assert env.poll() == [second]
    assert env.poll() == []

    env.request_stop()
    assert env.is_stopping() is True


def test_noop_background_loop_does_nothing():
    clock = FakeTimeProvider(START)
    env = ManualEnvironment(clock)
    loop = NoopBackgroundLoop(env)
    assert isinstance(loop, BackgroundLoop)
    assert loop.environment is env
    assert loop.is_running is False

    event = EnvironmentEvent(kind="message")
    env.submit(event)
    report = loop.tick()
    assert report == LoopReport(
        ticks=0, processed_events=0, actions=(), stopped=False
    )
    assert loop.tick(now=clock.now()) == LoopReport()
    # tick не читает очередь среды и не пишет действий.
    assert env.poll() == [event]

    loop.request_stop()  # no-op
    assert env.is_stopping() is False
    with pytest.raises(NotImplementedError, match="Phase 1/3"):
        loop.run_forever(max_ticks=1)


def test_environment_hat_no_threads_timers_or_network():
    before = threading.active_count()
    clock = FakeTimeProvider(START)
    env = ManualEnvironment(clock)
    loop = NoopBackgroundLoop(env)
    loop.tick()
    assert threading.active_count() == before

    for path in sorted((ROOT / "griga" / "environment").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for forbidden in (
            "threading.Thread",
            "time.sleep",
            "import asyncio",
            "import socket",
            "griga.dialogue",
            "griga.graph",
            "griga.storage",
            "griga.learning",
            "griga.perception",
            "griga.thinking",
        ):
            assert forbidden not in source, f"{path.name}: {forbidden}"


def test_environment_is_wired_into_entry_points():
    cli_source = (ROOT / "griga" / "interfaces" / "cli.py").read_text(
        encoding="utf-8"
    )
    agent_source = (ROOT / "griga" / "interfaces" / "agent.py").read_text(
        encoding="utf-8"
    )
    for source in (cli_source, agent_source):
        assert "ManualEnvironment" in source
        assert "NoopBackgroundLoop" in source
    assert "фон: выкл (Phase 1/3)" in cli_source
    assert "фон: выкл (Phase 1/3)" in agent_source
