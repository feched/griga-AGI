"""Блок 0.7 (P3): частная vs общая рефлексия, агрегаты, ACL/карантин."""

from __future__ import annotations

import inspect
import json
import re
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, ReflectionConfig
from griga.graph.edge import Edge, ScopeViolationError
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.reflection.aggregates import (
    AGGREGATE_NODE_NAME,
    GENERAL_NODE_NAME,
    AggregateStore,
    GeneralReflection,
    build_aggregate_delta,
    load_aggregate_snapshot,
    record_reflection_aggregate,
    run_general_reflection,
)
from griga.reflection.dream import DreamReplay
from griga.reflection.gestalt import (
    apply_trace_to_gestalts,
    list_gestalts,
    open_gestalt,
)
from griga.reflection.models import (
    AGGREGATE_KIND,
    AGGREGATE_SCHEMA,
    GENERAL_KIND,
    GENERAL_SCHEMA,
    AggregateDelta,
    AggregateSnapshot,
    DreamReport,
    Gestalt,
    MomentReport,
    gestalt_dedup_key,
)
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader
from griga.tracing.builder import AnswerTrace, TraceClaim
from griga.tracing.marks import is_service_node
from griga.tracing.service import AnswerTraceWriter

UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]
UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def _config(**reflection) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        reflection=ReflectionConfig(**reflection) if reflection else ReflectionConfig(),
    )


def _trace(owner, session, claims, *, turn_id=0):
    return AnswerTrace(
        owner_id=owner,
        session_id=session,
        scope="user",
        turn_id=turn_id,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=len(claims),
        claims_supported=sum(
            1 for item in claims if item.verdict in {"supported", "soft"}
        ),
        claims_unsupported=sum(
            1
            for item in claims
            if item.verdict
            in {"unsupported", "contradicted", "dropped", "unverified"}
        ),
        claims_contradicted=sum(
            1 for item in claims if item.verdict == "contradicted"
        ),
        claims_soft=sum(1 for item in claims if item.verdict == "soft"),
        claims_dropped=sum(1 for item in claims if item.verdict == "dropped"),
        has_unsupported=any(
            item.verdict
            in {"unsupported", "contradicted", "dropped", "unverified"}
            for item in claims
        ),
        epistemic_counts=(("know", 2), ("suppose", 1), ("unknown", 3)),
        claims=tuple(claims),
    )


def _closed_gestalt(owner, reason, seed):
    return Gestalt(
        gestalt_id="sha256:" + seed * 64,
        owner_id=owner,
        dedup_key="sha256:" + seed * 64,
        status="closed",
        closed_reason=reason,
        opened_at=START.isoformat(),
        last_seen_at=START.isoformat(),
        closed_at=START.isoformat(),
    )


def test_build_aggregate_delta_counts_and_anonymity():
    owner = uuid.uuid4()
    edge = uuid.uuid4()
    claims = (
        TraceClaim(
            claim_hash="sha256:" + "1" * 64,
            edge_ids=(edge,),
            relation="is_a",
            verdict="supported",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "2" * 64,
            edge_ids=(edge,),
            relation="part_of",
            verdict="soft",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "3" * 64,
            edge_ids=(edge,),
            relation="related_to",
            verdict="unsupported",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "4" * 64,
            edge_ids=(edge,),
            relation="is_a",
            verdict="contradicted",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "5" * 64,
            edge_ids=(edge,),
            relation="is_a",
            verdict="dropped",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "6" * 64,
            edge_ids=(edge,),
            relation="is_a",
            verdict="unverified",
            source="symbolic",
        ),
    )
    trace = _trace(owner, "s-agg", claims)
    delta = build_aggregate_delta(
        turns=3,
        traces=[trace],
        moment_reports=[
            MomentReport(opened=("g1",), closed=("g2",))
        ],
        dream_reports=[
            DreamReport(
                owner_id=str(owner),
                session_id="s-agg",
                reason="idle",
                gestalts_opened=1,
                gestalts_closed=1,
                edges_reinforced=2,
                edges_softened=1,
            )
        ],
        closed_gestalts=[
            _closed_gestalt(owner, "resolved", "a"),
            _closed_gestalt(owner, "confirmed", "b"),
        ],
    )
    assert delta.turns == 3
    assert delta.claims_total == 6
    assert delta.claims_supported == 1
    assert delta.claims_soft == 1
    assert delta.claims_unsupported == 1
    assert delta.claims_contradicted == 1
    assert delta.claims_dropped == 1
    assert delta.claims_unverified == 1
    assert delta.epistemic_know == 2
    assert delta.epistemic_suppose == 1
    assert delta.epistemic_unknown == 3
    assert delta.gestalts_opened == 2
    assert delta.gestalts_closed == 2
    assert delta.gestalts_resolved == 1
    assert delta.gestalts_confirmed == 1
    assert delta.dream_runs == 1
    assert delta.edges_reinforced == 2
    assert delta.edges_softened == 1
    verdicts = dict(delta.verdict_counts)
    assert verdicts == {
        "supported": 1,
        "soft": 1,
        "unsupported": 1,
        "contradicted": 1,
        "dropped": 1,
        "unverified": 1,
    }
    relations = dict(delta.relation_counts)
    assert relations == {"is_a": 4, "part_of": 1, "related_to": 1}

    data = delta.to_dict()
    raw = json.dumps(data, ensure_ascii=False)
    assert "owner_id" not in data and "session_id" not in data
    assert "claim_hash" not in data and "text" not in data
    assert "sha256" not in raw
    assert UUID_RE.search(raw) is None
    assert "s-agg" not in raw
    restored = AggregateDelta.from_dict(data)
    assert restored == delta
    for broken in (
        "not-a-mapping",
        {"turns": -1},
        {"turns": True},
        {"verdict_counts": "x"},
        {"verdict_counts": [["ok", -1]]},
    ):
        with pytest.raises(ValueError, match="aggregate metadata is invalid"):
            AggregateDelta.from_dict(broken)  # type: ignore[arg-type]


