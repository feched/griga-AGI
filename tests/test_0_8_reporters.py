"""Блок 0.8: отчётчики Reflection/materialize/Verifier и легаси no-op."""

from __future__ import annotations

import uuid
from pathlib import Path

from griga.config import Config
from griga.graph.edge import (
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_USER,
    STATUS_NEGATED,
    STATUS_RETRACTED,
    STATUS_STALE,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.learning.episode import SessionEpisode, TurnRecord
from griga.learning.reflection import Reflection
from griga.perception.materialize import apply_parse
from griga.perception.models import Mention, ParseResult, Polarity, Statement
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage


def _setup(include_quarantine: bool = True):
    storage = MemoryStorage()
    owner = uuid.uuid4()
    graph = KnowledgeGraph(
        storage,
        owner_id=owner,
        include_quarantine=include_quarantine,
        session_id="s1",
    )
    source = graph.add_node(
        Node("субъект", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    target = graph.add_node(
        Node("объект", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    service = EdgeService(graph, Config(), session_id="s1")
    return storage, graph, service, owner, source, target


def _statement(
    subject_lemma: str,
    obj_lemma: str,
    relation: RelationType,
    *,
    polarity: Polarity = Polarity.ASSERTED,
    subject_type: NodeType = NodeType.CONCEPT,
    label: str = "",
    source_text: str = "тест",
) -> Statement:
    subject = Mention(
        subject_lemma,
        subject_lemma,
        "NOUN",
        node_type=subject_type,
    )
    obj = Mention(obj_lemma, obj_lemma, "NOUN", node_type=NodeType.CONCEPT)
    return Statement(
        subject=subject,
        relation=relation,
        object=obj,
        label=label,
        polarity=polarity,
        confidence=0.55,
        source_text=source_text,
    )


def _result(statement: Statement) -> ParseResult:
    return ParseResult(
        text=statement.source_text,
        nodes=(statement.subject, statement.object),
        statements=(statement,),
    )


def test_materialize_validator_conflict_reports_trust_and_keeps_weight():
    storage, graph, service, owner, source, target = _setup()
    existing = graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.PART_OF,
            weight=0.5,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    conflict_target = graph.add_node(
        Node("часть2", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    statement = _statement(
        "субъект", "часть2", RelationType.PART_OF, source_text="субъект — часть2"
    )
    result = apply_parse(
        _result(statement),
        graph,
        owner_id=owner,
        session_id="s1",
        service=service,
    )
    assert result.conflicting_edges == 1
    assert result.created_edges
    created = result.created_edges[0]
    assert created.metadata.get("validation") == "conflict"
    assert created.metadata.get("trust") == 0.25
    assert created.weight == 0.15
    assert "trust" not in existing.metadata
    events = storage.load_events(50)
    validation_events = [
        event
        for event in events
        if event["action"] == "trust_change"
        and event["after"].get("reason") == "validation_conflict"
    ]
    assert len(validation_events) == 1
    assert validation_events[0]["after"].get("source") in {
        "trust_manager:validation_conflict",
        "materialize:validator",
    }
    assert conflict_target.id == created.target_id


def test_materialize_negate_reports_trust_and_keeps_weight_02():
    storage, graph, service, owner, source, target = _setup()
    first = _statement(
        "трава",
        "синий",
        RelationType.HAS_PROPERTY,
        label="цвет",
        source_text="трава синяя",
    )
    apply_parse(
        _result(first),
        graph,
        owner_id=owner,
        session_id="s1",
        service=service,
    )
    edges = [
        edge
        for edge in storage.edges.values()
        if edge.relation_type is RelationType.HAS_PROPERTY
    ]
    assert len(edges) == 1
    edge = edges[0]
    assert edge.metadata["trust"] == 0.5
    neg = _statement(
        "трава",
        "синий",
        RelationType.HAS_PROPERTY,
        polarity=Polarity.NEGATED,
        label="цвет",
        source_text="трава не синяя",
    )
    result = apply_parse(
        _result(neg),
        graph,
        owner_id=owner,
        session_id="s1",
        service=service,
    )
    assert result.negated_edges
    assert edge.status == STATUS_NEGATED
    assert edge.weight == Edge.MIN_WEIGHT
    assert edge.metadata["trust"] == 0.25
    events = storage.load_events(50)
    assert any(
        event["action"] == "trust_change"
        and event["after"].get("reason") == "negated"
        and event["after"].get("source") == "materialize:negate"
        for event in events
    )


def test_materialize_retract_reports_trust_and_keeps_weight_02():
    storage, graph, service, owner, source, target = _setup()
    user_node = graph.add_node(
        Node(
            "пользователь",
            NodeType.USER,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    profession = graph.add_node(
        Node(
            "преподаватель",
            NodeType.CONCEPT,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    edge = service.add_edge(
        Edge(
            user_node.id,
            profession.id,
            RelationType.WORKS_AS,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    assert edge.metadata["trust"] == 0.5
    statement = _statement(
        "пользователь",
        "преподаватель",
        RelationType.WORKS_AS,
        polarity=Polarity.NEGATED,
        subject_type=NodeType.USER,
        source_text="я не преподаватель",
    )
    statement = Statement(
        **{
            **statement.__dict__,
            "retraction": True,
        }
    )
    result = apply_parse(
        _result(statement),
        graph,
        owner_id=owner,
        session_id="s1",
        service=service,
    )
    assert result.retracted_edges
    assert edge.status == STATUS_RETRACTED
    assert edge.weight == Edge.MIN_WEIGHT
    assert edge.metadata["trust"] == 0.25
    events = storage.load_events(50)
    assert any(
        event["action"] == "trust_change"
        and event["after"].get("reason") == "retracted"
        and event["after"].get("source") == "materialize:retract"
        for event in events
    )


def test_materialize_legacy_service_none_writes_no_trust():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    statement = _statement(
        "трава", "зелёный", RelationType.HAS_PROPERTY, source_text="трава зелёная"
    )
    apply_parse(
        _result(statement),
        graph,
        owner_id=None,
        session_id=None,
        service=None,
    )
    assert storage.edges
    for edge in storage.edges.values():
        assert "trust" not in edge.metadata
    assert storage.trust_sources == {}
    assert not any(
        event["action"] == "trust_change" for event in storage.events
    )


def test_reflection_conflict_triple_reports_trust_idempotently():
    storage, graph, service, owner, source, target = _setup()
    first_target = graph.add_node(
        Node("цель1", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    second_target = graph.add_node(
        Node("цель2", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    edge1 = service.add_edge(
        Edge(
            source.id,
            first_target.id,
            RelationType.RELATED_TO,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    edge2 = service.add_edge(
        Edge(
            source.id,
            second_target.id,
            RelationType.RELATED_TO,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    assert edge1.metadata["trust"] == 0.5
    assert edge2.metadata["trust"] == 0.5
    episode = SessionEpisode(session_id="s1", owner_id=owner)
    episode.turns.append(
        TurnRecord(turn_id=1, created_edge_ids=[edge2.id])
    )
    reflection = Reflection(graph)
    report = reflection.run(episode)
    assert report.operations["conflict_triple"] >= 1
    assert edge2.metadata.get("validation") == "conflict"
    assert edge2.metadata["trust"] == 0.25
    assert edge1.metadata["trust"] == 0.25
    assert edge2.weight != 0.25
    events = storage.load_events(100)
    trust_events = [
        event
        for event in events
        if event["action"] == "trust_change"
        and event["entity_id"] == str(edge2.id)
    ]
    assert len(trust_events) == 1
    assert trust_events[0]["after"]["reason"] == "conflict_triple"
    assert trust_events[0]["after"]["source"] == "reflection:conflict_triple"

    # Повторный _mark_conflict не удваивает trust-штраф.
    reflection._mark_conflict(edge2, set(), lambda change: None)
    assert edge2.metadata["trust"] == 0.25
    trust_events_after = [
        event
        for event in storage.load_events(100)
        if event["action"] == "trust_change"
        and event["entity_id"] == str(edge2.id)
    ]
    assert len(trust_events_after) == 1


def test_reflection_conflict_slot_does_not_penalize_trust():
    storage, graph, service, owner, source, target = _setup()
    user_node = graph.add_node(
        Node(
            "пользователь",
            NodeType.USER,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    eng = graph.add_node(
        Node(
            "инженер",
            NodeType.CONCEPT,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    doc = graph.add_node(
        Node(
            "врач",
            NodeType.CONCEPT,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    old = service.add_edge(
        Edge(
            user_node.id,
            eng.id,
            RelationType.IS_A,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    new = service.add_edge(
        Edge(
            user_node.id,
            doc.id,
            RelationType.IS_A,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    events_before = len([
        event for event in storage.events
        if event["action"] == "trust_change"
    ])
    episode = SessionEpisode(session_id="s1", owner_id=owner)
    episode.turns.append(TurnRecord(turn_id=1, created_edge_ids=[new.id]))
    report = Reflection(graph).run(episode)
    assert report.operations["conflict_slot"] >= 1
    assert old.status == STATUS_STALE
    assert new.status == "asserted"
    assert old.metadata["trust"] == 0.5
    assert new.metadata["trust"] == 0.5
    trust_events = [
        event for event in storage.events
        if event["action"] == "trust_change"
    ]
    assert len(trust_events) == events_before


def test_reflection_repeat_does_not_raise_trust_for_same_owner():
    storage, graph, service, owner, source, target = _setup()
    edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    trust_before = edge.metadata["trust"]
    episode = SessionEpisode(session_id="s1", owner_id=owner)
    episode.turns.append(
        TurnRecord(turn_id=1, created_edge_ids=[edge.id])
    )
    episode.turns.append(
        TurnRecord(turn_id=2, created_edge_ids=[edge.id])
    )
    report = Reflection(graph).run(episode)
    assert report.operations["repeat"] >= 1
    assert edge.metadata["trust"] == trust_before
    assert not any(
        event["action"] == "trust_change" for event in storage.events
    )


def test_verifier_is_read_only_for_trust():
    storage, graph, service, owner, source, target = _setup()
    edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            owner_id=owner,
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )
    trust_before = edge.metadata["trust"]
    sources_before = {
        key: dict(row) for key, row in storage.trust_sources.items()
    }
    events_before = len(storage.events)
    verifier = Verifier(graph=graph)
    verifier.verify("трава синяя", [])
    assert edge.metadata["trust"] == trust_before
    assert {
        key: dict(row) for key, row in storage.trust_sources.items()
    } == sources_before
    assert len(storage.events) == events_before
    source = (
        Path(__file__).resolve().parent.parent
        / "griga"
        / "speech"
        / "verifier.py"
    ).read_text(encoding="utf-8")
    assert "trust_manager" not in source
    assert 'metadata["trust"]' not in source
    assert "trust_sources" not in source


def test_materialize_service_none_keeps_legacy_layers():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    statement = _statement(
        "камень", "твёрдый", RelationType.HAS_PROPERTY, source_text="камень твёрдый"
    )
    apply_parse(
        _result(statement),
        graph,
        owner_id=None,
        session_id=None,
        service=None,
    )
    assert storage.edges
    edge = next(iter(storage.edges.values()))
    assert edge.effective_scope == SCOPE_GLOBAL
    assert "trust" not in edge.metadata
    assert storage.trust_sources == {}
