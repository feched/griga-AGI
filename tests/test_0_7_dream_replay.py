"""Блок 0.7 (P2): сон-реплей по answer_trace без генеративной модели."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, ReflectionConfig
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.reflection.dream import DreamDecision, DreamReplay, has_dream_replay
from griga.reflection.gestalt import (
    gestalt_dedup_key,
    list_gestalts,
    load_gestalt,
    open_gestalt,
)
from griga.reflection.models import gestalt_opaque_id
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace, TraceClaim
from griga.tracing.service import AnswerTraceWriter, list_answer_traces

UTC = timezone.utc
START = datetime(2026, 1,1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def _config(**reflection) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        reflection=ReflectionConfig(**reflection) if reflection else ReflectionConfig(),
    )


def _graph(owner, session="s-dream"):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id=session)
    return graph, storage


def _edge(graph, owner, weight=0.5, status="asserted", name="a"):
    left = graph.add_node(
        Node(
            f"узел_{name}_1",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        )
    )
    right = graph.add_node(
        Node(
            f"узел_{name}_2",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        )
    )
    edge = Edge(
        left.id,
        right.id,
        RelationType.IS_A,
        weight=weight,
        metadata={"label": "это", "scope": "user", "status": status},
        scope="user",
        origin="user",
        owner_id=owner,
    )
    graph.add_edge(edge)
    return edge


def _claim(edge_id=None, *, verdict="supported", source="symbolic", seed="a"):
    return TraceClaim(
        claim_hash="sha256:" + seed * 64,
        edge_ids=(edge_id,) if edge_id is not None else (),
        relation="is_a",
        verdict=verdict,
        source=source,
    )


def _write_trace(graph, config, owner, session_id, turn_id, claims, clock):
    trace = AnswerTrace(
        owner_id=owner,
        session_id=session_id,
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
        has_unsupported=any(
            item.verdict
            in {"unsupported", "contradicted", "dropped", "unverified"}
            for item in claims
        ),
        claims=tuple(claims),
    )
    node = AnswerTraceWriter(graph, config, clock=clock).write(trace)
    assert node is not None
    return node, trace


def _open_review_gestalt(graph, owner, config, session="s-dream", seed="zz"):
    node, status = open_gestalt(
        graph,
        owner_id=owner,
        dedup_key=gestalt_dedup_key(claim_hashes=("sha256:" + seed,)),
        claim_hashes=("sha256:" + seed,),
        relation="is_a",
        session_id=session,
        turn_id=0,
        now=START,
        config=config,
    )
    assert status == "created"
    return node


def test_supported_claim_boosts_weight_once_and_is_idempotent():
    owner = uuid.uuid4()
    config = _config()
    graph, storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.5)
    gesture_node = _open_review_gestalt(graph, owner, config)
    clock = FakeTimeProvider(START)
    _write_trace(
        graph,
        config,
        owner,
        "s-dream",
        0,
        [_claim(edge.id, verdict="supported")],
        clock,
    )
    engine = DreamReplay(graph, config, clock=clock)
    report = engine.run(
        owner_id=owner,
        session_id="s-dream",
        reason="explicit",
        now=START,
    )
    assert report is not None
    assert report.traces == 1
    assert report.claims_reviewed == 1
    assert report.edges_reinforced == 1
    assert report.gestalts_closed == 0
    assert edge.weight == pytest.approx(0.525, abs=1e-6)
    assert edge.status == "asserted"
    reviewed = load_gestalt(gesture_node)
    assert reviewed.status == "open"
    assert reviewed.reviews == 1
    assert reviewed.last_reviewed_at == START.isoformat()

    # Идемпотентность: повторный запуск возвращает тот же отчёт и не меняет вес.
    nodes_before = len(graph.nodes)
    events_before = len(storage.events)
    again = engine.run(
        owner_id=owner,
        session_id="s-dream",
        reason="explicit",
        now=START,
    )
    assert again is not None
    assert again == report
    assert edge.weight == pytest.approx(0.525, abs=1e-6)
    assert len(graph.nodes) == nodes_before
    assert len(storage.events) == events_before
    settings = [
        node
        for node in graph.nodes.values()
        if (node.metadata or {}).get("kind") == "dream_replay"
    ]
    assert len(settings) == 1
    node = settings[0]
    metadata = node.metadata
    assert metadata["schema"] == "griga.dream_replay.v1"
    assert metadata["kind"] == "dream_replay"
    assert metadata["service"] is True
    assert metadata["scope"] == "user"
    assert metadata["source"] == "dream_replay"
    assert metadata["owner_id"] == str(owner)
    assert metadata["session_id"] == "s-dream"
    assert metadata["reason"] == "explicit"
    assert metadata["replay_key"].startswith("sha256:")
    assert metadata["traces"] == 1
    assert metadata["changed_edge_ids"] == [str(edge.id)]
    assert metadata["reason"]
    raw = json.dumps(metadata, ensure_ascii=False).lower()
    assert "узел_а" not in raw and "узел_a" not in raw
    assert "sha256_" not in raw
    for forbidden in ("subject", "object", "label", "text"):
        assert f'"{forbidden}"' not in json.dumps(metadata)


def test_two_mentions_confirm_asserted_edge():
    owner = uuid.uuid4()
    config = _config()
    graph, _storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.5)
    _open_review_gestalt(graph, owner, config)
    clock = FakeTimeProvider(START)
    claim = _claim(edge.id, verdict="supported")
    _write_trace(graph, config, owner, "s-dream", 0, [claim], clock)
    _write_trace(graph, config, owner, "s-dream", 1, [claim], clock)
    report = DreamReplay(graph, config, clock=clock).run(
        owner_id=owner, session_id="s-dream", reason="explicit", now=START
    )
    assert report is not None
    assert report.edges_reinforced == 1
    assert edge.weight == pytest.approx(0.525, abs=1e-6)
    assert edge.status == "confirmed"


def test_contradicted_claim_softens_weight_without_conflict_validation():
    owner = uuid.uuid4()
    config = _config()
    graph, _storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.8)
    _open_review_gestalt(graph, owner, config)
    clock = FakeTimeProvider(START)
    _write_trace(
        graph,
        config,
        owner,
        "s-dream",
        0,
        [_claim(edge.id, verdict="contradicted")],
        clock,
    )
    report = DreamReplay(graph, config, clock=clock).run(
        owner_id=owner, session_id="s-dream", reason="explicit", now=START
    )
    assert report is not None
    assert report.edges_softened == 1
    assert edge.weight == pytest.approx(0.76, abs=1e-6)
    assert edge.metadata.get("validation") != "conflict"


def test_gestalt_review_closes_matching_and_reviews_other():
    owner = uuid.uuid4()
    config = _config()
    graph, _storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.5)
    claim = _claim(edge.id, verdict="supported", seed="match")
    dedup = gestalt_dedup_key(
        claim_hashes=(claim.claim_hash,),
        edge_ids=claim.edge_ids,
        node_ids=claim.node_ids,
        relation=claim.relation,
    )
    matching, _ = open_gestalt(
        graph,
        owner_id=owner,
        dedup_key=dedup,
        claim_hashes=(claim.claim_hash,),
        edge_ids=claim.edge_ids,
        relation=claim.relation,
        session_id="s-dream",
        turn_id=0,
        now=START,
        config=config,
    )
    other = _open_review_gestalt(graph, owner, config, seed="other")
    clock = FakeTimeProvider(START)
    _write_trace(graph, config, owner, "s-dream", 0, [claim], clock)
    report = DreamReplay(graph, config, clock=clock).run(
        owner_id=owner, session_id="s-dream", reason="explicit", now=START
    )
    assert report is not None
    assert report.gestalts_closed == 1
    closed = load_gestalt(matching)
    assert closed.status == "closed"
    assert closed.closed_reason == "resolved"
    assert closed.closed_at == START.isoformat()
    still_open = load_gestalt(other)
    assert still_open.status == "open"
    assert still_open.reviews == 1
    assert still_open.last_reviewed_at == START.isoformat()


def test_exclude_edge_ids_and_m51_edges_untouched():
    owner = uuid.uuid4()
    config = _config()
    graph, _storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.5)
    _open_review_gestalt(graph, owner, config)
    clock = FakeTimeProvider(START)
    _write_trace(
        graph,
        config,
        owner,
        "s-dream",
        0,
        [_claim(edge.id, verdict="supported")],
        clock,
    )
    report = DreamReplay(graph, config, clock=clock).run(
        owner_id=owner,
        session_id="s-dream",
        reason="explicit",
        exclude_edge_ids=(edge.id,),
        now=START,
    )
    assert report is not None
    assert edge.weight == pytest.approx(0.5)
    assert edge.status == "asserted"
    assert report.edges_reinforced == 0
    assert report.skipped_excluded >= 1

    # Ребро, изменённое M51 в этой сессии, исключается автоматически.
    owner_b = uuid.uuid4()
    graph_b, _ = _graph(owner_b)
    edge_b = _edge(graph_b, owner_b, weight=0.5)
    _open_review_gestalt(graph_b, owner_b, config)
    _write_trace(
        graph_b,
        config,
        owner_b,
        "s-dream",
        0,
        [_claim(edge_b.id, verdict="supported", seed="b")],
        FakeTimeProvider(START),
    )
    graph_b.add_node(
        Node(
            "рефлексия_ep",
            NodeType.EVENT,
            metadata={
                "kind": "reflection",
                "session_id": "s-dream",
                "modified_edge_ids": [str(edge_b.id)],
                "created_edge_ids": [],
            },
            owner_id=owner_b,
            scope="user",
            origin="inferred",
        )
    )
    report_b = DreamReplay(graph_b, config, clock=FakeTimeProvider(START)).run(
        owner_id=owner_b, session_id="s-dream", reason="explicit", now=START
    )
    assert report_b is not None
    assert edge_b.weight == pytest.approx(0.5)
    assert report_b.edges_reinforced == 0
    assert report_b.skipped_excluded >= 1


def test_dream_max_ops_limits_changes():
    owner = uuid.uuid4()
    config = _config(dream_max_ops=1)
    graph, _storage = _graph(owner)
    edges = [_edge(graph, owner, weight=0.5, name=f"n{i}") for i in range(3)]
    _open_review_gestalt(graph, owner, config)
    clock = FakeTimeProvider(START)
    claims = [
        _claim(edge.id, verdict="supported", seed=str(index))
        for index, edge in enumerate(edges)
    ]
    _write_trace(graph, config, owner, "s-dream", 0, claims, clock)
    report = DreamReplay(graph, config, clock=clock).run(
        owner_id=owner, session_id="s-dream", reason="explicit", now=START
    )
    assert report is not None
    assert report.edges_reinforced == 1
    changed = [
        edge for edge in edges if abs(edge.weight - 0.5) > 1e-9
    ]
    assert len(changed) == 1


def test_disabled_legacy_and_decision_false_are_noops():
    owner = uuid.uuid4()
    config = _config()
    graph, storage = _graph(owner)
    edge = _edge(graph, owner, weight=0.5)
    clock = FakeTimeProvider(START)
    _write_trace(
        graph,
        config,
        owner,
        "s-dream",
        0,
        [_claim(edge.id, verdict="supported")],
        clock,
    )
    nodes_before = len(graph.nodes)
    assert DreamReplay(graph, config, clock=clock).run(owner_id=None) is None
    assert (
        DreamReplay(graph, _config(enabled=False), clock=clock).run(
            owner_id=owner, session_id="s-dream", reason="explicit"
        )
        is None
    )
    assert (
        DreamReplay(graph, _config(dream_enabled=False), clock=clock).run(
            owner_id=owner, session_id="s-dream", reason="explicit"
        )
        is None
    )
    # reason="decision": нет открытых гештальтов → None, граф не меняется.
    assert (
        DreamReplay(graph, config, clock=clock).run(
            owner_id=owner,
            session_id="s-dream",
            reason="decision",
            now=START,
        )
        is None
    )
    assert len(graph.nodes) == nodes_before
    assert edge.weight == pytest.approx(0.5)
    assert DreamDecision.should_run(
        graph,
        owner_id=owner,
        session_id="s-dream",
        now=START,
        config=config,
    ) is False

    # С открытым гештальтом решение истинно, а ниже порога — ложно.
    _open_review_gestalt(graph, owner, config)
    assert DreamDecision.should_run(
        graph,
        owner_id=owner,
        session_id="s-dream",
        now=START,
        config=config,
    ) is True
    assert DreamDecision.should_run(
        graph,
        owner_id=owner,
        session_id="s-dream",
        now=START,
        config=_config(priority_threshold=10.0),
    ) is False
    # Нет трасс — решение ложно.
    empty_owner = uuid.uuid4()
    empty_graph, _ = _graph(empty_owner)
    _open_review_gestalt(
        empty_graph, empty_owner, config
    )
    assert DreamDecision.should_run(
        empty_graph,
        owner_id=empty_owner,
        session_id="s-dream",
        now=START,
        config=config,
    ) is False


def test_reflection_module_untouched_and_no_forbidden_tokens():
    source = (
        ROOT / "griga" / "learning" / "reflection.py"
    ).read_text(encoding="utf-8")
    assert "dream" not in source.lower()
    for path in sorted((ROOT / "griga" / "reflection").glob("*.py")):
        text = path.read_text(encoding="utf-8").lower()
        assert "d" + "atetime.now(" not in text
        assert "t" + "ime.time(" not in text
    assert list_answer_traces is not None
    assert gestalt_opaque_id(owner_id=uuid.uuid4(), dedup_key="sha256:x").startswith(
        "sha256:"
    )
