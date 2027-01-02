"""BUG-020: «Создатель» не подставляется в приветствие без подтверждения.

В персистентном графе у пользователя нашлось ребро ``related_to`` с меткой
«имя» на узел «создатель» (статус ``asserted``, источник «Меня зовут Саша
и я твой создатель»). Генератор брал первое ребро «имя» и здоровался
«Привет, Создатель!». Роль допустима в приветствии только при статусе
``confirmed``; обычное имя из USER_NAME_LABEL не меняется.
"""

from __future__ import annotations

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_RETRACTED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception.models import USER_NAME_LABEL
from griga.storage.memory import MemoryStorage


def make_dialogue(graph: KnowledgeGraph | None = None) -> Dialogue:
    return Dialogue(
        graph if graph is not None else KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(),
        learning=False,
        
    )


def add_related_edge(
    graph: KnowledgeGraph,
    target_name: str,
    label: str,
    *,
    status: str = STATUS_ASSERTED,
    weight: float = 0.6,
    source: str | None = None,
):
    user = graph.find_user_node()
    if user is None:
        user = graph.add_node(Node("пользователь", NodeType.USER))
    target = graph.add_node(Node(target_name, NodeType.CONCEPT))
    metadata = {"label": label, "status": status}
    if source:
        metadata["source"] = source
    edge = graph.add_edge(
        Edge(
            user.id,
            target.id,
            RelationType.RELATED_TO,
            weight=weight,
            metadata=metadata,
        )
    )
    return edge, target


# --- без ребра / графа: обычное приветствие без «Создатель» --------------


def test_greeting_without_creator_edge_uses_hello():
    dialogue = make_dialogue()

    turn = dialogue.turn("привет")

    assert turn.intent == "поздороваться"
    assert turn.construction_id == "greet_hello"
    assert turn.response == "Привет! Я Гриша. Что расскажешь?"
    assert "создатель" not in turn.response.casefold()


def test_greeting_does_not_fail_without_user_node_or_edges():
    dialogue = make_dialogue(KnowledgeGraph(MemoryStorage(), system_context=True))

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_hello"
    assert "создатель" not in turn.response.casefold()


# --- роль из ребра «имя»: asserted => greet_hello, confirmed => можно ----


def test_asserted_creator_as_name_not_used_in_greeting():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "создатель",
        USER_NAME_LABEL,
        status=STATUS_ASSERTED,
        source="Меня зовут Саша и я твой создатель",
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_hello"
    assert turn.response == "Привет! Я Гриша. Что расскажешь?"
    assert "создатель" not in turn.response.casefold()


def test_confirmed_creator_name_allowed_in_greeting():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "создатель",
        USER_NAME_LABEL,
        status=STATUS_CONFIRMED,
        weight=0.8,
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.intent == "поздороваться"
    assert turn.construction_id == "greet_named"
    assert "Создатель" in turn.response


def test_asserted_role_edge_not_used_in_greeting():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "создатель",
        "создатель",
        status=STATUS_ASSERTED,
        weight=0.8,
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_hello"
    assert "создатель" not in turn.response.casefold()


def test_confirmed_role_edge_allowed_in_greeting():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "создатель",
        "создатель",
        status=STATUS_CONFIRMED,
        weight=0.9,
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_named"
    assert "Создатель" in turn.response


# --- обычное имя из USER_NAME_LABEL остаётся слотом имени ----------------


def test_normal_user_name_still_greeted():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "саша",
        USER_NAME_LABEL,
        weight=1.0,
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_named"
    assert "Саша" in turn.response
    assert "Создатель" not in turn.response


def test_bad_creator_name_edge_skipped_for_real_name():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph, "создатель", USER_NAME_LABEL, weight=0.6
    )
    add_related_edge(graph, "саша", USER_NAME_LABEL, weight=1.0)
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_named"
    assert "Саша" in turn.response
    assert "Создатель" not in turn.response


def test_retracted_name_not_used_for_greeting():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    add_related_edge(
        graph,
        "саша",
        USER_NAME_LABEL,
        status=STATUS_RETRACTED,
    )
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("привет")

    assert turn.construction_id == "greet_hello"
    assert "Саша" not in turn.response
