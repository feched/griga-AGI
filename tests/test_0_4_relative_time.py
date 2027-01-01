"""Блок 0.4: relative time через TimeProvider (P1)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.perception.parser import PerceptionParser
from griga.session.relative_time import (
    RelativeTimeResolver,
    RelativeTimeResult,
    describe_relative,
    format_moment,
    resolve_relative,
)
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage


UTC = timezone.utc
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)  # четверг


def test_relative_days():
    expected = {
        "сегодня": ("2026-12-24", 0),
        "вчера": ("2026-12-23", -86400),
        "позавчера": ("2026-12-22", -2 * 86400),
        "завтра": ("2026-12-25", 86400),
        "послезавтра": ("2026-12-26", 2 * 86400),
    }
    for word, (iso, delta) in expected.items():
        result = resolve_relative(f"Это было {word}, точно", NOW)
        assert isinstance(result, RelativeTimeResult)
        assert result.kind == "date"
        assert result.iso == iso
        assert result.label == word
        assert result.delta_seconds == delta


def test_relative_day_normalizes_case_and_yo():
    result = resolve_relative("СЕГОДНЯ хороший день", NOW)
    assert result.kind == "date"
    assert result.label == "сегодня"


def test_durations():
    base = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    cases = [
        ("через час", "2026-12-30T13:00:00+00:00", 3600),
        ("через 2 часа", "2026-12-30T14:00:00+00:00", 7200),
        ("через 30 минут", "2026-12-30T12:30:00+00:00", 1800),
        ("через полчаса", "2026-12-30T12:30:00+00:00", 1800),
        ("через 3 дня", "2027-01-02T12:00:00+00:00", 3 * 86400),
        ("через неделю", "2027-01-06T12:00:00+00:00", 7 * 86400),
    ]
    for text, iso, delta in cases:
        result = resolve_relative(text, base)
        assert result.kind == "datetime", text
        assert result.iso == iso, text
        assert result.delta_seconds == delta, text


def test_weekdays():
    weekend = resolve_relative("в субботу", NOW)
    assert weekend.kind == "date"
    assert weekend.iso == "2026-12-26"
    assert weekend.label == "в субботу"

    past = resolve_relative("в прошлую субботу", NOW)
    assert past.iso == "2026-12-19"
    assert past.label == "в прошлую субботу"

    following = resolve_relative("в следующую субботу", NOW)
    assert following.iso == "2026-12-26"
    assert following.label == "в следующую субботу"


def test_weekday_including_today_and_next_week():
    saturday = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    assert resolve_relative("в субботу", saturday).iso == "2026-12-26"
    assert (
        resolve_relative("в следующую субботу", saturday).iso
        == "2027-01-02"
    )
    assert (
        resolve_relative("в прошлую субботу", saturday).iso
        == "2026-12-19"
    )


def test_iso_date_priority_and_none():
    result = resolve_relative("2026-12-01, а не вчера", NOW)
    assert result.kind == "date"
    assert result.iso == "2026-12-01"
    assert result.label is None

    invalid = resolve_relative("2026-13-40", NOW)
    assert invalid.kind == "none"
    assert invalid.iso is None

    none = resolve_relative("просто привет", NOW)
    assert none.kind == "none"
    assert none.label is None


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        resolve_relative("вчера", datetime(2026, 12, 24, 12, 0))
    with pytest.raises(ValueError):
        describe_relative(
            datetime(2026, 12, 24, 12, 0, tzinfo=UTC),
            datetime(2026, 12, 24, 12, 0),
        )
    with pytest.raises(ValueError):
        format_moment(
            datetime(2026, 12, 24, 12, 0),
            datetime(2026, 12, 24, 12, 0, tzinfo=UTC),
        )


def test_describe_relative_durations_and_days():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    assert describe_relative(now + timedelta(seconds=10), now) == "сейчас"
    assert describe_relative(now + timedelta(seconds=60), now) == "через минуту"
    assert describe_relative(now + timedelta(minutes=2), now) == "через 2 минуты"
    assert describe_relative(now - timedelta(minutes=2), now) == "2 минуты назад"
    assert describe_relative(now + timedelta(hours=1), now) == "через час"
    assert describe_relative(now + timedelta(hours=2), now) == "через 2 часа"
    assert describe_relative(now - timedelta(hours=2), now) == "2 часа назад"
    yesterday = datetime(2026, 12, 29, 21, 0, tzinfo=UTC)
    assert describe_relative(yesterday, now) == "вчера"
    tomorrow = datetime(2026, 12, 31, 10, 0, tzinfo=UTC)
    assert describe_relative(tomorrow, now) == "завтра"
    assert (
        describe_relative(datetime(2026, 12, 28, 10, 0, tzinfo=UTC), now)
        == "позавчера"
    )
    assert (
        describe_relative(datetime(2027, 1, 1, 10, 0, tzinfo=UTC), now)
        == "послезавтра"
    )
    # 2026-12-30 — среда; +3 дня = суббота.
    assert (
        describe_relative(datetime(2027, 1, 2, 10, 0, tzinfo=UTC), now)
        == "в субботу"
    )
    # -3 дня = воскресенье (27.12.2026).
    assert (
        describe_relative(datetime(2026, 12, 27, 10, 0, tzinfo=UTC), now)
        == "в прошлое воскресенье"
    )


def test_format_moment_concert_and_other_year():
    now = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)  # воскресенье
    moment = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
    assert format_moment(moment, now) == "26 декабря, суббота, 21:00"
    assert describe_relative(moment, now) == "вчера"

    other_year = datetime(2025, 12, 26, 21, 0, tzinfo=UTC)
    formatted = format_moment(other_year, now)
    assert "2025" in formatted
    assert formatted.endswith("21:00")

    leading = datetime(2026, 1, 5, 9, 5, tzinfo=UTC)
    assert format_moment(leading, now) == "5 января, понедельник, 09:05"


def test_concert_contract_scenario():
    now = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    moment = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
    assert format_moment(moment, now) == "26 декабря, суббота, 21:00"
    assert describe_relative(moment, now) == "вчера"
    assert resolve_relative("вчера", now).iso == "2026-12-26"
    base = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    assert (
        resolve_relative("через час", base).iso
        == "2026-12-30T13:00:00+00:00"
    )
    assert resolve_relative("в субботу", base).iso == "2027-01-02"


def test_resolver_uses_fake_clock():
    fake = FakeTimeProvider(datetime(2026, 12, 27, 10, 0, tzinfo=UTC))
    resolver = RelativeTimeResolver(fake)
    assert resolver.now() == fake.now()
    assert resolver.resolve("вчера").iso == "2026-12-26"
    moment = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
    assert resolver.describe(moment) == "вчера"
    assert resolver.format_moment(moment) == "26 декабря, суббота, 21:00"
    fake.advance(3600)
    assert resolver.describe(fake.now()) == "сейчас"


def test_parser_integration_concert_scenario():
    cfg = Config(perception=PerceptionConfig(use_syntax=False))
    fake = FakeTimeProvider(datetime(2026, 12, 27, 10, 0, tzinfo=UTC))
    parser = PerceptionParser(cfg, clock=fake.now)
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = Dialogue(graph, cfg, parser=parser, learning=False)
    dialogue.turn("я вчера ходил на концерт в 21:00")

    events = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and node.metadata.get("date") == "2026-12-26"
    ]
    assert events
    event = events[0]
    assert event.metadata.get("time") == "21:00"
    assert event.metadata.get("date_label") == "вчера"
    assert "2026-12-26" in event.name


def test_relative_time_module_has_no_direct_clocks():
    from pathlib import Path

    source = (
        Path(__file__).resolve().parent.parent
        / "griga"
        / "session"
        / "relative_time.py"
    ).read_text(encoding="utf-8")
    for pattern in (
        "datetime.now(",
        "datetime.utcnow(",
        "time.time(",
        "date.today(",
    ):
        assert pattern not in source
