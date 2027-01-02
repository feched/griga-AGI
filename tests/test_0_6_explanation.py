"""Блок 0.6 (P3): объяснение без внешних моделей, фразы, шаблоны, /why."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace, TraceClaim
from griga.tracing.explain import (
    EXPLAIN_CONSTRUCTION_ID,
    EXPLAIN_INTENT,
    format_answer_explanation,
    format_no_trace,
    is_explain_answer_request,
    load_explain_templates,
)

ROOT = Path(__file__).resolve().parents[1]


def _config() -> Config:
    return Config(memory=MemoryConfig(top_k=8))


def _graph_with_fact(owner):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-explain")
    grass = graph.add_node(
        Node("трава", NodeType.CONCEPT, scope="user", origin="user", owner_id=owner),
        session_id="s-explain",
    )
    plant = graph.add_node(
        Node(
            "растение",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-explain",
    )
    edge = graph.add_edge(
        Edge(
            grass.id,
            plant.id,
            RelationType.IS_A,
            weight=0.9,
            metadata={
                "label": "это",
                "status": "confirmed",
                "scope": "user",
                "source": "user",
            },
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-explain",
    )
    return storage, graph, grass, plant, edge


def test_explain_request_detector_positive_and_negative():
    positives = [
        "Объясни, почему ты сказал X",
        "Почему ты так сказал?",
        "Почему ты это сказал?",
        "объясни, почему ты ответил так",
        "Поясни, пожалуйста, почему ты так сказал",
        "Скажи, почему ты говоришь это",
        "почему ты об этом сказал",
        "/why",
        "  /why  ",
    ]
    for text in positives:
        assert is_explain_answer_request(text) is True, text

    negatives = [
        "Объясни, почему небо голубое",
        "Почему я пошел в военкомат?",
        "Из-за чего я пошел в военкомат?",
        "Почему трава зелёная?",
        "Расскажи, почему ты сказал X",
        "",
        None,
    ]
    for text in negatives:
        assert is_explain_answer_request(text) is False, text


def test_templates_load_and_fail_fast(tmp_path):
    templates = load_explain_templates()
    assert templates["schema"] == "griga.explain_templates.v1"
    assert templates["epistemic"]["know"]
    broken = dict(templates)
    broken.pop("intro")
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="missing key intro"):
        load_explain_templates(path)

    broken_epistemic = dict(templates)
    broken_epistemic["epistemic"] = {"know": "x"}
    path2 = tmp_path / "broken2.json"
    path2.write_text(
        json.dumps(broken_epistemic, ensure_ascii=False), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="missing key epistemic"):
        load_explain_templates(path2)


def test_explanation_scenario_free_phrase_without_graph_writes():
    owner = uuid.uuid4()
    storage, graph, _grass, _plant, _edge = _graph_with_fact(owner)
    dialogue = Dialogue(
        graph,
        _config(),
        owner_id=owner,
        session_id="s-explain",
        learning=False,
    )
    first = dialogue.turn("что такое трава?")
    assert first.answer_trace is not None
    assert first.response == "Трава — это растение."
    last_trace = dialogue.last_answer_trace
    nodes_before = len(graph.nodes)
    edges_before = len(graph.edges)
    trace_events_before = dialogue.answer_traces

    # Объяснение не должно звать генератор/Верификатор.
    def fail(*args, **kwargs):
        raise AssertionError("generator/verifier must not be called")

    dialogue.realizer.realize = fail
    dialogue.verifier.verify = fail

    second = dialogue.turn("Объясни, почему ты сказал X")
    text = second.response
    assert text.strip()
    assert "трава" in text.lower()
    assert "растение" in text.lower()
    assert "это" in text.lower()
    assert "знаю точно" in text
    assert "{" not in text
    assert '"claim_hash"' not in text
    assert '"schema"' not in text
    assert second.intent == EXPLAIN_INTENT == "explain_answer"
    assert second.construction_id == EXPLAIN_CONSTRUCTION_ID
    assert second.plan is None
    assert second.answer_trace is None
    assert len(graph.nodes) == nodes_before
    assert len(graph.edges) == edges_before
    assert dialogue.last_answer_trace is last_trace
    assert dialogue.answer_traces == trace_events_before
    assert dialogue.explain_last_answer() == text
    assert dialogue.explain_last_answer(turn_id=0) == text


def test_epistemic_labels_verdicts_and_hidden_claims(tmp_path):
    owner = uuid.uuid4()
    storage, graph, _grass, _plant, edge = _graph_with_fact(owner)
    templates = load_explain_templates()
    claims = (
        TraceClaim(
            claim_hash="sha256:" + "1" * 64,
            edge_ids=(edge.id,),
            node_ids=(edge.source_id, edge.target_id),
            relation="is_a",
            verdict="supported",
            sentence_index=0,
            epistemic="know",
        ),
        TraceClaim(
            claim_hash="sha256:" + "2" * 64,
            edge_ids=(edge.id,),
            node_ids=(edge.source_id, edge.target_id),
            relation="is_a",
            verdict="unsupported",
            sentence_index=1,
            epistemic="suppose",
        ),
        TraceClaim(
            claim_hash="sha256:" + "3" * 64,
            edge_ids=(edge.id,),
            node_ids=(edge.source_id, edge.target_id),
            relation="is_a",
            verdict="contradicted",
            sentence_index=2,
            epistemic="unknown",
        ),
        TraceClaim(
            claim_hash="sha256:" + "4" * 64,
            edge_ids=(uuid.uuid4(),),
            node_ids=(),
            relation="is_a",
            verdict="dropped",
            sentence_index=3,
            epistemic="know",
            dropped=True,
        ),
    )
    trace = AnswerTrace(
        owner_id=owner,
        session_id="s-explain",
        scope="user",
        turn_id=7,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=7,
        claims_supported=1,
        claims_unsupported=3,
        claims_dropped=1,
        has_unsupported=True,
        epistemic_counts=(("know", 2), ("suppose", 1), ("unknown", 1)),
        claims=claims,
        created_at="2026-12-31T12:00:00+00:00",
    )
    text = format_answer_explanation(graph, trace, templates=templates)
    assert "знаю точно" in text
    assert "предполагаю" in text
    assert "не знаю точно" in text
    assert "не подтверждено графом" in text
    assert "противоречит графу" in text
    assert "вырезано проверкой" in text
    assert "(сейчас недоступно)" in text
    assert "И ещё 3 утверждений без подробностей." in text
    assert "{" not in text
    # Хэш-строка для claim без ребра/relation != "—".
    no_edge = AnswerTrace(
        owner_id=owner,
        session_id="s-explain",
        scope="user",
        turn_id=1,
        claims_total=1,
        claims=(
            TraceClaim(
                claim_hash="sha256:" + "a" * 64,
                relation="is_a",
                verdict="unverified",
                sentence_index=0,
                epistemic="unknown",
            ),
        ),
    )
    hash_text = format_answer_explanation(graph, no_edge, templates=templates)
    assert "sha256:aaaaa" in hash_text
    assert "трава" not in hash_text.lower()

    # Claim с node_ids без ребра показывает имена узлов из графа.
    node_backed = AnswerTrace(
        owner_id=owner,
        session_id="s-explain",
        scope="user",
        turn_id=2,
        claims_total=1,
        claims=(
            TraceClaim(
                claim_hash="sha256:" + "b" * 64,
                edge_ids=(),
                node_ids=(edge.source_id, edge.target_id),
                relation="is_a",
                verdict="supported",
                sentence_index=0,
                epistemic="know",
            ),
        ),
    )
    node_text = format_answer_explanation(
        graph, node_backed, templates=templates
    )
    assert "трава" in node_text.lower()
    assert "растение" in node_text.lower()
    assert "знаю точно" in node_text


def test_no_trace_and_negative_phrases_do_not_intercept():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), _config(), learning=False
    )
    expected = format_no_trace()
    assert dialogue.explain_last_answer() == expected
    nodes_before = len(dialogue.graph.nodes)
    turn = dialogue.turn("Почему ты так сказал?")
    assert turn.response == expected
    assert turn.intent == "explain_answer"
    assert turn.plan is None
    assert turn.answer_trace is None
    assert len(dialogue.graph.nodes) == nodes_before

    for text in (
        "Объясни, почему небо голубое",
        "Почему я пошел в военкомат?",
        "Из-за чего я пошел в военкомат?",
        "Почему трава зелёная?",
    ):
        result = dialogue.turn(text)
        assert result.intent != "explain_answer", text


def test_constructions_and_intents_unchanged():
    raw = json.loads(
        (ROOT / "griga" / "speech" / "constructions.json").read_text(
            encoding="utf-8"
        )
    )
    items = raw["constructions"] if isinstance(raw, dict) else raw
    assert len(items) == 175
    assert len({item["intent"] for item in items}) == 36


def test_cli_why_prints_explanation_without_turn(monkeypatch, capsys):
    from griga.interfaces import cli as cli_module
    from griga.logger import SessionLogger

    class _DummyLogger:
        def __init__(self, *args, **kwargs):
            self.filepath = Path("dummy.txt")
            self.jsonl_path = Path("dummy.jsonl")

        def log(self, step, data):
            pass

        def close(self):
            pass

    monkeypatch.setattr("%s.SessionLogger" % "griga.logger", _DummyLogger)
    inputs = iter(["/why", "/exit"])
    monkeypatch.setattr("builtins.input", lambda *args: next(inputs))
    storage = MemoryStorage()
    code = cli_module._run_chat(_config(), storage=storage)
    assert code == 0
    out = capsys.readouterr().out
    assert format_no_trace() in out
    assert SessionLogger is not None
