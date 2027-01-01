"""Блок 0.6 (P2): узел answer_trace, критерий, легаси, логи, приватность."""

from __future__ import annotations

import inspect
import json
import uuid
from pathlib import Path

from griga.config import Config, MemoryConfig, TracingConfig
from griga.dialogue import Dialogue, TurnResult
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.logger import SessionLogger
from griga.speech.plan import (
    PLAN_SCHEMA,
    EpistemicStatus,
    PlanClaim,
    ResponsePlan,
)
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace, TRACE_SCHEMA


class _CaptureLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []

    def log(self, step: str, data: object) -> None:
        self.events.append((str(step).upper(), data))


def _config(**tracing) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        tracing=TracingConfig(**tracing) if tracing else TracingConfig(),
    )


def _make_dialogue(
    *,
    owner_id=None,
    session_id="s-0-6",
    config=None,
    storage=None,
    logger=None,
):
    storage = storage if storage is not None else MemoryStorage()
    graph = KnowledgeGraph(
        storage,
        owner_id=owner_id,
        session_id=session_id if owner_id is not None else None,
        system_context=owner_id is None,
    )
    dialogue = Dialogue(
        graph,
        config or _config(),
        owner_id=owner_id,
        session_id=session_id,
        learning=False,
        trace_logger=logger,
    )
    return dialogue, storage, graph


def _trace_nodes(graph) -> list:
    return [
        node
        for node in graph.nodes.values()
        if node.metadata.get("kind") == "answer_trace"
    ]


def test_significant_turn_writes_answer_trace_node_and_metadata():
    owner = uuid.uuid4()
    dialogue, storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-0-6"
    )
    turn = dialogue.turn("трава — это растение")
    assert isinstance(turn.answer_trace, AnswerTrace)
    assert turn.answer_trace is dialogue.last_answer_trace
    assert dialogue.answer_traces[-1] is turn.answer_trace
    assert turn.answer_trace.owner_id == owner
    assert turn.answer_trace.scope == "user"

    nodes = _trace_nodes(graph)
    assert len(nodes) == 1
    node = nodes[0]
    assert node.node_type is NodeType.EVENT
    assert node.name == f"answer_trace_s-0-6_{turn.plan.turn_index}"
    assert node.owner_id == owner
    assert node.scope == "user"
    assert node.origin == "inferred"
    assert node.confidence == 1.0

    metadata = node.metadata
    assert metadata["schema"] == TRACE_SCHEMA
    assert metadata["kind"] == "answer_trace"
    assert metadata["service"] is True
    assert metadata["source"] == "answer_trace"
    assert metadata["owner_id"] == str(owner)
    assert metadata["session_id"] == "s-0-6"
    assert metadata["scope"] == "user"
    assert metadata["turn_id"] == turn.plan.turn_index
    assert isinstance(metadata["turn_id"], int)
    assert metadata["intent"] == turn.plan.intent
    assert metadata["construction_id"] == turn.plan.construction_id
    assert metadata["answer_source"] in {"symbolic", "mixed", "l" + "lm"}
    for key in (
        "claims_total",
        "claims_supported",
        "claims_unsupported",
        "claims_contradicted",
        "claims_stale",
        "claims_soft",
        "claims_dropped",
        "has_unsupported",
        "epistemic_counts",
        "claims",
        "other_claim_hashes",
        "other_claims_count",
        "created_at",
        "max_trace_claims",
    ):
        assert key in metadata, key
    assert set(metadata["epistemic_counts"]) == {"know", "suppose", "unknown"}
    assert len(metadata["claims"]) <= metadata["max_trace_claims"] == 8
    assert metadata["other_claims_count"] == (
        metadata["claims_total"] - len(metadata["claims"])
    )
    assert metadata["created_at"]
    from datetime import datetime

    datetime.fromisoformat(metadata["created_at"])
    raw = json.dumps(metadata, ensure_ascii=False).lower()
    assert "трава" not in raw
    assert "растение" not in raw
    for forbidden in ("subject", "object", "label", "text"):
        assert f'"{forbidden}"' not in json.dumps(metadata)
        assert forbidden not in metadata
    for item in metadata["claims"]:
        assert "subject" not in item and "object" not in item
        assert "text" not in item

    # graph_events: audit-событие создания узла.
    events = [
        event
        for event in storage.events
        if str(event.get("entity_id")) == str(node.id)
    ]
    assert events
    event = events[0]
    assert event["entity_type"] == "node"
    assert event["action"] == "create"
    assert event["source"] == "answer_trace"
    assert event["owner_id"] == owner
    assert event["scope"] == "user"
    assert event["session_id"] == "s-0-6"

    # Контракт 0.5: сигнатура turn и дефолт поля TurnResult.
    signature = inspect.signature(Dialogue.turn)
    assert list(signature.parameters) == ["self", "text"]
    assert TurnResult.__dataclass_fields__["answer_trace"].default is None
    assert PLAN_SCHEMA == "griga.response_plan.v1"


def test_writer_is_idempotent_for_same_turn():
    owner = uuid.uuid4()
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-idem"
    )
    turn = dialogue.turn("трава — это растение")
    before = len(graph.nodes)
    assert turn.answer_trace is not None
    node = dialogue.answer_trace_writer.write(turn.answer_trace)
    assert node is not None
    assert len(graph.nodes) == before
    assert len(_trace_nodes(graph)) == 1
    assert node.metadata["kind"] == "answer_trace"


