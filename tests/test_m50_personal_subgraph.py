"""M50.4 (ADR-050): персональный подграф активного события/действия."""

from __future__ import annotations

import uuid

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.azbuka import load_azbuka
from griga.graph.edge import (
    SCOPE_SESSION,
    SCOPE_SHARED,
    SCOPE_USER,
    STATUS_NEGATED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.speech.intents import (
    Intent,
    is_human_node,
    personal_subgraph_targets,
)
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import ActivatedNode, WorkingMemory

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(
    memory=MemoryConfig(top_k=8),
    perception=PerceptionConfig(udpipe_model=MODEL),
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def make_dialogue(
    graph: KnowledgeGraph | None = None,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> Dialogue:
    return Dialogue(
        graph if graph is not None else KnowledgeGraph(MemoryStorage(), system_context=True),
        CONFIG,
        owner_id=owner_id,
        session_id=session_id,
        learning=False,
        
    )


def node_named(graph: KnowledgeGraph, name: str) -> Node:
    for node in graph.nodes.values():
        if node.name == name:
            return node
    raise AssertionError(f"node {name!r} not found")


def add_human(graph: KnowledgeGraph, name: str) -> Node:
    node = graph.add_node(Node(name, NodeType.CONCEPT))
    human = node_named(graph, "человек")
    graph.add_edge(Edge(node.id, human.id, RelationType.IS_A, weight=1.0))
    return node


def memory_of(nodes, activation: float = 1.0) -> WorkingMemory:
    return WorkingMemory(
        items=tuple(ActivatedNode(node, activation) for node in nodes),
        threshold=0.1,
        top_k=10,
    )


def test_personal_subgraph_targets_returns_student_from_exam():
    dialogue = make_dialogue()

    turn = dialogue.turn("На экзамене студенты сдают ЕГЭ")
    targets = personal_subgraph_targets(dialogue.graph, turn.memory)
    names = [node.name for node in targets]

    assert names
    assert names[0] == "студент"
    assert "человек" not in names
    assert "пользователь" not in names


@pytest.mark.parametrize("question", ["Кто?", "Какие?", "Кто такие?"])
def test_personal_subgraph_intent_for_question_phrases(question):
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turn = dialogue.turn(question)

    assert turn.intent == "answer_personal_subgraph"
    assert turn.construction_id == "answer_personal_subgraph"
    assert "студент" in turn.response.casefold()
    assert "студент" in turn.memory.names()


def test_question_with_ege_topic_uses_personal_subgraph():
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turn = dialogue.turn("Кто сдает ЕГЭ?")

    assert turn.intent == "answer_personal_subgraph"
    assert turn.construction_id == "answer_personal_subgraph"
    assert "студент" in turn.response.casefold()


def test_explicit_human_definition_is_not_subgraph():
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turn = dialogue.turn("Кто такие студенты?")

    assert turn.intent != "answer_personal_subgraph"
    assert turn.construction_id == "answer_is_a"
    assert "студент" in turn.response.casefold()
    assert "человек" in turn.response.casefold()


@pytest.mark.parametrize("question", ["Кто ты?", "Что ты умеешь?"])
def test_self_questions_are_not_personal_subgraph(question):
    dialogue = make_dialogue()
    dialogue.turn("На экзамене студенты сдают ЕГЭ")

    turn = dialogue.turn(question)

    assert turn.intent == "answer_abilities"
    assert turn.construction_id.startswith("answer_abilities")
    assert "гриш" in turn.response.casefold()


def test_no_human_in_active_memory_no_subgraph():
    dialogue = make_dialogue()
    dialogue.turn("Трава зеленая")

    turn = dialogue.turn("Кто?")

    assert turn.intent != "answer_personal_subgraph"
    assert "студент" not in turn.response.casefold()


def test_is_human_node_uses_azbuka_and_user_defined_is_a():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    alice = add_human(graph, "Алиса")
    object_node = graph.add_node(Node("камень", NodeType.CONCEPT))
    user_node = graph.add_node(Node("я", NodeType.USER))

    assert is_human_node(graph, node_named(graph, "студент")) is True
    assert is_human_node(graph, node_named(graph, "человек")) is True
    assert is_human_node(graph, alice) is True
    assert is_human_node(graph, node_named(graph, "ЕГЭ")) is False
    assert is_human_node(graph, object_node) is False
    assert is_human_node(graph, user_node) is False


def test_personal_subgraph_targets_excludes_generic_humans():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    human = node_named(graph, "человек")
    generic_nodes = [
        human,
        add_human(graph, "люди"),
        add_human(graph, "пользователь"),
        add_human(graph, "гриша"),
    ]
    alice = add_human(graph, "Алиса")
    memory = memory_of([*generic_nodes, alice])

    targets = personal_subgraph_targets(graph, memory)

    assert [node.name for node in targets] == ["Алиса"]


def test_personal_subgraph_targets_filters_user_scope():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    event = graph.add_node(Node("экзамен", NodeType.EVENT))
    alice = add_human(graph, "Алиса")
    boris = add_human(graph, "Борис")
    shared = add_human(graph, "Общий")
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    graph.add_edge(
        Edge(
            event.id,
            alice.id,
            RelationType.RELATED_TO,
            weight=1.0,
            owner_id=owner_a,
            metadata={"scope": SCOPE_USER, "user_id": str(owner_a)},
        )
    )
    graph.add_edge(
        Edge(
            event.id,
            boris.id,
            RelationType.RELATED_TO,
            weight=1.0,
            owner_id=owner_b,
            metadata={"scope": SCOPE_USER, "user_id": str(owner_b)},
        )
    )
    graph.add_edge(
        Edge(
            event.id,
            shared.id,
            RelationType.RELATED_TO,
            weight=1.0,
            metadata={"scope": SCOPE_SHARED},
        )
    )
    memory = memory_of([event])

    names_a = [
        node.name for node in personal_subgraph_targets(graph, memory, owner_a)
    ]
    names_b = [
        node.name for node in personal_subgraph_targets(graph, memory, owner_b)
    ]
    legacy = [node.name for node in personal_subgraph_targets(graph, memory)]

    assert names_a == ["Алиса", "Общий"]
    assert names_b == ["Борис", "Общий"]
    assert legacy == ["Алиса", "Борис", "Общий"]


def test_personal_subgraph_targets_filters_session_scope():
    storage = MemoryStorage()
    graph_s1 = KnowledgeGraph(storage, session_id="s1", system_context=True)
    load_azbuka(graph_s1)
    event = graph_s1.add_node(Node("экзамен", NodeType.EVENT))
    first = add_human(graph_s1, "Первый")
    second = add_human(graph_s1, "Второй")
    graph_s1.add_edge(
        Edge(
            event.id,
            first.id,
            RelationType.RELATED_TO,
            weight=1.0,
            metadata={"scope": SCOPE_SESSION, "session_id": "s1"},
        )
    )
    graph_s1.add_edge(
        Edge(
            event.id,
            second.id,
            RelationType.RELATED_TO,
            weight=1.0,
            metadata={"scope": SCOPE_SESSION, "session_id": "s2"},
        )
    )
    memory = memory_of([event])

    names_s1 = [
        node.name
        for node in personal_subgraph_targets(graph_s1, memory)
    ]
    graph_s2 = graph_s1.for_session("s2")
    names_s2 = [
        node.name
        for node in personal_subgraph_targets(graph_s2, memory)
    ]

    assert names_s1 == ["Первый"]
    assert names_s2 == ["Второй"]


def test_personal_subgraph_ignores_inactive_and_azbuka_anchor_edges():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    event = graph.add_node(Node("экзамен", NodeType.EVENT))
    negated = add_human(graph, "Отрицаемый")
    azbuka_human = add_human(graph, "Азбучный")
    normal = add_human(graph, "Обычный")
    graph.add_edge(
        Edge(
            event.id,
            negated.id,
            RelationType.RELATED_TO,
            weight=1.0,
            metadata={"status": STATUS_NEGATED},
        )
    )
    graph.add_edge(
        Edge(
            event.id,
            azbuka_human.id,
            RelationType.INCLUDES,
            weight=1.0,
            metadata={"azbuka": True},
        )
    )
    graph.add_edge(
        Edge(
            event.id,
            normal.id,
            RelationType.RELATED_TO,
            weight=1.0,
        )
    )
    memory = memory_of([event])

    targets = personal_subgraph_targets(graph, memory)

    assert [node.name for node in targets] == ["Обычный"]


def test_personal_subgraph_targets_sorted_and_capped():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    event = graph.add_node(Node("экзамен", NodeType.EVENT))
    weights = [0.4, 1.0, 0.7, 0.6, 0.9, 0.5, 0.8]
    humans = [add_human(graph, f"Чел{index}") for index in range(1, 8)]
    for human, weight in zip(humans, weights):
        graph.add_edge(
            Edge(event.id, human.id, RelationType.RELATED_TO, weight=weight)
        )
    memory = memory_of([event])

    targets = personal_subgraph_targets(graph, memory)

    assert [node.name for node in targets] == [
        "Чел2",
        "Чел5",
        "Чел7",
        "Чел3",
        "Чел4",
    ]


def test_generator_lists_multiple_personal_subgraph_targets(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    load_azbuka(graph)
    alice = add_human(graph, "Алиса")
    boris = add_human(graph, "Борис")
    dialogue = make_dialogue(graph=graph)
    memory = WorkingMemory(
        items=(
            ActivatedNode(alice, 1.0),
            ActivatedNode(boris, 1.0),
        ),
        threshold=0.1,
        top_k=5,
    )

    generated = dialogue.generator.generate(parser.parse("Кто?"), memory)

    assert generated.intent is Intent.ANSWER_PERSONAL_SUBGRAPH
    assert generated.construction_id == "answer_personal_subgraph"
    assert "Алиса и Борис" in generated.text


def test_two_users_personal_subgraph_isolated_in_dialogue():
    storage = MemoryStorage()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    graph_a = KnowledgeGraph(storage, owner_id=owner_a)
    dialogue_a = make_dialogue(
        graph_a,
        owner_id=owner_a,
        session_id="s1",
    )
    dialogue_a.turn("На экзамене студенты сдают ЕГЭ")
    asked_a = dialogue_a.turn("Кто?")
    assert asked_a.intent == "answer_personal_subgraph"
    assert "студент" in asked_a.response.casefold()

    graph_b = KnowledgeGraph(storage, owner_id=owner_b)
    dialogue_b = make_dialogue(
        graph_b,
        owner_id=owner_b,
        session_id="s2",
    )
    asked_b = dialogue_b.turn("Кто?")

    assert asked_b.intent != "answer_personal_subgraph"
    assert "студент" not in asked_b.response.casefold()
