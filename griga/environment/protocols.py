"""Протоколы среды и фонового цикла (блок 0.4).

Пакет зависит только от стандартной библиотеки и ``TimeProvider``.
Реализация фонового цикла — Phase 1/3; здесь только контракт.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from griga.session.time_provider import TimeProvider


@dataclass(frozen=True)
class EnvironmentEvent:
    """Событие среды: сообщение, таймер, сигнал."""

    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    at: datetime | None = None


@runtime_checkable
class Environment(Protocol):
    """Источник событий и времени для фонового цикла."""

    @property
    def clock(self) -> TimeProvider:
        ...

    def now(self) -> datetime:
        ...

    def submit(self, event: EnvironmentEvent) -> None:
        ...

    def poll(self, *, limit: int = 0) -> list[EnvironmentEvent]:
        ...

    def is_stopping(self) -> bool:
        ...

    def request_stop(self) -> None:
        ...


@dataclass(frozen=True)
class LoopReport:
    """Итог одного тика/прогона фонового цикла."""

    ticks: int = 0
    processed_events: int = 0
    actions: tuple[str, ...] = ()
    stopped: bool = False


@runtime_checkable
class BackgroundLoop(Protocol):
    """Фоновый цикл (в 0.4 — заглушка)."""

    @property
    def environment(self) -> Environment:
        ...

    @property
    def is_running(self) -> bool:
        ...

    def tick(self, *, now: datetime | None = None) -> LoopReport:
        ...

    def run_forever(self, *, max_ticks: int | None = None) -> LoopReport:
        ...

    def request_stop(self) -> None:
        ...
