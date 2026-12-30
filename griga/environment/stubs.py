"""Заглушки Environment/BackgroundLoop (блок 0.4).

Без потоков, таймеров, сна и сети: только очередь событий в памяти.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime

from griga.environment.protocols import (
    Environment,
    EnvironmentEvent,
    LoopReport,
)
from griga.session.time_provider import TimeProvider


class ManualEnvironment:
    """Ручная среда: события кладёт вызывающий код, poll их забирает."""

    def __init__(self, clock: TimeProvider) -> None:
        self._clock = clock
        self._events: deque[EnvironmentEvent] = deque()
        self._stopping = False

    @property
    def clock(self) -> TimeProvider:
        return self._clock

    def now(self) -> datetime:
        return self._clock.now()

    def submit(self, event: EnvironmentEvent) -> None:
        self._events.append(event)

    def poll(self, *, limit: int = 0) -> list[EnvironmentEvent]:
        if limit <= 0:
            events = list(self._events)
            self._events.clear()
            return events
        events: list[EnvironmentEvent] = []
        while self._events and len(events) < limit:
            events.append(self._events.popleft())
        return events

    def is_stopping(self) -> bool:
        return self._stopping

    def request_stop(self) -> None:
        self._stopping = True


class NoopBackgroundLoop:
    """Фоновый цикл-заглушка: ничего не делает, цикл — Phase 1/3."""

    def __init__(self, environment: Environment) -> None:
        self._environment = environment

    @property
    def environment(self) -> Environment:
        return self._environment

    @property
    def is_running(self) -> bool:
        return False

    def tick(self, *, now: datetime | None = None) -> LoopReport:
        return LoopReport()

    def run_forever(self, *, max_ticks: int | None = None) -> LoopReport:
        raise NotImplementedError(
            "background loop is deferred to Phase 1/3"
        )

    def request_stop(self) -> None:
        return None
