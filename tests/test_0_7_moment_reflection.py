"""Блок 0.7 (P1): MomentReflection в Dialogue._turn_body (фаза A)."""

from __future__ import annotations

import inspect
import json
import uuid
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from griga.config import Config, MemoryConfig, ReflectionConfig
from griga.dialogue import Dialogue, TurnResult
from griga.graph.graph import KnowledgeGraph
from griga.reflection.gestalt import (
    gestalt_node_name,
    list_gestalts,
    load_gestalt,
    open_gestalt,
)
from griga.reflection.models import gestalt_dedup_key
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace


class _CaptureLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []

    def log(self, step: str, data: object) -> None:
        self.events.append((str(step).upper(), data))


def _config(**reflection) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        reflection=ReflectionConfig(**reflection) if reflection else ReflectionConfig(),
    )


def _dialogue(owner_id=None, session_id="s-0-7", config=None, logger=None):
    storage = MemoryStorage()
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


def _gestalts(graph):
    return [
        node
        for node in graph.nodes.values()
        if (node.metadata or {}).get("kind") == "gestalt"
    ]


def test_phase_a_turn_opens_gestalt_and_logs_without_text():
    owner = uuid.uuid4()
    logger = _CaptureLogger()
    dialogue, _storage, graph = _dialogue(owner_id=owner, logger=logger)
    turn = dialogue.turn("трава — это растение")
    assert isinstance(turn, TurnResult)
    assert turn.answer_trace is not None
    assert turn.answer_trace.claims
    nodes = _gestalts(graph)
    assert len(nodes) == 1
    node = nodes[0]
    metadata = node.metadata
    assert metadata["kind"] == "gestalt"
    assert metadata["source_kind"] == "answer_trace"
    assert metadata["status"] == "open"
    assert metadata["service"] is False
    assert node.name == gestalt_node_name(metadata["dedup_key"])
    assert node.owner_id == owner and node.scope == "user"
    assert metadata["last_seen_ref"] == f"{dialogue.session_id}:{turn.answer_trace.turn_id}"
    # Лог REFLECTION_MOMENT — только счётчики/коды, без текста реплики.
    events = [data for step, data in logger.events if step == "REFLECTION_MOMENT"]
    assert events
    payload = events[-1]
    assert set(payload) == {
        "opened",
        "updated",
        "closed",
        "capped",
        "skipped",
        "reason",
    }
    assert payload["opened"] == 1
    assert payload["capped"] == 0
    assert "трава" not in json.dumps(payload, ensure_ascii=False).lower()
    assert "растение" not in json.dumps(payload, ensure_ascii=False).lower()
    assert not any(step == "GESTALT_CAPPED" for step, _ in logger.events)


def test_supported_claim_closes_same_dedup_key_resolved():
    owner = uuid.uuid4()
    dialogue, _storage, graph = _dialogue(owner_id=owner)
    turn = dialogue.turn("трава — это растение")
    assert turn.answer_trace is not None
    nodes = _gestalts(graph)
    assert len(nodes) == 1
    opened = load_gestalt(nodes[0])
    claim = turn.answer_trace.claims[0]
    supported_claim = replace(claim, verdict="supported", dropped=False)
    supported_trace = replace(
        turn.answer_trace,
        turn_id=turn.answer_trace.turn_id + 1,
        claims=(supported_claim,),
        claims_total=1,
        claims_supported=1,
        claims_unsupported=0,
        claims_contradicted=0,
        claims_soft=0,
        claims_dropped=0,
        has_unsupported=False,
    )
    report = dialogue.moment_reflection.observe(
        supported_trace,
        owner_id=owner,
        session_id=dialogue.session_id,
        turn_id=supported_trace.turn_id,
    )
    assert not report.skipped
    assert len(report.closed) == 1
    current = load_gestalt(nodes[0])
    assert current.status == "closed"
    assert current.closed_reason == "resolved"
    assert current.closed_at is not None
    assert current.gestalt_id == opened.gestalt_id


def test_has_unsupported_without_claims_opens_fallback_gestalt():
    owner = uuid.uuid4()
    dialogue, _storage, graph = _dialogue(owner_id=owner)
    trace = AnswerTrace(
        owner_id=owner,
        session_id=dialogue.session_id,
        scope="user",
        turn_id=3,
        intent="ответить_прямо",
        claims_total=0,
        has_unsupported=True,
        claims=(),
    )
    report = dialogue.moment_reflection.observe(
        trace,
        owner_id=owner,
        session_id=dialogue.session_id,
        turn_id=3,
        now=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
    )
    assert len(report.opened) == 1
    nodes = _gestalts(graph)
    assert len(nodes) == 1
    expected = gestalt_dedup_key(
        fallback_code="unsupported:ответить_прямо"
    )
    assert nodes[0].metadata["dedup_key"] == expected
    assert nodes[0].metadata["claim_hashes"] == []
    assert nodes[0].metadata["relation"] == "—"


