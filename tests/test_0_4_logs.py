"""Блок 0.4: структурированный JSONL-лог и конфиг [logging] (P2)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.config import Config, LoggingConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.logger import SessionLogger, StructuredLogger, TraceLogger
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage


UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _lines(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def test_structured_logger_writes_schema_v1(tmp_path):
    clock = FakeTimeProvider(START)
    logger = StructuredLogger(
        tmp_path, clock=clock, session_id="sess-1", channel="cli"
    )
    assert logger.filepath.exists()
    assert logger.filepath.suffix == ".jsonl"
    logger.log("USER_INPUT", "секретная фраза")
    clock.advance(0.25)
    logger.log("INTENT", "small_talk")

    records = _lines(logger.filepath)
    assert len(records) == 2
    assert [item["seq"] for item in records] == [1, 2]
    assert all(item["schema"] == "griga.trace.v1" for item in records)
    assert all(item["session_id"] == "sess-1" for item in records)
    assert all(item["channel"] == "cli" for item in records)
    assert records[0]["ts"] == START.isoformat()
    assert records[0]["turn"] == 1
    assert records[1]["turn"] == 1
    assert records[0]["dt_ms"] == 0
    assert records[1]["dt_ms"] == 250

    first = records[0]["data"]
    assert first["text_len"] == len("секретная фраза")
    assert first["text_sha256"] == hashlib.sha256(
        "секретная фраза".encode("utf-8")
    ).hexdigest()
    raw = logger.filepath.read_text(encoding="utf-8")
    assert "секретная фраза" not in raw


def test_structured_logger_sanitizes_known_events(tmp_path):
    clock = FakeTimeProvider(START)
    logger = StructuredLogger(tmp_path, clock=clock)
    logger.log(
        "PARSER_NODES",
        [
            {"lemma": "кошка", "type": "concept"},
            {"lemma": "собака", "type": "concept"},
        ],
    )
    logger.log(
        "PARSER_STATEMENTS",
        [
            {"s": "я", "r": "related_to", "o": "кошка", "question": False},
            {"s": "кто", "r": "is_a", "o": "кот", "question": True},
        ],
    )
    logger.log(
        "ACTIVATION",
        [
            {"name": "кошка", "type": "concept", "activation": 0.8},
            {"name": "собака", "type": "concept", "activation": 0.4},
        ],
    )
    logger.log(
        "VERIFIER_RESULT",
        {
            "allowed": False,
            "reason": "hallucination",
            "message": "сырой текст проверки",
            "violations": ["unknown_fact: кошка", "raw_sentence"],
        },
    )
    logger.log(
        "ARBITER",
        {
            "winner": "symbolic",
            "coverage_symbolic": 1,
            "coverage_llm": 0,
            "reason": "tie",
        },
    )
    logger.log("LLM_PROMPT", {
        "system": "система",
        "user": "реплика",
        "facts": ["a", "b"],
        "unknown_words": ["x"],
        "intent_hint": "small_talk",
        "language": "ru",
    })

    records = {item["event"]: item["data"] for item in _lines(logger.filepath)}
    assert records["PARSER_NODES"]["count"] == 2
    assert records["PARSER_NODES"]["types"] == {"concept": 2}
    assert records["PARSER_STATEMENTS"]["questions"] == 1
    activation = records["ACTIVATION"]
    assert activation["count"] == 2
    assert activation["max_activation"] == 0.8
    assert "кошка" not in json.dumps(activation, ensure_ascii=False)
    verifier = records["VERIFIER_RESULT"]
    assert verifier["allowed"] is False
    assert verifier["reason"] == "hallucination"
    assert verifier["violations_count"] == 2
    assert verifier["violation_codes"] == ["unknown_fact", "raw_sentence"]
    assert "сырой" not in json.dumps(verifier, ensure_ascii=False)
    arbiter = records["ARBITER"]
    assert arbiter["winner"] == "symbolic"
    assert arbiter["coverage_symbolic"] == 1
    prompt = records["LLM_PROMPT"]
    assert prompt["system_len"] == len("система")
    assert prompt["user_len"] == len("реплика")
    assert prompt["facts_count"] == 2
    assert prompt["unknown_words_count"] == 1
    assert "реплика" not in json.dumps(prompt, ensure_ascii=False)


def test_structured_logger_include_text_and_truncation(tmp_path):
    clock = FakeTimeProvider(START)
    logger = StructuredLogger(tmp_path, clock=clock, include_text=True)
    phrase = "уникальная фраза " * 100
    logger.log("USER_INPUT", phrase)
    raw = logger.filepath.read_text(encoding="utf-8")
    assert "уникальная фраза" in raw

    short = StructuredLogger(
        tmp_path / "short", clock=clock, include_text=True, max_event_chars=512
    )
    short.log("USER_INPUT", phrase)
    lines = short.filepath.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert len(lines[0]) <= 512
    record = json.loads(lines[0])
    assert record["data"]["truncated"] is True
    assert "уникальная фраза" not in lines[0]


def test_session_logger_writes_text_and_jsonl_with_same_stem(tmp_path):
    clock = FakeTimeProvider(START)
    logger = SessionLogger(
        tmp_path, clock=clock, session_id="s1", channel="test"
    )
    assert logger.filepath.suffix == ".txt"
    assert logger.jsonl_path.suffix == ".jsonl"
    assert logger.filepath.stem == logger.jsonl_path.stem
    logger.log("USER_INPUT", "Привет")
    logger.log("FINAL_RESPONSE", "Привет!")
    assert "=== ГРИША ТРАССИРОВКА ===" in logger.filepath.read_text(
        encoding="utf-8"
    )
    records = _lines(logger.jsonl_path)
    assert [item["event"] for item in records] == [
        "USER_INPUT",
        "FINAL_RESPONSE",
    ]
    assert records[0]["data"]["text_len"] == len("Привет")


class _FakeStylist:
    def generate(self, user_text, facts, intent, unknown_words=None, **kwargs):
        return "Трава — это растение."


def test_dialogue_writes_jsonl_steps_without_raw_text(tmp_path):
    from griga.config import Config

    clock = FakeTimeProvider(START)
    logger = SessionLogger(
        tmp_path, clock=clock, session_id="s2", channel="cli"
    )
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph,
        Config(),
        learning=False,
        use_llm_stylist=True,
        stylist=_FakeStylist(),
        trace_logger=logger,
    )
    dialogue.turn("секретный вопрос про траву")

    records = _lines(logger.jsonl_path)
    events = {item["event"] for item in records}
    for step in (
        "USER_INPUT",
        "PARSER_NODES",
        "PARSER_STATEMENTS",
        "GRAPH_APPLIED",
        "ACTIVATION",
        "INTENT",
        "SYMBOLIC_RESPONSE",
        "FINAL_RESPONSE",
    ):
        assert step in events
    raw = logger.jsonl_path.read_text(encoding="utf-8")
    assert "секретный вопрос про траву" not in raw
    for item in records:
        assert isinstance(item["data"], dict)
        assert item["dt_ms"] >= 0


def test_dialogue_include_text_writes_raw_text(tmp_path):
    from griga.config import Config

    clock = FakeTimeProvider(START)
    logger = SessionLogger(
        tmp_path,
        clock=clock,
        session_id="s3",
        channel="cli",
        include_text=True,
    )
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph, Config(), learning=False, trace_logger=logger
    )
    dialogue.turn("уникальная реплика для проверки")
    raw = logger.jsonl_path.read_text(encoding="utf-8")
    assert "уникальная реплика для проверки" in raw


def test_logs_do_not_go_into_graph(tmp_path):
    from griga.config import Config

    storage = MemoryStorage()
    graph = KnowledgeGraph(storage)
    logger = SessionLogger(tmp_path, clock=FakeTimeProvider(START))
    dialogue = Dialogue(graph, Config(), learning=False, trace_logger=logger)
    before_nodes = len(graph.nodes)
    before_edges = len(graph.edges)
    dialogue.turn("привет")
    assert len(graph.nodes) == before_nodes
    assert len(graph.edges) == before_edges

    source = (
        Path(__file__).resolve().parent.parent / "griga" / "logger.py"
    ).read_text(encoding="utf-8")
    for forbidden in (
        "griga.storage",
        "griga.graph",
        "griga.dialogue",
        "import storage",
    ):
        assert forbidden not in source


def test_trace_logger_unchanged_and_gitignore(tmp_path):
    logger = TraceLogger(tmp_path)
    assert logger.filepath.suffix == ".txt"
    assert "=== ГРИША ТРАССИРОВКА ===" in logger.filepath.read_text(
        encoding="utf-8"
    )
    root = Path(__file__).resolve().parent.parent
    gitignore = (root / ".gitignore").read_text(encoding="utf-8")
    assert "logs/" in gitignore
    assert "*.jsonl" in gitignore


def test_logging_and_visualization_config_defaults_and_validation(tmp_path):
    cfg = load_config()
    assert cfg.logging == LoggingConfig()
    assert cfg.visualization.max_nodes == 500

    custom = tmp_path / "config.toml"
    custom.write_text(
        "[logging]\ninclude_text = true\nmax_event_chars = 1024\n"
        "[visualization]\nmax_nodes = 7\n",
        encoding="utf-8",
    )
    loaded = load_config(custom)
    assert loaded.logging.include_text is True
    assert loaded.logging.max_event_chars == 1024
    assert loaded.visualization.max_nodes == 7

    old = tmp_path / "old.toml"
    old.write_text("[activation]\ndecay = 0.9\n", encoding="utf-8")
    old_cfg = load_config(old)
    assert old_cfg.logging == LoggingConfig()
    assert old_cfg.visualization.max_nodes == 500

    bad = tmp_path / "bad.toml"
    bad.write_text("[logging]\nmax_event_chars = 100\n", encoding="utf-8")
    with pytest.raises(ValueError, match="max_event_chars"):
        load_config(bad)

    bad_vis = tmp_path / "bad_vis.toml"
    bad_vis.write_text("[visualization]\nmax_nodes = 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="max_nodes"):
        load_config(bad_vis)
