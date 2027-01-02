"""Блок 0.9 (P4): явный свип retention; автосвип не включён."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from griga.config import Config, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.session.models import SessionBudget
from griga.storage.memory import MemoryStorage
from griga.tracing.marks import ANSWER_TRACE_KIND
from griga.tracing.service import purge_expired_answer_traces
from scripts import sweep_retention

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)


def _add_trace(graph: KnowledgeGraph, owner, session_id: str, created: str | None):
    metadata = {"kind": ANSWER_TRACE_KIND, "session_id": session_id}
    if created is not None:
        metadata["created_at"] = created
    return graph.add_node(
        Node(
            f"answer_trace_{session_id}_{uuid.uuid4().hex[:6]}",
            NodeType.EVENT,
            metadata=metadata,
            owner_id=owner,
            scope="user",
            origin="inferred",
        )
    )


def test_explicit_purge_removes_only_expired_and_their_events():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    a, b = uuid.uuid4(), uuid.uuid4()
    old = _add_trace(graph, a, "s-old", (NOW - timedelta(days=10)).isoformat())
    fresh = _add_trace(graph, a, "s-fresh", (NOW - timedelta(days=1)).isoformat())
    other = _add_trace(graph, b, "s-b", (NOW - timedelta(days=10)).isoformat())
    no_date = _add_trace(graph, a, "s-nodate", None)
    bad_date = _add_trace(graph, a, "s-bad", "not-a-date")

    removed = purge_expired_answer_traces(
        graph, now=NOW, retention_days=7, owner_id=a
    )
    assert removed == 3
    ids = set(graph.nodes)
    assert old.id not in ids and no_date.id not in ids and bad_date.id not in ids
    assert fresh.id in ids and other.id in ids
    event_entities = {str(event.get("entity_id")) for event in storage.events}
    assert str(old.id) not in event_entities
    assert str(no_date.id) not in event_entities
    assert str(fresh.id) in event_entities
    assert str(other.id) in event_entities

    removed_all = purge_expired_answer_traces(
        graph, now=NOW, retention_days=7
    )
    assert removed_all == 1
    assert other.id not in graph.nodes


def test_sweep_script_dry_run_and_apply(capsys):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    owner = uuid.uuid4()
    expired = _add_trace(
        graph, owner, "s-script", (NOW - timedelta(days=9)).isoformat()
    )
    args = sweep_retention.build_parser().parse_args(
        ["--storage", "memory", "--now", NOW.isoformat(), "--json"]
    )
    rc = sweep_retention.run(args, graph=graph)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "dry-run"
    assert payload["candidates"] == 1
    assert payload["retention_days"] == 7
    assert expired.id in graph.nodes

    args_apply = sweep_retention.build_parser().parse_args(
        ["--storage", "memory", "--now", NOW.isoformat(), "--apply", "--json"]
    )
    rc = sweep_retention.run(args_apply, graph=graph)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "apply" and payload["removed"] == 1
    assert expired.id not in graph.nodes


def test_retention_days_default_is_seven():
    assert Config().tracing.retention_days == 7
    assert load_config().tracing.retention_days == 7
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert "retention_days = 7" in text


def test_no_automatic_sweep(monkeypatch):
    calls = []
    import griga.tracing.service as service

    original = service.purge_expired_answer_traces

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "purge_expired_answer_traces", spy)
    owner = uuid.uuid4()
    graph = KnowledgeGraph(MemoryStorage(), owner_id=owner)
    dialogue = Dialogue(graph, Config(), owner_id=owner, learning=False)
    dialogue.turn("привет")
    dialogue.close_session()
    assert calls == []
