"""Блок 0.2: тесты правил миграции (юнит, без БД)."""

from __future__ import annotations

import uuid

from griga.graph.edge import SCOPE_GLOBAL, SCOPE_QUARANTINE, SCOPE_SELF
from scripts.migrate_0_2 import (
    _plan_edges,
    _plan_events,
    _plan_nodes,
    _system_sources,
)

SOURCES = {"self_model", "azbuka", "synonyms", "seed"}


def _node(i, name, ntype="concept", owner=None, meta=None):
    return {
        "id": f"00000000-0000-0000-0000-{i:012d}",
        "name": name,
        "type": ntype,
        "owner_id": owner,
        "metadata": meta or {},
        "scope": None,
        "origin": None,
    }


def _edge(i, source, target, owner=None, meta=None, rel="related_to"):
    return {
        "id": f"00000000-0000-0000-0000-{i:012d}",
        "source_id": f"00000000-0000-0000-0000-{source:012d}",
        "target_id": f"00000000-0000-0000-0000-{target:012d}",
        "relation_type": rel,
        "owner_id": owner,
        "metadata": meta or {},
        "scope": None,
        "origin": None,
    }


def test_self_model_nodes_become_system_global():
    self_node = _node(1, "Гриша", "self")
    seed_node = _node(2, "дружелюбный", "property", meta={"seed": "self_model"})
    updates, planned = _plan_nodes([self_node, seed_node], SOURCES)
    for item in updates:
        assert item["scope"] == SCOPE_GLOBAL
        assert item["origin"] == "system"
    assert planned["nodes_self_core_global_system"] == 2


def test_azbuka_and_synonyms_get_system_origin():
    az = _node(3, "слово", meta={"azbuka": True})
    syn = _node(4, "термин", meta={"source": "synonyms"})
    updates, _ = _plan_nodes([az, syn], SOURCES)
    assert all(item["origin"] == "system" for item in updates)


def test_legacy_global_without_marks_is_legacy():
    plain = _node(5, "трава")
    updates, planned = _plan_nodes([plain], SOURCES)
    assert updates[0]["scope"] == SCOPE_GLOBAL
    assert updates[0]["origin"] == "legacy"
    assert planned["nodes_global_legacy"] == 1


def test_dynamic_self_edges_go_to_self_scope():
    self_node = _node(1, "Гриша", "self")
    other = _node(2, "цель")
    edge = _edge(10, 1, 2, meta={"seed": "user_learned"})
    nodes = {item["id"]: item for item in (self_node, other)}
    updates, planned, _ = _plan_edges([edge], nodes, SOURCES)
    assert updates[0]["scope"] == SCOPE_SELF
    assert planned["edges_dynamic_self"] == 1


def test_self_model_seed_edges_stay_global_system():
    self_node = _node(1, "Гриша", "self")
    other = _node(2, "сущность")
    edge = _edge(11, 1, 2, meta={"seed": "self_model"}, rel="is_a")
    nodes = {item["id"]: item for item in (self_node, other)}
    updates, planned, _ = _plan_edges([edge], nodes, SOURCES)
    assert updates[0]["scope"] == SCOPE_GLOBAL
    assert updates[0]["origin"] == "system"
    assert planned["edges_self_core_global_system"] == 1


def test_shared_with_and_without_provenance():
    nodes = {item["id"]: item for item in (_node(1, "a"), _node(2, "b"))}
    with_prov = _edge(20, 1, 2, meta={"scope": "shared", "source": "ingest"})
    without = _edge(21, 1, 2, meta={"scope": "shared"})
    updates, planned, _ = _plan_edges([with_prov, without], nodes, SOURCES)
    by_id = {item["id"]: item for item in updates}
    assert by_id[with_prov["id"]]["scope"] == SCOPE_GLOBAL
    assert by_id[without["id"]]["scope"] == SCOPE_QUARANTINE
    assert planned["edges_shared_to_global"] == 1
    assert planned["edges_shared_to_quarantine"] == 1


def test_user_scope_without_owner_warns_and_quarantines():
    nodes = {item["id"]: item for item in (_node(1, "a"), _node(2, "b"))}
    edge = _edge(22, 1, 2, meta={"scope": "user"})
    updates, _, warnings = _plan_edges([edge], nodes, SOURCES)
    assert updates[0]["scope"] == SCOPE_QUARANTINE
    assert warnings["user_scope_without_owner"] == 1


def test_events_backfill_is_partial_and_idempotent():
    user = uuid.uuid4()
    events = [
        {
            "id": 1,
            "owner_id": None,
            "scope": None,
            "before": None,
            "after": {"owner_id": str(user), "metadata": {"scope": "user"}},
        },
        {
            "id": 2,
            "owner_id": None,
            "scope": None,
            "before": {"metadata": {"scope": "user"}},
            "after": {"metadata": {"scope": "global"}},
        },
        {
            "id": 3,
            "owner_id": str(user),
            "scope": "quarantine",
            "before": None,
            "after": {},
        },
    ]
    planned, updates = _plan_events(events, {"owner_id", "scope"})
    ids = {item["id"] for item in updates}
    assert 1 in ids
    assert 2 not in ids  # конфликт before/after → остаётся NULL
    assert 3 not in ids
    # NULL остаётся только у строки 2 (у строки 3 колонки уже заполнены).
    assert planned["events_left_null"] == 1
    # После заполнения повторный расчёт не даёт изменений.
    events[0].update(updates[0])
    planned2, updates2 = _plan_events(events, {"owner_id", "scope"})
    assert updates2 == []


def test_system_sources_read_from_config():
    sources = _system_sources()
    assert "self_model" in sources
    assert "azbuka" in sources
