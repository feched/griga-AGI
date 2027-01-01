"""Блок 0.2: сервис записи рёбер — канон + зеркало, карантин и промоушен.

Единая точка мутаций для Hebb/Forgetting/Supervised/Reflection/materialize.
Транзакций нет (DEBT-101 → 0.3): изменения идемпотентны, повтор безопасен.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from griga.config import Config, PromotionConfig, TrustPolicy, load_config
from griga.graph.edge import (
    ORIGIN_LEGACY,
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SESSION,
    SCOPE_SHARED,
    SCOPE_USER,
    Edge,
    ScopeViolationError,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.trust import TrustManager

_SYSTEM_ORIGINS = frozenset({ORIGIN_SYSTEM})
# Белый список метаданных промоушенного факта (анонимизация, вопрос 4).
_PROMOTED_METADATA_WHITELIST = frozenset(
    {
        "label",
        "weight",
        "status",
        "contributors",
        "assertion_count",
        "trust",
        "anonymized",
    }
)
_PERSONAL_METADATA_KEYS = frozenset(
    {
        "source",
        "session_id",
        "asserted_by",
        "user_id",
        "owner_id",
        "retracted_by",
        "negated_by",
        "mirror_of",
    }
)


@dataclass
class EdgeChange:
    """Одно изменение ребра для пакетной синхронизации."""

    kind: str  # upsert | weight | status | delete
    edge: Edge
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    action: str = "upsert"


@dataclass
class BatchResult:
    """Итог пакетной операции (без транзакции)."""

    applied: list[uuid.UUID] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    retry: list[EdgeChange] = field(default_factory=list)


def _as_uuid(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def _is_system_edge(edge: Edge, cfg: PromotionConfig) -> bool:
    meta = edge.metadata or {}
    if edge.origin == ORIGIN_SYSTEM:
        return True
    if meta.get("seed") == "self_model":
        return True
    if meta.get("azbuka"):
        return True
    for key in ("seed", "source", "origin"):
        value = str(meta.get(key) or "").strip()
        if value and value in cfg.system_sources:
            return True
    return False


class EdgeService:
    """Канон + зеркало и промоушен quarantine → global (блок 0.2)."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        session_id: str | None = None,
    ) -> None:
        self.graph = graph
        if config is not None and not isinstance(config, Config):
            config = None
        self.config = config or load_config()
        self.session_id = session_id or getattr(graph, "session_id", None)
        self.storage = graph.storage
        # Блок 0.8: единый владелец формул/значений trust.
        self.trust_manager = TrustManager(
            graph,
            self.config,
            session_id=self.session_id,
            edge_service=self,
            clock=None,
        )

    # --- helpers -------------------------------------------------------

    @property
    def trust_policy(self) -> TrustPolicy:
        return self.config.trust

    @property
    def promotion(self) -> PromotionConfig:
        return self.config.promotion

    def _storage_edges(self, owner_id=None) -> list[Edge]:
        """Все рёбра хранилища (включая self/quarantine) для сервиса."""
        loader = getattr(self.storage, "load_all_edges", None)
        if loader is None:
            return list(self.graph.edges.values())
        try:
            return loader(
                owner_id,
                include_global=True,
                include_self=True,
                include_quarantine=True,
            )
        except TypeError:
            return loader(owner_id)

    def _storage_nodes(self, owner_id=None) -> list[Node]:
        loader = getattr(self.storage, "load_all_nodes", None)
        if loader is None:
            return list(self.graph.nodes.values())
        try:
            return loader(
                owner_id,
                include_global=True,
                include_self=True,
                include_quarantine=True,
            )
        except TypeError:
            return loader(owner_id)

    def _find_edge(self, edge_id: uuid.UUID | str) -> Edge:
        target = _as_uuid(edge_id)
        for edge in self._storage_edges(None):
            if edge.id == target:
                return edge
        raise KeyError(f"Edge {edge_id} not found")

    def _find_nodes_by_id(self) -> dict[uuid.UUID, Node]:
        return {node.id: node for node in self._storage_nodes(None)}

    def _save_edge(self, edge: Edge) -> Edge:
        """Пишет ребро в БД и обновляет индексы графа, если оно там есть."""
        self.storage.save_edge(edge)
        if edge.id in self.graph._all_edges or edge.id in self.graph.edges:
            self.graph._all_edges[edge.id] = edge
            self.graph._refresh_edge_visibility(edge)
        return edge

    def _is_user_context(self) -> bool:
        return (
            getattr(self.graph, "owner_id", None) is not None
            or self.session_id is not None
        )

    def _normalize_layer(self, edge: Edge) -> Edge:
        """Нормализует scope/origin при записи (ACL-03/ACL-07)."""
        scope = edge.scope or str(edge.metadata.get("scope") or "")
        origin = edge.origin or (
            str(edge.metadata.get("origin"))
            if edge.metadata.get("origin")
            else None
        )
        if scope == SCOPE_SHARED:
            # Новый shared не пишется (ACL-07): системный → global,
            # пользовательский → quarantine.
            scope = SCOPE_GLOBAL if origin == ORIGIN_SYSTEM else SCOPE_QUARANTINE
        if not scope:
            scope = SCOPE_USER if edge.owner_id is not None else SCOPE_GLOBAL
            if self._is_user_context() and scope == SCOPE_GLOBAL:
                scope = SCOPE_QUARANTINE
        if (
            self._is_user_context()
            and scope == SCOPE_GLOBAL
            and origin not in {ORIGIN_SYSTEM, ORIGIN_PROMOTED}
        ):
            # ACL-03: в пользовательском контексте мир уходит в карантин.
            scope = SCOPE_QUARANTINE
        if scope == SCOPE_QUARANTINE:
            edge.owner_id = None
        if origin is None:
            origin = (
                ORIGIN_SYSTEM
                if _is_system_edge(edge, self.promotion)
                else (
                    "user"
                    if self._is_user_context()
                    else ORIGIN_LEGACY
                )
            )
        edge.scope = scope
        edge.origin = origin
        edge.metadata["scope"] = scope
        edge.metadata["origin"] = origin
        return edge

    def _contribute(self, edge: Edge) -> Edge:
        """Добавляет текущего владельца в contributors (дедуп, UUID)."""
        owner = getattr(self.graph, "owner_id", None)
        if owner is None:
            return edge
        contributors = [
            str(item)
            for item in (edge.metadata.get("contributors") or [])
            if _as_uuid(item) is not None
        ]
        if str(owner) not in contributors:
            contributors.append(str(owner))
        edge.metadata["contributors"] = contributors
        edge.metadata["assertion_count"] = (
            int(edge.metadata.get("assertion_count") or 0) + 1
        )
        if edge.effective_scope == SCOPE_QUARANTINE:
            edge.owner_id = None
            edge.scope = SCOPE_QUARANTINE
            edge.origin = "user"
            edge.metadata["scope"] = SCOPE_QUARANTINE
            edge.metadata["origin"] = "user"
        return edge

    # --- единая точка записи (делегирует графовым примитивам) ---------

    def add_edge(
        self, edge: Edge, *, session_id: str | None = None
    ) -> Edge:
        self._normalize_layer(edge)
        try:
            saved = self.graph.add_edge(edge, session_id=session_id)
        except ScopeViolationError:
            # Сервис переводит мировое утверждение в карантин (ACL-03).
            edge.scope = SCOPE_QUARANTINE
            edge.owner_id = None
            edge.metadata["scope"] = SCOPE_QUARANTINE
            saved = self.graph.add_edge(edge, session_id=session_id)
        if saved.owner_id is not None and saved.effective_scope in {
            SCOPE_QUARANTINE,
        }:
            saved.owner_id = None
        owner = getattr(self.graph, "owner_id", None)
        contributors_before = list(saved.metadata.get("contributors") or [])
        new_owner = (
            owner is not None and str(owner) not in contributors_before
        )
        self._contribute(saved)
        self._save_edge(saved)
        # Блок 0.8: инициализация/подтверждение trust через TrustManager.
        self.trust_manager.on_edge_created(saved)
        if new_owner:
            self.trust_manager.on_confirmation(
                saved, owner, source="edge_service:add"
            )
        self._maybe_auto_promote(saved)
        return saved

    def save_edge(self, edge: Edge) -> Edge:
        """Сохраняет существующее ребро после правки метаданных (D-02)."""
        return self._save_edge(edge)

    def update_weight(self, edge, weight: float) -> Edge:
        target = (
            edge
            if isinstance(edge, Edge)
            else self.graph._resolve_edge(edge)
        )
        updated = self.graph.update_edge_weight(target, weight)
        self._sync_mirror_weights(updated)
        return updated

    def confirm_edge(self, edge, *, turn=None, by="user", session_id=None) -> Edge:
        return self.graph.confirm_edge(
            edge, turn=turn, by=by, session_id=session_id
        )

    def negate_edge(self, edge, *, source=None, session_id=None) -> Edge:
        updated = self.graph.negate_edge(
            edge, source=source, session_id=session_id
        )
        self.trust_manager.report_conflict(
            updated,
            reason="negated",
            source="edge_service:negate",
        )
        return updated

    def retract_edge(
        self, edge, *, source=None, turn=None, session_id=None
    ) -> Edge:
        updated = self.graph.retract_edge(
            edge, source=source, turn=turn, session_id=session_id
        )
        self.trust_manager.report_conflict(
            updated,
            reason="retracted",
            source="edge_service:retract",
        )
        return updated

    def restore_edge(
        self,
        edge,
        *,
        source=None,
        turn=None,
        weight=None,
        by=None,
        session_id=None,
    ) -> Edge:
        return self.graph.restore_edge(
            edge,
            source=source,
            turn=turn,
            weight=weight,
            by=by,
            session_id=session_id,
        )

    def set_status(self, edge_id, status: str, *, source=None) -> Edge:
        return self.graph.set_status(edge_id, status, source=source)

    # --- канон + зеркало ----------------------------------------------

    def ensure_mirror(
        self, canonical: Edge, *, scope: str, owner_id=None
    ) -> Edge:
        """Создаёт (или возвращает существующее) зеркало канона в целевом слое."""
        origin_id = canonical.canonical_edge_id
        owner = _as_uuid(owner_id)
        existing = None
        for candidate in self._storage_edges(None):
            if (
                candidate.metadata.get("mirror_of") == str(origin_id)
                and candidate.effective_scope == scope
                and candidate.owner_id == owner
            ):
                existing = candidate
                break
        if existing is not None:
            return existing
        if scope == SCOPE_SHARED:
            scope = SCOPE_QUARANTINE
        metadata = dict(canonical.metadata or {})
        metadata["mirror_of"] = str(origin_id)
        metadata["scope"] = scope
        mirror = Edge(
            source_id=canonical.source_id,
            target_id=canonical.target_id,
            relation_type=canonical.relation_type,
            weight=canonical.weight,
            owner_id=owner if scope in {SCOPE_USER, SCOPE_SESSION} else None,
            metadata=metadata,
            scope=scope,
            origin=canonical.origin,
        )
        self.trust_manager.ensure_edge_trust(mirror)
        self.storage.save_edge(mirror)
        if mirror.source_id in self.graph.nodes and mirror.target_id in self.graph.nodes:
            self.graph._index_edge(mirror)
        self.graph._audit(
            "edge",
            mirror.id,
            "create",
            after=mirror.to_row(),
            source="edge_service:mirror",
            session_id=self.session_id,
            scope=scope,
        )
        return mirror

    def sync_batch(
        self, changes: list[EdgeChange], *, stop_on_error: bool = False
    ) -> BatchResult:
        """Последовательно и идемпотентно применяет изменения (без транзакции)."""
        result = BatchResult()
        for change in changes:
            try:
                if change.kind == "delete":
                    self.storage.delete_edge(change.edge.id)
                    self.graph._unindex_visible_edge(change.edge.id)
                    self.graph._all_edges.pop(change.edge.id, None)
                elif change.kind == "weight":
                    self.graph.update_edge_weight(change.edge, change.edge.weight)
                elif change.kind == "status":
                    self.graph.set_status(
                        change.edge, change.edge.status, source=change.action
                    )
                else:
                    self._normalize_layer(change.edge)
                    self.storage.save_edge(change.edge)
                    if change.edge.id in self.graph._all_edges:
                        self.graph._refresh_edge_visibility(change.edge)
                result.applied.append(change.edge.id)
            except Exception as exc:  # noqa: BLE001
                result.failed.append(
                    {"id": str(change.edge.id), "error": str(exc)}
                )
                result.retry.append(change)
                if stop_on_error:
                    break
        return result

    def reconcile_mirrors(self, *, limit: int = 500) -> BatchResult:
        edges = self._storage_edges(None)
        by_id = {edge.id: edge for edge in edges}
        changes: list[EdgeChange] = []
        for edge in edges:
            mirror_of = edge.metadata.get("mirror_of")
            if not mirror_of or len(changes) >= limit:
                continue
            canonical = by_id.get(_as_uuid(mirror_of))
            if canonical is None:
                continue
            if (
                abs(edge.weight - canonical.weight) > 1e-6
                or edge.status != canonical.status
            ):
                edge.weight = canonical.weight
                edge.metadata["status"] = canonical.status
                changes.append(
                    EdgeChange(
                        kind="upsert",
                        edge=edge,
                        action="reconcile",
                    )
                )
        return self.sync_batch(changes)

    def _sync_mirror_weights(self, canonical: Edge) -> None:
        mirror_of = canonical.metadata.get("mirror_of")
        target_id = str(canonical.canonical_edge_id)
        changes: list[EdgeChange] = []
        for edge in self._storage_edges(None):
            if edge.id == canonical.id:
                continue
            if edge.metadata.get("mirror_of") == target_id and not mirror_of:
                if abs(edge.weight - canonical.weight) > 1e-6:
                    edge.weight = canonical.weight
                    changes.append(
                        EdgeChange(kind="upsert", edge=edge, action="mirror")
                    )
        if changes:
            self.sync_batch(changes)

    # --- карантин, trust, промоушен -----------------------------------

    def quarantine_candidates(self, *, owner_id=None) -> list[Edge]:
        edges = [
            edge
            for edge in self._storage_edges(owner_id)
            if edge.effective_scope == SCOPE_QUARANTINE
        ]
        return sorted(edges, key=lambda edge: str(edge.id))

    def distinct_owners(self, edge: Edge) -> list[uuid.UUID]:
        owners: list[uuid.UUID] = []
        for item in edge.metadata.get("contributors") or []:
            value = _as_uuid(item)
            if value is not None and value not in owners:
                owners.append(value)
        # graph_events: только однозначные события этого ребра.
        loader = getattr(self.storage, "load_events", None)
        events: list[dict[str, Any]] = []
        if loader is not None:
            try:
                events = loader(1000)
            except Exception:  # noqa: BLE001
                events = []
        for event in events:
            try:
                if _as_uuid(event.get("entity_id")) != edge.id:
                    continue
            except Exception:  # noqa: BLE001
                continue
            if event.get("action") not in {
                "assert",
                "quarantine_add",
            }:
                continue
            owner = _as_uuid(event.get("owner_id"))
            if owner is not None and owner not in owners:
                owners.append(owner)
        return owners

    def has_conflict(self, edge: Edge) -> bool:
        """Конфликт: активное global-ребро того же субъекта+отношения с
        другим объектом или negated/retracted того же триплета."""
        for other in self._storage_edges(None):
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

    def compute_trust(self, edge: Edge) -> tuple[float, int, bool]:
        return self.trust_manager.compute_trust(edge)

    def _maybe_auto_promote(self, edge: Edge) -> Edge:
        if edge.effective_scope != SCOPE_QUARANTINE:
            return edge
        if _is_system_edge(edge, self.promotion) or (
            self.trust_manager.trust_origin(edge) == ORIGIN_SYSTEM
        ):
            return edge
        if not self.promotion.auto_promote or self.promotion.require_manual_confirm:
            return edge
        decision = self.trust_manager.evaluate_promotion(edge)
        self._save_edge(edge)
        if decision.conflict:
            self._audit_event(edge, "trust_penalty", owner_id=None, before=None)
            return edge
        if not decision.allowed:
            return edge
        try:
            return self.promote(edge.id, promoter_id=None, source="auto:promote")
        except (ValueError, PermissionError):
            return edge

    def _endpoints_personal(self, edge: Edge, nodes: dict[uuid.UUID, Node]) -> bool:
        for node_id in (edge.source_id, edge.target_id):
            node = nodes.get(node_id)
            if node is None:
                continue
            if node.owner_id is not None or node.node_type is NodeType.USER:
                return True
        return False

    def _audit_event(
        self,
        edge: Edge,
        action: str,
        *,
        owner_id: uuid.UUID | None,
        before: dict[str, Any] | None,
        source: str | None = None,
        scope: str | None = None,
        after_extra: dict[str, Any] | None = None,
    ) -> None:
        logger = getattr(self.storage, "log_event", None)
        if logger is None:
            return
        after: dict[str, Any] = {
            "scope": edge.scope,
            "origin": edge.origin,
            "trust": edge.metadata.get("trust"),
            "promoted_from": edge.metadata.get("promoted_from"),
        }
        if after_extra:
            after.update(after_extra)
        kwargs: dict[str, Any] = {
            "before": before,
            "after": after,
            "source": source,
            "session_id": self.session_id,
            "owner_id": owner_id,
            "scope": scope or edge.scope,
        }
        try:
            logger("edge", edge.id, action, **kwargs)
        except TypeError:
            kwargs.pop("owner_id", None)
            kwargs.pop("scope", None)
            try:
                logger("edge", edge.id, action, **kwargs)
            except TypeError:
                kwargs.pop("session_id", None)
                logger("edge", edge.id, action, **kwargs)

    def promote(
        self,
        edge_id: uuid.UUID | str,
        *,
        promoter_id: uuid.UUID | str | None = None,
        source: str = "cli:promote",
        admin: bool = False,
    ) -> Edge:
        edge = self._find_edge(edge_id)
        if _is_system_edge(edge, self.promotion):
            raise ValueError("system edge cannot be promoted")
        if edge.effective_scope != SCOPE_QUARANTINE:
            raise ValueError("only quarantine edge can be promoted")
        promoter = _as_uuid(promoter_id)
        contributors = [
            value
            for value in (
                _as_uuid(item) for item in (edge.metadata.get("contributors") or [])
            )
            if value is not None
        ]
        if promoter is not None and not admin and promoter not in contributors:
            raise PermissionError("promoter is not a contributor of this edge")
        nodes = self._find_nodes_by_id()
        personal = self._endpoints_personal(edge, nodes)
        if personal:
            raise ValueError(
                "personal_edge_requires_anonymization: "
                "personal edge cannot be promoted"
            )
        before_trust = self.trust_manager.trust_of(edge)
        before_conflict = edge.metadata.get("conflict") is True
        stored_distinct = edge.metadata.get("distinct_owners")
        before_distinct = (
            stored_distinct
            if isinstance(stored_distinct, int)
            and not isinstance(stored_distinct, bool)
            else len(self.distinct_owners(edge))
        )
        raw_consent = edge.metadata.get("consent")
        trust, distinct, conflict = self.compute_trust(edge)
        if conflict and promoter is None:
            raise ValueError("conflict: auto-promotion blocked")
        if (
            promoter is None
            and distinct < self.trust_policy.min_distinct_owners
        ):
            raise ValueError("not enough distinct owners for promotion")
        if promoter is None and trust < self.trust_policy.trust_threshold:
            raise ValueError("trust below threshold")
        consent_ok, consent_source = self.trust_manager.has_consent(
            edge, distinct
        )
        if promoter is None and not consent_ok:
            if consent_source == "consent_denied":
                raise ValueError("consent denied")
            raise ValueError("consent required")
        if (
            promoter is not None
            and not admin
            and raw_consent is False
        ):
            raise ValueError("consent denied")

        promoted_trust = self.trust_manager.initial_trust(ORIGIN_PROMOTED)
        # Анонимизация: белый список метаданных.
        anonymized = bool(
            edge.metadata.get("anonymized")
            or edge.metadata.get("personal")
            or any(key in edge.metadata for key in _PERSONAL_METADATA_KEYS)
        )
        clean_metadata = {
            key: value
            for key, value in edge.metadata.items()
            if key in _PROMOTED_METADATA_WHITELIST
        }
        if anonymized:
            clean_metadata["anonymized"] = True
            clean_metadata.pop("contributors", None)
        clean_metadata.update(
            {
                "scope": SCOPE_GLOBAL,
                "origin": ORIGIN_PROMOTED,
                "promoted_from": SCOPE_QUARANTINE,
                "promoted_by": str(promoter) if promoter else "system",
                "promoted_at": datetime.now(timezone.utc).isoformat(),
                "trust": promoted_trust,
            }
        )
        before = {
            "scope": edge.effective_scope,
            "origin": edge.origin,
            "owner_id": str(edge.owner_id) if edge.owner_id else None,
        }
        edge.scope = SCOPE_GLOBAL
        edge.origin = ORIGIN_PROMOTED
        edge.owner_id = None
        edge.metadata = clean_metadata
        self._save_edge(edge)
        self.trust_manager.ensure_source(
            f"origin:{ORIGIN_PROMOTED}", origin=ORIGIN_PROMOTED
        )

        # Концы-карантинные узлы становятся global (видны в общем срезе).
        for node_id in (edge.source_id, edge.target_id):
            node = nodes.get(node_id)
            if node is not None and node.effective_scope == SCOPE_QUARANTINE:
                node.scope = SCOPE_GLOBAL
                node.origin = ORIGIN_PROMOTED
                self.storage.save_node(node)
                if node.id in self.graph.nodes:
                    self.graph._index_node(node)

        after_extra: dict[str, Any] = {}
        if isinstance(raw_consent, bool):
            after_extra["consent"] = raw_consent
        if consent_source:
            after_extra["consent_source"] = consent_source
        self._audit_event(
            edge,
            "promote",
            owner_id=promoter,
            before=before,
            source=source,
            scope=SCOPE_GLOBAL,
            after_extra=after_extra or None,
        )
        self.trust_manager.record_origin_change(
            edge,
            before_trust=before_trust,
            after_trust=promoted_trust,
            reason="promote",
            source=source,
            origin=ORIGIN_PROMOTED,
            actor_id=promoter,
            before_conflict=before_conflict,
            before_distinct=before_distinct,
            conflict=False,
        )
        return edge

    def unpromote(
        self,
        edge_id: uuid.UUID | str,
        *,
        actor_id: uuid.UUID | str | None = None,
        source: str = "cli:unpromote",
        admin: bool = False,
    ) -> Edge:
        edge = self._find_edge(edge_id)
        if _is_system_edge(edge, self.promotion):
            raise ValueError("system edge cannot be unpromoted")
        if edge.origin != ORIGIN_PROMOTED or edge.effective_scope != SCOPE_GLOBAL:
            raise ValueError("only promoted global edge can be unpromoted")
        actor = _as_uuid(actor_id)
        contributors = [
            value
            for value in (
                _as_uuid(item) for item in (edge.metadata.get("contributors") or [])
            )
            if value is not None
        ]
        promoted_by = _as_uuid(edge.metadata.get("promoted_by"))
        allowed = (
            admin
            or actor is None
            or actor in contributors
            or (promoted_by is not None and actor == promoted_by)
        )
        if not allowed:
            raise PermissionError("actor cannot unpromote this edge")
        before_trust = self.trust_manager.trust_of(edge)
        before_conflict = edge.metadata.get("conflict") is True
        stored_distinct = edge.metadata.get("distinct_owners")
        before_distinct = (
            stored_distinct
            if isinstance(stored_distinct, int)
            and not isinstance(stored_distinct, bool)
            else len(self.distinct_owners(edge))
        )
        before = {
            "scope": edge.effective_scope,
            "origin": edge.origin,
            "owner_id": str(edge.owner_id) if edge.owner_id else None,
        }
        legacy_trust = self.trust_manager.initial_trust(ORIGIN_LEGACY)
        edge.scope = SCOPE_QUARANTINE
        edge.origin = ORIGIN_LEGACY
        edge.owner_id = None
        edge.metadata["scope"] = SCOPE_QUARANTINE
        edge.metadata["origin"] = ORIGIN_LEGACY
        edge.metadata["unpromoted_by"] = str(actor) if actor else "cli"
        edge.metadata["trust"] = legacy_trust
        self._save_edge(edge)
        self.trust_manager.ensure_source(
            f"origin:{ORIGIN_LEGACY}", origin=ORIGIN_LEGACY
        )
        self._audit_event(
            edge,
            "unpromote",
            owner_id=actor,
            before=before,
            source=source,
            scope=SCOPE_GLOBAL,
        )
        self.trust_manager.record_origin_change(
            edge,
            before_trust=before_trust,
            after_trust=legacy_trust,
            reason="unpromote",
            source=source,
            origin=ORIGIN_LEGACY,
            actor_id=actor,
            before_conflict=before_conflict,
            before_distinct=before_distinct,
            conflict=False,
        )
        return edge
