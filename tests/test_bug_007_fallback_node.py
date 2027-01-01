"""BUG-007: PARSER_ERROR no_fact не должен подставлять случайный узел графа.

«Причем тут я?» парсер не разбирает в вопрос (error=no_fact), но если в
рабочей памяти активен узел «сущность»/«узел», генератор брал его как тему
и отвечал «Это узел.». Ожидается уточнение без подстановки случайного узла.
"""

from __future__ import annotations

import pytest

from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.perception.models import Markers, ParseError, ParseResult
from griga.speech.generator import Generator, TurnContext
from griga.speech.intents import Intent, choose_intent
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser()


def make_graph() -> tuple[KnowledgeGraph, Node, Node]:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    essence = Node(name="сущность", node_type=NodeType.CONCEPT)
    node = Node(name="узел", node_type=NodeType.CONCEPT)
    graph.add_node(essence)
    graph.add_node(node)
    graph.add_edge(
        Edge(
            source_id=node.id,
            target_id=essence.id,
            relation_type=RelationType.IS_A,
            weight=0.8,
        )
    )
    return graph, essence, node


def unparsed_question(reason: str = "no_fact") -> ParseResult:
    return ParseResult(
        text="причем тут я?",
        nodes=(),
        statements=(),
        unknown_words=(),
        markers=Markers(is_question=True),
        sentences=("причем тут я?",),
        error=ParseError(reason=reason, raw_text="причем тут я?"),
    )


def test_no_fact_with_active_memory_node_clarifies_instead_of_random_node():
    graph, _essence, node = make_graph()
    memory = Spreader(graph).activate([node], top_k=5)
    assert memory.names(), "нужен активный узел в рабочей памяти"

    result = unparsed_question("no_fact")
    decision = choose_intent(result, graph, memory, None)
    assert decision.intent is Intent.ANSWER_DIRECTLY

    response = Generator(graph).generate(result, memory, TurnContext())

    assert response.text != "Это узел."
    assert "узел" not in response.text.casefold()
    assert response.construction_id.startswith("clarify_")
    assert response.intent is Intent.CLARIFY
    assert response.used_node_ids == ()


def test_unknown_word_with_active_memory_node_clarifies_too():
    graph, _essence, node = make_graph()
    memory = Spreader(graph).activate([node], top_k=5)

    result = unparsed_question("unknown_word")
    response = Generator(graph).generate(result, memory, TurnContext())

    assert "узел" not in response.text.casefold()
    assert response.construction_id.startswith("clarify_")
    assert response.used_node_ids == ()


def test_real_graph_question_still_answered(parser):
    graph, essence, node = make_graph()
    parse = parser.parse("Что такое узел?")
    apply_parse(parse, graph)
    memory = Spreader(graph).activate([node], top_k=5)

    response = Generator(graph).generate(parse, memory, TurnContext())

    assert response.construction_id.startswith("answer_")
    assert "сущность" in response.text.casefold()
    assert essence.name in response.text.casefold()
