"""PostgreSQL-хранилище графа v0.1."""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Iterator

import psycopg2
from psycopg2.extras import Json, RealDictCursor, register_uuid

from griga.env import load_dotenv
from griga.graph.edge import Edge
from griga.graph.node import Node
from griga.session.models import SessionBudget, SessionMeta


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# Без этого psycopg2 не умеет передавать uuid.UUID в параметрах запроса.
register_uuid()


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


_SESSION_COLUMNS = (
    "session_id, owner_id, channel, started_at, last_activity_at, "
    "closed_at, status, metadata"
)


def _session_row_to_meta(row: dict[str, Any]) -> SessionMeta:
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


class PostgresStorage:
    """Тонкая прослойка над psycopg2.

    Соединение в autocommit-режиме: один вызов = одна атомарная запись.
    Для v0.1 этого достаточно; транзакции появятся вместе с audit/versioning.
    """

    def __init__(self, dsn: str | None = None) -> None:
        load_dotenv()
        self.dsn = dsn or os.environ.get("GRIGA_DATABASE_URL")
        if not self.dsn:
            raise RuntimeError(
                "GRIGA_DATABASE_URL is not set (see .env.example)"
            )
        self.conn = psycopg2.connect(self.dsn)
        self.conn.autocommit = True

    @contextmanager
    def _cursor(self) -> Iterator[RealDictCursor]:
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur

    def init_schema(self, path: str | Path | None = None) -> None:
        sql = (Path(path) if path is not None else SCHEMA_PATH).read_text(
            encoding="utf-8"
        )
        with self._cursor() as cur:
            cur.execute(sql)

    # --- users ---------------------------------------------------------

    def save_user(
        self,
        user_id: uuid.UUID | str,
        name: str,
        metadata: dict[str, Any] | None = None,
    ) -> uuid.UUID:
        user_uuid = (
            user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
        )
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (id, name, metadata)
                VALUES (%s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    metadata = EXCLUDED.metadata
                RETURNING id
                """,
                (user_uuid, name, Json(metadata or {})),
            )
            return cur.fetchone()["id"]

    def load_users(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM users ORDER BY created_at, id")
            return [dict(row) for row in cur.fetchall()]

    def delete_user(self, user_id: uuid.UUID | str) -> None:
        with self._cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (_as_uuid(user_id),))

    # --- nodes ---------------------------------------------------------

    def save_node(self, node: Node) -> uuid.UUID:
        params = node.to_row()
        params["metadata"] = Json(params["metadata"])
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO nodes (
                    id, name, type, owner_id, confidence, metadata,
                    scope, origin
                )
                VALUES (
                    %(id)s, %(name)s, %(type)s, %(owner_id)s,
                    %(confidence)s, %(metadata)s, %(scope)s, %(origin)s
                )
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    type = EXCLUDED.type,
                    owner_id = EXCLUDED.owner_id,
                    confidence = EXCLUDED.confidence,
                    metadata = EXCLUDED.metadata,
                    scope = EXCLUDED.scope,
                    origin = EXCLUDED.origin,
                    updated_at = now()
                RETURNING id
                """,
                params,
            )
            return cur.fetchone()["id"]

    def load_all_nodes(
        self,
        owner_id: uuid.UUID | str | None = None,
        *,
        include_global: bool = True,
        include_self: bool = False,
        include_quarantine: bool = False,
    ) -> list[Node]:
        sql = "SELECT * FROM nodes"
        clauses: list[str] = []
        params: list[Any] = []

        if not include_quarantine:
            clauses.append(
                "COALESCE(scope, CASE WHEN owner_id IS NULL "
                "THEN 'global' ELSE 'user' END) <> 'quarantine'"
            )
        if not include_self:
            clauses.append(
                "COALESCE(scope, CASE WHEN owner_id IS NULL "
                "THEN 'global' ELSE 'user' END) <> 'self'"
            )

        if owner_id is not None:
            owner_uuid = (
                owner_id
                if isinstance(owner_id, uuid.UUID)
                else uuid.UUID(str(owner_id))
            )
            if include_global:
                clauses.append("(owner_id IS NULL OR owner_id = %s)")
            else:
                clauses.append("owner_id = %s")
            params.append(owner_uuid)

        if clauses:
            sql += " WHERE " + " AND ".join(f"({item})" for item in clauses)
        sql += " ORDER BY created_at, id"
        with self._cursor() as cur:
            cur.execute(sql, params)
            return [Node.from_row(dict(row)) for row in cur.fetchall()]

    def delete_node(self, node_id: uuid.UUID | str) -> None:
        """Удаляет узел; рёбра удаляются каскадом (M13 cleanup)."""
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM nodes WHERE id = %s", (_as_uuid(node_id),)
            )

    # --- edges ---------------------------------------------------------

    def save_edge(self, edge: Edge) -> uuid.UUID:
        params = edge.to_row()
        params["metadata"] = Json(params["metadata"])
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO edges (
                    id, source_id, target_id, relation_type,
                    weight, owner_id, metadata, scope, origin
                )
                VALUES (
                    %(id)s, %(source_id)s, %(target_id)s, %(relation_type)s,
                    %(weight)s, %(owner_id)s, %(metadata)s,
                    %(scope)s, %(origin)s
                )
                ON CONFLICT (id) DO UPDATE SET
                    weight = EXCLUDED.weight,
                    owner_id = EXCLUDED.owner_id,
                    metadata = EXCLUDED.metadata,
                    scope = EXCLUDED.scope,
                    origin = EXCLUDED.origin,
                    updated_at = now()
                RETURNING id
                """,
                params,
            )
            return cur.fetchone()["id"]

    def save_edges_batch(self, edges: list[Edge]) -> dict[str, Any]:
        """Блок 0.2 (DEBT-101): идемпотентный пакетный upsert по id.

        Без общей транзакции: каждая строка autocommit, ошибки фиксируются
        и не откатывают уже записанные. Возвращает applied/failed.
        """
        applied: list[str] = []
        failed: list[dict[str, Any]] = []
        for edge in edges:
            try:
                self.save_edge(edge)
                applied.append(str(edge.id))
            except Exception as exc:  # noqa: BLE001 - пакет продолжает работу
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
        sql = "SELECT * FROM edges"
        clauses: list[str] = []
        params: list[Any] = []

        if not include_quarantine:
            clauses.append(
                "COALESCE(scope, CASE WHEN owner_id IS NULL "
                "THEN 'global' ELSE 'user' END) <> 'quarantine'"
            )
        if not include_self:
            clauses.append(
                "COALESCE(scope, CASE WHEN owner_id IS NULL "
                "THEN 'global' ELSE 'user' END) <> 'self'"
            )

        if owner_id is not None:
            owner_uuid = (
                owner_id
                if isinstance(owner_id, uuid.UUID)
                else uuid.UUID(str(owner_id))
            )
            if include_global:
                clauses.append("(owner_id IS NULL OR owner_id = %s)")
            else:
                clauses.append("owner_id = %s")
            params.append(owner_uuid)

        if clauses:
            sql += " WHERE " + " AND ".join(f"({item})" for item in clauses)
        sql += " ORDER BY created_at, id"
        with self._cursor() as cur:
            cur.execute(sql, params)
            return [Edge.from_row(dict(row)) for row in cur.fetchall()]

    def delete_edge(self, edge_id: uuid.UUID | str) -> None:
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM edges WHERE id = %s", (_as_uuid(edge_id),)
            )

    # --- audit / history ----------------------------------------------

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
        entity_uuid = (
            entity_id
            if isinstance(entity_id, uuid.UUID)
            else uuid.UUID(str(entity_id))
        )
        owner_uuid = None
        if owner_id is not None:
            owner_uuid = (
                owner_id
                if isinstance(owner_id, uuid.UUID)
                else uuid.UUID(str(owner_id))
            )
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO graph_events (
                    entity_type, entity_id, action, before, after, source,
                    session_id, owner_id, scope
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    entity_type,
                    entity_uuid,
                    action,
                    Json(before) if before is not None else None,
                    Json(after) if after is not None else None,
                    source,
                    session_id,
                    owner_uuid,
                    scope,
                ),
            )
            return int(cur.fetchone()["id"])

    def delete_graph_events(
        self,
        *,
        entity_ids: Iterable[uuid.UUID] | None = None,
        owner_id: uuid.UUID | str | None = None,
        source: str | None = None,
        session_id: str | None = None,
    ) -> int:
        """Удаляет audit-события по всем заданным фильтрам; без них — 0."""
        clauses: list[str] = []
        params: list[Any] = []
        if entity_ids is not None:
            ids = [_as_uuid(item) for item in entity_ids]
            if not ids:
                return 0
            clauses.append("entity_id = ANY(%s)")
            params.append(ids)
        if owner_id is not None:
            clauses.append("owner_id = %s")
            params.append(_as_uuid(owner_id))
        if source is not None:
            clauses.append("source = %s")
            params.append(source)
        if session_id is not None:
            clauses.append("session_id = %s")
            params.append(session_id)
        if not clauses:
            return 0
        sql = "DELETE FROM graph_events WHERE " + " AND ".join(clauses)
        with self._cursor() as cur:
            cur.execute(sql, params)
            return int(cur.rowcount)

    def load_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM graph_events
                ORDER BY id DESC
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]

    # --- sessions (блок 0.3) ------------------------------------------

    def save_session(self, meta: SessionMeta) -> SessionMeta:
        metadata = meta.to_metadata()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO sessions (
                    session_id, owner_id, channel, started_at,
                    last_activity_at, closed_at, status, metadata
                )
                VALUES (%s, %s, %s, %s, %s, NULL, 'open', %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    last_activity_at = GREATEST(
                        sessions.last_activity_at, EXCLUDED.last_activity_at
                    ),
                    metadata = EXCLUDED.metadata,
                    channel = EXCLUDED.channel,
                    owner_id = EXCLUDED.owner_id,
                    status = EXCLUDED.status
                RETURNING session_id, owner_id, channel, started_at,
                          last_activity_at, closed_at, status, metadata
                """,
                (
                    meta.session_id,
                    meta.user_id,
                    meta.channel.value,
                    meta.timestamp,
                    meta.last_activity_at or meta.timestamp,
                    Json(metadata),
                ),
            )
            return _session_row_to_meta(dict(cur.fetchone()))

    def load_session(self, session_id: str) -> SessionMeta | None:
        with self._cursor() as cur:
            cur.execute(
                f"SELECT {_SESSION_COLUMNS} FROM sessions "
                "WHERE session_id = %s",
                (session_id,),
            )
            row = cur.fetchone()
            return _session_row_to_meta(dict(row)) if row else None

    def load_sessions(
        self,
        owner_id: uuid.UUID | str | None = None,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[SessionMeta]:
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("owner_id = %s")
            params.append(_as_uuid(owner_id))
        if status is not None:
            clauses.append("status = %s")
            params.append(status)
        sql = f"SELECT {_SESSION_COLUMNS} FROM sessions"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY started_at DESC, session_id LIMIT %s"
        params.append(limit)
        with self._cursor() as cur:
            cur.execute(sql, params)
            return [
                _session_row_to_meta(dict(row)) for row in cur.fetchall()
            ]

    def delete_sessions_for_user(self, owner_id: uuid.UUID | str) -> int:
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM sessions WHERE owner_id = %s",
                (_as_uuid(owner_id),),
            )
            return int(cur.rowcount)

    def touch_session(
        self, session_id: str, at: datetime
    ) -> SessionMeta | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE sessions
                SET last_activity_at = GREATEST(last_activity_at, %s),
                    metadata = COALESCE(metadata, '{}'::jsonb)
                WHERE session_id = %s AND status = 'open'
                RETURNING session_id, owner_id, channel, started_at,
                          last_activity_at, closed_at, status, metadata
                """,
                (at, session_id),
            )
            row = cur.fetchone()
            return _session_row_to_meta(dict(row)) if row else None

    def close_session(
        self, session_id: str, at: datetime
    ) -> SessionMeta | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE sessions
                SET closed_at = COALESCE(closed_at, %s), status = 'closed'
                WHERE session_id = %s
                RETURNING session_id, owner_id, channel, started_at,
                          last_activity_at, closed_at, status, metadata
                """,
                (at, session_id),
            )
            row = cur.fetchone()
            return _session_row_to_meta(dict(row)) if row else None

    # --- quotas / pool (блок 0.3) -------------------------------------

    def ensure_quota(
        self,
        owner_id: uuid.UUID | str,
        slots_limit: int,
        disk_limit_mb: float,
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_quotas (
                    owner_id, slots_limit, disk_limit_mb
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (owner_id) DO NOTHING
                """,
                (_as_uuid(owner_id), int(slots_limit), float(disk_limit_mb)),
            )

    def save_quota(
        self,
        owner_id: uuid.UUID | str,
        *,
        slots_limit: int,
        slots_used: int = 0,
        disk_limit_mb: float,
        disk_used_mb: float = 0.0,
    ) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_quotas (
                    owner_id, slots_limit, slots_used,
                    disk_limit_mb, disk_used_mb
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (owner_id) DO UPDATE SET
                    slots_limit = EXCLUDED.slots_limit,
                    slots_used = EXCLUDED.slots_used,
                    disk_limit_mb = EXCLUDED.disk_limit_mb,
                    disk_used_mb = EXCLUDED.disk_used_mb,
                    updated_at = now()
                RETURNING slots_limit, slots_used,
                          disk_limit_mb, disk_used_mb
                """,
                (
                    _as_uuid(owner_id),
                    int(slots_limit),
                    int(slots_used),
                    float(disk_limit_mb),
                    float(disk_used_mb),
                ),
            )
            return dict(cur.fetchone())

    def load_quota(self, owner_id: uuid.UUID | str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT slots_limit, slots_used, disk_limit_mb, disk_used_mb
                FROM user_quotas WHERE owner_id = %s
                """,
                (_as_uuid(owner_id),),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def delete_quota(self, owner_id: uuid.UUID | str) -> int:
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM user_quotas WHERE owner_id = %s",
                (_as_uuid(owner_id),),
            )
            return int(cur.rowcount)

    def reserve_quota(
        self,
        owner_id: uuid.UUID | str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE user_quotas
                SET slots_used = slots_used + %s,
                    disk_used_mb = disk_used_mb + %s,
                    updated_at = now()
                WHERE owner_id = %s
                  AND slots_used + %s <= slots_limit
                  AND disk_used_mb + %s <= disk_limit_mb
                RETURNING slots_limit, slots_used,
                          disk_limit_mb, disk_used_mb
                """,
                (
                    int(slots),
                    float(disk_mb),
                    _as_uuid(owner_id),
                    int(slots),
                    float(disk_mb),
                ),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def release_quota(
        self,
        owner_id: uuid.UUID | str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE user_quotas
                SET slots_used = GREATEST(0, slots_used - %s),
                    disk_used_mb = GREATEST(0, disk_used_mb - %s),
                    updated_at = now()
                WHERE owner_id = %s
                RETURNING slots_limit, slots_used,
                          disk_limit_mb, disk_used_mb
                """,
                (int(slots), float(disk_mb), _as_uuid(owner_id)),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def sync_pool(
        self,
        pool_id: str,
        slots_limit: int,
        disk_limit_mb: float,
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO resource_pool (
                    pool_id, slots_limit, disk_limit_mb
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (pool_id) DO UPDATE SET
                    slots_limit = EXCLUDED.slots_limit,
                    disk_limit_mb = EXCLUDED.disk_limit_mb,
                    updated_at = now()
                """,
                (pool_id, int(slots_limit), float(disk_limit_mb)),
            )

    def load_pool(self, pool_id: str = "global") -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT slots_limit, slots_used, disk_limit_mb, disk_used_mb
                FROM resource_pool WHERE pool_id = %s
                """,
                (pool_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def reserve_pool(
        self,
        pool_id: str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE resource_pool
                SET slots_used = slots_used + %s,
                    disk_used_mb = disk_used_mb + %s,
                    updated_at = now()
                WHERE pool_id = %s
                  AND slots_used + %s <= slots_limit
                  AND disk_used_mb + %s <= disk_limit_mb
                RETURNING slots_limit, slots_used,
                          disk_limit_mb, disk_used_mb
                """,
                (int(slots), float(disk_mb), pool_id, int(slots), float(disk_mb)),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def release_pool(
        self,
        pool_id: str,
        slots: int,
        disk_mb: float,
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE resource_pool
                SET slots_used = GREATEST(0, slots_used - %s),
                    disk_used_mb = GREATEST(0, disk_used_mb - %s),
                    updated_at = now()
                WHERE pool_id = %s
                RETURNING slots_limit, slots_used,
                          disk_limit_mb, disk_used_mb
                """,
                (int(slots), float(disk_mb), pool_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    # --- trust sources (блок 0.8) -------------------------------------

    def load_trust_source(self, source_key: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM trust_sources WHERE source_key = %s",
                (source_key,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def load_trust_sources(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM trust_sources ORDER BY source_key"
            )
            return [dict(row) for row in cur.fetchall()]

    def save_trust_source(
        self,
        source_key: str,
        *,
        trust: float,
        confirmation_count: int | None = None,
        conflict_count: int | None = None,
    ) -> dict[str, Any]:
        trust_value = round(min(1.0, max(0.0, float(trust))), 6)
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO trust_sources (
                    source_key, trust, confirmation_count, conflict_count
                )
                VALUES (%s, %s, COALESCE(%s, 0), COALESCE(%s, 0))
                ON CONFLICT (source_key) DO UPDATE SET
                    trust = EXCLUDED.trust,
                    confirmation_count = COALESCE(
                        %s, trust_sources.confirmation_count
                    ),
                    conflict_count = COALESCE(
                        %s, trust_sources.conflict_count
                    ),
                    updated_at = now()
                RETURNING *
                """,
                (
                    source_key,
                    trust_value,
                    confirmation_count,
                    conflict_count,
                    confirmation_count,
                    conflict_count,
                ),
            )
            return dict(cur.fetchone())

    def delete_trust_source(self, source_key: str) -> int:
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM trust_sources WHERE source_key = %s",
                (source_key,),
            )
            return int(cur.rowcount)

    def ensure_trust_source(
        self, source_key: str, trust: float
    ) -> dict[str, Any]:
        trust_value = round(min(1.0, max(0.0, float(trust))), 6)
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO trust_sources (source_key, trust)
                VALUES (%s, %s)
                ON CONFLICT (source_key) DO NOTHING
                """,
                (source_key, trust_value),
            )
            cur.execute(
                "SELECT * FROM trust_sources WHERE source_key = %s",
                (source_key,),
            )
            return dict(cur.fetchone())

    # --- maintenance ---------------------------------------------------

    def truncate_all(self) -> None:
        """Очищает граф. Используется тестами и /reset в будущем."""
        with self._cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE graph_events, edges, nodes, users, "
                "sessions, user_quotas, resource_pool, trust_sources CASCADE"
            )

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()

    def __enter__(self) -> "PostgresStorage":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
