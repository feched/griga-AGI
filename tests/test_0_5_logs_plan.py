"""Блок 0.5 (P2): RESPONSE_PLAN/REALIZER_FALLBACK в JSONL и приватность."""

from __future__ import annotations

import json

from griga.config import (
    Config,
    GeneratorConfig,
    LoggingConfig,
    MemoryConfig,
)
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.logger import SessionLogger
from griga.speech.plan import EpistemicStatus, PlanClaim, ResponsePlan
from griga.storage.memory import MemoryStorage


def _lines(path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _dialogue(tmp_path, *, include_text=False, logger_box=None):
    logger = SessionLogger(tmp_path, include_text=include_text)
    if logger_box is not None:
        logger_box.append(logger)
    cfg = Config(
        memory=MemoryConfig(top_k=8),
        generator=GeneratorConfig(backend="realizer"),
        logging=LoggingConfig(include_text=include_text),
    )
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        cfg,
        learning=False,
        trace_logger=logger,
    )
    return dialogue, logger


def test_response_plan_log_privacy_without_text(tmp_path):
    box: list[SessionLogger] = []
    dialogue, logger = _dialogue(tmp_path, include_text=False, logger_box=box)
    turn = dialogue.turn("трава — это растение")
    assert turn.plan is not None
    records = _lines(logger.jsonl_path)
    plans = [item for item in records if item["event"] == "RESPONSE_PLAN"]
    assert len(plans) == 1
    payload = plans[0]["data"]
    assert payload["schema"] == "griga.response_plan.v1"
    # Русский intent санитайзер превращает в хэш (код/счётчики без имён).
    assert payload["intent"]
    assert payload["construction_id"] == turn.plan.construction_id
    assert payload["backend"] == "realizer"
    assert "epistemic_counts" in payload
    assert set(payload["epistemic_counts"]) == {"know", "suppose", "unknown"}
    assert "claims_count" in payload
    assert "in_text_count" in payload
    assert "dropped_count" in payload
    assert "text" not in payload
    assert "claims" not in payload
    raw = logger.jsonl_path.read_text(encoding="utf-8")
    assert "трава" not in raw.lower()
    assert "растение" not in raw.lower()
    assert turn.response not in raw
    # schema v1 не меняется
    assert all(item["schema"] == "griga.trace.v1" for item in records)


def test_response_plan_log_include_text_true(tmp_path):
    dialogue, logger = _dialogue(tmp_path, include_text=True)
    turn = dialogue.turn("трава — это растение")
    assert turn.plan is not None
    records = _lines(logger.jsonl_path)
    payload = next(
        item["data"] for item in records if item["event"] == "RESPONSE_PLAN"
    )
    assert payload["text"] == turn.plan.text
    assert isinstance(payload["claims"], list)
    assert payload["claims"]
    assert all("epistemic" in claim for claim in payload["claims"])
    assert any(claim["subject"] == "трава" for claim in payload["claims"])


def test_realizer_fallback_and_verifier_events_logged(tmp_path):
    dialogue, logger = _dialogue(tmp_path, include_text=False)
    dialogue.realizer.realize = lambda *args, **kwargs: ResponsePlan(
        intent="поздороваться",
        construction_id="greet_hello",
        backend="realizer",
        text="Hello world.",
        claims=(),
        effort=1,
        fallback=None,
    )
    turn = dialogue.turn("привет")
    assert turn.plan is not None
    assert turn.plan.fallback is not None
    records = _lines(logger.jsonl_path)
    events = [item["event"] for item in records]
    assert "VERIFIER_RESULT" in events
    assert "REALIZER_FALLBACK" in events
    assert "RESPONSE_PLAN" in events
    fallback_events = [
        item["data"] for item in records if item["event"] == "REALIZER_FALLBACK"
    ]
    reject = next(
        data for data in fallback_events if data.get("reason") == "verifier_reject"
    )
    assert set(reject["epistemic_counts"]) == {"know", "suppose", "unknown"}
    verifier_results = [
        item["data"] for item in records if item["event"] == "VERIFIER_RESULT"
    ]
    assert verifier_results[0]["allowed"] is False
    assert verifier_results[0]["reason"] == "language"
    assert not any(event.startswith("L" + "LM_") for event in events)
    assert "ARBITER" not in events


def test_verifier_drop_logged_for_partial_drop(tmp_path):
    dialogue, logger = _dialogue(tmp_path, include_text=False)
    supported = PlanClaim(
        subject="трава",
        relation="is_a",
        object="растение",
        label="это",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
        origin="user",
        confidence=0.8,
    )
    unsupported = PlanClaim(
        subject="луна",
        relation="is_a",
        object="сыр",
        epistemic=EpistemicStatus.UNKNOWN,
        status="asserted",
    )
    dialogue.realizer.realize = lambda *args, **kwargs: ResponsePlan(
        intent="ответить_прямо",
        construction_id="answer_is_a",
        backend="realizer",
        text="Трава — это растение. Луна — это сыр.",
        claims=(supported, unsupported),
    )
    turn = dialogue.turn("трава — это растение")
    assert turn.response == "Трава — это растение."
    records = _lines(logger.jsonl_path)
    drop = [item["data"] for item in records if item["event"] == "VERIFIER_DROP"]
    assert drop
    assert drop[0]["dropped_count"] == 1
    assert "text_len" in drop[0]
    assert "text" not in drop[0]
    assert "Луна" not in json.dumps(drop[0], ensure_ascii=False)


def test_logs_do_not_write_to_graph(tmp_path):
    dialogue, _ = _dialogue(tmp_path, include_text=False)
    nodes_before = len(dialogue.graph.nodes)
    edges_before = len(dialogue.graph.edges)
    turn = dialogue.turn("привет")
    assert turn.plan is not None
    assert len(dialogue.graph.nodes) == nodes_before
    assert len(dialogue.graph.edges) == edges_before
