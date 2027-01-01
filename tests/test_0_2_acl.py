"""Блок 0.2: тесты матрицы ACL (12-acl-input.md, ACL-01…ACL-12)."""

from __future__ import annotations

import uuid

import pytest

from griga.config import load_config
from griga.graph.edge import (
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SELF,
    SCOPE_SESSION,
    SCOPE_USER,
    Edge,
    ScopeViolationError,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.memory.users import UserDirectory
from griga.perception.materialize import apply_parse
from griga.perception.parser import PerceptionParser
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader


def _setup():
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user_a = directory.ensure("Алиса")
    user_b = directory.ensure("Боб")
    return storage, directory, user_a, user_b


def _add_pair(graph, owner_id=None, *, scope=None, origin=None, names=("A", "B")):
    source = graph.add_node(
        Node(names[0], owner_id=owner_id, scope=scope, origin=origin)
    )
    target = graph.add_node(
        Node(names[1], owner_id=owner_id, scope=scope, origin=origin)
    )
    return source, target


def test_acl_01_a_does_not_see_b():
    """ACL-01: A не видит B."""
    storage, directory, alice, bob = _setup()
    graph_a = KnowledgeGraph(storage, owner_id=alice.id)
    source, target = _add_pair(
        graph_a, alice.id, scope=SCOPE_USER, origin=ORIGIN_USER, names=("тайна", "факт")
    )
    graph_a.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            owner_id=alice.id,
            metadata={"scope": SCOPE_USER},
            scope=SCOPE_USER,
            origin=ORIGIN_USER,
        )
    )

    graph_b = KnowledgeGraph(storage, owner_id=bob.id)
    assert source.id not in graph_b.nodes
    assert target.id not in graph_b.nodes
    assert all(edge.owner_id != alice.id for edge in graph_b.edges.values())
    loaded = storage.load_all_nodes(bob.id, include_global=True)
    assert all(node.owner_id != alice.id for node in loaded)


def test_acl_02_activation_does_not_pull_other_user_edges():
    """ACL-02: активация не тянет из user:{other}."""
    storage = MemoryStorage()
    user_a, user_b = uuid.uuid4(), uuid.uuid4()
    graph = KnowledgeGraph(storage, system_context=True)
    root = graph.add_node(Node("root"))
    secret = graph.add_node(Node("секрет", owner_id=user_a, scope=SCOPE_USER))
    edge = graph.add_edge(
        Edge(
            root.id,
            secret.id,
            RelationType.RELATED_TO,
            owner_id=user_a,
            metadata={"scope": SCOPE_USER, "user_id": str(user_a)},
            scope=SCOPE_USER,
        )
    )
    spreader = Spreader(graph)
    assert spreader._edge_allowed(edge, user_id=user_b) is False
    assert spreader._edge_allowed(edge, user_id=user_a) is True
    state = spreader.step([root], user_id=user_b)
    assert secret.id not in state


def test_acl_03_direct_general_write_refused():
    """ACL-03: прямая запись в general запрещена."""
    storage, directory, alice, _ = _setup()
    graph = KnowledgeGraph(storage, owner_id=alice.id, session_id="s1")
    source, target = _add_pair(
        graph, None, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM, names=("трава", "синий")
    )
    with pytest.raises(ScopeViolationError):
        graph.add_edge(
            Edge(
                source.id,
                target.id,
                RelationType.HAS_PROPERTY,
                scope=SCOPE_GLOBAL,
                origin=ORIGIN_USER,
                metadata={"scope": SCOPE_GLOBAL, "origin": ORIGIN_USER},
            )
        )

    parser = PerceptionParser()
    result = parser.parse("трава синяя")
    applied = apply_parse(
        result, graph, owner_id=alice.id, session_id="s1"
    )
    quarantined = [
        edge
        for edge in storage.edges.values()
        if edge.effective_scope == SCOPE_QUARANTINE
    ]
    assert quarantined, "мировое утверждение должно уйти в карантин"
    assert all(edge.owner_id is None for edge in quarantined)
    assert all(edge.id not in graph.edges for edge in quarantined)


