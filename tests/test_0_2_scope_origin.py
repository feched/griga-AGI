"""Блок 0.2: тесты scope/origin, слоёв и правил миграции."""

from __future__ import annotations

import uuid

from griga.graph.edge import (
    ORIGIN_LEGACY,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SELF,
    SCOPE_USER,
    VALID_ORIGINS,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from scripts.migrate_0_2 import _plan_edges, _plan_events, _plan_nodes


def test_effective_scope_column_then_metadata_then_default():
    user = uuid.uuid4()
    edge = Edge(uuid.uuid4(), uuid.uuid4(), RelationType.RELATED_TO, metadata={"scope": SCOPE_USER})
    assert edge.effective_scope == SCOPE_USER
    edge.scope = SCOPE_QUARANTINE
    assert edge.effective_scope == SCOPE_QUARANTINE
    default = Edge(uuid.uuid4(), uuid.uuid4(), RelationType.RELATED_TO, owner_id=user)
    assert default.effective_scope == SCOPE_USER
    global_edge = Edge(uuid.uuid4(), uuid.uuid4(), RelationType.RELATED_TO)
    assert global_edge.effective_scope == SCOPE_GLOBAL


def test_origin_constants_and_valid_origins():
    assert VALID_ORIGINS == {
        "system",
        "legacy",
        "user",
        "promoted",
        "inferred",
    }
    assert ORIGIN_SYSTEM != ORIGIN_LEGACY != ORIGIN_USER


def test_memory_storage_filters_quarantine_and_self():
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    global_node = graph.add_node(Node("g", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    other = graph.add_node(Node("o", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    storage.save_edge(
        Edge(
            global_node.id,
            other.id,
            RelationType.RELATED_TO,
            scope=SCOPE_QUARANTINE,
            origin=ORIGIN_USER,
        )
    )
    storage.save_edge(
        Edge(
            global_node.id,
            other.id,
            RelationType.RELATED_TO,
            scope=SCOPE_SELF,
            origin=ORIGIN_USER,
        )
    )
    storage.save_edge(
        Edge(
            global_node.id,
            other.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    default = storage.load_all_edges(user)
    assert len(default) == 1 and default[0].effective_scope == SCOPE_GLOBAL
    with_quarantine = storage.load_all_edges(user, include_quarantine=True)
    assert any(edge.effective_scope == SCOPE_QUARANTINE for edge in with_quarantine)
    with_self = storage.load_all_edges(user, include_self=True)
    assert any(edge.effective_scope == SCOPE_SELF for edge in with_self)


def test_migration_rules_nodes_and_edges():
    sources = {"self_model", "azbuka", "synonyms", "seed"}
    self_node = {"id": "-".join(["0"] * 8), "name": "Гриша", "type": "self", "owner_id": None, "metadata": {}, "scope": None, "origin": None}
    azbuka_node = {"id": "00000000-0000-0000-0000-000000000002", "name": "слово", "type": "concept", "owner_id": None, "metadata": {"azbuka": True}, "scope": None, "origin": None}
    user_node = {"id": "00000000-0000-0000-0000-000000000003", "name": "кошка", "type": "concept", "owner_id": uuid.uuid4(), "metadata": {}, "scope": None, "origin": None}
    updates, planned = _plan_nodes([self_node, azbuka_node, user_node], sources)
    scopes = {item["id"]: (item["scope"], item["origin"]) for item in updates}
    assert scopes[self_node["id"]] == ("global", "system")
    assert scopes[azbuka_node["id"]] == ("global", "system")
    assert scopes[user_node["id"]] == ("user", "legacy")
    assert planned["nodes_self_core_global_system"] == 2
    assert planned["nodes_user_scope"] == 1

    nodes_by_id = {item["id"]: dict(item) for item in [self_node, azbuka_node, user_node]}
    edges = [
        {"id": "00000000-0000-0000-0000-000000000010", "source_id": self_node["id"], "target_id": azbuka_node["id"], "relation_type": "is_a", "owner_id": None, "metadata": {"seed": "self_model"}, "scope": None, "origin": None},
        {"id": "00000000-0000-0000-0000-000000000011", "source_id": azbuka_node["id"], "target_id": user_node["id"], "relation_type": "related_to", "owner_id": None, "metadata": {"scope": "shared"}, "scope": None, "origin": None},
        {"id": "00000000-0000-0000-0000-000000000012", "source_id": azbuka_node["id"], "target_id": user_node["id"], "relation_type": "related_to", "owner_id": None, "metadata": {"scope": "shared", "source": "azbuka"}, "scope": None, "origin": None},
    ]
    edge_updates, edge_planned, warnings = _plan_edges(edges, nodes_by_id, sources)
    by_id = {item["id"]: (item["scope"], item["origin"]) for item in edge_updates}
    assert by_id[edges[0]["id"]] == ("global", "system")
    assert by_id[edges[1]["id"]] == ("quarantine", "legacy")
    assert by_id[edges[2]["id"]] == ("global", "system")
    assert edge_planned["edges_self_core_global_system"] == 1
    assert edge_planned["edges_shared_to_global"] == 1
    assert edge_planned["edges_shared_to_quarantine"] == 1


def test_migration_events_partial_backfill():
    user = uuid.uuid4()
    events = [
        {"id": 1, "owner_id": None, "scope": None, "before": None, "after": {"owner_id": str(user), "metadata": {"scope": "user"}}},
        {"id": 2, "owner_id": None, "scope": None, "before": {"metadata": {"scope": "user"}}, "after": {"metadata": {"scope": "global"}}},
        {"id": 3, "owner_id": None, "scope": None, "before": None, "after": {}},
    ]
    planned, updates = _plan_events(events, {"owner_id", "scope"})
    by_id = {item["id"]: item for item in updates}
    assert by_id[1]["owner_id"] == str(user)
    assert by_id[1]["scope"] == "user"
    assert 2 not in by_id  # конфликт before/after → остаётся NULL
    assert 3 not in by_id
    assert planned["events_owner_backfilled"] == 1
    assert planned["events_scope_backfilled"] == 1
    assert planned["events_left_null"] == 2


def test_new_shared_is_not_written_via_service():
    from griga.config import load_config
    from griga.graph.edge_service import EdgeService

    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user, session_id="s1")
    source = graph.add_node(Node("s", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("t", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    service = EdgeService(graph, load_config(), session_id="s1")
    edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            metadata={"scope": "shared"},
            scope="shared",
            origin=ORIGIN_USER,
        )
    )
    assert edge.effective_scope in {SCOPE_QUARANTINE, SCOPE_GLOBAL}
    assert edge.effective_scope != "shared"
    assert edge.origin == ORIGIN_USER
