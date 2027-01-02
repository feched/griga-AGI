"""Менеджер ресурсов: персональная квота + глобальный пул (блок 0.3)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from griga.config import Config
from griga.session.models import Channel, SessionBudget
from griga.session.time_provider import TimeProvider


@dataclass(frozen=True)
class ReconcileReport:
    dry_run: bool = True
    users_checked: int = 0
    slots_released: int = 0
    disk_released_mb: float = 0.0
    pool_slots_released: int = 0
    pool_disk_released_mb: float = 0.0
    changes: int = 0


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

    # --- DEBT-101: сверка подвисших слотов -----------------------------

    @staticmethod
    def _actual_usage(sessions: list[Any]) -> tuple[int, float]:
        """Фактическое использование по открытым сессиям (max бюджета).

        ``acquire`` возвращает накопительный снимок квоты, поэтому у
        нескольких открытых сессий корректное значение — максимум, а не
        сумма. Нет открытых сессий — 0.
        """
        slots = 0
        disk = 0.0
        for session in sessions:
            if getattr(session, "session_id", None) is None:
                continue
            budget = getattr(session, "budget", None)
            if budget is None:
                continue
            slots = max(slots, int(budget.slots_used))
            disk = max(disk, float(budget.disk_used_mb))
        return slots, disk

    def reconcile(self, *, dry_run: bool = True) -> ReconcileReport:
        """DEBT-101: приводит квоты и пул к фактическим открытым сессиям.

        Освобождает подвисшие слоты/диск; не уводит счётчики в минус;
        чужие квоты/пул не ломает; идемпотентно (повтор — нулевые счётчики).
        """
        users = self.storage.load_users()
        quotas_known: set[uuid.UUID] = set()
        slots_released = 0
        disk_released = 0.0
        changes = 0
        checked = 0
        target_slots_total = 0
        target_disk_total = 0.0
        for user in users:
            user_id = user.get("id")
            if not isinstance(user_id, uuid.UUID):
                try:
                    user_id = uuid.UUID(str(user_id))
                except (ValueError, TypeError):
                    continue
            quotas_known.add(user_id)
            checked += 1
            sessions = [
                session
                for session in self.storage.load_sessions(
                    user_id, status="open", limit=1_000_000
                )
            ]
            actual_slots, actual_disk = self._actual_usage(sessions)
            quota = self.storage.load_quota(user_id)
            if quota is None:
                continue
            current_slots = max(0, int(quota.get("slots_used", 0)))
            current_disk = max(0.0, float(quota.get("disk_used_mb", 0.0)))
            new_slots = max(0, min(current_slots, actual_slots))
            new_disk = max(0.0, min(current_disk, actual_disk))
            target_slots_total += new_slots
            target_disk_total += new_disk
            if new_slots != current_slots or abs(new_disk - current_disk) > 1e-9:
                slots_released += current_slots - new_slots
                disk_released += current_disk - new_disk
                changes += 1
                if not dry_run:
                    self.storage.save_quota(
                        user_id,
                        slots_limit=int(quota.get("slots_limit", 0)),
                        slots_used=new_slots,
                        disk_limit_mb=float(quota.get("disk_limit_mb", 0.0)),
                        disk_used_mb=new_disk,
                    )

        # Квоты без строки users (сироты) тоже освобождаем от подвисших слотов.
        load_users = getattr(self.storage, "load_users", None)
        if callable(load_users):
            for user_id, quota in list(
                getattr(self.storage, "user_quotas", {}).items()
            ):
                if user_id in quotas_known:
                    continue
                current_slots = max(0, int(quota.get("slots_used", 0)))
                current_disk = max(0.0, float(quota.get("disk_used_mb", 0.0)))
                if current_slots or current_disk:
                    slots_released += current_slots
                    disk_released += current_disk
                    changes += 1
                    if not dry_run:
                        self.storage.release_quota(
                            user_id, current_slots, current_disk
                        )

        pool_row = self.storage.load_pool("global")
        pool_slots_released = 0
        pool_disk_released = 0.0
        if pool_row is not None:
            current_pool_slots = max(0, int(pool_row.get("slots_used", 0)))
            current_pool_disk = max(0.0, float(pool_row.get("disk_used_mb", 0.0)))
            new_pool_slots = max(0, min(current_pool_slots, target_slots_total))
            new_pool_disk = max(0.0, min(current_pool_disk, target_disk_total))
            if (
                new_pool_slots != current_pool_slots
                or abs(new_pool_disk - current_pool_disk) > 1e-9
            ):
                pool_slots_released = current_pool_slots - new_pool_slots
                pool_disk_released = current_pool_disk - new_pool_disk
                changes += 1
                if not dry_run:
                    self.storage.release_pool(
                        "global",
                        pool_slots_released,
                        pool_disk_released,
                    )
        return ReconcileReport(
            dry_run=dry_run,
            users_checked=checked,
            slots_released=slots_released,
            disk_released_mb=round(disk_released, 6),
            pool_slots_released=pool_slots_released,
            pool_disk_released_mb=round(pool_disk_released, 6),
            changes=changes,
        )

    def _all_quotas(self) -> list[dict[str, Any]]:
        loader = getattr(self.storage, "load_quota", None)
        users = self.storage.load_users()
        result: list[dict[str, Any]] = []
        for user in users:
            user_id = user.get("id")
            if user_id is None:
                continue
            try:
                quota = loader(user_id) if callable(loader) else None
            except Exception:  # noqa: BLE001
                quota = None
            if quota is not None:
                result.append(quota)
        # Для MemoryStorage/тестовых дублей: квоты без users тоже учитываем.
        direct = getattr(self.storage, "user_quotas", None)
        if isinstance(direct, dict):
            seen_users = {
                user.get("id") for user in users if user.get("id") is not None
            }
            for user_id, quota in direct.items():
                if user_id not in seen_users and isinstance(quota, dict):
                    result.append(quota)
        return result