def test_legacy_without_owner_is_noop_and_no_log():
    logger = _CaptureLogger()
    dialogue, _storage, graph = _dialogue(owner_id=None, logger=logger)
    turn = dialogue.turn("трава — это растение")
    assert turn.response
    assert _gestalts(graph) == []
    assert not any(
        node.metadata.get("kind") in {"gestalt", "dream_replay"}
        for node in graph.nodes.values()
    )
    assert not any(
        node.metadata.get("kind") == "answer_trace"
        for node in graph.nodes.values()
    )
    assert not any(step == "REFLECTION_MOMENT" for step, _ in logger.events)


def test_disabled_reflection_is_noop():
    owner = uuid.uuid4()
    logger = _CaptureLogger()
    dialogue, _storage, graph = _dialogue(
        owner_id=owner,
        config=_config(enabled=False),
        logger=logger,
    )
    dialogue.turn("трава — это растение")
    assert _gestalts(graph) == []
    assert not any(step == "REFLECTION_MOMENT" for step, _ in logger.events)


def test_observe_error_does_not_break_turn(monkeypatch):
    owner = uuid.uuid4()
    logger = _CaptureLogger()
    dialogue, _storage, graph = _dialogue(owner_id=owner, logger=logger)

    def boom(*args, **kwargs):
        raise RuntimeError("moment failed")

    monkeypatch.setattr(dialogue.moment_reflection, "observe", boom)
    turn = dialogue.turn("трава — это растение")
    assert turn.response
    assert turn.answer_trace is not None
    assert _gestalts(graph) == []
    assert not any(step == "REFLECTION_MOMENT" for step, _ in logger.events)


def test_dialogue_turn_contract_and_turn_result_fields():
    signature = inspect.signature(Dialogue.turn)
    assert list(signature.parameters) == ["self", "text"]
    fields = TurnResult.__dataclass_fields__
    assert fields["answer_trace"].default is None
    assert set(fields) == {
        "user_text",
        "response",
        "parse",
        "applied",
        "memory",
        "intent",
        "construction_id",
        "attempts",
        "learned",
        "forgotten",
        "anomalies",
        "stats",
        "mode",
        "reflection",
        "plan",
        "answer_trace",
    }


def test_observe_naive_now_raises_timezone_error():
    owner = uuid.uuid4()
    dialogue, _storage, _graph = _dialogue(owner_id=owner)
    trace = AnswerTrace(
        owner_id=owner,
        session_id=dialogue.session_id,
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        claims_total=0,
        has_unsupported=True,
        claims=(),
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        dialogue.moment_reflection.observe(
            trace,
            owner_id=owner,
            session_id=dialogue.session_id,
            turn_id=0,
            now=datetime(2026, 1, 1, 12, 0),
        )


def test_phase_a_capped_logs_gestalt_capped_and_keeps_limit():
    owner = uuid.uuid4()
    logger = _CaptureLogger()
    config = _config(max_open_gestalts=1)
    dialogue, _storage, graph = _dialogue(
        owner_id=owner, config=config, logger=logger
    )
    existing, created = open_gestalt(
        graph,
        owner_id=owner,
        dedup_key=gestalt_dedup_key(claim_hashes=("sha256:existing",)),
        claim_hashes=("sha256:existing",),
        session_id=dialogue.session_id,
        turn_id=0,
        now=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        config=config,
    )
    assert created == "created" and existing is not None
    before_ids = {node.id for node in _gestalts(graph)}
    turn = dialogue.turn("трава — это растение")
    assert turn.response
    assert {node.id for node in _gestalts(graph)} == before_ids
    assert len(_gestalts(graph)) == 1
    moment_events = [
        data for step, data in logger.events if step == "REFLECTION_MOMENT"
    ]
    assert moment_events
    payload = moment_events[-1]
    assert payload["opened"] == 0
    assert payload["capped"] == 1
    assert payload["reason"] == ""
    capped_events = [
        data for step, data in logger.events if step == "GESTALT_CAPPED"
    ]
    assert len(capped_events) == 1
    capped_payload = capped_events[0]
    assert capped_payload == {
        "action": "cap",
        "capped": 1,
        "reason": "max_open_gestalts",
    }
    raw = json.dumps(capped_payload, ensure_ascii=False).lower()
    assert "трава" not in raw and "растение" not in raw
