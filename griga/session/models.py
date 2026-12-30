"""Модели контракта сессии: Channel, SessionBudget, SessionMeta (блок 0.3)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

try:  # Python 3.11+
    from enum import StrEnum
except ImportError:  # Python 3.10 fallback
    from enum import Enum

    class StrEnum(str, Enum):
        pass


# Допустимые значения канала для БД/валидации (не менять без миграции).
CHANNEL_VALUES = ("cli", "agent", "api", "telegram", "test")


class Channel(StrEnum):
    """Канал, в котором живёт сессия."""

    CLI = "cli"
    AGENT = "agent"
    API = "api"
    TELEGRAM = "telegram"
    TEST = "test"

    @classmethod
    def _missing_(cls, value: object) -> "Channel":
        raise ValueError(f"unknown channel {value!r}")


def _require_aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime):
        raise ValueError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


@dataclass(frozen=True)
class SessionBudget:
    """Лимит и использование ресурсов сессии (слоты — int, диск — MB)."""

    slots_limit: int
    slots_used: int = 0
    disk_limit_mb: float = 0.0
    disk_used_mb: float = 0.0

    def __post_init__(self) -> None:
        if self.slots_limit < 0:
            raise ValueError("slots_limit must be >= 0")
        if self.slots_used < 0 or self.slots_used > self.slots_limit:
            raise ValueError("slots_used must be in [0, slots_limit]")
        if self.disk_limit_mb < 0:
            raise ValueError("disk_limit_mb must be >= 0")
        if self.disk_used_mb < 0 or self.disk_used_mb > self.disk_limit_mb:
            raise ValueError("disk_used_mb must be in [0, disk_limit_mb]")

    @property
    def slots_free(self) -> int:
        return max(0, self.slots_limit - self.slots_used)

    @property
    def disk_free_mb(self) -> float:
        return max(0.0, self.disk_limit_mb - self.disk_used_mb)

    def with_usage(
        self,
        *,
        slots_used: int | None = None,
        disk_used_mb: float | None = None,
    ) -> "SessionBudget":
        return replace(
            self,
            slots_used=self.slots_used if slots_used is None else slots_used,
            disk_used_mb=(
                self.disk_used_mb if disk_used_mb is None else disk_used_mb
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "slots_limit": self.slots_limit,
            "slots_used": self.slots_used,
            "disk_limit_mb": self.disk_limit_mb,
            "disk_used_mb": self.disk_used_mb,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionBudget":
        return cls(
            slots_limit=int(data.get("slots_limit", 0)),
            slots_used=int(data.get("slots_used", 0)),
            disk_limit_mb=float(data.get("disk_limit_mb", 0.0)),
            disk_used_mb=float(data.get("disk_used_mb", 0.0)),
        )


@dataclass(frozen=True)
class SessionMeta:
    """Единый объект метаданных сессии (снаружи графа, параметр)."""

    user_id: uuid.UUID | None
    session_id: str
    channel: Channel
    timestamp: datetime
    language: str = "ru"
    budget: SessionBudget = field(
        default_factory=lambda: SessionBudget(0, 0, 0.0, 0.0)
    )
    last_activity_at: datetime | None = None
    idle_threshold_seconds: float = 1800.0

    def __post_init__(self) -> None:
        if not isinstance(self.channel, Channel):
            try:
                object.__setattr__(self, "channel", Channel(self.channel))
            except ValueError:
                raise ValueError(f"unknown channel {self.channel!r}") from None
        if not isinstance(self.session_id, str) or not self.session_id.strip():
            raise ValueError("session_id must be a non-empty string")
        if self.user_id is not None and not isinstance(self.user_id, uuid.UUID):
            try:
                object.__setattr__(self, "user_id", uuid.UUID(str(self.user_id)))
            except (ValueError, AttributeError):
                raise ValueError("user_id must be a UUID or None") from None
        _require_aware(self.timestamp, "timestamp")
        if self.last_activity_at is not None:
            _require_aware(self.last_activity_at, "last_activity_at")
        if self.idle_threshold_seconds <= 0:
            raise ValueError("idle_threshold_seconds must be > 0")

    @property
    def is_idle(self) -> bool:
        """Вычисляется из timestamp и last_activity_at; не поле и не в БД."""
        return self.is_idle_at(self.timestamp)

    def is_idle_at(self, now: datetime) -> bool:
        if self.last_activity_at is None:
            return False
        _require_aware(now, "now")
        return (
            (now - self.last_activity_at).total_seconds()
            > self.idle_threshold_seconds
        )

    def with_budget(self, budget: SessionBudget) -> "SessionMeta":
        return replace(self, budget=budget)

    def with_timestamp(self, moment: datetime) -> "SessionMeta":
        _require_aware(moment, "moment")
        return replace(self, timestamp=moment)

    def touched(self, at: datetime) -> "SessionMeta":
        _require_aware(at, "at")
        return replace(self, timestamp=at, last_activity_at=at)

    def to_metadata(self) -> dict[str, Any]:
        return {
            "started_at": self.timestamp.isoformat(),
            "language": self.language,
            "budget": self.budget.to_dict(),
            "idle_threshold_seconds": self.idle_threshold_seconds,
        }


def legacy_session_meta(
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    language: str = "ru",
    clock: Any = None,
    idle_threshold_seconds: float = 1800.0,
) -> SessionMeta:
    """Легаси-мета для ``Dialogue`` без явного ``session_meta``.

    Единственное место, где легаси-путь создаёт мету: ``Channel.TEST``,
    нулевой бюджет, ``last_activity_at=None``; время — через провайдер.
    """
    from griga.session.time_provider import SystemTimeProvider

    now = (clock or SystemTimeProvider()).now()
    return SessionMeta(
        user_id=owner_id,
        session_id=session_id,
        channel=Channel.TEST,
        timestamp=now,
        language=language,
        budget=SessionBudget(
            slots_limit=0, slots_used=0, disk_limit_mb=0.0, disk_used_mb=0.0
        ),
        last_activity_at=None,
        idle_threshold_seconds=idle_threshold_seconds,
    )
