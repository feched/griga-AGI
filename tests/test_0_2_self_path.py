"""Блок 0.2: self-слой, SelfFactsProvider, верификатор и DEBT-259."""

from __future__ import annotations

import uuid

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import (
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_SELF,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.graph.self_view import SelfFactsProvider
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage


def _self_graph():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    self_node = graph.add_node(
        Node("Гриша", NodeType.SELF, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    prop = graph.add_node(
        Node("дружелюбный", NodeType.PROPERTY, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    core = graph.add_edge(
        Edge(
            self_node.id,
            prop.id,
            RelationType.HAS_PROPERTY,
            metadata={"seed": "self_model", "scope": SCOPE_GLOBAL, "origin": ORIGIN_SYSTEM},
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    dynamic = Edge(
        self_node.id,
        prop.id,
        RelationType.RELATED_TO,
        metadata={"scope": SCOPE_SELF, "origin": ORIGIN_USER},
        scope=SCOPE_SELF,
        origin=ORIGIN_USER,
    )
    storage.save_edge(dynamic)
    return storage, graph, self_node, prop, core, dynamic


def test_self_core_global_system_dynamic_self_scope():
    storage, graph, self_node, prop, core, dynamic = _self_graph()
    assert core.effective_scope == SCOPE_GLOBAL
    assert core.origin == ORIGIN_SYSTEM
    assert dynamic.effective_scope == SCOPE_SELF
    ordinary = KnowledgeGraph(storage, system_context=True)
    assert core.id in ordinary.edges
    assert dynamic.id not in ordinary.edges
    with_self = KnowledgeGraph(storage, include_self=True, system_context=True)
    assert dynamic.id in with_self.edges


def test_self_provider_returns_self_and_core_only():
    storage, graph, self_node, prop, core, dynamic = _self_graph()
    provider = SelfFactsProvider(graph)
    facts = provider.facts_for()
    keys = {(fact.subject.lemma, fact.relation.value, fact.object.lemma) for fact in facts}
    assert ("Гриша", "has_property", "дружелюбный") in keys
    assert any(relation == "related_to" for _, relation, _ in keys)
    assert provider.calls == 1


def test_provider_not_called_in_ordinary_verifier_intent():
    storage, graph, self_node, prop, core, dynamic = _self_graph()
    provider = SelfFactsProvider(graph)
    verifier = Verifier(graph=graph, self_provider=provider)
    verifier.verify_facts(
        "Трава зелёная.",
        allowed_facts=[],
        intent="ответить_прямо",
    )
    assert provider.calls == 0


def test_provider_called_only_in_self_intent():
    storage, graph, self_node, prop, core, dynamic = _self_graph()
    provider = SelfFactsProvider(graph)
    verifier = Verifier(graph=graph, self_provider=provider)
    result = verifier.verify_facts(
        "Я дружелюбный.",
        allowed_facts=[],
        intent="answer_self",
    )
    assert provider.calls == 1
    assert result is not None


def test_ordinary_session_graph_has_no_self_edges_and_dialogue_seeds_core():
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user, session_id="s1")
    dialogue = Dialogue(
        graph,
        Config(memory=MemoryConfig(top_k=5)),
        owner_id=user,
        session_id="s1",
        learning=False,
        
    )
    assert dialogue.graph.include_self is False
    core_edges = [
        edge
        for edge in dialogue.graph.edges.values()
        if edge.metadata.get("seed") == "self_model"
    ]
    assert core_edges
    assert all(edge.scope == SCOPE_GLOBAL for edge in core_edges)
    assert all(edge.origin == ORIGIN_SYSTEM for edge in core_edges)
    turn = dialogue.turn("Что ты умеешь?")
    assert turn.intent == "answer_abilities"
    assert "запоминать факты" in turn.response
    # DEBT-259: все CAN перечислены, а не только первый.
    assert "отвечать по графу" in turn.response
    assert "искать причины" in turn.response


def test_debt_259_all_cannot_listed():
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user, session_id="s1")
    dialogue = Dialogue(
        graph,
        Config(),
        owner_id=user,
        session_id="s1",
        learning=False,
        
    )
    turn = dialogue.turn("Что ты не умеешь?")
    assert "писать код" in turn.response
    assert "ходить" in turn.response
