"""PostgreSQL-хранилище графа v0.1."""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import psycopg2
from psycopg2.extras import Json, RealDictCursor, register_uuid

from griga.env import load_dotenv
from griga.graph.edge import Edge
from griga.graph.node import Node


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# Без этого psycopg2 не умеет передавать uuid.UUID в параметрах запроса.
register_uuid()


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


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

    # --- maintenance ---------------------------------------------------

    def truncate_all(self) -> None:
        """Очищает граф. Используется тестами и /reset в будущем."""
        with self._cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE graph_events, edges, nodes, users CASCADE"
            )

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()

    def __enter__(self) -> "PostgresStorage":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
