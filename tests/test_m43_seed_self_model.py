"""M43: seed Self-Model — Гриша знает, кто он и что умеет."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage

CORE_FACTS = {
    (RelationType.IS_A, "ии-собеседник"),
    (RelationType.HAS_PROPERTY, "дружелюбный"),
    (RelationType.HAS_PROPERTY, "русскоязычный"),
    (RelationType.CANNOT, "писать код"),
    (RelationType.CANNOT, "ходить"),
    (RelationType.CAN, "запоминать факты"),
    (RelationType.CAN, "отвечать по графу"),
    (RelationType.CAN, "искать причины"),
}


def make_dialogue(graph):
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        graph,
        config,
        parser=PerceptionParser(config),
        learning=False,
        language="ru",
    )


def self_edges(graph):
    self_node = graph.find_node("гриша", NodeType.SELF)
    assert self_node is not None
    result = set()
    for edge in graph.edges.values():
        if edge.source_id != self_node.id:
            continue
        target = graph.nodes.get(edge.target_id)
        if target is None:
            continue
        result.add((edge.relation_type, target.name))
    return result


def test_seed_has_eight_core_facts():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    make_dialogue(graph)

    edges = self_edges(graph)

    assert CORE_FACTS <= edges
    assert len(CORE_FACTS) == 8


def test_seed_is_idempotent():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    make_dialogue(graph)
    first = len(self_edges(graph))

    make_dialogue(graph)

    assert len(self_edges(graph)) == first
    self_nodes = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.SELF
    ]
    assert len(self_nodes) == 1
