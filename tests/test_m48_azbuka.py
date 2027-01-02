"""M48 / сессия 1: азбука как данные и загрузчик в граф."""

from __future__ import annotations

from griga.graph.azbuka import (
    AZBUKA_SOURCE,
    azbuka_incompatibilities,
    load_azbuka,
    load_azbuka_data,
)
from griga.graph.edge import STATUS_ASSERTED, STATUS_CONFIRMED, Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def edge_between(
    graph: KnowledgeGraph,
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    subject_type: NodeType = NodeType.CONCEPT,
    object_type: NodeType = NodeType.CONCEPT,
) -> Edge | None:
    source = graph.find_node(subject, subject_type)
    target = graph.find_node(obj, object_type)
    if source is None or target is None:
        return None
    return graph.find_edge(source.id, target.id, relation)


def test_azbuka_file_has_expected_sections_and_fact_count():
    data = load_azbuka_data()

    assert data["version"] == 1
    assert data["source"] == AZBUKA_SOURCE
    for section in (
        "types",
        "definitions",
        "incompatibilities",
        "service_words",
        "meta_lexicon",
    ):
        assert isinstance(data[section], list)
        assert data[section], section

    facts = (
        sum(1 for item in data["types"] if item.get("parent"))
        + len(data["definitions"])
        + len(data["incompatibilities"])
        + len(data["service_words"])
        + len(data["meta_lexicon"])
    )
    assert 50 <= facts <= 100


def test_azbuka_loads_types_definitions_and_trusted_edges():
    graph = make_graph()

    result = load_azbuka(graph)

    assert 50 <= result.facts_total <= 100
    assert result.edges_created == result.facts_total
    assert result.edges_skipped == 0

    human = graph.find_node("человек")
    alive = graph.find_node("живое существо")
    assert human is not None and alive is not None
    human_edge = graph.find_edge(human.id, alive.id, RelationType.IS_A)
    assert human_edge is not None
    assert human_edge.status == STATUS_CONFIRMED
    assert human_edge.weight == 1.0
    assert human_edge.metadata["asserted_by"] == AZBUKA_SOURCE
    assert human_edge.metadata["source"] == AZBUKA_SOURCE

    review = graph.find_node("обзор")
    action = graph.find_node("действие")
    assert review is not None and action is not None
    assert graph.find_edge(review.id, action.id, RelationType.IS_A) is not None

    assert human.metadata["source"] == AZBUKA_SOURCE
    assert human.metadata["azbuka"] is True


def test_azbuka_load_is_idempotent():
    graph = make_graph()
    first = load_azbuka(graph)
    node_count = graph.node_count
    edge_count = graph.edge_count

    second = load_azbuka(graph)

    assert first.changed is True
    assert second.changed is False
    assert second.nodes_created == 0
    assert second.edges_created == 0
    assert second.edges_skipped == second.facts_total
    assert graph.node_count == node_count
    assert graph.edge_count == edge_count


def test_azbuka_does_not_overwrite_user_fact():
    graph = make_graph()
    review = graph.add_node(Node("обзор", NodeType.CONCEPT))
    action = graph.add_node(Node("действие", NodeType.CONCEPT))
    user_edge = graph.add_edge(
        Edge(
            review.id,
            action.id,
            RelationType.IS_A,
            weight=0.7,
            metadata={
                "label": "это",
                "status": STATUS_ASSERTED,
                "asserted_by": "user",
            },
        )
    )

    result = load_azbuka(graph)

    assert result.edges_skipped >= 1
    kept = graph.find_edge(review.id, action.id, RelationType.IS_A)
    assert kept is not None
    assert kept.id == user_edge.id
    assert kept.status == STATUS_ASSERTED
    assert kept.weight == 0.7
    assert kept.metadata["asserted_by"] == "user"


def test_azbuka_service_words_and_abbreviation_are_distinct():
    graph = make_graph()
    load_azbuka(graph)

    oi = graph.find_node("ой")
    interjection = graph.find_node("междометие")
    assert oi is not None and interjection is not None
    assert graph.find_edge(oi.id, interjection.id, RelationType.IS_A) is not None

    preposition = graph.find_node("по", NodeType.CONCEPT)
    abbreviation = graph.find_node("ПО", NodeType.PROPERTY)
    assert preposition is not None
    assert abbreviation is not None
    assert preposition.id != abbreviation.id

    prep_class = graph.find_node("предлог")
    abbr_class = graph.find_node("сокращение")
    assert prep_class is not None and abbr_class is not None
    assert (
        graph.find_edge(preposition.id, prep_class.id, RelationType.IS_A)
        is not None
    )
    assert (
        graph.find_edge(abbreviation.id, abbr_class.id, RelationType.IS_A)
        is not None
    )
    assert abbreviation.metadata["case_sensitive"] is True


def test_azbuka_meta_lexicon_and_incompatibilities_are_loaded():
    graph = make_graph()
    load_azbuka(graph)

    known = graph.find_node("известно")
    meta = graph.find_node("мета_лексика")
    assert known is not None and meta is not None
    assert graph.find_edge(known.id, meta.id, RelationType.IS_A) is not None

    phrase = graph.find_node("по сообщению")
    assert phrase is not None
    assert graph.find_edge(phrase.id, meta.id, RelationType.IS_A) is not None

    incompatibilities = azbuka_incompatibilities(graph)
    assert ("человек", "is_a", "действие") in incompatibilities
    assert ("человек", "is_a", "предмет") in incompatibilities
    assert ("предлог", "is_a", "подлежащее") in incompatibilities

    human = graph.find_node("человек")
    action = graph.find_node("действие")
    assert human is not None and action is not None
    edge = graph.find_edge(human.id, action.id, RelationType.RELATED_TO)
    assert edge is not None
    assert edge.metadata["rule"] == "type_incompatibility"
    assert edge.metadata["for_relation"] == "is_a"
