"""BUG-005: «а причем тут я?» не должен превращаться в «Это узел.».

Сквозной сценарий: в графе есть пользователь, сущность, друг, гриша,
колледж и связь «узел is_a сущность». На реплику «а причем тут я?»
парсер отдаёт no_fact, но в рабочей памяти активна «сущность», из-за чего
старый fallback генератора брал входящее ребро «узел is_a сущность» и
отвечал «Это узел.».

Ожидается уточнение («Не понял, о чём ты» / «Уточни» и т. п.) либо
уточнение от LLM, если стилист разрешён. В trace не должно быть
symbolic-ответа «Это узел.».
"""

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

MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)
PHRASE = "а причем тут я?"
LLM_CLARIFICATION = (
    "Я здесь, чтобы помочь тебе с вопросом. "
    "Пожалуйста, уточни, о чем именно ты спрашиваешь?"
)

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


class FakeStylist:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = list(outputs)
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def make_graph() -> KnowledgeGraph:
    """Граф из живого лога бага + узел «узел» как ловушка fallback."""
    graph = KnowledgeGraph(MemoryStorage())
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


def make_dialogue(
    parser,
    *,
    stylist: FakeStylist | None = None,
) -> tuple[Dialogue, TraceCollector]:
    collector = TraceCollector()
    return (
        Dialogue(
            make_graph(),
            CONFIG,
            parser=parser,
            learning=False,
            use_llm_stylist=stylist is not None,
            stylist=stylist,
            trace_logger=collector,
        ),
        collector,
    )


def _is_clarification(text: str) -> bool:
    normalized = " ".join(text.casefold().replace("ё", "е").split())
    return any(marker in normalized for marker in _CLARIFY_MARKERS)


def _assert_trace_has_no_node_answer(records: list[tuple[str, object]]) -> None:
    last_symbolic: str | None = None
    saw_final = False
    for step, data in records:
        if step == "SYMBOLIC_RESPONSE":
            last_symbolic = str(data).strip()
            assert last_symbolic.casefold().rstrip(".") != "это узел"
            assert "это узел" not in last_symbolic.casefold()
        elif step == "ARBITER":
            payload = data if isinstance(data, dict) else {}
            if payload.get("winner") == "symbolic":
                chosen = (last_symbolic or "").casefold().rstrip(".")
                assert chosen != "это узел"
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
    _assert_trace_has_no_node_answer(collector.records)


def test_prichyom_ya_with_stylist_allows_llm_clarification(parser):
    dialogue, collector = make_dialogue(
        parser,
        stylist=FakeStylist([LLM_CLARIFICATION]),
    )

    result = dialogue.turn(PHRASE)

    assert result.response.strip() != "Это узел."
    assert "узел" not in result.response.casefold()
    assert (
        _is_clarification(result.response)
        or result.response.strip() == LLM_CLARIFICATION
    )
    llm_steps = [
        data for step, data in collector.records if step == "LLM_RAW_OUTPUT"
    ]
    assert LLM_CLARIFICATION in [str(item).strip() for item in llm_steps]
    _assert_trace_has_no_node_answer(collector.records)