def test_private_isolation_between_owners_and_scope_layers():
    storage = MemoryStorage()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    config = _config()
    graph_a = KnowledgeGraph(storage, owner_id=owner_a, session_id="s-a")
    graph_b = KnowledgeGraph(storage, owner_id=owner_b, session_id="s-b")
    edge_a = Edge(
        graph_a.add_node(
            Node("a1", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_a)
        ).id,
        graph_a.add_node(
            Node("a2", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_a)
        ).id,
        RelationType.IS_A,
        weight=0.5,
        scope="user",
        origin="user",
        owner_id=owner_a,
    )
    graph_a.add_edge(edge_a)
    node_b1 = graph_b.add_node(
        Node("b1", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_b)
    )
    node_b2 = graph_b.add_node(
        Node("b2", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner_b)
    )
    edge_b = Edge(
        node_b1.id,
        node_b2.id,
        RelationType.IS_A,
        weight=0.5,
        scope="user",
        origin="user",
        owner_id=owner_b,
    )
    graph_b.add_edge(edge_b)

    claim_a = TraceClaim(
        claim_hash="sha256:" + "a" * 64,
        edge_ids=(edge_a.id,),
        relation="is_a",
        verdict="unsupported",
        source="symbolic",
    )
    trace_a = _trace(owner_a, "s-a", (claim_a,))
    apply_trace_to_gestalts(
        graph_a,
        trace_a,
        owner_id=owner_a,
        session_id="s-a",
        turn_id=0,
        now=START,
        config=config,
    )
    open_gestalt(
        graph_b,
        owner_id=owner_b,
        dedup_key=gestalt_dedup_key(claim_hashes=("sha256:bb",)),
        claim_hashes=("sha256:bb",),
        session_id="s-b",
        turn_id=0,
        now=START,
        config=config,
    )
    assert len(list_gestalts(graph_a, owner_id=owner_a)) == 1
    assert list_gestalts(graph_a, owner_id=owner_b) == []
    assert len(list_gestalts(graph_b, owner_id=owner_b)) == 1
    assert all(
        node.owner_id == owner_a and node.scope == "user"
        for node in list_gestalts(graph_a, owner_id=owner_a)
    )
    # Сон-реплей A ссылается на ребро B, но граф A его не видит и не меняет.
    claim_cross = TraceClaim(
        claim_hash="sha256:" + "c" * 64,
        edge_ids=(edge_b.id,),
        relation="is_a",
        verdict="supported",
        source="symbolic",
    )
    writer = AnswerTraceWriter(graph_a, config)
    writer.write(_trace(owner_a, "s-a", (claim_cross,), turn_id=1))
    report = DreamReplay(graph_a, config).run(
        owner_id=owner_a, session_id="s-a", reason="explicit", now=START
    )
    assert report is not None
    assert edge_b.weight == pytest.approx(0.5)
    assert storage.edges[edge_b.id].weight == pytest.approx(0.5)
    assert edge_a.weight == pytest.approx(0.5)

    # self/quarantine не читаются без явных флагов и не промоутятся.
    system_graph = KnowledgeGraph(storage, owner_id=None)
    self_node = system_graph.add_node(
        Node(
            "self_gest",
            NodeType.EVENT,
            metadata={"kind": "gestalt", "service": False},
            owner_id=owner_a,
            scope="self",
            origin="inferred",
        )
    )
    quarantine_node = system_graph.add_node(
        Node(
            "quarantine_gest",
            NodeType.EVENT,
            metadata={"kind": "gestalt", "service": False},
            owner_id=None,
            scope="quarantine",
            origin="inferred",
        )
    )
    graph_reset = KnowledgeGraph(storage, owner_id=owner_a, session_id="s-a")
    visible_ids = {node.id for node in list_gestalts(graph_reset, owner_id=owner_a)}
    assert self_node.id not in visible_ids
    assert quarantine_node.id not in visible_ids
    assert storage.nodes[quarantine_node.id].scope == "quarantine"
    assert storage.nodes[quarantine_node.id].owner_id is None