def test_legacy_owner_none_writes_session_trace_but_no_node():
    logger = _CaptureLogger()
    dialogue, _storage, graph = _make_dialogue(
        owner_id=None, session_id="legacy-s", logger=logger
    )
    turn = dialogue.turn("трава — это растение")
    assert isinstance(turn.answer_trace, AnswerTrace)
    assert turn.answer_trace.owner_id is None
    assert turn.answer_trace.scope == "session"
    assert _trace_nodes(graph) == []
    event_names = [name for name, _ in logger.events]
    assert "ANSWER_TRACE" in event_names


def test_small_talk_and_meta_are_not_traced():
    logger = _CaptureLogger()
    owner = uuid.uuid4()
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-chat", logger=logger
    )
    for text in (
        "привет",
        "давай поговорим",
        "а чего это ты на вы перешел? ты давай без таких приколов",
    ):
        turn = dialogue.turn(text)
        assert turn.answer_trace is None, (text, turn.intent)
        assert _trace_nodes(graph) == []
    assert not any(name == "ANSWER_TRACE" for name, _ in logger.events)


def test_max_trace_claims_from_config_limits_node_claims():
    owner = uuid.uuid4()
    config = _config(max_trace_claims=2)
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-limit", config=config
    )
    claims = []
    for index in range(5):
        claims.append(
            PlanClaim(
                subject=f"тема{index}",
                relation="—",
                object="",
                label="незнание",
                epistemic=EpistemicStatus.UNKNOWN,
                in_text=True,
            )
        )
    plan = ResponsePlan(
        turn_index=0,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        backend="realizer",
        text="Утверждение.",
        claims=tuple(claims),
    )
    dialogue.realizer.realize = lambda *args, **kwargs: plan
    dialogue.verifier.verify = lambda *args, **kwargs: __import__(
        "griga.speech.verifier", fromlist=["VerificationResult"]
    ).VerificationResult(allowed=True, text="Утверждение.")
    turn = dialogue.turn("что такое трава?")
    assert turn.answer_trace is not None
    nodes = _trace_nodes(graph)
    assert len(nodes) == 1
    metadata = nodes[0].metadata
    assert metadata["claims_total"] == 5
    assert len(metadata["claims"]) == 2
    assert metadata["other_claims_count"] == 3
    assert metadata["max_trace_claims"] == 2
    assert len(metadata["other_claim_hashes"]) == 3


def test_tracing_disabled_produces_nothing():
    logger = _CaptureLogger()
    owner = uuid.uuid4()
    config = _config(enabled=False)
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-off", config=config, logger=logger
    )
    turn = dialogue.turn("трава — это растение")
    assert turn.answer_trace is None
    assert dialogue.last_answer_trace is None
    assert dialogue.answer_traces == []
    assert _trace_nodes(graph) == []
    assert not any(name == "ANSWER_TRACE" for name, _ in logger.events)


def test_ingest_and_restore_have_no_answer_trace():
    legacy, _storage_legacy, legacy_graph = _make_dialogue(
        owner_id=None, session_id="s-ingest"
    )
    ingest = legacy.turn("Марс — это планета. " * 20)
    assert ingest.mode == "ingest"
    assert ingest.answer_trace is None
    assert _trace_nodes(legacy_graph) == []

    owner = uuid.uuid4()
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-modes"
    )
    first = dialogue.turn("трава — это растение")
    assert first.answer_trace is not None
    nodes_before = len(graph.nodes)
    restore = dialogue.turn("все те же")
    assert restore.answer_trace is None
    assert len(graph.nodes) == nodes_before


def test_answer_trace_log_privacy_without_and_with_text(tmp_path):
    owner = uuid.uuid4()
    logger = SessionLogger(tmp_path / "plain", include_text=False)
    dialogue, _storage, _graph = _make_dialogue(
        owner_id=owner, session_id="s-log", logger=logger
    )
    dialogue.turn("трава — это растение")
    records = [
        json.loads(line)
        for line in logger.jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert all(item["schema"] == "griga.trace.v1" for item in records)
    trace_records = [
        item for item in records if item["event"] == "ANSWER_TRACE"
    ]
    assert len(trace_records) == 1
    data = trace_records[0]["data"]
    assert data["schema"] == TRACE_SCHEMA
    for forbidden in ("text", "claims", "subject", "object", "label"):
        assert forbidden not in data
    assert isinstance(data["claim_hashes"], list)
    assert all(
        isinstance(value, str) and value.startswith("sha256:")
        for value in data["claim_hashes"]
    )
    raw = logger.jsonl_path.read_text(encoding="utf-8").lower()
    assert "трава" not in raw
    assert "растение" not in raw

    logger_text = SessionLogger(tmp_path / "with_text", include_text=True)
    dialogue_text, _storage2, _graph2 = _make_dialogue(
        owner_id=owner, session_id="s-log-text", logger=logger_text
    )
    dialogue_text.turn("трава — это растение")
    records_text = [
        json.loads(line)
        for line in logger_text.jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    trace_text = next(
        item["data"] for item in records_text if item["event"] == "ANSWER_TRACE"
    )
    for forbidden in ("text", "claims", "subject", "object", "label"):
        assert forbidden not in trace_text
    assert "трава" not in json.dumps(trace_text, ensure_ascii=False).lower()
    assert "растение" not in json.dumps(trace_text, ensure_ascii=False).lower()


def test_unknown_claim_trace_is_supported():
    owner = uuid.uuid4()
    dialogue, _storage, graph = _make_dialogue(
        owner_id=owner, session_id="s-unknown"
    )
    turn = dialogue.turn("что такое bioshock?")
    assert turn.answer_trace is not None
    trace = turn.answer_trace
    assert trace.claims_total >= 1
    unknown_claims = [item for item in trace.claims if item.relation == "—"]
    assert unknown_claims
    assert unknown_claims[0].verdict == "supported"
    assert unknown_claims[0].epistemic == "unknown"
    assert len(_trace_nodes(graph)) == 1
