"""BUG-006: «а причем тут я?» — вопрос о связи со мной, а не no_fact.

Реплика должна разбираться без ошибки ``no_fact``, получать маркер
``connection_question`` и уходить в уточнение, а не в ответ по случайному
узлу графа (``ANSWER_DIRECTLY`` / «Это узел.»).
"""

from __future__ import annotations

import pytest

from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.speech.generator import Generator, TurnContext
from griga.speech.intents import Intent, choose_intent
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader, WorkingMemory

PHRASE = "а причем тут я?"
CONNECTION_PHRASES = (
    "а причем тут я?",
    "причем тут я?",
    "при чём тут я?",
    "а я тут причем?",
    "как это связано со мной?",
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser()


@pytest.mark.parametrize("phrase", CONNECTION_PHRASES)
def test_connection_question_parsed_without_no_fact(parser, phrase):
    result = parser.parse(phrase)

    assert result.error is None
    assert result.markers.is_question is True
    assert result.markers.connection_question is True
    assert result.statements == ()
    assert result.facts() == ()


def test_choose_intent_clarifies_connection_question(parser):
    result = parser.parse(PHRASE)
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    memory = WorkingMemory((), 0.0, 5)

    decision = choose_intent(result, graph, memory)

    assert decision.intent is not Intent.ANSWER_DIRECTLY
    assert decision.intent is Intent.CLARIFY
    assert decision.reason == "connection question"


def test_symbolic_answer_is_not_random_node(parser):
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
    memory = Spreader(graph).activate([node], top_k=5)

    result = parser.parse(PHRASE)
    decision = choose_intent(result, graph, memory, None)
    response = Generator(graph).generate(result, memory, TurnContext())

    assert decision.intent is Intent.CLARIFY
    assert response.text != "Это узел."
    assert "узел" not in response.text.casefold()
    assert response.construction_id.startswith("clarify_")
    assert response.intent is Intent.CLARIFY
    assert response.used_node_ids == ()
