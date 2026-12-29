"""Хранилище графа в памяти процесса (тесты, eval, демо).

Реализует тот же контракт, что и ``PostgresStorage``: узлы, рёбра и
audit-события. Данные живут только до конца процесса — PostgreSQL не
нужен. Используется многоходовыми сценариями (M11), чтобы каждый сценарий
начинался с чистого графа.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from griga.graph.edge import Edge
from griga.graph.node import Node


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


class MemoryStorage:
    """Минимальное in-memory хранилище с тем же API, что у PostgreSQL."""

    def __init__(self) -> None:
        self.nodes: dict[uuid.UUID, Node] = {}
        self.edges: dict[uuid.UUID, Edge] = {}
        self.users: dict[uuid.UUID, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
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

    def load_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        return list(reversed(self.events[-limit:]))

    # --- helpers -------------------------------------------------------

    def truncate_all(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self.users.clear()
        self.events.clear()
        self._events_seq = 0
