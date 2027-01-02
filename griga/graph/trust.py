"""Блок 0.8: единый TrustManager — живой trust на ребре и агрегат источника.

Единственный писатель ``metadata["trust"]`` в рантайме. Формулы
детерминированные (без генеративной модели):

- база: ``min(1.0, distinct_owner_weight * distinct_owners)``;
- конфликт: умножение на ``conflict_penalty`` идемпотентно на активный
  конфликт;
- ``system`` -> ``initial_system``, ``promoted`` -> ``initial_promoted``;
- агрегат источника: подтверждение ``t + w * (1 - t)``, конфликт ``t * p``.

Модуль не импортирует ``edge_service``/``dialogue``/``speech``/``reflection``;
``EdgeService`` передаётся как ``Any``. ``weight`` не трогается.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any

from griga.config import Config, load_config
from griga.graph.edge import (
    ACTIVE_STATUSES,
    ORIGIN_INFERRED,
    ORIGIN_LEGACY,
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    VALID_ORIGINS,
)
from griga.session.time_provider import SystemTimeProvider


def _as_uuid(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


@dataclass(frozen=True)
class TrustChange:
    """Одно изменение trust (для отчётов/тестов/аудита)."""

    edge_id: uuid.UUID
    before: float
    after: float
    reason: str
    origin: str
    source_keys: tuple[str, ...] = ()
    source_before: tuple[tuple[str, float], ...] = ()
    source_after: tuple[tuple[str, float], ...] = ()
    distinct_owners: int = 0
    conflict: bool = False


@dataclass(frozen=True)
class PromotionDecision:
    """Решение о допустимости авто-промоушена (без мутации ребра)."""

    allowed: bool
    reason: str
    trust: float
    distinct_owners: int
    conflict: bool
    consent_source: str | None = None


class TrustManager:
    """Доверительный менеджер: значения по origin, формулы, источники, аудит."""

    def __init__(
        self,
        graph: Any,
        config: Any | None = None,
        *,
        session_id: str | None = None,
        edge_service: Any | None = None,
        clock: Any | None = None,
    ) -> None:
        self.graph = graph
        if config is not None and not isinstance(config, Config):
            config = None
        self.config = config or load_config()
        self.policy = self.config.trust
        self.promotion = self.config.promotion
        self.session_id = session_id or getattr(graph, "session_id", None)
        self.edge_service = edge_service
        self.storage = getattr(graph, "storage", None)
        self.clock = clock or SystemTimeProvider()
        self._local_sources: dict[str, float] = {}

    # --- значения / источники -----------------------------------------

    def trust_origin(self, edge: Any) -> str:
        metadata = getattr(edge, "metadata", None) or {}
        origin = getattr(edge, "origin", None)
        if origin == ORIGIN_INFERRED or metadata.get("inferred") is True:
            return ORIGIN_INFERRED
        if origin in VALID_ORIGINS:
            return str(origin)
        return ORIGIN_LEGACY

    def initial_trust(self, origin: str | None) -> float:
        policy = self.policy
        values = {
            ORIGIN_SYSTEM: policy.initial_system,
            ORIGIN_USER: policy.initial_user,
            ORIGIN_LEGACY: policy.initial_legacy,
            ORIGIN_PROMOTED: policy.initial_promoted,
            ORIGIN_INFERRED: policy.initial_inferred,
        }
        value = values.get(str(origin), policy.initial_legacy)
        return round(float(value), 6)

    @staticmethod
    def _valid_trust(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            return None
        return round(number, 6)

    def _resolve_canonical(self, edge: Any) -> Any | None:
        if edge is None:
            return None
        if not getattr(edge, "is_mirror", False):
            return edge
        canonical_id = getattr(edge, "canonical_edge_id", getattr(edge, "id", None))
        finder = getattr(self.edge_service, "_find_edge", None)
        if callable(finder):
            try:
                found = finder(canonical_id)
                if found is not None:
                    return found
            except Exception:  # noqa: BLE001
                pass
        loader = getattr(self.storage, "load_all_edges", None)
        if callable(loader):
            try:
                try:
                    candidates = loader(
                        None,
                        include_global=True,
                        include_self=True,
                        include_quarantine=True,
                    )
                except TypeError:
                    candidates = loader(None)
                for candidate in candidates:
                    if candidate.id == canonical_id:
                        return candidate
            except Exception:  # noqa: BLE001
                pass
        all_edges = getattr(self.graph, "_all_edges", {})
        if isinstance(all_edges, dict) and canonical_id in all_edges:
            return all_edges[canonical_id]
        return edge

    def _is_legacy_no_owner(self, edge: Any) -> bool:
        graph_owner = getattr(self.graph, "owner_id", None)
        edge_owner = getattr(edge, "owner_id", None)
        return (
            graph_owner is None
            and edge_owner is None
            and getattr(edge, "effective_scope", None) == SCOPE_GLOBAL
        )

    def trust_of(self, edge: Any) -> float:
        target = edge
        if getattr(edge, "is_mirror", False):
            canonical = self._resolve_canonical(edge)
            if canonical is not None and canonical is not edge:
                target = canonical
        metadata = getattr(target, "metadata", None) or {}
        value = self._valid_trust(metadata.get("trust"))
        if value is not None:
            return value
        return self.initial_trust(self.trust_origin(target))

    def ensure_edge_trust(self, edge: Any) -> float:
        metadata = getattr(edge, "metadata", None)
        if metadata is None:
            metadata = {}
            edge.metadata = metadata
        value = self._valid_trust(metadata.get("trust"))
        if value is not None:
            return value
        if getattr(edge, "is_mirror", False):
            canonical = self._resolve_canonical(edge)
            if canonical is not None and canonical is not edge:
                value = self.trust_of(canonical)
            else:
                value = self.initial_trust(self.trust_origin(edge))
        else:
            value = self.initial_trust(self.trust_origin(edge))
        edge.metadata["trust"] = round(float(value), 6)
        return edge.metadata["trust"]

    def source_keys_for(self, edge: Any) -> tuple[str, ...]:
        target = self._resolve_canonical(edge) or edge
        origin = self.trust_origin(target)
        keys: list[str] = [f"origin:{origin}"]
        if origin == ORIGIN_SYSTEM:
            return tuple(keys)
        owner = _as_uuid(getattr(target, "owner_id", None))
        if owner is not None:
            key = f"user:{owner}"
            if key not in keys:
                keys.append(key)
        metadata = getattr(target, "metadata", None) or {}
        for item in metadata.get("contributors") or []:
            value = _as_uuid(item)
            if value is not None:
                key = f"user:{value}"
                if key not in keys:
                    keys.append(key)
        return tuple(keys)

    @staticmethod
    def _source_initial_key(source_key: str) -> str:
        if source_key.startswith("origin:"):
            suffix = source_key.split(":", 1)[1]
            if suffix not in VALID_ORIGINS:
                raise ValueError(f"unknown trust source origin: {suffix}")
            return suffix
        if source_key.startswith("user:"):
            raw = source_key.split(":", 1)[1]
            if _as_uuid(raw) is None:
                raise ValueError(f"invalid trust source user key: {source_key}")
            return ORIGIN_USER
        raise ValueError(f"invalid trust source key: {source_key}")

    def ensure_source(
        self, source_key: str, *, origin: str | None = None
    ) -> float:
        suffix = self._source_initial_key(source_key)
        initial = self.initial_trust(origin or suffix)
        ensurer = getattr(self.storage, "ensure_trust_source", None)
        if callable(ensurer):
            try:
                row = ensurer(source_key, initial)
            except Exception:  # noqa: BLE001
                row = None
            if isinstance(row, dict):
                value = self._valid_trust(row.get("trust"))
                if value is not None:
                    return value
        self._local_sources.setdefault(source_key, initial)
        return self._local_sources[source_key]

    def source_trust(self, source_key: str) -> float:
        loader = getattr(self.storage, "load_trust_source", None)
        if callable(loader):
            try:
                row = loader(source_key)
            except Exception:  # noqa: BLE001
                row = None
            if isinstance(row, dict):
                value = self._valid_trust(row.get("trust"))
                if value is not None:
                    return value
        if source_key in self._local_sources:
            return self._local_sources[source_key]
        return self.ensure_source(source_key)

    def forget_user(self, user_id: Any) -> int:
        """DEBT-015: забыть локальный кэш доверия ``user:<id>``."""
        key = f"user:{user_id}"
        removed = 0
        if key in self._local_sources:
            self._local_sources.pop(key, None)
            removed += 1
        return removed

    def _load_source_row(self, source_key: str) -> dict[str, Any] | None:
        loader = getattr(self.storage, "load_trust_source", None)
        if callable(loader):
            try:
                row = loader(source_key)
            except Exception:  # noqa: BLE001
                row = None
            if isinstance(row, dict):
                return row
        return None

    def _save_source(
        self,
        source_key: str,
        *,
        trust: float,
        confirmation_count: int | None = None,
        conflict_count: int | None = None,
    ) -> None:
        saver = getattr(self.storage, "save_trust_source", None)
        if callable(saver):
            saver(
                source_key,
                trust=trust,
                confirmation_count=confirmation_count,
                conflict_count=conflict_count,
            )
        else:
            self._local_sources[source_key] = round(float(trust), 6)

    # --- владельцы/конфликты ------------------------------------------

    def _distinct_owners(self, edge: Any) -> list[uuid.UUID]:
        target = self._resolve_canonical(edge) or edge
        checker = getattr(self.edge_service, "distinct_owners", None)
        if callable(checker):
            try:
                return list(checker(target))
            except Exception:  # noqa: BLE001
                pass
        owners: list[uuid.UUID] = []
        metadata = getattr(target, "metadata", None) or {}
        for item in metadata.get("contributors") or []:
            value = _as_uuid(item)
            if value is not None and value not in owners:
                owners.append(value)
        loader = getattr(self.storage, "load_events", None)
        events: list[dict[str, Any]] = []
        if callable(loader):
            try:
                events = loader(1000)
            except Exception:  # noqa: BLE001
                events = []
        for event in events:
            if _as_uuid(event.get("entity_id")) != target.id:
                continue
            if event.get("action") not in {"assert", "quarantine_add"}:
                continue
            owner = _as_uuid(event.get("owner_id"))
            if owner is not None and owner not in owners:
                owners.append(owner)
        return owners

    def _storage_edges(self) -> list[Any]:
        loader = getattr(self.edge_service, "_storage_edges", None)
        if callable(loader):
            try:
                return list(loader(None))
            except Exception:  # noqa: BLE001
                pass
        storage_loader = getattr(self.storage, "load_all_edges", None)
        if callable(storage_loader):
            try:
                try:
                    return list(
                        storage_loader(
                            None,
                            include_global=True,
                            include_self=True,
                            include_quarantine=True,
                        )
                    )
                except TypeError:
                    return list(storage_loader(None))
            except Exception:  # noqa: BLE001
                pass
        return list(getattr(getattr(self.graph, "edges", {}), "values", lambda: [])())

    def _has_conflict(self, edge: Any) -> bool:
        checker = getattr(self.edge_service, "has_conflict", None)
        if callable(checker):
            try:
                return bool(checker(edge))
            except Exception:  # noqa: BLE001
                pass
        for other in self._storage_edges():
            if other.id == edge.id:
                continue
            same_subject_relation = (
                other.source_id == edge.source_id
                and other.relation_type == edge.relation_type
            )
            if (
                other.effective_scope == SCOPE_GLOBAL
                and other.is_active
                and same_subject_relation
                and other.target_id != edge.target_id
            ):
                return True
            if (
                other.source_id == edge.source_id
                and other.target_id == edge.target_id
                and other.relation_type == edge.relation_type
                and other.status in {"negated", "retracted"}
            ):
                return True
        return False

    def is_conflict(self, edge: Any) -> bool:
        target = self._resolve_canonical(edge) or edge
        if self.trust_origin(target) == ORIGIN_SYSTEM:
            return False
        metadata = getattr(target, "metadata", None) or {}
        if metadata.get("validation") == "conflict":
            return True
        if metadata.get("conflict") is True:
            return True
        if getattr(target, "status", "asserted") not in ACTIVE_STATUSES:
            return True
        return self._has_conflict(target)

    def _is_system_like(self, edge: Any) -> bool:
        if getattr(edge, "origin", None) == ORIGIN_SYSTEM:
            return True
        if self.trust_origin(edge) == ORIGIN_SYSTEM:
            return True
        metadata = getattr(edge, "metadata", None) or {}
        if metadata.get("seed") == "self_model":
            return True
        if metadata.get("azbuka"):
            return True
        for key in ("seed", "source", "origin"):
            value = str(metadata.get(key) or "").strip()
            if value and value in self.promotion.system_sources:
                return True
        return False

    # --- жизненный цикл ------------------------------------------------

    def _save_edge(self, edge: Any) -> Any:
        saver = getattr(self.edge_service, "_save_edge", None)
        if callable(saver):
            saved = saver(edge)
        else:
            if self.storage is not None and hasattr(self.storage, "save_edge"):
                self.storage.save_edge(edge)
            all_edges = getattr(self.graph, "_all_edges", None)
            if isinstance(all_edges, dict) and edge.id in all_edges:
                all_edges[edge.id] = edge
                refresh = getattr(self.graph, "_refresh_edge_visibility", None)
                if callable(refresh):
                    try:
                        refresh(edge)
                    except Exception:  # noqa: BLE001
                        pass
            saved = edge
        if not getattr(edge, "is_mirror", False):
            self._sync_mirror_trust(edge)
        return saved

    def _sync_mirror_trust(self, canonical: Any) -> None:
        """Зеркала — проекция trust канона (без веса и без новых владельцев)."""
        trust = canonical.metadata.get("trust")
        if trust is None:
            return
        conflict = canonical.metadata.get("conflict") is True
        for candidate in self._storage_edges():
            if candidate.id == canonical.id:
                continue
            if str(candidate.metadata.get("mirror_of") or "") != str(
                canonical.id
            ):
                continue
            changed = False
            if candidate.metadata.get("trust") != trust:
                candidate.metadata["trust"] = trust
                changed = True
            if conflict and candidate.metadata.get("conflict") is not True:
                candidate.metadata["conflict"] = True
                changed = True
            if not changed:
                continue
            if self.storage is not None and hasattr(self.storage, "save_edge"):
                self.storage.save_edge(candidate)
            all_edges = getattr(self.graph, "_all_edges", None)
            if isinstance(all_edges, dict) and candidate.id in all_edges:
                all_edges[candidate.id] = candidate

    def on_edge_created(self, edge: Any) -> Any:
        if getattr(edge, "is_mirror", False):
            self.ensure_edge_trust(edge)
            return edge
        if self._is_legacy_no_owner(edge):
            # §8.4: легаси-граф без владельца (global) не получает
            # trust-записей/событий; чтение идёт через ленивый fallback.
            return edge
        metadata = edge.metadata if getattr(edge, "metadata", None) is not None else {}
        edge.metadata = metadata
        had_valid = self._valid_trust(metadata.get("trust")) is not None
        self.ensure_edge_trust(edge)
        changed = not had_valid
        for key in self.source_keys_for(edge):
            self.ensure_source(key)
        if "distinct_owners" not in metadata:
            metadata["distinct_owners"] = len(self._distinct_owners(edge))
            changed = True
        if changed:
            self._save_edge(edge)
        if metadata.get("validation") == "conflict" or metadata.get("conflict") is True:
            self.report_conflict(
                edge,
                reason="validation_conflict",
                source="trust_manager:validation_conflict",
            )
        return edge

    def on_confirmation(
        self,
        edge: Any,
        owner_id: Any,
        *,
        source: str = "edge_service:add",
    ) -> TrustChange | None:
        if getattr(edge, "is_mirror", False):
            return None
        if self._is_legacy_no_owner(edge):
            return None
        owner = _as_uuid(owner_id)
        if owner is None:
            return None
        origin = self.trust_origin(edge)
        if origin == ORIGIN_SYSTEM:
            return None
        owners_before = self._distinct_owners(edge)
        stored = edge.metadata.get("distinct_owners")
        stored_int = (
            stored
            if isinstance(stored, int) and not isinstance(stored, bool)
            else None
        )
        if owner in owners_before and (
            stored_int is None or stored_int == len(owners_before)
        ):
            return None
        contributors = [
            str(item)
            for item in (edge.metadata.get("contributors") or [])
            if _as_uuid(item) is not None
        ]
        if str(owner) not in contributors:
            contributors.append(str(owner))
            edge.metadata["contributors"] = contributors
        before_trust = self.trust_of(edge)
        before_conflict = edge.metadata.get("conflict") is True
        trust_value, count, conflict = self.compute_trust(edge)
        if origin == ORIGIN_PROMOTED:
            trust_value = round(max(float(before_trust), float(trust_value)), 6)
            edge.metadata["trust"] = trust_value
        weight = self.policy.distinct_owner_weight
        source_before: dict[str, float] = {}
        source_after: dict[str, float] = {}
        keys_to_update: list[str] = [f"user:{owner}"]
        if origin != ORIGIN_SYSTEM:
            origin_key = f"origin:{origin}"
            if origin_key not in keys_to_update:
                keys_to_update.append(origin_key)
        for key in keys_to_update:
            current = self.source_trust(key)
            source_before[key] = current
            row = self._load_source_row(key) or {}
            confirmations = int(row.get("confirmation_count") or 0)
            updated = round(
                min(1.0, current + weight * (1.0 - current)), 6
            )
            self._save_source(
                key, trust=updated, confirmation_count=confirmations + 1
            )
            source_after[key] = updated
        changed = (
            round(before_trust, 6) != round(trust_value, 6)
            or stored_int != count
            or any(
                round(source_before[key], 6) != round(source_after[key], 6)
                for key in keys_to_update
            )
        )
        if not changed:
            return None
        self._save_edge(edge)
        self._audit_trust_change(
            edge,
            before_trust=before_trust,
            before_conflict=before_conflict,
            before_distinct=stored_int if stored_int is not None else len(owners_before),
            after_trust=trust_value,
            origin=origin,
            reason="confirmation",
            source=source,
            distinct_owners=count,
            conflict=conflict,
            source_keys=tuple(keys_to_update),
            source_before=source_before,
            source_after=source_after,
            actor_id=owner,
        )
        return TrustChange(
            edge_id=edge.id,
            before=round(before_trust, 6),
            after=round(trust_value, 6),
            reason="confirmation",
            origin=origin,
            source_keys=tuple(keys_to_update),
            source_before=tuple(source_before.items()),
            source_after=tuple(source_after.items()),
            distinct_owners=count,
            conflict=bool(conflict),
        )

    def report_conflict(
        self,
        edge: Any,
        *,
        reason: str,
        source: str | None = None,
        actor_id: Any = None,
    ) -> TrustChange | None:
        target = self._resolve_canonical(edge) or edge
        if self.trust_origin(target) == ORIGIN_SYSTEM:
            return None
        if self._is_legacy_no_owner(target):
            return None
        metadata = target.metadata if target.metadata is not None else {}
        target.metadata = metadata
        if metadata.get("conflict") is True:
            return None
        before_trust = self.trust_of(target)
        before_conflict = metadata.get("conflict") is True
        owners = self._distinct_owners(target)
        stored = metadata.get("distinct_owners")
        before_distinct = (
            stored
            if isinstance(stored, int) and not isinstance(stored, bool)
            else len(owners)
        )
        after_trust = round(
            min(
                1.0,
                max(
                    0.0,
                    float(before_trust) * float(self.policy.conflict_penalty),
                ),
            ),
            6,
        )
        metadata["trust"] = after_trust
        metadata["conflict"] = True
        metadata["distinct_owners"] = len(owners)
        keys = self.source_keys_for(target)
        source_before: dict[str, float] = {}
        source_after: dict[str, float] = {}
        for key in keys:
            current = self.source_trust(key)
            source_before[key] = current
            if key == "origin:system":
                source_after[key] = current
                continue
            row = self._load_source_row(key) or {}
            conflicts = int(row.get("conflict_count") or 0)
            updated = round(
                min(
                    1.0,
                    max(
                        0.0,
                        current * float(self.policy.conflict_penalty),
                    ),
                ),
                6,
            )
            self._save_source(
                key, trust=updated, conflict_count=conflicts + 1
            )
            source_after[key] = updated
        self._save_edge(target)
        audit_source = source or f"trust_manager:{reason}"
        self._audit_trust_change(
            target,
            before_trust=before_trust,
            before_conflict=before_conflict,
            before_distinct=before_distinct,
            after_trust=after_trust,
            origin=self.trust_origin(target),
            reason=reason,
            source=audit_source,
            distinct_owners=len(owners),
            conflict=True,
            source_keys=keys,
            source_before=source_before,
            source_after=source_after,
            actor_id=actor_id,
        )
        return TrustChange(
            edge_id=target.id,
            before=round(before_trust, 6),
            after=after_trust,
            reason=reason,
            origin=self.trust_origin(target),
            source_keys=keys,
            source_before=tuple(source_before.items()),
            source_after=tuple(source_after.items()),
            distinct_owners=len(owners),
            conflict=True,
        )

    # --- формулы и политика -------------------------------------------

    def compute_trust(self, edge: Any) -> tuple[float, int, bool]:
        target = self._resolve_canonical(edge) or edge
        policy = self.policy
        owners = self._distinct_owners(target)
        count = len(owners)
        origin = self.trust_origin(target)
        conflict = self.is_conflict(target)
        if origin == ORIGIN_SYSTEM:
            base = self.initial_trust(ORIGIN_SYSTEM)
        elif origin == ORIGIN_PROMOTED:
            base = self.initial_trust(ORIGIN_PROMOTED)
        elif count > 0:
            base = min(1.0, policy.distinct_owner_weight * count)
        else:
            base = self.initial_trust(origin)
        if conflict and origin != ORIGIN_SYSTEM:
            trust = round(base * policy.conflict_penalty, 6)
        else:
            trust = round(base, 6)
        target.metadata["trust"] = trust
        target.metadata["distinct_owners"] = count
        if conflict:
            target.metadata["conflict"] = True
        return trust, count, conflict

    def has_consent(
        self, edge: Any, distinct_owners: int
    ) -> tuple[bool, str | None]:
        metadata = getattr(edge, "metadata", None) or {}
        raw = metadata.get("consent")
        if raw is True:
            return True, "metadata"
        if raw is False:
            return False, "consent_denied"
        if int(distinct_owners) >= int(self.policy.min_distinct_owners):
            return True, "contributors"
        return False, "no_consent"

    def evaluate_promotion(self, edge: Any) -> PromotionDecision:
        target = self._resolve_canonical(edge) or edge
        if self._is_system_like(target):
            return PromotionDecision(
                allowed=False,
                reason="system",
                trust=self.initial_trust(ORIGIN_SYSTEM),
                distinct_owners=0,
                conflict=False,
                consent_source=None,
            )
        if getattr(target, "effective_scope", None) != SCOPE_QUARANTINE:
            return PromotionDecision(
                allowed=False,
                reason="not_quarantine",
                trust=self.trust_of(target),
                distinct_owners=len(self._distinct_owners(target)),
                conflict=self.is_conflict(target),
                consent_source=None,
            )
        trust, distinct, conflict = self.compute_trust(target)
        if conflict:
            inactive = (
                getattr(target, "status", "asserted") not in ACTIVE_STATUSES
                and not self._has_conflict(target)
                and (target.metadata or {}).get("validation") != "conflict"
                and (target.metadata or {}).get("conflict") is not True
            )
            return PromotionDecision(
                allowed=False,
                reason="inactive" if inactive else "conflict",
                trust=trust,
                distinct_owners=distinct,
                conflict=True,
                consent_source=None,
            )
        if distinct < self.policy.min_distinct_owners:
            return PromotionDecision(
                allowed=False,
                reason="not_enough_owners",
                trust=trust,
                distinct_owners=distinct,
                conflict=False,
                consent_source=None,
            )
        if trust < self.policy.trust_threshold:
            return PromotionDecision(
                allowed=False,
                reason="trust_below_threshold",
                trust=trust,
                distinct_owners=distinct,
                conflict=False,
                consent_source=None,
            )
        ok, consent_source = self.has_consent(target, distinct)
        if not ok:
            return PromotionDecision(
                allowed=False,
                reason=consent_source or "no_consent",
                trust=trust,
                distinct_owners=distinct,
                conflict=False,
                consent_source=consent_source,
            )
        return PromotionDecision(
            allowed=True,
            reason="allowed",
            trust=trust,
            distinct_owners=distinct,
            conflict=False,
            consent_source=consent_source,
        )

    # --- служебное для promote/unpromote -------------------------------

    def record_origin_change(
        self,
        edge: Any,
        *,
        before_trust: float,
        after_trust: float,
        reason: str,
        source: str,
        origin: str,
        actor_id: Any = None,
        before_conflict: bool = False,
        before_distinct: int = 0,
        conflict: bool = False,
    ) -> TrustChange | None:
        before_rounded = round(float(before_trust), 6)
        after_rounded = round(float(after_trust), 6)
        origin_key = f"origin:{origin}"
        origin_value = self.ensure_source(origin_key)
        if before_rounded == after_rounded:
            return None
        keys = self.source_keys_for(edge)
        source_before: dict[str, float] = {}
        source_after: dict[str, float] = {}
        if origin_key in keys:
            source_before[origin_key] = origin_value
            source_after[origin_key] = origin_value
        for key in keys:
            if key == origin_key:
                continue
            row = self._load_source_row(key)
            if row is not None:
                value = self._valid_trust(row.get("trust"))
                if value is not None:
                    source_before[key] = value
                    source_after[key] = value
        stored = getattr(edge, "metadata", {}).get("distinct_owners")
        distinct = (
            stored
            if isinstance(stored, int) and not isinstance(stored, bool)
            else max(0, int(before_distinct or 0))
        )
        self._audit_trust_change(
            edge,
            before_trust=before_rounded,
            before_conflict=before_conflict,
            before_distinct=before_distinct,
            after_trust=after_rounded,
            origin=origin,
            reason=reason,
            source=source,
            distinct_owners=distinct,
            conflict=bool(conflict),
            source_keys=keys,
            source_before=source_before,
            source_after=source_after,
            actor_id=actor_id,
        )
        return TrustChange(
            edge_id=edge.id,
            before=before_rounded,
            after=after_rounded,
            reason=reason,
            origin=origin,
            source_keys=keys,
            source_before=tuple(source_before.items()),
            source_after=tuple(source_after.items()),
            distinct_owners=distinct,
            conflict=bool(conflict),
        )

    def _audit_trust_change(
        self,
        edge: Any,
        *,
        before_trust: float,
        before_conflict: bool,
        before_distinct: int,
        after_trust: float,
        origin: str,
        reason: str,
        source: str,
        distinct_owners: int,
        conflict: bool,
        source_keys: tuple[str, ...] = (),
        source_before: dict[str, float] | None = None,
        source_after: dict[str, float] | None = None,
        actor_id: Any = None,
    ) -> None:
        logger = getattr(self.storage, "log_event", None)
        if logger is None:
            return
        before = {
            "trust": round(float(before_trust), 6),
            "conflict": bool(before_conflict),
            "distinct_owners": int(before_distinct or 0),
        }
        after = {
            "trust": round(float(after_trust), 6),
            "origin": origin,
            "reason": reason,
            "source": source,
            "distinct_owners": int(distinct_owners),
            "conflict": bool(conflict),
            "source_keys": list(source_keys),
            "source_before": {
                str(key): round(float(value), 6)
                for key, value in (source_before or {}).items()
            },
            "source_after": {
                str(key): round(float(value), 6)
                for key, value in (source_after or {}).items()
            },
        }
        kwargs: dict[str, Any] = {
            "before": before,
            "after": after,
            "source": source,
            "session_id": self.session_id,
            "owner_id": _as_uuid(actor_id),
            "scope": getattr(edge, "effective_scope", None),
        }
        try:
            logger("edge", edge.id, "trust_change", **kwargs)
        except TypeError:
            kwargs.pop("owner_id", None)
            kwargs.pop("scope", None)
            try:
                logger("edge", edge.id, "trust_change", **kwargs)
            except TypeError:
                kwargs.pop("session_id", None)
                logger("edge", edge.id, "trust_change", **kwargs)
