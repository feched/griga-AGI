"""Блок 0.2: тесты trust, промоушена, unpromote, аудита и анонимизации."""

from __future__ import annotations

import uuid

import pytest

from griga.config import Config, PromotionConfig, TrustPolicy, load_config
from griga.graph.edge import (
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage


def _setup(users=2):
    storage = MemoryStorage()
    owner = uuid.uuid4()
    graph = KnowledgeGraph(
        storage, owner_id=owner, include_quarantine=True
    )
    source = graph.add_node(Node("s", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("t", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    contributors = [str(uuid.uuid4()) for _ in range(users)]
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"contributors": contributors},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config(), session_id="s1")
    return storage, graph, service, edge, contributors


def test_trust_policy_defaults_and_validation():
    cfg = load_config()
    assert cfg.trust.trust_threshold == 0.7
    assert cfg.trust.min_distinct_owners == 2
    assert cfg.trust.distinct_owner_weight == 0.5
    assert cfg.trust.conflict_penalty == 0.5
    assert cfg.promotion.auto_promote is True
    assert "self_model" in cfg.promotion.system_sources
    with pytest.raises(ValueError):
        TrustPolicy(min_distinct_owners=1)
    with pytest.raises(ValueError):
        TrustPolicy(trust_threshold=1.5)


def test_trust_counts_distinct_owners_not_sessions():
    storage, graph, service, edge, contributors = _setup(users=2)
    edge.metadata["contributors"] = [contributors[0], contributors[0]]
    trust, distinct, conflict = service.compute_trust(edge)
    assert distinct == 1 and trust == 0.5 and conflict is False
    edge.metadata["contributors"] = contributors
    trust, distinct, _ = service.compute_trust(edge)
    assert distinct == 2 and trust == 1.0


def test_auto_promotion_requires_two_distinct_owners():
    storage, graph, service, edge, contributors = _setup(users=1)
    service._maybe_auto_promote(edge)
    assert edge.effective_scope == SCOPE_QUARANTINE
    edge.metadata["contributors"] = [contributors[0], str(uuid.uuid4())]
    promoted = service._maybe_auto_promote(edge)
    assert promoted.effective_scope == SCOPE_GLOBAL
    assert promoted.origin == ORIGIN_PROMOTED
    assert promoted.metadata.get("promoted_from") == SCOPE_QUARANTINE
    actions = [event["action"] for event in storage.load_events(20)]
    assert "promote" in actions


def test_conflict_penalizes_trust_and_blocks_auto_promotion():
    storage, graph, service, edge, contributors = _setup(users=2)
    other = graph.add_node(Node("other", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    conflict = Edge(
        edge.source_id,
        other.id,
        RelationType.RELATED_TO,
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_USER,
    )
    storage.save_edge(conflict)
    trust, distinct, conflict_flag = service.compute_trust(edge)
    assert conflict_flag is True
    assert trust == 0.5
    service._maybe_auto_promote(edge)
    assert edge.effective_scope == SCOPE_QUARANTINE
    actions = [event["action"] for event in storage.load_events(20)]
    assert "trust_penalty" in actions


def test_config_policy_controls_promotion():
    storage, graph, service, edge, contributors = _setup(users=2)
    strict = Config(
        trust=TrustPolicy(min_distinct_owners=3),
        promotion=PromotionConfig(auto_promote=True),
    )
    strict_service = EdgeService(graph, strict, session_id="s1")
    strict_service._maybe_auto_promote(edge)
    assert edge.effective_scope == SCOPE_QUARANTINE

    manual_off = Config(
        trust=TrustPolicy(min_distinct_owners=2),
        promotion=PromotionConfig(auto_promote=False),
    )
    off_service = EdgeService(graph, manual_off, session_id="s1")
    off_service._maybe_auto_promote(edge)
    assert edge.effective_scope == SCOPE_QUARANTINE


def test_manual_promote_unpromote_and_anonymization():
    storage, graph, service, edge, contributors = _setup(users=2)
    edge.metadata.update(
        {
            "source": "сырая личная фраза",
            "session_id": "s1",
            "asserted_by": "user",
            "user_id": contributors[0],
            "owner_id": contributors[0],
            "retracted_by": "x",
            "negated_by": "y",
            "mirror_of": "z",
        }
    )
    storage.save_edge(edge)
    promoter = uuid.UUID(contributors[0])
    promoted = service.promote(edge.id, promoter_id=promoter, source="cli:promote")
    assert promoted.effective_scope == SCOPE_GLOBAL
    assert promoted.origin == ORIGIN_PROMOTED
    for key in ("source", "session_id", "asserted_by", "user_id", "owner_id", "mirror_of"):
        assert key not in promoted.metadata
    assert promoted.metadata.get("anonymized") is True
    assert promoted.metadata.get("promoted_by") == str(promoter)
    assert promoted.metadata.get("promoted_at")

    events = storage.load_events(20)
    promote_event = next(e for e in events if e["action"] == "promote")
    assert promote_event["owner_id"] == promoter
    assert promote_event["scope"] == SCOPE_GLOBAL
    assert promote_event["source"] == "cli:promote"

    restored = service.unpromote(edge.id, actor_id=promoter, source="cli:unpromote")
    assert restored.effective_scope == SCOPE_QUARANTINE
    assert any(e["action"] == "unpromote" for e in storage.load_events(20))
    with pytest.raises(ValueError):
        service.unpromote(edge.id, actor_id=promoter)


def test_system_edge_never_promoted():
    storage, graph, service, edge, contributors = _setup(users=2)
    edge.origin = ORIGIN_SYSTEM
    storage.save_edge(edge)
    with pytest.raises(ValueError):
        service.promote(edge.id, promoter_id=contributors[0])


def test_quarantine_candidates_returns_only_quarantine():
    storage, graph, service, edge, contributors = _setup(users=2)
    candidate_ids = [item.id for item in service.quarantine_candidates()]
    assert edge.id in candidate_ids
