"""Менеджер ресурсов: персональная квота + глобальный пул (блок 0.3)."""

from __future__ import annotations

import uuid
from typing import Any

from griga.config import Config
from griga.session.models import Channel, SessionBudget
from griga.session.time_provider import TimeProvider


class QuotaExceededError(RuntimeError):
    """Отказ в резервировании ресурса: ``user:*`` или ``global:*``."""

    def __init__(
        self,
        resource: str,
        owner_id: Any,
        *,
        slots: int = 0,
        disk_mb: float = 0.0,
    ) -> None:
        self.resource = resource
        self.owner_id = owner_id
        self.slots = slots
        self.disk_mb = disk_mb
        super().__init__(
            f"quota exceeded: {resource} "
            f"(owner={owner_id}, slots={slots}, disk_mb={disk_mb})"
        )


def _budget_from_row(row: dict[str, Any]) -> SessionBudget:
    return SessionBudget(
        slots_limit=int(row["slots_limit"]),
        slots_used=int(row["slots_used"]),
        disk_limit_mb=float(row["disk_limit_mb"]),
        disk_used_mb=float(row["disk_used_mb"]),
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class ResourceManager:
    """Списание и возврат квот (DEBT-101: без явных транзакций)."""

    def __init__(self, storage: Any, config: Config, clock: TimeProvider) -> None:
        self.storage = storage
        self.config = config
        self.clock = clock

    # --- служебное -----------------------------------------------------

    def _user_row(self, owner_id: uuid.UUID | str) -> dict[str, Any]:
        target = (
            owner_id
            if isinstance(owner_id, uuid.UUID)
            else uuid.UUID(str(owner_id))
        )
        for user in self.storage.load_users():
            if user.get("id") == target:
                return user
        raise KeyError(owner_id)

    def ensure_quota(self, owner_id: uuid.UUID | str) -> None:
        user = self._user_row(owner_id)
        metadata = user.get("metadata") or {}
        slots_limit = metadata.get("slots_limit")
        disk_limit_mb = metadata.get("disk_limit_mb")
        if not (_is_number(slots_limit) and slots_limit >= 0):
            slots_limit = self.config.sessions.default_slots_limit
        if not (_is_number(disk_limit_mb) and disk_limit_mb >= 0):
            disk_limit_mb = self.config.sessions.default_disk_limit_mb
        self.storage.ensure_quota(
            owner_id, int(slots_limit), float(disk_limit_mb)
        )

    def ensure_pool(self) -> None:
        self.storage.sync_pool(
            "global",
            self.config.sessions.global_slots_limit,
            self.config.sessions.global_disk_limit_mb,
        )

    # --- acquire / release --------------------------------------------

    def acquire(
        self,
        owner_id: uuid.UUID | str,
        channel: Channel,
        *,
        slots: int = 1,
        disk_mb: float = 0.0,
    ) -> SessionBudget:
        if slots < 0 or disk_mb < 0:
            raise ValueError("slots and disk_mb must be >= 0")
        self.ensure_quota(owner_id)
        self.ensure_pool()

        reserved = self.storage.reserve_quota(owner_id, slots, disk_mb)
        if reserved is None:
            quota = self.storage.load_quota(owner_id) or {}
            if (
                quota
                and quota.get("slots_used", 0) + slots
                > quota.get("slots_limit", 0)
            ):
                resource = "user:slots"
            else:
                resource = "user:disk"
            raise QuotaExceededError(
                resource, owner_id, slots=slots, disk_mb=disk_mb
            )

        pool_reserved = self.storage.reserve_pool("global", slots, disk_mb)
        if pool_reserved is None:
            # Компенсация персональной квоты (DEBT-101).
            self.storage.release_quota(owner_id, slots, disk_mb)
            pool = self.storage.load_pool("global") or {}
            if (
                pool
                and pool.get("slots_used", 0) + slots
                > pool.get("slots_limit", 0)
            ):
                resource = "global:slots"
            else:
                resource = "global:disk"
            raise QuotaExceededError(
                resource, owner_id, slots=slots, disk_mb=disk_mb
            )

        return _budget_from_row(reserved)

    def release(
        self,
        owner_id: uuid.UUID | str,
        *,
        slots: int | None = None,
        disk_mb: float | None = None,
        budget: SessionBudget | None = None,
        channel: Channel | None = None,
    ) -> SessionBudget:
        """Возвращает списанное.

        Сумма возврата — аргументы ``slots``/``disk_mb`` (точка входа помнит,
        сколько списала); ``budget`` — только диагностика/совместимость.
        Если аргументы не заданы вовсе — возвращается 1 слот (сессия CLI).
        """
        if slots is None and disk_mb is None and budget is None:
            slots, disk_mb = 1, 0.0
        if slots is None:
            slots = 0
        if disk_mb is None:
            disk_mb = 0.0
        if slots < 0 or disk_mb < 0:
            raise ValueError("slots and disk_mb must be >= 0")
        self.ensure_pool()
        updated = self.storage.release_quota(owner_id, slots, disk_mb)
        if updated is None:
            raise KeyError(owner_id)
        self.storage.release_pool("global", slots, disk_mb)
        return _budget_from_row(updated)

    def available(self, owner_id: uuid.UUID | str) -> SessionBudget:
        self.ensure_quota(owner_id)
        quota = self.storage.load_quota(owner_id)
        if quota is None:
            raise KeyError(owner_id)
        return _budget_from_row(quota)

    def pool(self) -> SessionBudget:
        self.ensure_pool()
        row = self.storage.load_pool("global")
        if row is None:
            raise KeyError("global")
        return _budget_from_row(row)
