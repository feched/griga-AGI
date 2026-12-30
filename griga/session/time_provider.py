"""Провайдер времени (блок 0.3).

Все метки сессии/реестра/квот берутся через ``TimeProvider``; прямой
``datetime.now()`` в контракте запрещён (см. ``tests/test_0_3_no_direct.py``).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Protocol, runtime_checkable


@runtime_checkable
class TimeProvider(Protocol):
    """Источник текущего момента (всегда aware UTC)."""

    def now(self) -> datetime:
        ...


class SystemTimeProvider:
    """Системные часы (CLI/agent/продакшн)."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FakeTimeProvider:
    """Управляемые часы для тестов и воспроизводимых проверок."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        if self._now.tzinfo is None or self._now.utcoffset() is None:
            raise ValueError("start must be timezone-aware")

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        if seconds < 0:
            raise ValueError("seconds must be >= 0")
        self._now = self._now + timedelta(seconds=seconds)
        return self._now

    def set(self, moment: datetime) -> None:
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise ValueError("moment must be timezone-aware")
        self._now = moment
