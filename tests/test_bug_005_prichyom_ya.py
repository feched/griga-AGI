"""BUG-005: «а причем тут я?» не должен превращаться в «Это узел.»."""

from __future__ import annotations

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)
PHRASE = "а причем тут я?"

_CLARIFY_MARKERS = (
    "не понял",
    "не совсем понял",
    "уточни",
    "переформулир",
    "о чем",
    "имел в виду",
    "что ты имеешь",
    "подробнее",
    "расскажи",
    "запутал",
    "не уловил",
)


class TraceCollector:
    """Перехватывает trace-шаги Dialogue без записи файлов в logs/."""

    def __init__(self) -> None:
        self.records: list[tuple[str, object]] = []

    def log(self, step: str, data: object) -> None:
        self.records.append((step, data))


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def make_graph() -> KnowledgeGraph:
    """Граф из живого лога бага + узел «узел» как ловушка fallback."""
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    user = graph.add_node(Node(name="пользователь", node_type=NodeType.USER))
    essence = graph.add_node(Node(name="сущность", node_type=NodeType.CONCEPT))
    friend = graph.add_node(Node(name="друг", node_type=NodeType.CONCEPT))
    grisha = graph.add_node(Node(name="гриша", node_type=NodeType.SELF))
    college = graph.add_node(Node(name="колледж", node_type=NodeType.CONCEPT))
    node = graph.add_node(Node(name="узел", node_type=NodeType.CONCEPT))
    human = graph.add_node(Node(name="человек", node_type=NodeType.CONCEPT))

    def edge(source, target, relation, *, label=None, weight=0.8):
        metadata = {"label": label} if label else {}
        graph.add_edge(
            Edge(
                source_id=source.id,
                target_id=target.id,
                relation_type=relation,
                weight=weight,
                metadata=metadata,
            )
        )

    edge(user, college, RelationType.RELATED_TO, label="работать")
    edge(user, essence, RelationType.IS_A)
    edge(grisha, essence, RelationType.IS_A)
    edge(grisha, friend, RelationType.RELATED_TO, label="называть")
    edge(friend, human, RelationType.IS_A)
    edge(college, essence, RelationType.IS_A)
    # Ловушка бага: входящее is_a в «сущность» давало шаблон
    # answer_instances «Это {X}.» → «Это узел.».
    edge(node, essence, RelationType.IS_A)
    return graph


def make_dialogue(parser) -> tuple[Dialogue, TraceCollector]:
    collector = TraceCollector()
    return (
        Dialogue(
            make_graph(),
            CONFIG,
            parser=parser,
            learning=False,
            trace_logger=collector,
        ),
        collector,
    )


def _is_clarification(text: str) -> bool:
    normalized = " ".join(text.casefold().replace("ё", "е").split())
    return any(marker in normalized for marker in _CLARIFY_MARKERS)


def _assert_trace_has_no_node_answer(records: list[tuple[str, object]]) -> None:
    saw_final = False
    for step, data in records:
        if step == "SYMBOLIC_RESPONSE":
            assert "это узел" not in str(data).casefold()
        elif step == "FINAL_RESPONSE":
            saw_final = True
            assert str(data).strip().casefold().rstrip(".") != "это узел"
            assert "это узел" not in str(data).casefold()
    assert saw_final, "trace должен содержать FINAL_RESPONSE"


def test_prichyom_ya_clarifies_instead_of_eto_uzel(parser):
    dialogue, collector = make_dialogue(parser)

    result = dialogue.turn(PHRASE)

    assert result.response.strip() != "Это узел."
    assert "узел" not in result.response.casefold()
    assert _is_clarification(result.response)
    assert result.plan is not None
    _assert_trace_has_no_node_answer(collector.records)