def test_acl_04_self_fact_is_not_world_fact():
    """ACL-04: self-узел/self-ребро не выводится как факт о мире."""
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    self_node = graph.add_node(
        Node("Гриша", NodeType.SELF, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    prop = graph.add_node(
        Node("дружелюбный", NodeType.PROPERTY, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    )
    seed_edge = graph.add_edge(
        Edge(
            self_node.id,
            prop.id,
            RelationType.HAS_PROPERTY,
            metadata={"seed": "self_model", "scope": SCOPE_GLOBAL},
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    spreader = Spreader(graph)
    assert spreader._edge_allowed(seed_edge) is False

    # Динамический self-факт скрыт в обычном срезе и виден с include_self.
    dynamic = Edge(
        self_node.id,
        prop.id,
        RelationType.RELATED_TO,
        scope=SCOPE_SELF,
        origin=ORIGIN_USER,
        metadata={"scope": SCOPE_SELF},
    )
    storage.save_edge(dynamic)
    ordinary = KnowledgeGraph(storage, system_context=True)
    assert dynamic.id not in ordinary.edges
    with_self = KnowledgeGraph(storage, include_self=True, system_context=True)
    assert dynamic.id in with_self.edges


def test_acl_05_mirror_is_not_separate_fact():
    """ACL-05: mirror_of не считается отдельным фактом."""
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    source = graph.add_node(Node("канон", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("цель", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    canon = graph.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
    )
    service = EdgeService(graph, load_config(), session_id="s1")
    mirror = service.ensure_mirror(canon, scope=SCOPE_USER, owner_id=user)
    assert mirror.id != canon.id
    assert mirror.metadata["mirror_of"] == str(canon.id)
    assert mirror.canonical_edge_id == canon.id
    assert canon.canonical_edge_id == canon.id
    canonical_facts = {
        edge.canonical_edge_id for edge in storage.edges.values()
    }
    assert canonical_facts == {canon.id}
    assert service.compute_trust(canon)[1] == 0


def test_acl_06_quarantine_hidden_in_ordinary_slice():
    """ACL-06: карантин не виден в обычном срезе."""
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    source = graph.add_node(Node("мир", scope=SCOPE_QUARANTINE))
    target = graph.add_node(Node("факт", scope=SCOPE_QUARANTINE))
    storage.save_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            scope=SCOPE_QUARANTINE,
            origin=ORIGIN_USER,
        )
    )
    ordinary = KnowledgeGraph(storage, owner_id=user)
    assert not ordinary.edges
    assert source.id not in ordinary.nodes
    with_quarantine = KnowledgeGraph(
        storage, owner_id=user, include_quarantine=True
    )
    assert len(with_quarantine.edges) == 1


def test_acl_07_new_shared_is_not_written():
    """ACL-07: новый scope='shared' не пишется."""
    storage, directory, alice, __ = _setup()
    graph = KnowledgeGraph(storage, owner_id=alice.id, session_id="s1")
    source, target = _add_pair(graph, None, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    service = EdgeService(graph, load_config(), session_id="s1")
    edge = service.add_edge(
        Edge(
            source.id,
            target.id,
            RelationType.RELATED_TO,
            metadata={"scope": "shared"},
            scope="shared",
            origin=ORIGIN_USER,
        )
    )
    assert edge.effective_scope != "shared"
    assert edge.effective_scope == SCOPE_QUARANTINE


def test_acl_08_system_edge_not_promoted_or_unpromoted():
    """ACL-08: системное ребро не промоутится и не откатывается."""
    storage, directory, alice, _ = _setup()
    graph = KnowledgeGraph(storage, owner_id=alice.id, include_quarantine=True)
    source, target = _add_pair(graph, None, scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM)
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_SYSTEM,
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config(), session_id="s1")
    with pytest.raises(ValueError):
        service.promote(edge.id, promoter_id=alice.id)
    with pytest.raises(ValueError):
        service.unpromote(edge.id, actor_id=alice.id)


def test_acl_09_foreign_session_is_not_read():
    """ACL-09: чужая сессия не читается."""
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    source = graph.add_node(Node("узел", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("цель", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"scope": SCOPE_SESSION, "session_id": "s1"},
        scope=SCOPE_SESSION,
        origin=ORIGIN_USER,
    )
    storage.save_edge(edge)
    s2 = KnowledgeGraph(storage, owner_id=user, session_id="s2")
    assert edge.id not in s2.edges
    assert s2.find_edge(source.id, target.id, RelationType.RELATED_TO) is None
    assert Spreader(s2)._edge_allowed(edge, user_id=user, session_id="s2") is False


def test_acl_10_promotion_without_right_or_single_owner_refused():
    """ACL-10: промоушен без права/при одном владельце/конфликте запрещён."""
    storage, directory, alice, bob = _setup()
    graph = KnowledgeGraph(
        storage, owner_id=alice.id, include_quarantine=True
    )
    source = graph.add_node(Node("факт", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("значение", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        metadata={"contributors": [str(alice.id)]},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config(), session_id="s1")
    trust, distinct, _ = service.compute_trust(edge)
    assert distinct == 1 and trust == 0.5
    service._maybe_auto_promote(edge)
    assert edge.effective_scope == SCOPE_QUARANTINE
    with pytest.raises(PermissionError):
        service.promote(edge.id, promoter_id=bob.id)

    # Личное ребро — отказ.
    personal_edge = Edge(
        source.id,
        target.id,
        RelationType.HAS_PROPERTY,
        metadata={"contributors": [str(alice.id)]},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(personal_edge)
    user_node = Node("пользователь", NodeType.USER, owner_id=alice.id)
    graph.add_node(user_node)
    personal_edge2 = Edge(
        user_node.id,
        target.id,
        RelationType.HAS_PROPERTY,
        metadata={"contributors": [str(alice.id)]},
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(personal_edge2)
    with pytest.raises(ValueError):
        service.promote(personal_edge2.id, promoter_id=alice.id)


def test_acl_11_permissions_and_promote_unpromote_work():
    """ACL-11 (позитив): положительный промоушен и unpromote с аудитом."""
    storage, directory, alice, bob = _setup()
    graph = KnowledgeGraph(
        storage, owner_id=alice.id, include_quarantine=True
    )
    source = graph.add_node(Node("земля", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("шарообразная", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    edge = Edge(
        source.id,
        target.id,
        RelationType.HAS_PROPERTY,
        metadata={
            "contributors": [str(alice.id), str(bob.id)],
            "source": "сырая личная фраза",
            "session_id": "s1",
        },
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config(), session_id="s1")
    promoted = service.promote(edge.id, promoter_id=alice.id, source="cli:promote")
    assert promoted.effective_scope == SCOPE_GLOBAL
    assert promoted.origin == ORIGIN_PROMOTED
    assert promoted.metadata.get("promoted_from") == SCOPE_QUARANTINE
    assert "source" not in promoted.metadata
    assert "session_id" not in promoted.metadata
    events = storage.load_events(10)
    assert any(
        event["action"] == "promote" and event["scope"] == SCOPE_GLOBAL
        for event in events
    )
    unpromoted = service.unpromote(edge.id, actor_id=alice.id)
    assert unpromoted.effective_scope == SCOPE_QUARANTINE
    assert any(event["action"] == "unpromote" for event in storage.load_events(10))


def test_acl_12_null_event_owner_is_not_owner():
    """ACL-12: NULL в graph_events не владелец."""
    storage = MemoryStorage()
    storage.log_event("edge", uuid.uuid4(), "create", owner_id=None, scope=None)
    events = storage.load_events(5)
    assert events[0]["owner_id"] is None
    assert events[0]["scope"] is None
    # NULL-событие не увеличивает distinct owners.
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user, include_quarantine=True)
    source = graph.add_node(Node("s", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    target = graph.add_node(Node("t", scope=SCOPE_GLOBAL, origin=ORIGIN_SYSTEM))
    edge = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        scope=SCOPE_QUARANTINE,
        origin=ORIGIN_USER,
        metadata={"contributors": []},
    )
    storage.save_edge(edge)
    service = EdgeService(graph, load_config(), session_id="s1")
    assert service.distinct_owners(edge) == []