def test_general_reflection_signature_and_snapshot_rules():
    params = list(inspect.signature(GeneralReflection.run).parameters)
    assert params == ["self", "snapshot", "now"]
    storage = MemoryStorage()
    config = _config()
    graph = KnowledgeGraph(storage, owner_id=None)
    with pytest.raises(TypeError):
        GeneralReflection(config).run(graph)  # type: ignore[arg-type]
    empty = AggregateSnapshot()
    report = GeneralReflection(config).run(empty)
    assert report.buckets == 0
    assert report.ratios == {}
    assert report.top_relation_code is None
    assert report.event_id is None
    assert all(value == 0 for value in report.totals.values())

    snapshot = AggregateSnapshot(
        buckets=2,
        updated_at=START.isoformat(),
        delta=AggregateDelta(
            claims_total=3,
            claims_supported=1,
            verdict_counts=(("is_a", 2), ("part_of", 2)),
            relation_counts=(("is_a", 2), ("part_of", 2)),
        ),
    )
    report2 = GeneralReflection(config).run(snapshot)
    assert report2.buckets == 2
    assert report2.bucket_updated_at == START.isoformat()
    assert report2.top_relation_code == "is_a"
    assert report2.ratios["claims_supported"] == 0.3333
    assert report2.event_id is None


def test_aggregate_store_record_merge_and_spy_nodes_not_read():
    owner = uuid.uuid4()
    config = _config()
    storage = MemoryStorage()
    user_graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-u")
    delta1 = AggregateDelta(
        turns=1,
        claims_total=2,
        claims_supported=1,
        verdict_counts=(("supported", 1),),
        relation_counts=(("is_a", 1),),
    )
    node = record_reflection_aggregate(
        user_graph, delta1, config=config, now=START
    )
    assert node.name == AGGREGATE_NODE_NAME
    assert node.node_type is NodeType.EVENT
    assert node.owner_id is None
    assert node.scope == "global"
    assert node.origin == "inferred"
    metadata = node.metadata
    assert metadata["schema"] == AGGREGATE_SCHEMA
    assert metadata["kind"] == AGGREGATE_KIND
    assert metadata["service"] is True
    assert metadata["source"] == "reflection"
    assert metadata["owner_id"] is None
    assert metadata["scope"] == "global"
    assert metadata["origin"] == "inferred"
    assert metadata["buckets"] == 1
    assert metadata["updated_at"] == START.isoformat()
    assert metadata["counters"]["turns"] == 1
    assert is_service_node(node) is True

    delta2 = AggregateDelta(
        turns=2,
        claims_total=1,
        claims_contradicted=1,
        relation_counts=(("part_of", 1),),
    )
    later = START + timedelta(minutes=5)
    node2 = AggregateStore(user_graph, config).record(delta2, now=later)
    assert node2.id == node.id
    assert node2.metadata["updated_at"] == later.isoformat()
    assert node2.metadata["counters"]["turns"] == 3
    assert node2.metadata["counters"]["claims_total"] == 3
    buckets = [
        item
        for item in storage.nodes.values()
        if item.name == AGGREGATE_NODE_NAME
    ]
    assert len(buckets) == 1
    snapshot = load_aggregate_snapshot(user_graph, config=config)
    assert snapshot.buckets == 1
    assert snapshot.updated_at == later.isoformat()
    assert snapshot.delta.turns == 3
    assert snapshot.delta.claims_total == 3
    assert dict(snapshot.delta.relation_counts) == {"is_a": 1, "part_of": 1}

    class _Spy:
        def __init__(self, owner_id, scope):
            self.owner_id = owner_id
            self.scope = scope
            self.node_type = NodeType.EVENT
            self.name = "spy"
            self.id = uuid.uuid4()

        @property
        def metadata(self):
            raise AssertionError("metadata must not be read")

    system_graph = KnowledgeGraph(storage, owner_id=None)
    system_graph.nodes[uuid.uuid4()] = _Spy(owner, "user")
    system_graph.nodes[uuid.uuid4()] = _Spy(None, "quarantine")
    system_graph.nodes[uuid.uuid4()] = _Spy(None, "self")
    snapshot2 = load_aggregate_snapshot(system_graph, config=config)
    assert snapshot2.buckets == 1
    assert snapshot2.delta.turns == 3


