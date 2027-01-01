"""Блок 0.8: промоушен, согласие, 3 именованных теста дополнений DoD."""

from __future__ import annotations

import uuid

import pytest

from griga.config import Config, PromotionConfig, TrustPolicy, load_config
from griga.graph.edge import (
    ORIGIN_LEGACY,
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_USER,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage


def _setup(owner: uuid.UUID | None = None, config: Config | None = None):
    storage = MemoryStorage()
    if owner is None:
        owner = uuid.uuid4()
    graph = KnowledgeGraph(
        storage,
        owner_id=owner,
        include_quarantine=True,
        session_id="s1",
    )
    source = graph.add_node(
        Node("субъект", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    target = graph.add_node(
        Node("объект", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    service = EdgeService(
        graph, config or load_config(), session_id="s1"
    )
    return storage, graph, service, owner, source, target


def _quarantine(
    service: EdgeService,
    source: Node,
    target: Node,
    contributors: list[str],
    *,
    consent: bool | None = True,
    metadata: dict | None = None,
    relation: RelationType = RelationType.RELATED_TO,
) -> Edge:
    meta = {"contributors": list(contributors)}
    if consent is not None:
        meta["consent"] = consent
    if metadata:
        meta.update(metadata)
    edge = Edge(
        source.id,
        target.id,
        relation,
        metadata=meta,
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    return service.add_edge(edge)


def test_0_8_untrusted_source_not_in_general():
    """Именованный: недоверенный источник не попадает в general."""
    # Подкейс 1: один owner_id (trust=0.5 < 0.7, distinct=1 < 2).
    storage, graph, service, owner, source, target = _setup()
    edge = _quarantine(
        service, source, target, [str(owner)], consent=True
    )
    assert edge.effective_scope == SCOPE_QUARANTINE
    assert edge.origin == ORIGIN_USER
    assert edge.metadata["trust"] == 0.5
    assert edge.metadata["distinct_owners"] == 1
    actions = [event["action"] for event in storage.load_events(50)]
    assert "promote" not in actions
    assert edge.effective_scope == SCOPE_QUARANTINE

    # Подкейс 2: trust ниже порога при 2 владельцах (вес 0.2 -> 0.4).
    storage2, graph2, _, owner2, source2, target2 = _setup()
    low_cfg = Config(
        trust=TrustPolicy(distinct_owner_weight=0.2),
        promotion=PromotionConfig(auto_promote=True),
    )
    service_low = EdgeService(graph2, low_cfg, session_id="s1")
    other_owner = uuid.uuid4()
    edge_low = _quarantine(
        service_low,
        source2,
        target2,
        [str(owner2), str(other_owner)],
        consent=True,
    )
    assert edge_low.metadata["distinct_owners"] == 2
    assert edge_low.metadata["trust"] == 0.4
    assert edge_low.effective_scope == SCOPE_QUARANTINE
    assert "promote" not in [
        event["action"] for event in storage2.load_events(50)
    ]

    # Подкейс 3: активный конфликт блокирует промоушен.
    storage3, graph3, service3, owner3, source3, target3 = _setup()
    conflict_target = graph3.add_node(
        Node("конфликт", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    graph3.add_edge(
        Edge(
            source3.id,
            conflict_target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    edge_conflict = _quarantine(
        service3,
        source3,
        target3,
        [str(owner3), str(uuid.uuid4())],
        consent=True,
    )
    actions3 = [event["action"] for event in storage3.load_events(50)]
    assert "trust_penalty" in actions3
    assert "promote" not in actions3
    assert edge_conflict.effective_scope == SCOPE_QUARANTINE
    assert edge_conflict.metadata["trust"] == 0.5


def test_0_8_trusted_source_promoted_to_global():
    """Именованный: доверенный попадает -> global/promoted/trust 0.8."""
    storage, graph, service, owner, source, target = _setup()
    edge = _quarantine(
        service,
        source,
        target,
        [str(owner)],
        consent=True,
        metadata={"source": "сырая личная фраза", "session_id": "s1"},
    )
    second = uuid.uuid4()
    change = service.trust_manager.on_confirmation(
        edge, second, source="edge_service:add"
    )
    assert change is not None
    assert edge.metadata["trust"] == 1.0
    assert edge.metadata["distinct_owners"] == 2

    promoted = service._maybe_auto_promote(edge)
    assert promoted.effective_scope == SCOPE_GLOBAL
    assert promoted.origin == ORIGIN_PROMOTED
    assert promoted.metadata["trust"] == 0.8
    assert promoted.metadata["promoted_from"] == SCOPE_QUARANTINE
    # Анонимизация 0.2 сохранена, trust остаётся в whitelist.
    assert "source" not in promoted.metadata
    assert "session_id" not in promoted.metadata
    assert "contributors" not in promoted.metadata
    assert promoted.metadata.get("anonymized") is True

    events = storage.load_events(50)
    actions = [event["action"] for event in events]
    assert "promote" in actions
    assert "trust_change" in actions
    promote_event = next(
        event for event in events if event["action"] == "promote"
    )
    assert promote_event["after"]["trust"] == 0.8
    assert promote_event["after"]["consent"] is True
    assert promote_event["after"]["consent_source"] == "metadata"
    trust_event = next(
        event
        for event in events
        if event["action"] == "trust_change"
        and event["after"].get("reason") == "promote"
    )
    assert trust_event["after"]["trust"] == 0.8
    assert trust_event["before"]["trust"] == 1.0


def test_0_8_new_user_starts_trust_05_and_changes():
    """Именованный: новый пользователь trust=0.5 — стартовый дефолт, живёт."""
    storage, graph, service, owner, source, target = _setup()
    tm = service.trust_manager
    assert tm.ensure_source(f"user:{owner}") == 0.5
    assert tm.source_trust(f"user:{owner}") == 0.5

    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        weight=0.4,
        owner_id=owner,
        metadata={},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    service.add_edge(edge)
    assert edge.metadata["trust"] == 0.5
    assert tm.source_trust(f"user:{owner}") == 0.5
    assert tm.source_trust("origin:user") == 0.5
    assert edge.weight == 0.4

    change = tm.report_conflict(edge, reason="test")
    assert change is not None
    assert edge.metadata["trust"] == 0.25
    assert tm.source_trust(f"user:{owner}") == 0.25
    assert tm.source_trust("origin:user") == 0.25
    assert edge.weight == 0.4

    # Повтор того же владельца не меняет значения.
    assert tm.on_confirmation(edge, owner) is None
    assert edge.metadata["trust"] == 0.25
    assert tm.source_trust(f"user:{owner}") == 0.25

    # Подтверждение новым owner_id меняет trust/источник вверх.
    second = uuid.uuid4()
    confirm = tm.on_confirmation(edge, second)
    assert confirm is not None
    assert confirm.before == 0.25 and confirm.after == 0.5
    assert edge.metadata["trust"] == 0.5
    assert tm.source_trust(f"user:{second}") == 0.75
    assert tm.source_trust("origin:user") == 0.625
    assert edge.weight == 0.4

    events_before = len(storage.events)
    assert tm.on_confirmation(edge, second) is None
    assert len(storage.events) == events_before

    # Значение не константа: initial_user берётся из конфига.
    storage2, graph2, _, owner2, source2, target2 = _setup()
    custom_cfg = Config(trust=TrustPolicy(initial_user=0.6))
    custom_service = EdgeService(graph2, custom_cfg, session_id="s1")
    assert (
        custom_service.trust_manager.ensure_source(f"user:{owner2}") == 0.6
    )
    custom_edge = Edge(
        source2.id,
        target2.id,
        RelationType.RELATED_TO,
        owner_id=owner2,
        metadata={},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    custom_service.add_edge(custom_edge)
    assert custom_edge.metadata["trust"] == 0.6


def test_auto_promote_false_and_require_manual_confirm_block_auto():
    for promotion in (
        PromotionConfig(auto_promote=False),
        PromotionConfig(auto_promote=True, require_manual_confirm=True),
    ):
        storage, graph, service, owner, source, target = _setup(
            config=Config(promotion=promotion)
        )
        edge = _quarantine(
            service,
            source,
            target,
            [str(owner), str(uuid.uuid4())],
            consent=True,
        )
        assert edge.effective_scope == SCOPE_QUARANTINE
        assert "promote" not in [
            event["action"] for event in storage.load_events(50)
        ]
        promoted = service.promote(
            edge.id, promoter_id=owner, source="cli:promote"
        )
        assert promoted.effective_scope == SCOPE_GLOBAL
        assert promoted.origin == ORIGIN_PROMOTED
        assert promoted.metadata["trust"] == 0.8


def test_min_distinct_owners_three_blocks_two_owners():
    storage, graph, service, owner, source, target = _setup(
        config=Config(trust=TrustPolicy(min_distinct_owners=3))
    )
    edge = _quarantine(
        service,
        source,
        target,
        [str(owner), str(uuid.uuid4())],
        consent=True,
    )
    assert edge.effective_scope == SCOPE_QUARANTINE
    assert "promote" not in [
        event["action"] for event in storage.load_events(50)
    ]


def test_consent_tri_state_denied_absent_metadata():
    # consent=False: авто заблокировано, ручной без admin отказ.
    storage, graph, service, owner, source, target = _setup()
    edge = _quarantine(
        service,
        source,
        target,
        [str(owner), str(uuid.uuid4())],
        consent=False,
    )
    assert edge.effective_scope == SCOPE_QUARANTINE
    with pytest.raises(ValueError, match="consent denied"):
        service.promote(edge.id, promoter_id=owner)
    # admin обходит отказ (как админка 0.2).
    promoted = service.promote(
        edge.id, promoter_id=owner, admin=True, source="cli:promote"
    )
    assert promoted.origin == ORIGIN_PROMOTED
    assert promoted.metadata["trust"] == 0.8

    # consent отсутствует + 2 contributors -> совместимость 0.2.
    storage2, graph2, service2, owner2, source2, target2 = _setup()
    edge2 = _quarantine(
        service2,
        source2,
        target2,
        [str(owner2), str(uuid.uuid4())],
        consent=None,
    )
    assert edge2.effective_scope == SCOPE_GLOBAL
    assert edge2.origin == ORIGIN_PROMOTED
    promote_event = next(
        event
        for event in storage2.load_events(50)
        if event["action"] == "promote"
    )
    assert promote_event["after"]["consent_source"] == "contributors"

    # consent отсутствует + 1 contributor: ручной promote contributor'а
    # по-прежнему работает (0.2-семантика).
    storage3, graph3, service3, owner3, source3, target3 = _setup()
    edge3 = _quarantine(
        service3, source3, target3, [str(owner3)], consent=None
    )
    assert edge3.effective_scope == SCOPE_QUARANTINE
    manual = service3.promote(edge3.id, promoter_id=owner3)
    assert manual.origin == ORIGIN_PROMOTED
    assert manual.metadata["trust"] == 0.8


def test_system_edges_out_of_promotion_and_keep_trust_1():
    storage, graph, service, owner, source, target = _setup()
    system_edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"seed": "self_model"},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_SYSTEM,
    )
    storage.save_edge(system_edge)
    service.trust_manager.on_edge_created(system_edge)
    assert system_edge.origin == ORIGIN_SYSTEM
    assert system_edge.metadata["trust"] == 1.0
    assert system_edge.effective_scope == SCOPE_QUARANTINE
    service._maybe_auto_promote(system_edge)
    actions = [event["action"] for event in storage.load_events(50)]
    assert "promote" not in actions
    assert "trust_penalty" not in actions
    assert system_edge.effective_scope == SCOPE_QUARANTINE
    assert system_edge.metadata["trust"] == 1.0
    with pytest.raises(ValueError, match="system edge cannot be promoted"):
        service.promote(system_edge.id, promoter_id=owner)
    with pytest.raises(ValueError, match="system edge cannot be unpromoted"):
        service.unpromote(system_edge.id, actor_id=owner)


def test_conflict_blocks_auto_and_keeps_trust_penalty():
    storage, graph, service, owner, source, target = _setup()
    other_target = graph.add_node(
        Node("другой", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    graph.add_edge(
        Edge(
            source.id,
            other_target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    edge = _quarantine(
        service,
        source,
        target,
        [str(owner), str(uuid.uuid4())],
        consent=True,
    )
    assert edge.effective_scope == SCOPE_QUARANTINE
    assert edge.metadata["trust"] == 0.5
    actions = [event["action"] for event in storage.load_events(50)]
    assert "trust_penalty" in actions
    assert "promote" not in actions


def test_manual_promote_unpromote_02_rights_audit_and_trust():
    storage, graph, service, owner, source, target = _setup()
    edge = _quarantine(
        service,
        source,
        target,
        [str(owner)],
        consent=None,
        metadata={"source": "сырая фраза", "session_id": "s1"},
    )
    bob = uuid.uuid4()
    with pytest.raises(PermissionError):
        service.promote(edge.id, promoter_id=bob)

    promoted = service.promote(
        edge.id, promoter_id=owner, source="cli:promote"
    )
    assert promoted.effective_scope == SCOPE_GLOBAL
    assert promoted.origin == ORIGIN_PROMOTED
    assert promoted.metadata["trust"] == 0.8
    for key in ("source", "session_id", "asserted_by", "user_id"):
        assert key not in promoted.metadata
    events = storage.load_events(50)
    promote_event = next(
        event for event in events if event["action"] == "promote"
    )
    assert promote_event["owner_id"] == owner
    assert promote_event["scope"] == SCOPE_GLOBAL
    assert promote_event["source"] == "cli:promote"
    assert promote_event["after"]["trust"] == 0.8

    restored = service.unpromote(
        edge.id, actor_id=owner, source="cli:unpromote"
    )
    assert restored.effective_scope == SCOPE_QUARANTINE
    assert restored.origin == ORIGIN_LEGACY
    assert restored.metadata["trust"] == 0.5
    events = storage.load_events(50)
    assert any(event["action"] == "unpromote" for event in events)
    assert any(
        event["action"] == "trust_change"
        and event["after"].get("reason") == "unpromote"
        and event["after"]["trust"] == 0.5
        for event in events
    )
    with pytest.raises(ValueError):
        service.unpromote(edge.id, actor_id=owner)
