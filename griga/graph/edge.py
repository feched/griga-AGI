"""Ребро графа знаний (ADR-001, ADR-003)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from griga.graph.relations import RelationType

# M47.1 (ADR-047): статусы belief-state в Edge.metadata.
STATUS_ASSERTED = "asserted"
STATUS_CONFIRMED = "confirmed"
STATUS_NEGATED = "negated"
STATUS_RETRACTED = "retracted"
# M48 (ADR-048): типовая несовместимость или мусорный старый факт.
# Ребро не используется в выводе, но остаётся в графе как история.
STATUS_STRANGE = "strange"
# M51 (ADR-051): значение функционального слота вытеснено более новым
# (например, пользователь сменил место работы после рефлексии).
# Ребро остаётся в графе как история, но в выводе не участвует.
STATUS_STALE = "stale"

# M47.3 (ADR-047 §5): область видимости ребра.
SCOPE_GLOBAL = "global"
SCOPE_USER = "user"
SCOPE_SESSION = "session"
# M50 (ADR-050): общий слой, видимый всем пользователям и сессиям.
# После 0.2 только для чтения старых записей/легаси-фикстур; новые не пишутся.
SCOPE_SHARED = "shared"
# Блок 0.2: явные слои self и quarantine.
SCOPE_SELF = "self"
SCOPE_QUARANTINE = "quarantine"

# Блок 0.2: происхождение факта (отдельно от слоя).
ORIGIN_SYSTEM = "system"
ORIGIN_LEGACY = "legacy"
ORIGIN_USER = "user"
ORIGIN_PROMOTED = "promoted"
ORIGIN_INFERRED = "inferred"
VALID_ORIGINS = frozenset(
    {
        ORIGIN_SYSTEM,
        ORIGIN_LEGACY,
        ORIGIN_USER,
        ORIGIN_PROMOTED,
        ORIGIN_INFERRED,
    }
)


class ScopeViolationError(ValueError):
    """Блок 0.2 (ACL-03): прямая запись в общий мир из пользовательского контекста."""

    def __init__(self, message: str = "") -> None:
        super().__init__(
            message
            or "direct write to general is forbidden; use quarantine/promotion"
        )


ACTIVE_STATUSES = frozenset({STATUS_ASSERTED, STATUS_CONFIRMED})
INACTIVE_STATUSES = frozenset(
    {STATUS_NEGATED, STATUS_RETRACTED, STATUS_STRANGE, STATUS_STALE}
)
VALID_STATUSES = ACTIVE_STATUSES | INACTIVE_STATUSES


@dataclass
class Edge:
    MIN_WEIGHT: ClassVar[float] = 0.05
    MAX_WEIGHT: ClassVar[float] = 1.0

    source_id: uuid.UUID
    target_id: uuid.UUID
    relation_type: RelationType
    weight: float = 0.5
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    owner_id: uuid.UUID | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Блок 0.2: слой и происхождение (колонка — источник истины после миграции).
    scope: str | None = None
    origin: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, uuid.UUID):
            self.source_id = uuid.UUID(str(self.source_id))
        if not isinstance(self.target_id, uuid.UUID):
            self.target_id = uuid.UUID(str(self.target_id))
        if not isinstance(self.relation_type, RelationType):
            self.relation_type = RelationType(self.relation_type)
        if not isinstance(self.id, uuid.UUID):
            self.id = uuid.UUID(str(self.id))
        if self.owner_id is not None and not isinstance(self.owner_id, uuid.UUID):
            self.owner_id = uuid.UUID(str(self.owner_id))

        if self.source_id == self.target_id:
            raise ValueError("Edge cannot connect a node to itself")
        if not 0.05 <= self.weight <= 1.0:
            raise ValueError("Edge.weight must be in [0.05, 1.0]")

    @property
    def status(self) -> str:
        """Belief-статус ребра (M47.1); без метки — ``asserted``."""
        return str(self.metadata.get("status") or STATUS_ASSERTED)

    @property
    def is_active(self) -> bool:
        """Ребро участвует в выводе: ``asserted`` или ``confirmed``."""
        return self.status in ACTIVE_STATUSES

    @property
    def is_retracted(self) -> bool:
        """Пользователь отменил собственное утверждение (M47.1)."""
        return self.status == STATUS_RETRACTED

    @property
    def is_negated(self) -> bool:
        """Legacy: ребро не используется (любой неактивный статус)."""
        return self.status in INACTIVE_STATUSES

    @property
    def effective_scope(self) -> str:
        """Слой ребра: колонка → metadata["scope"] → global/user (0.2)."""
        if self.scope:
            return self.scope
        meta_scope = self.metadata.get("scope")
        if meta_scope:
            return str(meta_scope)
        return SCOPE_GLOBAL if self.owner_id is None else SCOPE_USER

    @property
    def is_mirror(self) -> bool:
        """Зеркало канонического ребра (0.2): mirror_of ставит только EdgeService."""
        return bool(self.metadata.get("mirror_of"))

    @property
    def canonical_edge_id(self) -> uuid.UUID:
        """ID канона: для зеркала — mirror_of, иначе собственный id."""
        mirror = self.metadata.get("mirror_of")
        if mirror:
            try:
                return uuid.UUID(str(mirror))
            except (ValueError, TypeError):
                return self.id
        return self.id

    def to_row(self) -> dict[str, Any]:
        """Параметры для INSERT/UPDATE в таблицу edges."""
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation_type": self.relation_type.value,
            "weight": self.weight,
            "owner_id": self.owner_id,
            "metadata": self.metadata,
            "scope": self.scope,
            "origin": self.origin,
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Edge":
        return cls(
            id=row["id"],
            source_id=row["source_id"],
            target_id=row["target_id"],
            relation_type=RelationType(row["relation_type"]),
            weight=float(row["weight"]),
            owner_id=row.get("owner_id"),
            metadata=dict(row.get("metadata") or {}),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            scope=row.get("scope"),
            origin=row.get("origin"),
        )

    def __repr__(self) -> str:
        return (
            f"Edge({self.source_id} --{self.relation_type.value}--> "
            f"{self.target_id}, w={self.weight})"
        )
