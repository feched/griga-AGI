"""Хранилище графа в памяти процесса (тесты, eval, демо).

Реализует тот же контракт, что и ``PostgresStorage``: узлы, рёбра и
audit-события. Данные живут только до конца процесса — PostgreSQL не
нужен. Используется многоходовыми сценариями (M11), чтобы каждый сценарий
начинался с чистого графа.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Iterable

from griga.graph.edge import Edge
from griga.graph.node import Node
from griga.session.models import SessionBudget, SessionMeta


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _row_to_meta(row: dict[str, Any]) -> SessionMeta:
    metadata = row.get("metadata") or {}
    raw_budget = metadata.get("budget")
    budget = (
        SessionBudget.from_dict(raw_budget)
        if isinstance(raw_budget, dict)
        else SessionBudget(0, 0, 0.0, 0.0)
    )
    activity = row["last_activity_at"]
    return SessionMeta(
        user_id=row.get("owner_id"),
        session_id=row["session_id"],
        channel=row["channel"],
        timestamp=activity,
        language=str(metadata.get("language", "ru")),
        budget=budget,
        last_activity_at=activity,
        idle_threshold_seconds=float(
            metadata.get("idle_threshold_seconds", 1800.0)
        ),
    )


class MemoryStorage:
    """Минимальное in-memory хранилище с тем же API, что у PostgreSQL."""

    def __init__(self) -> None:
        self.nodes: dict[uuid.UUID, Node] = {}
        self.edges: dict[uuid.UUID, Edge] = {}
        self.users: dict[uuid.UUID, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.sessions: dict[str, dict[str, Any]] = {}
        self.user_quotas: dict[uuid.UUID, dict[str, Any]] = {}
        self.resource_pool: dict[str, dict[str, Any]] = {}
        # Блок 0.8: агрегаты доверия источников (origin:* / user:*).
        self.trust_sources: dict[str, dict[str, Any]] = {}
        self._events_seq = 0

    # --- users ---------------------------------------------------------

    def save_user(
        self,
        user_id: uuid.UUID | str,
        name: str,
        metadata: dict[str, Any] | None = None,
    ) -> uuid.UUID:
        uid = _as_uuid(user_id)
        self.users[uid] = {
            "id": uid,
            "name": name,
            "metadata": dict(metadata or {}),
        }
        return uid

    def load_users(self) -> list[dict[str, Any]]:
        return list(self.users.values())

    def delete_user(self, user_id: uuid.UUID | str) -> None:
        self.users.pop(_as_uuid(user_id), None)

    # --- nodes ---------------------------------------------------------

    def save_node(self, node: Node) -> uuid.UUID:
        self.nodes[node.id] = node
        return node.id

    @staticmethod
    def _visible_scope(
        item: Node | Edge,
        *,
        include_self: bool,
        include_quarantine: bool,
    ) -> bool:
        scope = item.effective_scope
        if scope == "quarantine" and not include_quarantine:
            return False
        if scope == "self" and not include_self:
            return False
        return True

    def load_all_nodes(
        self,
        owner_id: uuid.UUID | str | None = None,
        *,
        include_global: bool = True,
        include_self: bool = False,
        include_quarantine: bool = False,
    ) -> list[Node]:
        nodes = [
            node
            for node in self.nodes.values()
            if self._visible_scope(
                node,
                include_self=include_self,
                include_quarantine=include_quarantine,
            )
        ]
        if owner_id is None:
            return nodes

        owner = _as_uuid(owner_id)
        if include_global:
            return [
                node
                for node in nodes
                if node.owner_id is None or node.owner_id == owner
            ]
        return [node for node in nodes if node.owner_id == owner]

    # --- edges ---------------------------------------------------------

    def save_edge(self, edge: Edge) -> uuid.UUID:
        self.edges[edge.id] = edge
        return edge.id

    def save_edges_batch(self, edges: list[Edge]) -> dict[str, Any]:
        applied: list[str] = []
        failed: list[dict[str, Any]] = []
        for edge in edges:
            try:
                self.save_edge(edge)
                applied.append(str(edge.id))
            except Exception as exc:  # noqa: BLE001
                failed.append({"id": str(edge.id), "error": str(exc)})
        return {"applied": applied, "failed": failed}

    def load_all_edges(
        self,
        owner_id: uuid.UUID | str | None = None,
        *,
        include_global: bool = True,
        include_self: bool = False,
        include_quarantine: bool = False,
    ) -> list[Edge]:
        edges = [
            edge
            for edge in self.edges.values()
            if self._visible_scope(
                edge,
                include_self=include_self,
                include_quarantine=include_quarantine,
            )
        ]
        if owner_id is None:
            return edges

        owner = _as_uuid(owner_id)
        if include_global:
            return [
                edge
                for edge in edges
                if edge.owner_id is None or edge.owner_id == owner
            ]
        return [edge for edge in edges if edge.owner_id == owner]

    def delete_node(self, node_id: uuid.UUID | str) -> None:
        target = _as_uuid(node_id)
        self.nodes.pop(target, None)
        for edge_id, edge in list(self.edges.items()):
            if edge.source_id == target or edge.target_id == target:
                self.edges.pop(edge_id, None)

    def delete_edge(self, edge_id: uuid.UUID | str) -> None:
        self.edges.pop(_as_uuid(edge_id), None)

    # --- audit ---------------------------------------------------------

    def log_event(
        self,
        entity_type: str,
        entity_id: uuid.UUID | str,
        action: str,
        *,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        source: str | None = None,
        session_id: str | None = None,
        owner_id: uuid.UUID | str | None = None,
        scope: str | None = None,
    ) -> int:
        self._events_seq += 1
        owner_value = None
        if owner_id is not None:
            owner_value = _as_uuid(owner_id)
        self.events.append(
            {
                "id": self._events_seq,
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "action": action,
                "before": before,
                "after": after,
                "source": source,
                "session_id": session_id,
                "owner_id": owner_value,
                "scope": scope,
                "created_at": datetime.now(),
            }
        )
        return self._events_seq

    def delete_graph_events(
        self,
        *,
        entity_ids: Iterable[uuid.UUID] | None = None,
        owner_id: uuid.UUID | str | None = None,
        source: str | None = None,
        session_id: str | None = None,
    ) -> int:
        """Удаляет audit-события по всем заданным фильтрам; без них — 0."""
        if (
            entity_ids is None
            and owner_id is None
            and source is None
            and session_id is None
        ):
            return 0
        entity_set: set[str] | None = None
        if entity_ids is not None:
            entity_set = {str(_as_uuid(item)) for item in entity_ids}
            if not entity_set:
                return 0
        owner_value = _as_uuid(owner_id) if owner_id is not None else None
        kept: list[dict[str, Any]] = []
        removed = 0
        for event in self.events:
            matches = True
            if entity_set is not None and str(event.get("entity_id")) not in entity_set:
                matches = False
            if matches and owner_value is not None and event.get("owner_id") != owner_value:
                matches = False
            if matches and source is not None and event.get("source") != source:
                matches = False
            if matches and session_id is not None and event.get("session_id") != session_id:
                matches = False
            if matches:
                removed += 1
            else:
                kept.append(event)
        self.events[:] = kept
        return removed

    def load_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        return list(reversed(self.events[-limit:]))

    # --- sessions (блок 0.3) ------------------------------------------

    def save_session(self, meta: SessionMeta) -> SessionMeta:
        existing = self.sessions.get(meta.session_id)
        activity = meta.last_activity_at or meta.timestamp
        if existing is not None:
            if existing["last_activity_at"] > activity:
                activity = existing["last_activity_at"]
        metadata = meta.to_metadata()
        started_at = existing["started_at"] if existing else meta.timestamp
        metadata["started_at"] = started_at.isoformat()
        row = {
            "session_id": meta.session_id,
            "owner_id": meta.user_id,
            "channel": meta.channel.value,
            "started_at": started_at,
            "last_activity_at": activity,
            "closed_at": existing["closed_at"] if existing else None,
            "status": existing["status"] if existing else "open",
            "metadata": metadata,
        }
        self.sessions[meta.session_id] = row
        return _row_to_meta(row)

    def load_session(self, session_id: str) -> SessionMeta | None:
        row = self.sessions.get(session_id)
        return _row_to_meta(row) if row is not None else None

    def load_sessions(
        self,
        owner_id: uuid.UUID | str | None = None,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[SessionMeta]:
        rows = list(self.sessions.values())
        if owner_id is not None:
            owner = _as_uuid(owner_id)
            rows = [row for row in rows if row.get("owner_id") == owner]
        if status is not None:
            rows = [row for row in rows if row.get("status") == status]
        rows.sort(
            key=lambda row: (row["started_at"], row["session_id"]),
            reverse=True,
        )
        return [_row_to_meta(row) for row in rows[:limit]]

    def delete_sessions_for_user(
        self, owner_id: uuid.UUID | str
    ) -> int:
        owner = _as_uuid(owner_id)
        selected = [
            sid
            for sid, row in self.sessions.items()
            if row.get("owner_id") == owner
        ]
        for sid in selected:
            self.sessions.pop(sid, None)
        return len(selected)

    def touch_session(
        self, session_id: str, at: datetime
    ) -> SessionMeta | None:
        row = self.sessions.get(session_id)
        if row is None or row.get("status") != "open":
            return None
        if at > row["last_activity_at"]:
            row["last_activity_at"] = at
        return _row_to_meta(row)

    def close_session(
        self, session_id: str, at: datetime
    ) -> SessionMeta | None:
        row = self.sessions.get(session_id)
        if row is None:
            return None
        if row.get("closed_at") is None:
            row["closed_at"] = at
        row["status"] = "closed"
        return _row_to_meta(row)

    # --- quotas / pool (блок 0.3) -------------------------------------

    def ensure_quota(
        self,
        owner_id: uuid.UUID | str,
        slots_limit: int,
        disk_limit_mb: float,
    ) -> None:
        uid = _as_uuid(owner_id)
        if uid not in self.user_quotas:
            self.user_quotas[uid] = {
                "slots_limit": int(slots_limit),
                "slots_used": 0,
                "disk_limit_mb": float(disk_limit_mb),
                "disk_used_mb": 0.0,
            }

    def save_quota(
        self,
        owner_id: uuid.UUID | str,
        *,
        slots_limit: int,
        slots_used: int = 0,
        disk_limit_mb: float,
        disk_used_mb: float = 0.0,
    ) -> dict[str, Any]:
        uid = _as_uuid(owner_id)
        self.user_quotas[uid] = {
            "slots_limit": int(slots_limit),
            "slots_used": int(slots_used),
            "disk_limit_mb": float(disk_limit_mb),
            "disk_used_mb": float(disk_used_mb),
        }
        return dict(self.user_quotas[uid])

    def load_quota(self, owner_id: uuid.UUID | str) -> dict[str, Any] | None:
        row = self.user_quotas.get(_as_uuid(owner_id))
        return dict(row) if row is not None else None

    def delete_quota(self, owner_id: uuid.UUID | str) -> int:
        return 1 if self.user_quotas.pop(_as_uuid(owner_id), None) is not None else 0

    def reserve_quota(
        self,
        owner_id: uuid.UUID | str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        row = self.user_quotas.get(_as_uuid(owner_id))
        if row is None:
            return None
        if (
            row["slots_used"] + slots <= row["slots_limit"]
            and row["disk_used_mb"] + disk_mb <= row["disk_limit_mb"]
        ):
            row["slots_used"] += slots
            row["disk_used_mb"] += disk_mb
            return dict(row)
        return None

    def release_quota(
        self,
        owner_id: uuid.UUID | str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        row = self.user_quotas.get(_as_uuid(owner_id))
        if row is None:
            return None
        row["slots_used"] = max(0, row["slots_used"] - slots)
        row["disk_used_mb"] = max(0.0, row["disk_used_mb"] - disk_mb)
        return dict(row)

    def sync_pool(
        self,
        pool_id: str,
        slots_limit: int,
        disk_limit_mb: float,
    ) -> None:
        row = self.resource_pool.get(pool_id)
        if row is None:
            self.resource_pool[pool_id] = {
                "slots_limit": int(slots_limit),
                "slots_used": 0,
                "disk_limit_mb": float(disk_limit_mb),
                "disk_used_mb": 0.0,
            }
        else:
            row["slots_limit"] = int(slots_limit)
            row["disk_limit_mb"] = float(disk_limit_mb)

    def load_pool(self, pool_id: str = "global") -> dict[str, Any] | None:
        row = self.resource_pool.get(pool_id)
        return dict(row) if row is not None else None

    def reserve_pool(
        self,
        pool_id: str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        row = self.resource_pool.get(pool_id)
        if row is None:
            return None
        if (
            row["slots_used"] + slots <= row["slots_limit"]
            and row["disk_used_mb"] + disk_mb <= row["disk_limit_mb"]
        ):
            row["slots_used"] += slots
            row["disk_used_mb"] += disk_mb
            return dict(row)
        return None

    def release_pool(
        self,
        pool_id: str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        row = self.resource_pool.get(pool_id)
        if row is None:
            return None
        row["slots_used"] = max(0, row["slots_used"] - slots)
        row["disk_used_mb"] = max(0.0, row["disk_used_mb"] - disk_mb)
        return dict(row)

    # --- trust sources (блок 0.8) -------------------------------------

    def load_trust_source(self, source_key: str) -> dict[str, Any] | None:
        row = self.trust_sources.get(source_key)
        return dict(row) if row is not None else None

    def load_trust_sources(self) -> list[dict[str, Any]]:
        return [
            dict(row) for _, row in sorted(self.trust_sources.items())
        ]

    def save_trust_source(
        self,
        source_key: str,
        *,
        trust: float,
        confirmation_count: int | None = None,
        conflict_count: int | None = None,
    ) -> dict[str, Any]:
        trust_value = round(min(1.0, max(0.0, float(trust))), 6)
        existing = self.trust_sources.get(source_key)
        if confirmation_count is None:
            confirmation_count = (
                int(existing["confirmation_count"]) if existing else 0
            )
        if conflict_count is None:
            conflict_count = int(existing["conflict_count"]) if existing else 0
        row = {
            "source_key": source_key,
            "trust": trust_value,
            "confirmation_count": max(0, int(confirmation_count)),
            "conflict_count": max(0, int(conflict_count)),
            "updated_at": datetime.now(),
        }
        self.trust_sources[source_key] = row
        return dict(row)

    def ensure_trust_source(
        self, source_key: str, trust: float
    ) -> dict[str, Any]:
        existing = self.trust_sources.get(source_key)
        if existing is not None:
            return dict(existing)
        return self.save_trust_source(
            source_key,
            trust=trust,
            confirmation_count=0,
            conflict_count=0,
        )

    def delete_trust_source(self, source_key: str) -> int:
        return 1 if self.trust_sources.pop(source_key, None) is not None else 0

    # --- helpers -------------------------------------------------------

    def truncate_all(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self.users.clear()
        self.events.clear()
        self.sessions.clear()
        self.user_quotas.clear()
        self.resource_pool.clear()
        self.trust_sources.clear()
        self._events_seq = 0
