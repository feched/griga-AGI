"""Body — ресурсный фасад над ResourceManager (блок 0.4).

BodyStub не хранит состояние, не имеет своих таблиц и SQL: он только
делегирует учёт квот. Потоки и диск не реализованы (Phase 4).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from griga.environment.protocols import Environment
from griga.session.models import SessionBudget
from griga.session.resources import ResourceManager


class ThreadHandle(Protocol):
    """Заглушка будущего потока «тела»."""

    name: str

    def join(self, timeout: float | None = None) -> None:
        ...


class DiskAllocation(Protocol):
    """Заглушка будущего дискового слота «тела»."""

    mb: float

    def release(self) -> None:
        ...


@runtime_checkable
class Body(Protocol):
    """Интерфейс «тела»: ресурсы сейчас, потоки/диск — Phase 4."""

    @property
    def resources(self) -> ResourceManager:
        ...

    @property
    def supports_threads(self) -> bool:
        ...

    @property
    def supports_disk(self) -> bool:
        ...

    @property
    def environment(self) -> Environment | None:
        ...

    def acquire(
        self,
        owner_id,
        channel: Any,
        *,
        slots: int = 1,
        disk_mb: float = 0.0,
    ) -> SessionBudget:
        ...

    def release(
        self,
        owner_id,
        *,
        slots: int | None = None,
        disk_mb: float | None = None,
        budget: SessionBudget | None = None,
    ) -> SessionBudget:
        ...

    def available(self, owner_id) -> SessionBudget:
        ...

    def pool(self) -> SessionBudget:
        ...

    def spawn_thread(self, owner_id, *, name: str = "") -> ThreadHandle:
        ...

    def allocate_disk(self, owner_id, *, mb: float) -> DiskAllocation:
        ...


class BodyStub:
    """Фасад над ResourceManager; потоки/диск не реализованы (Phase 4)."""

    def __init__(
        self,
        resources: ResourceManager,
        environment: Environment | None = None,
    ) -> None:
        self._resources = resources
        self._environment = environment

    @property
    def resources(self) -> ResourceManager:
        return self._resources

    @property
    def supports_threads(self) -> bool:
        return False

    @property
    def supports_disk(self) -> bool:
        return False

    @property
    def environment(self) -> Environment | None:
        return self._environment

    def acquire(
        self,
        owner_id,
        channel: Any,
        *,
        slots: int = 1,
        disk_mb: float = 0.0,
    ) -> SessionBudget:
        return self._resources.acquire(
            owner_id, channel, slots=slots, disk_mb=disk_mb
        )

    def release(
        self,
        owner_id,
        *,
        slots: int | None = None,
        disk_mb: float | None = None,
        budget: SessionBudget | None = None,
    ) -> SessionBudget:
        return self._resources.release(
            owner_id, slots=slots, disk_mb=disk_mb, budget=budget
        )

    def available(self, owner_id) -> SessionBudget:
        return self._resources.available(owner_id)

    def pool(self) -> SessionBudget:
        return self._resources.pool()

    def spawn_thread(self, owner_id, *, name: str = "") -> ThreadHandle:
        raise NotImplementedError("threads are deferred to Phase 4")

    def allocate_disk(self, owner_id, *, mb: float) -> DiskAllocation:
        raise NotImplementedError("disk is deferred to Phase 4")
