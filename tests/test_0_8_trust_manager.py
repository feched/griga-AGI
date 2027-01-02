"""Блок 0.8: TrustManager, формулы, источники, аудит, trust != weight."""

from __future__ import annotations

import uuid

import pytest

from griga.config import Config, TrustPolicy, load_config
from griga.graph.edge import (
    ORIGIN_INFERRED,
    ORIGIN_LEGACY,
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SESSION,
    SCOPE_USER,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.graph.trust import TrustManager
from griga.storage.memory import MemoryStorage


def _setup(owner: uuid.UUID | None = None, include_quarantine: bool = True):
    storage = MemoryStorage()
    if owner is None:
        owner = uuid.uuid4()
    graph = KnowledgeGraph(
        storage,
        owner_id=owner,
        include_quarantine=include_quarantine,
        session_id="s1",
    )
    source = graph.add_node(
        Node("источник", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    target = graph.add_node(
        Node("цель", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    service = EdgeService(graph, load_config(), session_id="s1")
    return storage, graph, service, owner, source, target


def _user_edge(
    service: EdgeService,
    source: Node,
    target: Node,
    owner: uuid.UUID,
    *,
    weight: float = 0.5,
    metadata: dict | None = None,
) -> Edge:
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        weight=weight,
        owner_id=owner,
        metadata=dict(metadata or {}),
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    return service.add_edge(edge)


def test_initial_values_by_origin_and_sources():
    storage, graph, service, owner, source, target = _setup()
    tm = service.trust_manager
    assert isinstance(tm, TrustManager)
    assert tm.initial_trust(ORIGIN_SYSTEM) == 1.0
    assert tm.initial_trust(ORIGIN_USER) == 0.5
    assert tm.initial_trust(ORIGIN_LEGACY) == 0.5
    assert tm.initial_trust(ORIGIN_PROMOTED) == 0.8
    assert tm.initial_trust(ORIGIN_INFERRED) == 0.5

    system_edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    assert system_edge.metadata["trust"] == 1.0

    user_target = graph.add_node(
        Node("цель2", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    user_edge = Edge(
        source.id,
        user_target.id,
        RelationType.RELATED_TO,
        owner_id=owner,
        metadata={},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    service.add_edge(user_edge)
    assert user_edge.metadata["trust"] == 0.5

    # Остальные origin-классы через on_edge_created (без ACL-шума).
    index = 3
    for origin in (ORIGIN_LEGACY, ORIGIN_PROMOTED, ORIGIN_INFERRED):
        extra_target = graph.add_node(
            Node(
                f"доп{index}",
                scope=SCOPE_GLOBAL,
                origin=ORIGIN_SYSTEM,
            )
        )
        index += 1
        edge = Edge(
            source.id,
            extra_target.id,
            RelationType.RELATED_TO,
            metadata={},
            scope=SCOPE_USER if origin != ORIGIN_PROMOTED else SCOPE_GLOBAL,
            origin=origin,
            owner_id=owner if origin != ORIGIN_PROMOTED else None,
        )
        storage.save_edge(edge)
        tm.on_edge_created(edge)
        assert edge.metadata["trust"] == tm.initial_trust(origin), origin

    for key, expected in (
        ("origin:system", 1.0),
        ("origin:user", 0.5),
        ("origin:legacy", 0.5),
        ("origin:promoted", 0.8),
        ("origin:inferred", 0.5),
        (f"user:{owner}", 0.5),
    ):
        assert tm.ensure_source(key) == expected
        assert tm.source_trust(key) == expected


def test_user_node_untouched_and_trust_not_in_nodes():
    storage, graph, service, owner, source, target = _setup()
    assert graph.find_user_node(owner) is None
    edge = _user_edge(service, source, target, owner)
    service.trust_manager.report_conflict(edge, reason="test")
    assert graph.find_user_node(owner) is None
    for node in storage.nodes.values():
        assert "trust" not in (node.metadata or {})
        assert node.node_type is not NodeType.USER


def test_compute_trust_02_compatibility_and_conflict():
    storage, graph, service, owner, source, target = _setup()
    one = uuid.uuid4()
    two = [str(uuid.uuid4()), str(uuid.uuid4())]
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"contributors": [str(one)]},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(edge)
    trust, distinct, conflict = service.compute_trust(edge)
    assert (trust, distinct, conflict) == (0.5, 1, False)
    edge.metadata["contributors"] = two
    trust, distinct, conflict = service.compute_trust(edge)
    assert (trust, distinct, conflict) == (1.0, 2, False)
    assert edge.metadata["trust"] == 1.0

    other = graph.add_node(
        Node("другой", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    storage.save_edge(
        Edge(
            source.id,
            other.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_USER,
        )
    )
    trust, distinct, conflict = service.compute_trust(edge)
    assert conflict is True and distinct == 2 and trust == 0.5
    edge.metadata["contributors"] = [two[0]]
    trust, distinct, conflict = service.compute_trust(edge)
    assert conflict is True and distinct == 1 and trust == 0.25


def test_conflict_multiplies_idempotently_and_audits():
    storage, graph, service, owner, source, target = _setup()
    edge = _user_edge(service, source, target, owner)
    before_weight = edge.weight
    change = service.trust_manager.report_conflict(
        edge, reason="negated", source="test:negate"
    )
    assert change is not None
    assert change.before == 0.5 and change.after == 0.25
    assert edge.metadata["trust"] == 0.25
    assert edge.metadata["conflict"] is True
    assert edge.weight == before_weight
    assert service.trust_manager.source_trust(f"user:{owner}") == 0.25
    assert service.trust_manager.source_trust("origin:user") == 0.25

    events_before = len(storage.events)
    again = service.trust_manager.report_conflict(
        edge, reason="negated", source="test:negate"
    )
    assert again is None
    assert edge.metadata["trust"] == 0.25
    assert len(storage.events) == events_before

    events = storage.load_events(20)
    trust_events = [e for e in events if e["action"] == "trust_change"]
    assert len(trust_events) == 1
    event = trust_events[0]
    assert event["entity_type"] == "edge"
    assert event["entity_id"] == str(edge.id)
    assert event["before"]["trust"] == 0.5
    assert event["after"]["trust"] == 0.25
    assert event["after"]["reason"] == "negated"
    assert event["after"]["origin"] == ORIGIN_USER
    assert event["after"]["conflict"] is True
    assert event["after"]["distinct_owners"] == 1
    assert f"user:{owner}" in event["after"]["source_keys"]
    assert event["scope"] == SCOPE_USER
    assert event["source"] == "test:negate"


def test_confirmation_only_by_new_owner_not_repeats():
    storage, graph, service, owner, source, target = _setup()
    edge = _user_edge(service, source, target, owner)
    assert edge.metadata["trust"] == 0.5
    assert service.trust_manager.source_trust(f"user:{owner}") == 0.5
    assert service.trust_manager.source_trust("origin:user") == 0.5

    # Повтор того же владельца — no-op.
    assert service.trust_manager.on_confirmation(edge, owner) is None
    assert edge.metadata["trust"] == 0.5
    assert service.trust_manager.source_trust(f"user:{owner}") == 0.5

    second = uuid.uuid4()
    change = service.trust_manager.on_confirmation(
        edge, second, source="edge_service:add"
    )
    assert change is not None
    assert change.before == 0.5 and change.after == 1.0
    assert edge.metadata["trust"] == 1.0
    assert edge.metadata["distinct_owners"] == 2
    assert service.trust_manager.source_trust(f"user:{second}") == 0.75
    assert service.trust_manager.source_trust("origin:user") == 0.75
    assert service.trust_manager.source_trust(f"user:{owner}") == 0.5

    # Повтор нового владельца — no-op без событий.
    events_before = len(storage.events)
    assert service.trust_manager.on_confirmation(edge, second) is None
    assert len(storage.events) == events_before
    assert edge.metadata["trust"] == 1.0

    # Третий владелец не поднимает выше 1.0.
    third = uuid.uuid4()
    service.trust_manager.on_confirmation(edge, third)
    assert edge.metadata["trust"] == 1.0
    assert edge.metadata["distinct_owners"] == 3


def test_same_owner_different_sessions_is_not_distinct():
    storage, graph, service, owner, source, target = _setup()
    edge = _user_edge(service, source, target, owner)
    graph.session_id = "s2"
    graph2 = KnowledgeGraph(
        storage, owner_id=owner, include_quarantine=True, session_id="s2"
    )
    service2 = EdgeService(graph2, load_config(), session_id="s2")
    candidate = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    service2.add_edge(candidate)
    assert len(service.distinct_owners(edge)) == 1
    assert edge.metadata["trust"] == 0.5


def test_mirror_is_projection_and_not_owner():
    storage, graph, service, owner, source, target = _setup()
    canonical = _user_edge(service, source, target, owner)
    mirror = service.ensure_mirror(
        canonical, scope=SCOPE_SESSION, owner_id=owner
    )
    assert mirror.is_mirror
    assert service.trust_manager.trust_of(mirror) == 0.5
    assert f"user:{owner}" in service.trust_manager.source_keys_for(mirror)
    other = uuid.uuid4()
    assert service.trust_manager.on_confirmation(mirror, other) is None
    assert service.trust_manager.source_trust(f"user:{other}") == 0.5
    assert service.trust_manager.report_conflict(
        mirror, reason="test"
    ) is not None
    assert canonical.metadata["trust"] == 0.25
    assert mirror.metadata["trust"] == 0.25


def test_system_and_promoted_trust_rules():
    storage, graph, service, owner, source, target = _setup()
    system_edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    assert system_edge.metadata["trust"] == 1.0
    assert service.trust_manager.report_conflict(
        system_edge, reason="test"
    ) is None
    assert service.trust_manager.on_confirmation(
        system_edge, uuid.uuid4()
    ) is None
    assert system_edge.metadata["trust"] == 1.0

    promoted = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"contributors": [str(uuid.uuid4()), str(uuid.uuid4())]},
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_PROMOTED,
    )
    storage.save_edge(promoted)
    trust, distinct, conflict = service.compute_trust(promoted)
    assert trust == 0.8 and distinct == 2 and conflict is False
    assert promoted.metadata["trust"] == 0.8
    change = service.trust_manager.report_conflict(promoted, reason="test")
    assert change is not None and change.after == 0.4
    assert promoted.metadata["trust"] == 0.4


def test_unpromoted_legacy_initial_and_inferred_metadata():
    storage, graph, service, owner, source, target = _setup()
    inferred = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"inferred": True},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
        owner_id=owner,
    )
    assert service.trust_manager.trust_origin(inferred) == ORIGIN_INFERRED
    assert service.trust_manager.trust_of(inferred) == 0.5
    assert service.trust_manager.ensure_edge_trust(inferred) == 0.5
    assert inferred.metadata["trust"] == 0.5


def test_trust_is_not_weight_even_when_update_weight_is_forbidden(
    monkeypatch,
):
    storage, graph, service, owner, source, target = _setup()
    edge = _user_edge(service, source, target, owner, weight=0.7)
    original_weight = edge.weight

    def fail(*args, **kwargs):
        raise AssertionError("trust must not call update_weight")

    monkeypatch.setattr(service, "update_weight", fail)
    monkeypatch.setattr(graph, "update_edge_weight", fail)
    service.trust_manager.on_confirmation(edge, uuid.uuid4())
    service.trust_manager.report_conflict(edge, reason="test")
    assert edge.weight == original_weight
    assert "weight" not in edge.metadata


def test_legacy_no_owner_report_conflict_is_noop():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    source = graph.add_node(
        Node("с", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    target = graph.add_node(
        Node("т", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_LEGACY,
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config())
    assert service.trust_manager.report_conflict(edge, reason="test") is None
    assert service.trust_manager.on_confirmation(edge, uuid.uuid4()) is None
    assert not any(
        event["action"] == "trust_change" for event in storage.events
    )
    assert edge.metadata.get("trust") is None
    # Новое легаси-ребро без владельца тоже не получает trust-записей.
    other_target = graph.add_node(
        Node("т2", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    legacy_new = service.add_edge(
        Edge(
            source.id,
            other_target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_LEGACY,
        )
    )
    assert legacy_new.metadata.get("trust") is None
    assert service.trust_manager.trust_of(legacy_new) == 0.5


def test_proposed_initial_trust_is_not_hardcoded_in_service():
    storage, graph, service, owner, source, target = _setup()
    custom = Config(trust=TrustPolicy(initial_user=0.6))
    custom_service = EdgeService(graph, custom, session_id="s1")
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
        owner_id=owner,
    )
    custom_service.add_edge(edge)
    assert edge.metadata["trust"] == 0.6
    assert custom_service.trust_manager.source_trust(f"user:{owner}") == 0.6