def test_acl_user_graph_cannot_write_global_inferred():
    owner = uuid.uuid4()
    storage = MemoryStorage()
    user_graph = KnowledgeGraph(storage, owner_id=owner)
    with pytest.raises(ScopeViolationError):
        user_graph.add_node(
            Node(
                "bad_global",
                NodeType.EVENT,
                scope="global",
                origin="inferred",
                owner_id=None,
            )
        )
    # Системный безвладельческий контекст пишет global+inferred без ошибки.
    system_graph = KnowledgeGraph(storage, owner_id=None, system_context=True)
    good = system_graph.add_node(
        Node(
            "good_global",
            NodeType.EVENT,
            scope="global",
            origin="inferred",
            owner_id=None,
        )
    )
    assert good.scope == "global" and good.owner_id is None


def test_run_general_reflection_writes_service_node_and_respects_flag():
    owner = uuid.uuid4()
    config = _config()
    storage = MemoryStorage()
    user_graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-g")
    record_reflection_aggregate(
        user_graph,
        AggregateDelta(
            turns=1,
            claims_total=2,
            claims_supported=1,
            relation_counts=(("is_a", 1),),
        ),
        config=config,
        now=START,
    )
    report = run_general_reflection(user_graph, config, now=START)
    assert report.buckets == 1
    assert report.event_id is not None
    assert report.top_relation_code == "is_a"
    nodes = [
        node
        for node in storage.nodes.values()
        if node.name == GENERAL_NODE_NAME
    ]
    assert len(nodes) == 1
    node = nodes[0]
    assert node.owner_id is None
    assert node.scope == "global"
    assert node.origin == "inferred"
    metadata = node.metadata
    assert metadata["schema"] == GENERAL_SCHEMA
    assert metadata["kind"] == GENERAL_KIND
    assert metadata["service"] is True
    assert metadata["source"] == "reflection"
    assert metadata["scope"] == "global"
    assert metadata["buckets"] == 1
    assert metadata["top_relation_code"] == "is_a"
    assert metadata["updated_at"] == START.isoformat()
    assert "totals" in metadata and "ratios" in metadata
    assert is_service_node(node) is True
    serialized = json.dumps(metadata, ensure_ascii=False)
    assert "owner_id" not in json.dumps(metadata.get("totals", {}))
    assert "session_id" not in metadata
    assert UUID_RE.search(serialized) is None
    # Сервисные узлы не попадают в видимые/активацию.
    system_graph = KnowledgeGraph(storage, owner_id=None)
    visible = system_graph.find_visible_node(
        GENERAL_NODE_NAME, NodeType.EVENT
    )
    assert visible is None
    spreader = Spreader(system_graph, config)
    assert spreader.initialize([node]) == {}

    # Повторный запуск обновляет тот же узел, не плодит.
    report2 = run_general_reflection(
        user_graph, config, now=START + timedelta(minutes=1)
    )
    nodes2 = [
        item
        for item in storage.nodes.values()
        if item.name == GENERAL_NODE_NAME
    ]
    assert len(nodes2) == 1
    assert nodes2[0].metadata["updated_at"] == (
        START + timedelta(minutes=1)
    ).isoformat()
    assert report2.event_id == report.event_id

    # general_enabled=False — только отчёт, без записи узла.
    storage_off = MemoryStorage()
    graph_off = KnowledgeGraph(storage_off, owner_id=owner, session_id="s-off")
    record_reflection_aggregate(
        graph_off,
        AggregateDelta(turns=1),
        config=_config(general_enabled=False),
        now=START,
    )
    report_off = run_general_reflection(
        graph_off, _config(general_enabled=False), now=START
    )
    assert report_off.event_id is None
    assert not any(
        item.name == GENERAL_NODE_NAME
        for item in storage_off.nodes.values()
    )


def test_reflection_aggregate_delta_is_pure_and_contains_no_ids():
    from griga.dialogue import Dialogue

    owner = uuid.uuid4()
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-d")
    dialogue = Dialogue(
        graph,
        _config(),
        owner_id=owner,
        session_id="s-d",
        learning=False,
    )
    delta = dialogue.reflection_aggregate_delta()
    assert delta is not None
    data = delta.to_dict()
    raw = json.dumps(data, ensure_ascii=False)
    assert UUID_RE.search(raw) is None
    assert "owner_id" not in data and "session_id" not in data
    legacy = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), _config(), learning=False
    )
    assert legacy.reflection_aggregate_delta() is None
