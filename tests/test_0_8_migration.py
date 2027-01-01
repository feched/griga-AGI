"""Блок 0.8: чистые правила миграции trust и обязательность бэкапа."""

from __future__ import annotations

import uuid

from scripts import migrate_0_8
from scripts.migrate_0_8 import (
    _plan_edges_0_8,
    _plan_sources,
    _public,
    _valid_trust,
    trust_origin_row,
)


def _edge(i: int, *, origin: str | None, metadata: dict | None = None):
    return {
        "id": f"00000000-0000-0000-0000-{i:012d}",
        "source_id": "00000000-0000-0000-0000-000000000001",
        "target_id": "00000000-0000-0000-0000-000000000002",
        "relation_type": "related_to",
        "owner_id": None,
        "metadata": metadata or {},
        "scope": "global",
        "origin": origin,
    }


def test_plan_edges_initial_by_origin_and_inferred_flag():
    edges = [
        _edge(1, origin="system"),
        _edge(2, origin="user"),
        _edge(3, origin="legacy"),
        _edge(4, origin="promoted"),
        _edge(5, origin="inferred"),
        _edge(6, origin="user", metadata={"inferred": True}),
        _edge(7, origin=None),
    ]
    plan = _plan_edges_0_8(edges)
    assert plan["edges_total"] == 7
    assert plan["edges_missing_trust"] == 7
    assert plan["edges_with_existing_trust"] == 0
    assert plan["edges_to_set_trust"] == 7
    assert plan["edges_by_origin"]["system"] == 1
    assert plan["edges_by_origin"]["user"] == 1
    assert plan["edges_by_origin"]["legacy"] == 2
    assert plan["edges_by_origin"]["promoted"] == 1
    assert plan["edges_by_origin"]["inferred"] == 2
    after = {item["id"]: item["after"] for item in plan["_updates"]}
    assert after[edges[0]["id"]] == 1.0
    assert after[edges[1]["id"]] == 0.5
    assert after[edges[2]["id"]] == 0.5
    assert after[edges[3]["id"]] == 0.8
    assert after[edges[4]["id"]] == 0.5
    assert after[edges[5]["id"]] == 0.5
    assert after[edges[6]["id"]] == 0.5


def test_plan_edges_idempotent_after_apply():
    edges = [
        _edge(1, origin="system", metadata={"trust": 1.0}),
        _edge(2, origin="user", metadata={"trust": 0.5}),
        _edge(3, origin="legacy", metadata={"trust": 0.5}),
        _edge(4, origin="promoted", metadata={"trust": 0.8}),
        _edge(
            5,
            origin="user",
            metadata={"trust": 0.5, "inferred": True},
        ),
    ]
    plan = _plan_edges_0_8(edges)
    assert plan["edges_missing_trust"] == 0
    assert plan["edges_with_existing_trust"] == 5
    assert plan["edges_to_set_trust"] == 0
    assert plan["_updates"] == []


def test_plan_edges_handles_invalid_and_json_metadata():
    edges = [
        _edge(1, origin="user", metadata={"trust": "bad"}),
        _edge(2, origin="user", metadata={"trust": True}),
        _edge(3, origin="user", metadata={"trust": 2.0}),
        {
            "id": "00000000-0000-0000-0000-000000000004",
            "metadata": '{"trust": 0.5, "inferred": true}',
            "origin": "user",
        },
    ]
    plan = _plan_edges_0_8(edges)
    assert plan["edges_missing_trust"] == 3
    assert plan["edges_with_existing_trust"] == 1
    assert plan["edges_to_set_trust"] == 3
    assert trust_origin_row(edges[3]) == "inferred"
    for bad in ("bad", True, 2.0, -1, float("nan"), None):
        assert _valid_trust(bad) is None
    assert _valid_trust(0) == 0.0
    assert _valid_trust(1) == 1.0


def test_plan_sources_origins_and_users_without_pii():
    users = [
        {"id": str(uuid.uuid4())},
        {"id": str(uuid.uuid4())},
        {"id": str(uuid.uuid4())},
        {"id": "not-a-uuid"},
    ]
    plan = _plan_sources(users)
    assert plan["origin_sources"] == 5
    assert plan["user_sources"] == 3
    assert plan["trust_sources_total"] == 8
    assert plan["trust_sources_to_create"] == 8
    assert plan["users_total"] == 3
    by_key = {
        item["source_key"]: item["trust"] for item in plan["_planned"]
    }
    assert by_key["origin:system"] == 1.0
    assert by_key["origin:user"] == 0.5
    assert by_key["origin:legacy"] == 0.5
    assert by_key["origin:promoted"] == 0.8
    assert by_key["origin:inferred"] == 0.5
    user_keys = [key for key in by_key if key.startswith("user:")]
    assert len(user_keys) == 3
    assert all(by_key[key] == 0.5 for key in user_keys)
    # В публичной части нет имён/сырых данных.
    public = _public(plan)
    assert "users" not in public
    assert all(not isinstance(value, dict) or "name" not in value for value in public.values())


def test_plan_sources_idempotent_with_existing_keys():
    user_id = str(uuid.uuid4())
    users = [{"id": user_id}]
    existing = {
        "origin:system",
        "origin:user",
        "origin:legacy",
        "origin:promoted",
        "origin:inferred",
        f"user:{user_id}",
    }
    plan = _plan_sources(users, existing)
    assert plan["trust_sources_to_create"] == 0
    assert plan["trust_sources_total"] == 6


def test_apply_requires_backup_returns_2(monkeypatch):
    class DummyConn:
        def close(self):
            return None

    monkeypatch.setenv("GRIGA_DATABASE_URL", "postgresql://user:pass@host/db")
    monkeypatch.setattr(
        migrate_0_8, "_connect", lambda dsn: (DummyConn(), object)
    )
    assert migrate_0_8.main(["--apply"]) == 2
    assert migrate_0_8.main(["--apply", "--backup-file", "missing.json"]) == 2


def test_public_report_has_no_private_keys():
    plan = _plan_edges_0_8([_edge(1, origin="user")])
    public = _public(plan)
    assert "edges_total" in public
    assert "edges_by_origin" in public
    assert "_updates" not in public
