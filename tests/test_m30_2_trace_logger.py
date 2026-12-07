"""M30.2: трассировка ходов диалога в logs/."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.logger import DEFAULT_LOG_DIR, PROJECT_ROOT, TraceLogger
from griga.perception.parser import PerceptionParser


class MemoryStorage:
    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


class FakeStylist:
    def __init__(self, text):
        self.text = text

    def generate(self, user_text, facts, intent, unknown_words=None):
        return self.text


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(Config())


def make_dialogue(parser, tmp_path, *, stylist=None):
    graph = KnowledgeGraph(MemoryStorage())
    grass = graph.add_node(Node("трава"))
    plant = graph.add_node(Node("растение"))
    graph.add_edge(
        Edge(
            source_id=grass.id,
            target_id=plant.id,
            relation_type=RelationType.IS_A,
            weight=0.8,
        )
    )
    trace = TraceLogger(tmp_path)
    dialogue = Dialogue(
        graph,
        Config(),
        parser=parser,
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        trace_logger=trace,
    )
    return dialogue, trace


def test_default_log_dir_is_anchored_to_project_root():
    assert DEFAULT_LOG_DIR == PROJECT_ROOT / "logs"
    assert (PROJECT_ROOT / "config.toml").exists()


def test_trace_logger_creates_file_with_header(tmp_path):
    logger = TraceLogger(tmp_path)

    assert logger.filepath.parent == tmp_path
    assert logger.filepath.name.startswith("session_")
    header = logger.filepath.read_text(encoding="utf-8")
    assert "=== ГРИША ТРАССИРОВКА ===" in header
    assert "Дата старта:" in header


def test_trace_logger_writes_string_and_json_steps(tmp_path):
    logger = TraceLogger(tmp_path)

    logger.log("user_input", "Привет")
    logger.log("facts", {"subject": "трава", "object": "растение"})
    logger.log("empty", [])

    text = logger.filepath.read_text(encoding="utf-8")
    assert "--- [USER_INPUT] ---" in text
    assert "Привет" in text
    assert "--- [FACTS] ---" in text
    assert '"subject": "трава"' in text
    assert "--- [EMPTY] ---" in text


def test_trace_logger_does_not_overwrite_same_second(tmp_path):
    first = TraceLogger(tmp_path)
    second = TraceLogger(tmp_path)

    assert first.filepath != second.filepath


def test_dialogue_traces_all_steps(tmp_path, parser):
    dialogue, trace = make_dialogue(
        parser, tmp_path, stylist=FakeStylist("Привет!")
    )

    dialogue.turn("Привет")

    text = trace.filepath.read_text(encoding="utf-8")
    for step in (
        "USER_INPUT",
        "PARSER_NODES",
        "PARSER_STATEMENTS",
        "PARSER_MARKERS",
        "ACTIVATION",
        "INTENT",
        "SYMBOLIC_RESPONSE",
        "LLM_PROMPT",
        "LLM_RAW_OUTPUT",
        "VERIFIER_RESULT",
        "FINAL_RESPONSE",
    ):
        assert f"[{step}]" in text
    assert "Привет!" in text


def test_dialogue_trace_contains_parser_statement(tmp_path, parser):
    dialogue, trace = make_dialogue(parser, tmp_path)

    dialogue.turn("Трава — это растение.")

    text = trace.filepath.read_text(encoding="utf-8")
    assert '"s": "трава"' in text
    assert '"r": "is_a"' in text
    assert '"o": "растение"' in text


def test_dialogue_trace_records_verifier_rejection(tmp_path, parser):
    dialogue, trace = make_dialogue(
        parser, tmp_path, stylist=FakeStylist("Трава — это камень.")
    )

    turn = dialogue.turn("Что такое трава?")

    text = trace.filepath.read_text(encoding="utf-8")
    assert "[VERIFIER_RESULT]" in text
    assert '"allowed": false' in text
    assert '"reason": "hallucination"' in text
    assert "[LLM_REJECTED]" in text
    assert "камень" not in turn.response


def test_dialogue_without_trace_creates_no_logger(tmp_path, parser):
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph,
        Config(),
        parser=parser,
        learning=False,
        trace=False,
    )

    assert dialogue.logger is None
