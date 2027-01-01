"""Блок 0.7 (P1): модель гештальта, зуд, приоритет, service-фильтр."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from griga.config import Config, MemoryConfig, ReflectionConfig
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.reflection.gestalt import (
    apply_reflection_report_to_gestalts,
    apply_trace_to_gestalts,
    close_gestalt,
    find_gestalt_by_dedup,
    find_open_gestalts,
    gestalt_node_name,
    is_gestalt_node,
    list_gestalts,
    load_gestalt,
    open_gestalt,
    purge_gestalts_for_user,
)
from griga.reflection.models import (
    GESTALT_KIND,
    GESTALT_SCHEMA,
    GESTALT_SOURCE,
    Gestalt,
    decide_priority,
    gestalt_dedup_key,
    gestalt_opaque_id,
    itch_score,
    should_act,
    should_run_dream,
)
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader
from griga.tracing.marks import SERVICE_NODE_KINDS, is_service_node

UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def _config(**reflection) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        reflection=ReflectionConfig(**reflection) if reflection else ReflectionConfig(),
    )


def _graph(owner=None, session="s-0-7"):
    storage = MemoryStorage()
    graph = KnowledgeGraph(
        storage,
        owner_id=owner,
        session_id=session if owner is not None else None,
    )
    return graph, storage


def _open(graph, owner, *, key=None, now=START, config=None, session="s-0-7", turn=0):
    dedup = key or gestalt_dedup_key(claim_hashes=("sha256:abc",))
    cfg = config or _config()
    return open_gestalt(
        graph,
        owner_id=owner,
        dedup_key=dedup,
        claim_hashes=("sha256:abc",),
        relation="is_a",
        session_id=session,
        turn_id=turn,
        now=now,
        config=cfg,
    )


def test_gestalt_dedup_key_is_deterministic_and_opaque():
    owner = uuid.uuid4()
    edge = uuid.uuid4()
    node = uuid.uuid4()
    first = gestalt_dedup_key(claim_hashes=("sha256:abc",))
    second = gestalt_dedup_key(claim_hashes=("sha256:abc",))
    assert first == second and first.startswith("sha256:")
    assert len(first) == len("sha256:") + 64
    assert first.isascii()
    assert "трава" not in first and "растение" not in first
    assert gestalt_dedup_key(claim_hashes=("sha256:abc",)) != gestalt_dedup_key(
        claim_hashes=("sha256:def",)
    )
    by_edges = gestalt_dedup_key(edge_ids=(edge,), relation="is_a")
    assert by_edges.startswith("sha256:") and by_edges.isascii()
    other_node = uuid.uuid4()
    by_nodes = gestalt_dedup_key(
        node_ids=(node, other_node), relation="is_a"
    )
    assert by_nodes == gestalt_dedup_key(
        node_ids=(other_node, node), relation="is_a"
    )
    assert by_nodes == gestalt_dedup_key(
        node_ids=(node, other_node), relation="is_a"
    )
    fallback = gestalt_dedup_key(fallback_code="unsupported:ответить_прямо")
    assert fallback.startswith("sha256:")
    assert "ответить" not in fallback
    assert gestalt_node_name(first) == "gestalt_" + first.split(":", 1)[1][:16]
    assert gestalt_node_name(first).startswith("gestalt_")
    gid = gestalt_opaque_id(owner, first)
    assert gid.startswith("sha256:") and str(owner) not in gid


def test_gestalt_metadata_roundtrip_and_validation():
    owner = uuid.uuid4()
    edge = uuid.uuid4()
    node_id = uuid.uuid4()
    gestalt = Gestalt(
        gestalt_id="sha256:" + "a" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "b" * 64,
        status="open",
        claim_hashes=("sha256:c",),
        edge_ids=(edge,),
        node_ids=(node_id,),
        relation="is_a",
        source_kind="answer_trace",
        tension=1.0,
        occurrences=1,
        session_id="s-1",
        turn_id=0,
        last_seen_ref="s-1:0",
        opened_at=START.isoformat(),
        last_seen_at=START.isoformat(),
    )
    metadata = gestalt.to_metadata()
    assert metadata["schema"] == GESTALT_SCHEMA
    assert metadata["kind"] == GESTALT_KIND
    assert metadata["source"] == GESTALT_SOURCE
    assert metadata["service"] is False
    assert metadata["scope"] == "user"
    assert metadata["owner_id"] == str(owner)
    assert metadata["claim_hashes"] == ["sha256:c"]
    assert metadata["edge_ids"] == [str(edge)]
    assert metadata["node_ids"] == [str(node_id)]
    restored = Gestalt.from_metadata(metadata)
    assert restored == gestalt
    for forbidden in ("subject", "object", "label", "text"):
        assert forbidden not in metadata

    for key, value in (
        ("schema", "other"),
        ("kind", "other"),
        ("source", "other"),
        ("service", True),
        ("scope", "global"),
        ("status", "unknown"),
        ("owner_id", "not-a-uuid"),
        ("session_id", ""),
        ("gestalt_id", ""),
        ("dedup_key", ""),
        ("occurrences", 0),
        ("tension", -1.0),
        ("opened_at", "not-a-date"),
        ("closed_reason", "other"),
        ("claim_hashes", "x"),
        ("edge_ids", "x"),
    ):
        broken = dict(metadata)
        broken[key] = value
        with pytest.raises(ValueError, match="gestalt metadata is invalid"):
            Gestalt.from_metadata(broken)


def test_open_gestalt_node_fields_and_no_text():
    owner = uuid.uuid4()
    graph, storage = _graph(owner)
    node, status = _open(graph, owner)
    assert status == "created" and node is not None
    assert node.node_type is NodeType.EVENT
    assert node.name == gestalt_node_name(node.metadata["dedup_key"])
    assert node.owner_id == owner
    assert node.scope == "user"
    assert node.origin == "inferred"
    assert node.confidence == 1.0
    metadata = node.metadata
    assert metadata["schema"] == GESTALT_SCHEMA
    assert metadata["kind"] == GESTALT_KIND
    assert metadata["source"] == GESTALT_SOURCE
    assert metadata["service"] is False
    assert metadata["scope"] == "user"
    assert metadata["status"] == "open"
    assert metadata["occurrences"] == 1
    assert metadata["tension"] == 1.0
    assert metadata["last_seen_ref"] == "s-0-7:0"
    assert metadata["closed_at"] is None and metadata["closed_reason"] is None
    assert metadata["reviews"] == 0 and metadata["last_reviewed_at"] is None
    for key in (
        "gestalt_id",
        "dedup_key",
        "claim_hashes",
        "edge_ids",
        "node_ids",
        "relation",
        "source_kind",
        "turn_id",
        "opened_at",
        "last_seen_at",
    ):
        assert key in metadata
    raw = json.dumps(metadata, ensure_ascii=False).lower()
    assert "трава" not in raw and "растение" not in raw
    for forbidden in ("subject", "object", "label", "text"):
        assert f'"{forbidden}"' not in json.dumps(metadata)
    # audit-событие graph_events создания узла
    events = [
        event
        for event in storage.events
        if str(event.get("entity_id")) == str(node.id)
    ]
    assert events and events[0]["action"] == "create"
    assert events[0]["source"] == "gestalt"
    assert events[0]["scope"] == "user"
    assert is_gestalt_node(node) is True
    assert load_gestalt(node).status == "open"


def test_open_gestalt_skipped_without_owner_or_disabled():
    graph, storage = _graph()
    node, status = _open(graph, None)
    assert node is None and status == "skipped"
    assert list_gestalts(graph) == []
    owner = uuid.uuid4()
    graph_owner, _ = _graph(owner)
    node, status = _open(
        graph_owner,
        owner,
        config=_config(enabled=False),
    )
    assert node is None and status == "skipped"
    assert list_gestalts(graph_owner) == []


def test_open_gestalt_dedup_and_double_count_guard():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    node, status = _open(graph, owner, turn=0)
    assert status == "created"
    # Тот же last_seen_ref — без инкремента.
    same, status = _open(graph, owner, turn=0)
    assert status == "updated" and same.id == node.id
    assert load_gestalt(same).occurrences == 1
    assert load_gestalt(same).tension == 1.0
    # Другой ход — тот же узел, счётчики растут.
    later = START + timedelta(minutes=5)
    updated, status = _open(graph, owner, turn=1, now=later)
    assert status == "updated" and updated.id == node.id
    gestalt = load_gestalt(updated)
    assert gestalt.occurrences == 2
    assert gestalt.tension == 2.0
    assert gestalt.last_seen_ref == "s-0-7:1"
    assert gestalt.last_seen_at == later.isoformat()
    assert len(list_gestalts(graph, owner_id=owner)) == 1


def test_open_gestalt_limit_and_reopen_closed():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    cfg = _config(max_open_gestalts=2)
    first, status = _open(
        graph, owner, key=gestalt_dedup_key(claim_hashes=("sha256:1",)), config=cfg
    )
    second, status2 = _open(
        graph, owner, key=gestalt_dedup_key(claim_hashes=("sha256:2",)), config=cfg
    )
    third, status3 = _open(
        graph, owner, key=gestalt_dedup_key(claim_hashes=("sha256:3",)), config=cfg
    )
    assert status == "created" and status2 == "created"
    assert third is None and status3 == "capped"
    assert len(find_open_gestalts(graph, owner_id=owner)) == 2
    # Существующий можно усиливать на лимите.
    again, st = _open(
        graph,
        owner,
        key=gestalt_dedup_key(claim_hashes=("sha256:1",)),
        config=cfg,
        turn=5,
    )
    assert st == "updated" and again.id == first.id
    assert load_gestalt(again).occurrences == 2
    # Закрытие и повторное открытие: узел тот же, статус open.
    assert close_gestalt(graph, first, reason="resolved", now=START, config=cfg)
    assert load_gestalt(first).status == "closed"
    assert load_gestalt(first).closed_reason == "resolved"
    reopened, st = _open(
        graph,
        owner,
        key=gestalt_dedup_key(claim_hashes=("sha256:1",)),
        config=cfg,
        turn=6,
    )
    assert st == "updated" and reopened.id == first.id
    assert len(list_gestalts(graph, owner_id=owner)) == 2
    current = load_gestalt(reopened)
    assert current.status == "open"
    assert current.closed_at is None and current.closed_reason is None
    assert current.occurrences == 3


def test_close_gestalt_variants_and_idempotency():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    node, _ = _open(graph, owner)
    assert close_gestalt(graph, node, reason="resolved", now=START)
    closed = load_gestalt(node)
    assert closed.status == "closed"
    assert closed.closed_reason == "resolved"
    assert closed.closed_at == START.isoformat()
    assert close_gestalt(graph, node, reason="confirmed", now=START) is False
    other, _ = _open(
        graph,
        owner,
        key=gestalt_dedup_key(claim_hashes=("sha256:2",)),
        turn=1,
    )
    assert close_gestalt(graph, other.id, reason="confirmed", now=START)
    assert load_gestalt(other).closed_reason == "confirmed"
    with pytest.raises(ValueError, match="reason"):
        close_gestalt(graph, other, reason="bad", now=START)
    assert close_gestalt(graph, uuid.uuid4(), reason="resolved", now=START) is False


def test_itch_score_formula_bounds_and_awareness():
    owner = uuid.uuid4()
    cfg = _config()
    base = Gestalt(
        gestalt_id="sha256:" + "1" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "2" * 64,
        status="open",
        opened_at=START.isoformat(),
        last_seen_at=START.isoformat(),
        tension=1.0,
        occurrences=1,
    )
    assert itch_score(base, now=START, config=cfg) == pytest.approx(1.5)
    hour_later = START + timedelta(hours=1)
    assert itch_score(base, now=hour_later, config=cfg) == pytest.approx(1.6)
    # Возраст ограничен itch_age_cap_hours=168.
    far = START + timedelta(hours=500)
    expected_cap = 1.0 + 0.5 + 168.0 * 0.1
    assert itch_score(base, now=far, config=cfg) == pytest.approx(expected_cap)
    # occurrences ограничены 12.
    many = Gestalt(
        **{
            **base.__dict__,
            "occurrences": 100,
        }
    )
    assert itch_score(many, now=START, config=cfg) == pytest.approx(
        1.0 + 12 * 0.5
    )
    closed = Gestalt(**{**base.__dict__, "status": "closed"})
    assert itch_score(closed, now=START, config=cfg) == 0.0
    with pytest.raises(ValueError, match="timezone-aware"):
        itch_score(base, now=datetime(2026, 1, 1, 12, 0), config=cfg)
    with pytest.raises(ValueError, match="timezone-aware"):
        decide_priority([base], now=datetime(2026, 1, 1, 12, 0), config=cfg)


def test_decide_priority_sorting_and_tie_break():
    owner = uuid.uuid4()
    cfg = _config()
    opened = START.isoformat()
    late = (START + timedelta(minutes=10)).isoformat()
    low = Gestalt(
        gestalt_id="sha256:" + "a" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "1" * 64,
        status="open",
        opened_at=opened,
        last_seen_at=opened,
        tension=1.0,
    )
    high = Gestalt(
        gestalt_id="sha256:" + "b" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "2" * 64,
        status="open",
        opened_at=opened,
        last_seen_at=opened,
        tension=3.0,
    )
    tie_a = Gestalt(
        gestalt_id="sha256:" + "c" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "3" * 64,
        status="open",
        opened_at=late,
        last_seen_at=late,
        tension=3.0,
    )
    closed = Gestalt(
        gestalt_id="sha256:" + "d" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "4" * 64,
        status="closed",
        opened_at=opened,
        last_seen_at=opened,
        tension=10.0,
    )
    ordered = decide_priority(
        [low, tie_a, closed, high], now=START, config=cfg
    )
    assert [item.gestalt_id for _, item in ordered] == [
        high.gestalt_id,
        tie_a.gestalt_id,
        low.gestalt_id,
    ]
    assert ordered[0][0] == ordered[1][0] > ordered[2][0]
    # tie-break по gestalt_id при равной opened_at/зуде.
    same_score_first = Gestalt(
        gestalt_id="sha256:" + "a" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "5" * 64,
        status="open",
        opened_at=opened,
        last_seen_at=opened,
        tension=1.0,
    )
    same_score_second = Gestalt(
        gestalt_id="sha256:" + "b" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "6" * 64,
        status="open",
        opened_at=opened,
        last_seen_at=opened,
        tension=1.0,
    )
    tied = decide_priority(
        [same_score_second, same_score_first], now=START, config=cfg
    )
    assert [item.gestalt_id for _, item in tied] == [
        same_score_first.gestalt_id,
        same_score_second.gestalt_id,
    ]


def test_should_act_and_should_run_dream_boundaries():
    owner = uuid.uuid4()
    base = Gestalt(
        gestalt_id="sha256:" + "1" * 64,
        owner_id=owner,
        dedup_key="sha256:" + "2" * 64,
        status="open",
        opened_at=START.isoformat(),
        last_seen_at=START.isoformat(),
        tension=1.0,
        occurrences=1,
    )
    top = (1.5, base)
    assert should_act(top, config=_config(priority_threshold=1.5)) is True
    assert should_act(top, config=_config(priority_threshold=1.6)) is False
    assert should_act(None, config=_config()) is False
    cfg = _config()
    assert should_run_dream([base], 1, now=START, config=cfg) is True
    assert should_run_dream([], 1, now=START, config=cfg) is False
    assert should_run_dream([base], 0, now=START, config=cfg) is False
    assert (
        should_run_dream(
            [base], 1, now=START, config=_config(priority_threshold=5.0)
        )
        is False
    )
    assert (
        should_run_dream(
            [base], 1, now=START, config=_config(dream_enabled=False)
        )
        is False
    )
    assert (
        should_run_dream(
            [base], 1, now=START, config=_config(enabled=False)
        )
        is False
    )
    assert (
        should_run_dream(
            [base], 1, now=START, config=_config(dream_min_open_gestalts=2)
        )
        is False
    )


def test_service_filter_and_marks_unchanged():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    node, _ = _open(graph, owner)
    assert is_service_node(node) is False
    assert "gestalt" not in SERVICE_NODE_KINDS
    assert SERVICE_NODE_KINDS == frozenset(
        {"answer_trace", "session_episode", "reflection"}
    )
    marks_source = (
        ROOT / "griga" / "tracing" / "marks.py"
    ).read_text(encoding="utf-8")
    assert "gestalt" not in marks_source
    assert "SERVICE_NODE_KINDS" in marks_source


def test_spreader_does_not_activate_gestalt_without_edges():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    content = graph.add_node(
        Node(
            "трава",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        )
    )
    node, _ = _open(graph, owner)
    spreader = Spreader(graph, _config())
    # Гештальт не сидируется и не связан рёбрами — волна от контента его не задевает.
    spread = spreader.spread([content])
    assert node.id not in spread
    activation = spreader.step([content])
    assert node.id not in activation
    memory = spreader.working_memory(activation, top_k=8)
    assert node.id not in memory.node_ids()
    # Граф/диалог не меняются от самого существования гештальта.
    assert node in graph.nodes.values()


def test_apply_trace_and_purge_gestalts_for_user():
    owner = uuid.uuid4()
    other = uuid.uuid4()
    graph, storage = _graph(owner)
    cfg = _config()
    from griga.tracing.builder import AnswerTrace, TraceClaim

    claim = TraceClaim(
        claim_hash="sha256:" + "f" * 64,
        edge_ids=(),
        node_ids=(uuid.uuid4(),),
        relation="is_a",
        verdict="unsupported",
        source="symbolic",
    )
    trace = AnswerTrace(
        owner_id=owner,
        session_id="s-0-7",
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        claims_total=1,
        claims_unsupported=1,
        has_unsupported=True,
        claims=(claim,),
    )
    report = apply_trace_to_gestalts(
        graph,
        trace,
        owner_id=owner,
        session_id="s-0-7",
        turn_id=0,
        now=START,
        config=cfg,
    )
    assert not report.skipped and len(report.opened) == 1
    assert len(find_open_gestalts(graph, owner_id=owner)) == 1
    assert find_gestalt_by_dedup(
        graph,
        owner_id=owner,
        dedup_key=gestalt_dedup_key(
            claim_hashes=(claim.claim_hash,),
            edge_ids=claim.edge_ids,
            node_ids=claim.node_ids,
            relation=claim.relation,
        ),
    ) is not None
    # Трасса легаси (scope="session") и без владельца — skipped.
    legacy = AnswerTrace(
        owner_id=None,
        session_id="s-legacy",
        scope="session",
        turn_id=0,
    )
    skipped = apply_trace_to_gestalts(
        graph,
        legacy,
        owner_id=owner,
        session_id="s-legacy",
        turn_id=0,
        now=START,
        config=cfg,
    )
    assert skipped.skipped and skipped.reason == "legacy_scope"
    # Хук purge удаляет только гештальты владельца и их события.
    other_graph, _ = _graph(other)
    _open(other_graph, other)
    own_ids = {str(node.id) for node in list_gestalts(graph, owner_id=owner)}
    assert own_ids
    assert purge_gestalts_for_user(graph, owner) == 1
    assert list_gestalts(graph, owner_id=owner) == []
    assert not any(
        str(event.get("entity_id")) in own_ids for event in storage.events
    )
    assert len(list_gestalts(other_graph, owner_id=other)) == 1


def test_reopen_closed_gestalt_respects_max_open_limit():
    owner = uuid.uuid4()
    graph, _ = _graph(owner)
    cfg = _config(max_open_gestalts=2)
    key_a = gestalt_dedup_key(claim_hashes=("sha256:a",))
    key_b = gestalt_dedup_key(claim_hashes=("sha256:b",))
    key_c = gestalt_dedup_key(claim_hashes=("sha256:c",))
    node_a, status_a = _open(graph, owner, key=key_a, config=cfg)
    node_b, status_b = _open(graph, owner, key=key_b, config=cfg)
    assert status_a == "created" and status_b == "created"
    assert close_gestalt(graph, node_b, reason="resolved", now=START, config=cfg)
    node_c, status_c = _open(graph, owner, key=key_c, config=cfg)
    assert status_c == "created"
    assert len(find_open_gestalts(graph, owner_id=owner)) == 2

    # Переоткрытие закрытого B при достигнутом лимите 2 → capped, B закрыт.
    reopened, status = _open(graph, owner, key=key_b, config=cfg, turn=5)
    assert reopened is None and status == "capped"
    assert load_gestalt(node_b).status == "closed"
    assert len(find_open_gestalts(graph, owner_id=owner)) == 2
    assert len(list_gestalts(graph, owner_id=owner)) == 3

    # Существующий открытый A можно усиливать на лимите.
    updated, status = _open(graph, owner, key=key_a, config=cfg, turn=6)
    assert status == "updated" and updated.id == node_a.id
    assert load_gestalt(updated).occurrences == 2

    # Освобождение слота разрешает переоткрыть тот же узел B без дубля.
    assert close_gestalt(graph, node_a, reason="resolved", now=START, config=cfg)
    reopened, status = _open(graph, owner, key=key_b, config=cfg, turn=7)
    assert status == "updated" and reopened.id == node_b.id
    assert load_gestalt(reopened).status == "open"
    assert len(find_open_gestalts(graph, owner_id=owner)) == 2


def test_apply_trace_and_reflection_count_capped():
    from griga.tracing.builder import AnswerTrace, TraceClaim

    owner = uuid.uuid4()
    cfg = _config(max_open_gestalts=1)
    graph, _ = _graph(owner)
    claims = (
        TraceClaim(
            claim_hash="sha256:" + "a" * 64,
            relation="is_a",
            verdict="unsupported",
            source="symbolic",
        ),
        TraceClaim(
            claim_hash="sha256:" + "b" * 64,
            relation="is_a",
            verdict="contradicted",
            source="symbolic",
        ),
    )
    trace = AnswerTrace(
        owner_id=owner,
        session_id="s-0-7",
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        claims_total=2,
        claims_unsupported=2,
        has_unsupported=True,
        claims=claims,
    )
    report = apply_trace_to_gestalts(
        graph,
        trace,
        owner_id=owner,
        session_id="s-0-7",
        turn_id=0,
        now=START,
        config=cfg,
    )
    assert len(report.opened) == 1
    assert report.capped == 1
    assert len(find_open_gestalts(graph, owner_id=owner)) == 1

    # Fallback has_unsupported без подробных claims тоже считается capped.
    fallback = AnswerTrace(
        owner_id=owner,
        session_id="s-0-7",
        scope="user",
        turn_id=1,
        intent="ответить_прямо",
        claims_total=0,
        has_unsupported=True,
        claims=(),
    )
    report2 = apply_trace_to_gestalts(
        graph,
        fallback,
        owner_id=owner,
        session_id="s-0-7",
        turn_id=1,
        now=START,
        config=cfg,
    )
    assert report2.capped == 1 and report2.opened == ()
    assert len(find_open_gestalts(graph, owner_id=owner)) == 1

    # M51 conflict_triple на пределе тоже capped.
    change = SimpleNamespace(
        operation="conflict_triple", edge_id=uuid.uuid4()
    )
    reflection_report = SimpleNamespace(modified=(change,), created=())
    report3 = apply_reflection_report_to_gestalts(
        graph,
        reflection_report,
        owner_id=owner,
        session_id="s-0-7",
        now=START,
        config=cfg,
    )
    assert report3.capped == 1 and report3.opened == ()
    assert len(find_open_gestalts(graph, owner_id=owner)) == 1
