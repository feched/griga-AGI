"""Тесты очистки мусорных рёбер и узлов (M33 cleanup)."""

from scripts.cleanup_graph_junk import apply_plan, build_plan

from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType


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

    def delete_node(self, node_id):
        self.nodes.pop(node_id, None)
        for edge_id, edge in list(self.edges.items()):
            if node_id in (edge.source_id, edge.target_id):
                self.edges.pop(edge_id)

    def delete_edge(self, edge_id):
        self.edges.pop(edge_id, None)


def _graph():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)

    def node(name, node_type=NodeType.CONCEPT, **metadata):
        item = Node(name=name, node_type=node_type, metadata=metadata)
        graph.add_node(item)
        return item

    def edge(source, target, relation, **metadata):
        return graph.add_edge(
            Edge(
                source_id=source.id,
                target_id=target.id,
                relation_type=relation,
                metadata=metadata,
            )
        )

    mars = node("марс")
    satellite = node("спутник")
    phobos = node("фобос", pos="PROPN", form="Фобос")
    deimos = node("деймос", pos="PROPN", form="Деймос")
    typo_phobos = node("фобосой", pos="PROPN", form="Фобос")
    typo_deimos = node("демос", pos="PROPN", form="Демос")

    edge(satellite, mars, RelationType.RELATED_TO, rule="possession")
    edge(satellite, mars, RelationType.PART_OF, label="часть")
    edge(phobos, satellite, RelationType.IS_A)
    edge(deimos, satellite, RelationType.IS_A)
    edge(satellite, phobos, RelationType.RELATED_TO, label="называться")
    edge(satellite, typo_phobos, RelationType.IS_A)
    edge(satellite, typo_deimos, RelationType.IS_A)

    wheel = node("колесо")
    car = node("машина")
    edge(wheel, car, RelationType.PART_OF, label="часть")

    return graph, storage, {
        "mars": mars,
        "satellite": satellite,
        "phobos": phobos,
        "deimos": deimos,
        "typo_phobos": typo_phobos,
        "typo_deimos": typo_deimos,
        "wheel": wheel,
        "car": car,
    }


def test_plan_removes_only_junk():
    graph, _, nodes = _graph()

    plan = build_plan(graph)
    planned_edges = {(edge.source_id, edge.target_id) for edge in plan.edges}
    planned_nodes = {node.id for node in plan.nodes}

    assert planned_nodes == {
        nodes["typo_phobos"].id,
        nodes["typo_deimos"].id,
    }
    assert (
        nodes["satellite"].id,
        nodes["mars"].id,
    ) in planned_edges
    assert (
        nodes["satellite"].id,
        nodes["phobos"].id,
    ) in planned_edges
    assert (
        nodes["wheel"].id,
        nodes["car"].id,
    ) not in planned_edges
    assert len(plan.edges) == 4


def test_apply_keeps_canonical_graph_and_is_idempotent():
    graph, storage, nodes = _graph()

    apply_plan(graph, build_plan(graph))
    graph = KnowledgeGraph(storage, system_context=True)

    assert nodes["typo_phobos"].id not in storage.nodes
    assert nodes["typo_deimos"].id not in storage.nodes
    assert nodes["phobos"].id in storage.nodes
    assert nodes["deimos"].id in storage.nodes
    assert graph.find_edge(
        nodes["satellite"].id,
        nodes["mars"].id,
        RelationType.RELATED_TO,
    )
    assert graph.find_edge(
        nodes["satellite"].id,
        nodes["mars"].id,
        RelationType.PART_OF,
    ) is None
    assert graph.find_edge(
        nodes["phobos"].id,
        nodes["satellite"].id,
        RelationType.IS_A,
    )

    assert build_plan(graph).empty
