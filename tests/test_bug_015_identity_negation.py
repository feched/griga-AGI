"""BUG-015: отрицание роли пользователя в придаточном.

Лог session_2026-12-27_20-20-09.txt, ход 2:
«обращайся ко мне просто саша, и я пока что не доказал тебе что я
создатель, поэтому пока что просто саша».

Парсер помечает negated только related_to к событию «доказал», а роль
«создатель» остаётся лишь узлом в nodes. Узкое правило materialize
ретрактит активное role/identity-ребро пользователя к упомянутому узлу,
не трогая вес и не задевая имя/место/weak-рёбра.
"""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_RETRACTED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.materialize import apply_parse
from griga.perception.models import (
    Markers,
    Mention,
    ParseResult,
    Polarity,
    Statement,
)
from griga.storage.memory import MemoryStorage

BUG_TEXT = (
    "обращайся ко мне просто саша, и я пока что не доказал тебе "
    "что я создатель, поэтому пока что просто саша"
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def seed_user_edge(
    graph: KnowledgeGraph,
    target: str,
    relation: RelationType,
    *,
    label: str,
    weight: float = 0.8,
    metadata: dict | None = None,
) -> Edge:
    user = graph.find_user_node(None)
    if user is None:
        user = graph.add_node(Node("пользователь", NodeType.USER))
    obj = graph.add_node(Node(target, NodeType.CONCEPT))
    meta = {"label": label, "status": STATUS_ASSERTED}
    if metadata:
        meta.update(metadata)
    return graph.add_edge(
        Edge(
            user.id,
            obj.id,
            relation,
            weight=weight,
            metadata=meta,
        )
    )


def edge_to(graph: KnowledgeGraph, target_name: str) -> Edge | None:
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


# --- 1. основной сценарий BUG-015 ---------------------------------------


def test_parse_bug_turn_matches_log(parser):
    result = parser.parse(BUG_TEXT)

    assert result.markers.has_negation is True
    assert "создатель" in result.node_names()
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.polarity is Polarity.NEGATED
    assert statement.relation is RelationType.RELATED_TO
    assert statement.object.lemma.startswith("доказал")


def test_indirect_role_negation_retracts_creator_edge_keeps_weight(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph,
        "создатель",
        RelationType.RELATED_TO,
        label="создатель",
        weight=0.8,
    )
    edges_before = len(graph.edges)
    nodes_before = len(graph.nodes)

    applied = apply_parse(
        parser.parse(BUG_TEXT), graph, turn_index=2
    )

    assert edge.status == STATUS_RETRACTED
    assert edge.weight == pytest.approx(0.8)
    assert edge in applied.retracted_edges
    assert len(graph.edges) == edges_before
    assert len(graph.nodes) == nodes_before
    assert edge.metadata["retracted_by"] == BUG_TEXT
    assert edge.metadata["retracted_turn"] == 2
    actions = [event["action"] for event in graph.storage.events]
    assert "retract" in actions


def test_retracted_creator_is_restorable(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph,
        "создатель",
        RelationType.RELATED_TO,
        label="создатель",
        weight=0.8,
    )
    apply_parse(parser.parse(BUG_TEXT), graph, turn_index=2)
    assert edge.status == STATUS_RETRACTED

    graph.restore_edge(edge, source="я создатель", turn=3, weight=0.8)

    assert edge.status == STATUS_ASSERTED
    assert edge.is_active is True
    assert "retracted_by" not in edge.metadata
    assert "retracted_turn" not in edge.metadata


def test_negation_without_existing_edge_does_not_crash(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)

    applied = apply_parse(
        parser.parse(BUG_TEXT), graph, turn_index=2
    )

    assert applied.retracted_edges == ()
    assert applied.negated_edges == ()
    assert applied.edge_count == 0


def test_retracted_creator_absent_from_next_plan_claims(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    creator_edge = seed_user_edge(
        graph,
        "создатель",
        RelationType.RELATED_TO,
        label="создатель",
        weight=0.8,
    )
    # Имя должно остаться фактом, чтобы промпт не ушёл в fallback.
    seed_user_edge(
        graph,
        "саша",
        RelationType.RELATED_TO,
        label="имя",
        weight=0.8,
    )
    dialogue = Dialogue(graph, Config(), learning=False)

    turn = dialogue.turn(BUG_TEXT)

    assert creator_edge.status == STATUS_RETRACTED
    assert creator_edge.weight == pytest.approx(0.8)
    assert turn.applied.retracted_edges

    # Claims следующего хода на рабочей памяти хода 2: отменённого нет.
    next_parse = parser.parse("обращайся ко мне просто саша")
    claims = dialogue.realizer.build_claims(
        next_parse, turn.memory, "Ты — Саша.", intent="answer_identity"
    )

    assert not any(claim.object == "создатель" for claim in claims)
    assert any(claim.object == "саша" for claim in claims)


# --- 2. регрессии узкого правила -----------------------------------------


def test_direct_creator_negation_retracts_role_and_keeps_weight(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph,
        "создатель",
        RelationType.RELATED_TO,
        label="создатель",
        weight=0.9,
    )

    apply_parse(parser.parse("я не создатель"), graph, turn_index=1)

    assert edge.status == STATUS_RETRACTED
    assert edge.weight == pytest.approx(0.9)


def test_place_and_weak_edge_not_retracted_by_negation(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    place_edge = seed_user_edge(
        graph,
        "магазин",
        RelationType.RELATED_TO,
        label="место",
        weight=0.7,
        metadata={"weak": True},
    )

    apply_parse(parser.parse("я не в магазине"), graph, turn_index=1)

    assert place_edge.status == STATUS_ASSERTED
    assert place_edge.is_active is True
    assert place_edge.weight == pytest.approx(0.7)
    actions = [
        event["action"]
        for event in graph.storage.events
        if event["entity_id"] == str(place_edge.id)
    ]
    assert "retract" not in actions
    assert "negate" not in actions


def test_place_node_not_retracted_under_indirect_negation(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    place_edge = seed_user_edge(
        graph,
        "магазин",
        RelationType.RELATED_TO,
        label="место",
        weight=0.7,
        metadata={"weak": True},
    )
    result = parser.parse("я не доказал что я в магазине")

    apply_parse(result, graph, turn_index=1)

    assert place_edge.status == STATUS_ASSERTED
    assert place_edge.is_active is True
    assert place_edge.weight == pytest.approx(0.7)


def test_indirect_name_negation_does_not_retract_name(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    name_edge = seed_user_edge(
        graph,
        "саша",
        RelationType.RELATED_TO,
        label="имя",
        weight=0.8,
    )

    apply_parse(
        parser.parse("я не доказал что я саша"), graph, turn_index=1
    )

    assert name_edge.status == STATUS_ASSERTED
    assert name_edge.is_active is True
    assert name_edge.weight == pytest.approx(0.8)


def test_direct_name_negation_does_not_erase_name_node_or_edge(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    name_edge = seed_user_edge(
        graph,
        "саша",
        RelationType.RELATED_TO,
        label="имя",
        weight=0.8,
    )
    edges_before = len(graph.edges)
    nodes_before = len(graph.nodes)

    apply_parse(parser.parse("я не саша"), graph, turn_index=1)

    # Прямая ретракция M47.2 обратима и не удаляет узел/ребро из графа.
    assert name_edge.status == STATUS_RETRACTED
    assert edge_to(graph, "саша") is name_edge
    assert len(graph.edges) == edges_before
    assert len(graph.nodes) == nodes_before
    assert "саша" in {node.name for node in graph.nodes.values()}

    graph.restore_edge(name_edge, source="я саша", turn=2, weight=0.8)
    assert name_edge.is_active is True


def test_asserted_role_in_same_turn_not_retracted():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    edge = seed_user_edge(
        graph,
        "создатель",
        RelationType.RELATED_TO,
        label="создатель",
        weight=0.8,
    )
    user = Mention("пользователь", "я", "PRON", NodeType.USER)
    creator = Mention("создатель", "создатель", "NOUN", NodeType.CONCEPT)
    event = Mention("доказал", "доказал", "VERB", NodeType.EVENT)
    result = ParseResult(
        text="я не доказал что я создатель, я создатель",
        nodes=(creator, user, event),
        statements=(
            Statement(
                user,
                RelationType.RELATED_TO,
                event,
                "совершил",
                polarity=Polarity.NEGATED,
            ),
            Statement(
                user,
                RelationType.RELATED_TO,
                creator,
                "создатель",
                polarity=Polarity.ASSERTED,
            ),
        ),
        markers=Markers(has_negation=True),
    )

    apply_parse(result, graph, turn_index=1)

    assert edge.status == STATUS_ASSERTED
    assert edge.is_active is True
