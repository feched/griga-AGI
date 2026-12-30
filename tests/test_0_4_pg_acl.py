"""Блок 0.4: закрытие D-04 из 0.2 — [pg] CHECK/индексы/фильтры/ACL."""

from __future__ import annotations

import os
import uuid

import pytest

from griga.graph.edge import (
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SELF,
    SCOPE_USER,
    Edge,
    ScopeViolationError,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType


def _pg_storage():
    from griga.env import load_dotenv
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    dsn = os.environ.get("GRIGA_TEST_DATABASE_URL") or os.environ.get(
        "GRIGA_DATABASE_URL"
    )
    if not dsn:
        pytest.skip("GRIGA_TEST_DATABASE_URL / GRIGA_DATABASE_URL is not set")
    try:
        storage = PostgresStorage(dsn)
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - tests must skip on no DB
        pytest.skip(f"PostgreSQL is not available: {exc}")
    return storage


@pytest.mark.pg
def test_pg_checks_scope_origin_on_nodes_and_edges():
    storage = _pg_storage()
    node_id = uuid.uuid4()
    try:
        with pytest.raises(Exception):
            with storage._cursor() as cur:
                cur.execute(
                    "INSERT INTO nodes (id, name, type, scope) "
                    "VALUES (%s, %s, %s, %s)",
                    (node_id, "bad_scope", "concept", "invalid_scope"),
                )
        edge_id = uuid.uuid4()
        with pytest.raises(Exception):
            with storage._cursor() as cur:
                cur.execute(
                    "INSERT INTO edges (id, source_id, target_id, "
                    "relation_type, scope) VALUES (%s, %s, %s, %s, %s)",
                    (
                        edge_id,
                        node_id,
                        uuid.uuid4(),
                        "related_to",
                        "invalid_scope",
                    ),
                )
    finally:
        with storage._cursor() as cur:
            cur.execute("DELETE FROM nodes WHERE id = %s", (node_id,))
        storage.close()


@pytest.mark.pg
def test_pg_partial_unique_indexes_exist_and_work():
    storage = _pg_storage()
    owner = uuid.uuid4()
    node_ids = []
    try:
        storage.save_user(owner, f"tmp04_{uuid.uuid4().hex[:12]}")
        with storage._cursor() as cur:
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' "
                "AND indexname = ANY(%s)",
                (
                    [
                        "ux_nodes_global_name_type",
                        "ux_nodes_self_name_type",
                        "ux_nodes_quarantine_name_type",
                        "ux_edges_global_triple",
                        "ux_edges_user_triple",
                        "ux_edges_quarantine_triple",
                    ],
                ),
            )
            names = {row["indexname"] for row in cur.fetchall()}
        assert {
            "ux_nodes_global_name_type",
            "ux_edges_global_triple",
            "ux_edges_user_triple",
            "ux_edges_quarantine_triple",
        } <= names

        # Дубль в одном слое (user) — ошибка уникального индекса.
        graph = KnowledgeGraph(storage, owner_id=owner)
        first = graph.add_node(Node("дубль", owner_id=owner))
        node_ids.append(first.id)
        duplicate = Node("дубль", owner_id=owner)
        with pytest.raises(Exception):
            storage.save_node(duplicate)
    finally:
        with storage._cursor() as cur:
            for node_id in node_ids:
                cur.execute("DELETE FROM nodes WHERE id = %s", (node_id,))
            cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner,))
            cur.execute("DELETE FROM users WHERE id = %s", (owner,))
        storage.close()


@pytest.mark.pg
def test_pg_sql_filters_self_and_quarantine():
    storage = _pg_storage()
    owner = uuid.uuid4()
    created_nodes = []
    try:
        storage.save_user(owner, f"tmp04_{uuid.uuid4().hex[:12]}")
        global_node = Node(
            "общий_pg04", owner_id=None, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM
        )
        storage.save_node(global_node)
        created_nodes.append(global_node.id)
        user_node = Node(
            "личный_pg04", owner_id=owner, scope=SCOPE_USER, origin=ORIGIN_USER
        )
        storage.save_node(user_node)
        created_nodes.append(user_node.id)
        self_node = Node(
            "self_pg04",
            owner_id=None,
            scope=SCOPE_SELF,
            origin=ORIGIN_SYSTEM,
        )
        storage.save_node(self_node)
        created_nodes.append(self_node.id)
        quarantine_node = Node(
            "карантин_pg04",
            owner_id=None,
            scope=SCOPE_QUARANTINE,
            origin=ORIGIN_USER,
        )
        storage.save_node(quarantine_node)
        created_nodes.append(quarantine_node.id)

        default_names = {
            node.name for node in storage.load_all_nodes(owner)
        }
        assert "общий_pg04" in default_names
        assert "личный_pg04" in default_names
        assert "self_pg04" not in default_names
        assert "карантин_pg04" not in default_names

        with_self = {
            node.name
            for node in storage.load_all_nodes(owner, include_self=True)
        }
        assert "self_pg04" in with_self
        with_quarantine = {
            node.name
            for node in storage.load_all_nodes(
                owner, include_quarantine=True
            )
        }
        assert "карантин_pg04" in with_quarantine
    finally:
        with storage._cursor() as cur:
            for node_id in created_nodes:
                cur.execute("DELETE FROM nodes WHERE id = %s", (node_id,))
            cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner,))
            cur.execute("DELETE FROM users WHERE id = %s", (owner,))
        storage.close()


@pytest.mark.pg
def test_pg_acl_forbids_direct_general_write():
    storage = _pg_storage()
    owner = uuid.uuid4()
    try:
        storage.save_user(owner, f"tmp04_{uuid.uuid4().hex[:12]}")
        graph = KnowledgeGraph(storage, owner_id=owner, session_id="pg04-acl")
        with pytest.raises(ScopeViolationError):
            graph.add_node(
                Node(
                    "запрещённый_pg04",
                    owner_id=None,
                    scope=SCOPE_GLOBAL,
                    origin=ORIGIN_USER,
                )
            )
    finally:
        with storage._cursor() as cur:
            cur.execute(
                "DELETE FROM nodes WHERE name = %s", ("запрещённый_pg04",)
            )
            cur.execute("DELETE FROM user_quotas WHERE owner_id = %s", (owner,))
            cur.execute("DELETE FROM users WHERE id = %s", (owner,))
        storage.close()
