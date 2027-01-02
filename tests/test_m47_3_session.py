"""M47.3 (ADR-047 §5): изоляция сессий, scope рёбер и audit session_id."""

from __future__ import annotations

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import (
    SCOPE_GLOBAL,
    SCOPE_SESSION,
    SCOPE_USER,
    STATUS_CONFIRMED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(perception=PerceptionConfig(udpipe_model=MODEL))


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def make_dialogue(
    graph: KnowledgeGraph, session_id: str | None = None
) -> Dialogue:
    return Dialogue(
        graph,
        CONFIG,
        learning=False,
        session_id=session_id,
        
    )


def edge_to(graph: KnowledgeGraph, target_name: str) -> Edge | None:
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def storage_edge_to(storage: MemoryStorage, target_name: str) -> Edge | None:
    for edge in storage.edges.values():
        target = storage.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def user_property_edges(
    graph: KnowledgeGraph, target_name: str
) -> list[Edge]:
    result = []
    for edge in graph.edges.values():
        source = graph.nodes.get(edge.source_id)
        target = graph.nodes.get(edge.target_id)
        if (
            source is not None
            and source.node_type is NodeType.USER
            and target is not None
            and target.name == target_name
            and edge.relation_type is RelationType.HAS_PROPERTY
        ):
            result.append(edge)
    return result


# --- 1. сессионная идентичность ------------------------------------------


def test_asserted_name_does_not_leak_to_another_session():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    dialogue1 = make_dialogue(graph1, session_id="s1")
    dialogue1.turn("я саша")
    assert dialogue1.turn("кто я?").response == "Ты — Саша."

    name_edge = storage_edge_to(storage, "саша")
    assert name_edge is not None
    assert name_edge.metadata["scope"] == SCOPE_SESSION
    assert name_edge.metadata["session_id"] == "s1"

    graph2 = KnowledgeGraph(storage, system_context=True)
    dialogue2 = make_dialogue(graph2, session_id="s2")
    assert graph2.find_edge(
        name_edge.source_id, name_edge.target_id, RelationType.RELATED_TO
    ) is None
    assert name_edge.id not in graph2.edges
    assert "саша" not in dialogue2.turn("кто я?").response.casefold()


def test_confirmed_identity_is_visible_in_next_session():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    dialogue1 = make_dialogue(graph1, session_id="s1")
    dialogue1.turn("я саша")
    dialogue1.turn("я саша")

    name_edge = storage_edge_to(storage, "саша")
    assert name_edge is not None
    assert name_edge.metadata["status"] == STATUS_CONFIRMED
    assert name_edge.metadata["scope"] == SCOPE_USER
    assert name_edge.metadata["session_id"] is None
    assert name_edge.metadata["confirmed_session_id"] == "s1"

    graph2 = KnowledgeGraph(storage, system_context=True)
    dialogue2 = make_dialogue(graph2, session_id="s2")
    assert graph2.find_edge(
        name_edge.source_id, name_edge.target_id, RelationType.RELATED_TO
    ) is not None
    assert dialogue2.turn("кто я?").response == "Ты — Саша."


def test_cross_session_reassertion_confirms_and_third_session_sees_name():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    make_dialogue(graph1, session_id="s1").turn("я саша")

    graph2 = KnowledgeGraph(storage, system_context=True)
    dialogue2 = make_dialogue(graph2, session_id="s2")
    # «я саша» в новой сессии — повтор того же триплета: подтверждение.
    dialogue2.turn("я саша")

    name_edge = storage_edge_to(storage, "саша")
    assert name_edge is not None
    assert name_edge.metadata["status"] == STATUS_CONFIRMED
    assert name_edge.metadata["scope"] == SCOPE_USER
    assert name_edge.metadata["session_id"] is None
    assert name_edge.metadata["confirmed_session_id"] == "s2"
    assert name_edge.id in graph2.edges

    graph3 = KnowledgeGraph(storage, system_context=True)
    dialogue3 = make_dialogue(graph3, session_id="s3")
    assert dialogue3.turn("кто я?").response == "Ты — Саша."


# --- 2. состояние пользователя остаётся сессионным ----------------------


def test_user_state_has_property_stays_session_scoped():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    dialogue1 = make_dialogue(graph1, session_id="s1")
    dialogue1.turn("я усталый")
    dialogue1.turn("я усталый")

    state_edges = user_property_edges(graph1, "усталый")
    assert len(state_edges) == 1
    state_edge = state_edges[0]
    assert state_edge.metadata["status"] == STATUS_CONFIRMED
    assert state_edge.metadata["scope"] == SCOPE_SESSION
    assert state_edge.metadata["session_id"] == "s1"

    graph2 = KnowledgeGraph(storage, session_id="s2", system_context=True)
    assert user_property_edges(graph2, "усталый") == []


def test_reasserted_user_state_rehomes_to_current_session_only():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    make_dialogue(graph1, session_id="s1").turn("я усталый")

    graph2 = KnowledgeGraph(storage, system_context=True)
    dialogue2 = make_dialogue(graph2, session_id="s2")
    dialogue2.turn("я усталый")

    state_edges = user_property_edges(graph2, "усталый")
    assert len(state_edges) == 1
    assert state_edges[0].metadata["scope"] == SCOPE_SESSION
    assert state_edges[0].metadata["session_id"] == "s2"

    graph3 = KnowledgeGraph(storage, session_id="s3", system_context=True)
    assert user_property_edges(graph3, "усталый") == []


# --- 3. мир и личные факты ------------------------------------------------


def test_world_facts_are_global_and_visible_everywhere(parser):
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    apply_parse(
        parser.parse("трава зеленая"),
        graph1,
        session_id="s1",
        turn_index=0,
    )
    world_edge = storage_edge_to(storage, "зеленый")
    assert world_edge is not None
    assert world_edge.metadata["scope"] == SCOPE_GLOBAL
    assert world_edge.metadata["session_id"] is None

    graph2 = KnowledgeGraph(storage, system_context=True)
    dialogue2 = make_dialogue(graph2, session_id="s2")
    assert world_edge.id in graph2.edges
    assert dialogue2.turn("какая трава?").response != ""


def test_preferences_and_possession_are_user_scoped(parser):
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    apply_parse(
        parser.parse("я люблю кофе"),
        graph1,
        session_id="s1",
        turn_index=0,
    )
    apply_parse(
        parser.parse("у меня есть кошка"),
        graph1,
        session_id="s1",
        turn_index=1,
    )

    coffee = storage_edge_to(storage, "кофе")
    cat = None
    for candidate in storage.edges.values():
        source = storage.nodes.get(candidate.source_id)
        target = storage.nodes.get(candidate.target_id)
        if (
            source is not None
            and target is not None
            and source.name == "кошка"
            and target.node_type is NodeType.USER
        ):
            cat = candidate
            break
    assert coffee is not None and cat is not None
    assert coffee.metadata["scope"] == SCOPE_USER
    assert coffee.metadata["session_id"] is None
    assert cat.metadata["scope"] == SCOPE_USER
    assert cat.metadata["session_id"] is None

    graph2 = KnowledgeGraph(storage, session_id="s2", system_context=True)
    assert coffee.id in graph2.edges
    assert cat.id in graph2.edges


# --- 4. apply_parse, scope и for_session ---------------------------------


def test_apply_parse_stamps_scope_and_confirmation_transition(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(
        parser.parse("я саша"),
        graph,
        session_id="s1",
        turn_index=0,
    )
    name_edge = edge_to(graph, "саша")
    assert name_edge is not None
    assert name_edge.metadata["scope"] == SCOPE_SESSION
    assert name_edge.metadata["session_id"] == "s1"
    assert name_edge.status != STATUS_CONFIRMED

    apply_parse(
        parser.parse("я саша"),
        graph,
        session_id="s1",
        turn_index=1,
    )
    assert name_edge.metadata["status"] == STATUS_CONFIRMED
    assert name_edge.metadata["scope"] == SCOPE_USER
    assert name_edge.metadata["session_id"] is None
    assert name_edge.metadata["confirmed_session_id"] == "s1"


def test_apply_parse_without_session_keeps_legacy_metadata(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    apply_parse(parser.parse("я саша"), graph, turn_index=0)
    edge = edge_to(graph, "саша")
    assert edge is not None
    assert "scope" not in edge.metadata
    assert "session_id" not in edge.metadata


def test_graph_for_session_filters_only_session_edges(parser):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    apply_parse(
        parser.parse("я саша"),
        graph,
        session_id="s1",
        turn_index=0,
    )
    apply_parse(
        parser.parse("я люблю кофе"),
        graph,
        session_id="s1",
        turn_index=1,
    )
    apply_parse(
        parser.parse("трава зеленая"),
        graph,
        session_id="s1",
        turn_index=2,
    )

    s1 = graph.for_session("s1")
    s2 = graph.for_session("s2")
    legacy = graph.for_session(None)

    assert edge_to(s1, "саша") is not None
    assert edge_to(s1, "кофе") is not None
    assert edge_to(s1, "зеленый") is not None

    assert edge_to(s2, "саша") is None
    assert edge_to(s2, "кофе") is not None
    assert edge_to(s2, "зеленый") is not None

    assert edge_to(legacy, "саша") is not None
    assert len(legacy.edges) == len(graph.edges)


# --- 5. legacy-режим без явной сессии ------------------------------------


def test_default_session_id_is_generated_uuid():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    first = Dialogue(graph, CONFIG, learning=False)
    second = Dialogue(graph, CONFIG, learning=False)
    assert len(first.session_id) == 32
    assert first.session_id != second.session_id


def test_dialogue_without_explicit_session_keeps_legacy_visibility():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue1 = make_dialogue(graph)
    dialogue1.turn("я саша")
    assert graph.session_id is None
    assert edge_to(graph, "саша") is not None

    dialogue2 = make_dialogue(graph)
    assert dialogue2.turn("кто я?").response == "Ты — Саша."


def test_agent_cli_dialogues_are_isolated_sessions():
    import uuid
    from types import SimpleNamespace

    from griga.interfaces.agent import _new_dialogue

    storage = MemoryStorage()
    user = SimpleNamespace(id=uuid.uuid4(), language="ru")
    graph1 = KnowledgeGraph(storage, owner_id=user.id)
    dialogue1 = _new_dialogue(
        graph1,
        CONFIG,
        user,
        learning=True,
        
    )
    dialogue1.turn("я саша")
    assert graph1.session_id == dialogue1.session_id

    graph2 = KnowledgeGraph(storage, owner_id=user.id)
    dialogue2 = _new_dialogue(
        graph2,
        CONFIG,
        user,
        learning=True,
        
    )
    assert dialogue2.session_id != dialogue1.session_id
    assert "саша" not in dialogue2.turn("кто я?").response.casefold()


# --- 6. audit и ретракция ------------------------------------------------


def test_audit_events_include_session_id():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    dialogue = make_dialogue(graph, session_id="s-audit")
    dialogue.turn("я саша")
    dialogue.turn("я саша")

    events = storage.load_events()
    graph_events = [
        event for event in events if event["entity_type"] in {"edge", "node"}
    ]
    assert graph_events
    assert {event["session_id"] for event in graph_events} == {"s-audit"}
    confirm = next(
        event for event in graph_events if event["action"] == "confirm"
    )
    assert confirm["session_id"] == "s-audit"
    assert confirm["after"]["confirmed_session_id"] == "s-audit"
    assert confirm["after"]["scope"] == SCOPE_USER


def test_retraction_audit_and_session_isolation():
    storage = MemoryStorage()
    graph1 = KnowledgeGraph(storage, system_context=True)
    dialogue1 = make_dialogue(graph1, session_id="s1")
    dialogue1.turn("я саша")

    dialogue2 = make_dialogue(KnowledgeGraph(storage, system_context=True), session_id="s2")
    assert "саша" not in dialogue2.turn("кто я?").response.casefold()

    dialogue1.turn("я не саша")
    retract = next(
        event
        for event in storage.load_events()
        if event["action"] == "retract"
    )
    assert retract["session_id"] == "s1"

    graph3 = KnowledgeGraph(storage, system_context=True)
    dialogue3 = make_dialogue(graph3, session_id="s3")
    assert "саша" not in dialogue3.turn("кто я?").response.casefold()
