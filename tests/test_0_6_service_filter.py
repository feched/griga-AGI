"""Блок 0.6 (P2): service-фильтр в Spreader/intents/graph."""

from __future__ import annotations

import uuid

from griga.config import Config, MemoryConfig
from griga.graph.azbuka import load_azbuka
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Mention, ParseResult
from griga.speech import intents as intents_module
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import ActivatedNode, Spreader, WorkingMemory
from griga.tracing.marks import (
    ANSWER_TRACE_KIND,
    SERVICE_NODE_KINDS,
    is_service_node,
)


def _graph_with_service():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-service")
    load_azbuka(graph)
    grass = graph.add_node(
        Node(
            "трава",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    plant = graph.add_node(
        Node(
            "растение",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    service = graph.add_node(
        Node(
            "answer_trace_s-service_0",
            NodeType.EVENT,
            metadata={"kind": ANSWER_TRACE_KIND, "service": True, "source": "answer_trace"},
            scope="user",
            origin="inferred",
            owner_id=owner,
            confidence=1.0,
        ),
        session_id="s-service",
    )
    grass_edge = graph.add_edge(
        Edge(
            grass.id,
            plant.id,
            RelationType.IS_A,
            weight=0.9,
            metadata={"label": "это", "scope": "user", "owner_id": str(owner)},
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    service_edge = graph.add_edge(
        Edge(
            grass.id,
            service.id,
            RelationType.RELATED_TO,
            weight=0.9,
            metadata={"label": "связано", "scope": "user", "owner_id": str(owner)},
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    return graph, owner, grass, plant, service, grass_edge, service_edge


def test_is_service_node_variants():
    assert ANSWER_TRACE_KIND == "answer_trace"
    assert SERVICE_NODE_KINDS == frozenset(
        {"answer_trace", "session_episode", "reflection"}
    )
    service = Node("x", NodeType.EVENT, metadata={"service": True, "kind": "other"})
    assert is_service_node(service) is True
    for kind in ("answer_trace", "session_episode", "reflection"):
        node = Node("x", NodeType.EVENT, metadata={"kind": kind})
        assert is_service_node(node) is True
    plain = Node("x", NodeType.CONCEPT, metadata={"kind": "concept"})
    assert is_service_node(plain) is False
    assert is_service_node(Node("x", NodeType.CONCEPT)) is False
    assert is_service_node(None) is False
    assert is_service_node(object()) is False


def test_spreader_filters_service_nodes_everywhere():
    graph, owner, grass, plant, service, _grass_edge, service_edge = (
        _graph_with_service()
    )
    activated: list[str] = []
    spreader = Spreader(
        graph,
        Config(memory=MemoryConfig(top_k=8)),
        on_activate=lambda node, context: activated.append(node.name),
    )

    assert spreader.initialize([service]) == {}
    assert spreader.step([service]) == {}
    assert service.id not in spreader.last_activation
    assert service.id not in spreader.last_memory.node_ids()

    activation = spreader.step(
        [grass],
        prior_state={service.id: 0.9, grass.id: 0.5},
    )
    assert service.id not in activation
    assert service.id not in spreader.last_activation
    assert service.id not in spreader.last_memory.node_ids()
    assert plant.id in activation
    assert service.name not in activated

    assert spreader._edge_allowed(service_edge) is False
    outgoing, incoming = spreader._spreading_edges(grass.id)
    assert service_edge.id not in {edge.id for edge in outgoing + incoming}
    assert _grass_edge.id in {edge.id for edge in outgoing}

    memory = spreader.working_memory({service.id: 1.0, plant.id: 0.9})
    assert [item.id for item in memory.items] == [plant.id]

    # Дублирующая проверка kind без service=True.
    session_episode = graph.add_node(
        Node(
            "session_episode_x",
            NodeType.EVENT,
            metadata={"kind": "session_episode"},
            scope="user",
            origin="inferred",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    reflection = graph.add_node(
        Node(
            "reflection_x",
            NodeType.EVENT,
            metadata={"kind": "reflection"},
            scope="user",
            origin="inferred",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    assert spreader.initialize([session_episode, reflection]) == {}
    assert spreader.working_memory(
        {session_episode.id: 1.0, reflection.id: 0.9, grass.id: 0.8}
    ).node_ids() == [grass.id]


def test_find_visible_node_hides_service_but_find_node_raw_sees_it():
    graph, owner, grass, _plant, service, _e1, _e2 = _graph_with_service()
    assert graph.find_visible_node(service.name, None, owner) is None
    assert graph.find_visible_node(service.name, NodeType.EVENT, owner) is None
    assert graph.find_visible_node("трава", NodeType.CONCEPT, owner) is grass
    assert graph.find_node(service.name, NodeType.EVENT, owner) is service

    for kind in ("session_episode", "reflection"):
        node = graph.add_node(
            Node(
                f"{kind}_visible",
                NodeType.EVENT,
                metadata={"kind": kind},
                scope="user",
                origin="inferred",
                owner_id=owner,
            ),
            session_id="s-service",
        )
        assert graph.find_visible_node(node.name, None, owner) is None
        assert graph.find_node(node.name, NodeType.EVENT, owner) is node


def test_topic_node_ignores_service_memory_and_service_mentions():
    graph, owner, grass, _plant, service, _e1, _e2 = _graph_with_service()
    memory = WorkingMemory(
        items=(ActivatedNode(service, 1.0),),
        threshold=0.1,
        top_k=5,
    )
    parse = ParseResult(text="")
    assert intents_module.topic_node(parse, graph, memory, owner) is None

    parse_mention = ParseResult(
        text=service.name,
        nodes=(
            Mention(
                lemma=service.name,
                form=service.name,
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    assert intents_module.topic_node(parse_mention, graph, memory, owner) is None

    normal_memory = WorkingMemory(
        items=(ActivatedNode(grass, 1.0),),
        threshold=0.1,
        top_k=5,
    )
    assert (
        intents_module.topic_node(ParseResult(text=""), graph, normal_memory, owner)
        is grass
    )
    assert intents_module.answer_topic(service, None) is None
    assert intents_module.answer_topic(grass, None) is grass


def test_visible_edges_and_personal_subgraph_skip_service():
    graph, owner, grass, _plant, service, grass_edge, service_edge = (
        _graph_with_service()
    )
    edges = intents_module.visible_edges(graph, grass, owner)
    edge_ids = {edge.id for edge in edges}
    assert service_edge.id not in edge_ids
    assert grass_edge.id in edge_ids

    service_concept = graph.add_node(
        Node(
            "студент",
            NodeType.CONCEPT,
            metadata={"service": True, "kind": "answer_trace"},
            scope="user",
            origin="inferred",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    memory = WorkingMemory(
        items=(ActivatedNode(service_concept, 1.0),),
        threshold=0.1,
        top_k=5,
    )
    targets = intents_module.personal_subgraph_targets(graph, memory, owner)
    assert service_concept.id not in {node.id for node in targets}
    assert targets == []

    normal_student = graph.add_node(
        Node(
            "ученик",
            NodeType.CONCEPT,
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    human_edge = graph.add_edge(
        Edge(
            normal_student.id,
            service_concept.id,
            RelationType.IS_A,
            weight=0.8,
            metadata={"scope": "user", "owner_id": str(owner)},
            scope="user",
            origin="user",
            owner_id=owner,
        ),
        session_id="s-service",
    )
    assert intents_module._edge_touches_service(graph, human_edge) is True
