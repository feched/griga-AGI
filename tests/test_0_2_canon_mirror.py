"""Блок 0.2: тесты канон+зеркало (`EdgeService`, D-03 / ТС-02).

Проверяются: канон в слое владельца, `mirror_of` только через сервис,
идемпотентность `sync_batch`, ошибка элемента → `failed`/`retry`,
`reconcile_mirrors`.
"""

from __future__ import annotations

import uuid

from griga.config import load_config
from griga.graph.edge import (
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_SESSION,
    SCOPE_USER,
    Edge,
)
from griga.graph.edge_service import EdgeChange, EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage


def _setup():
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user, session_id="s1")
    source = graph.add_node(
        Node("канон", owner_id=user, scope=SCOPE_USER, origin=ORIGIN_USER)
    )
    target = graph.add_node(
        Node("цель", owner_id=user, scope=SCOPE_USER, origin=ORIGIN_USER)
    )
    service = EdgeService(graph, load_config(), session_id="s1")
    return storage, graph, service, user, source, target


def _canon_edge(source, target, user):
    return Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        owner_id=user,
        metadata={"scope": SCOPE_USER, "origin": ORIGIN_USER},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )


def test_canon_lives_in_owner_layer_and_is_not_mirror():
    """Канон пишется в слой владельца субъекта; сервис не ставит mirror_of."""
    storage, graph, service, user, source, target = _setup()
    canon = service.add_edge(_canon_edge(source, target, user))

    assert canon.effective_scope == SCOPE_USER
    assert canon.owner_id == user
    assert canon.origin == ORIGIN_USER
    assert not canon.is_mirror
    assert canon.canonical_edge_id == canon.id
    assert len(storage.edges) == 1


def test_ensure_mirror_sets_mirror_of_and_is_idempotent():
    """mirror_of ставит только ensure_mirror; повтор возвращает то же зеркало."""
    storage, graph, service, user, source, target = _setup()
    canon = service.add_edge(_canon_edge(source, target, user))

    mirror = service.ensure_mirror(canon, scope=SCOPE_SESSION, owner_id=user)

    assert mirror.id != canon.id
    assert mirror.metadata["mirror_of"] == str(canon.id)
    assert mirror.is_mirror
    assert mirror.canonical_edge_id == canon.id
    assert mirror.effective_scope == SCOPE_SESSION
    assert mirror.origin == canon.origin
    assert not canon.is_mirror

    # Повторный вызов находит существующее зеркало, новых строк нет.
    again = service.ensure_mirror(canon, scope=SCOPE_SESSION, owner_id=user)
    assert again.id == mirror.id
    assert len(storage.edges) == 2
    assert {
        edge.canonical_edge_id for edge in storage.edges.values()
    } == {canon.id}


def test_ensure_mirror_shared_normalized_to_quarantine():
    """Новый shared не пишется: зеркало с shared уходит в quarantine."""
    storage, graph, service, user, source, target = _setup()
    canon = service.add_edge(_canon_edge(source, target, user))
    mirror = service.ensure_mirror(canon, scope="shared")
    assert mirror.effective_scope == "quarantine"
    assert mirror.owner_id is None
    assert mirror.metadata["mirror_of"] == str(canon.id)


def test_sync_batch_upsert_is_idempotent():
    """Повторный sync_batch с теми же изменениями не создаёт дублей."""
    storage, graph, service, user, source, target = _setup()
    edge = _canon_edge(source, target, user)
    changes = [EdgeChange(kind="upsert", edge=edge, action="test")]

    first = service.sync_batch(changes)
    assert first.applied == [edge.id]
    assert not first.failed and not first.retry
    assert edge.id in storage.edges
    assert len(storage.edges) == 1

    second = service.sync_batch(changes)
    assert second.applied == [edge.id]
    assert not second.failed and not second.retry
    assert len(storage.edges) == 1
    saved = storage.edges[edge.id]
    assert saved.effective_scope == SCOPE_USER
    assert saved.owner_id == user
    assert saved.origin == ORIGIN_USER


def test_sync_batch_failure_goes_to_failed_and_retry():
    """Ошибка элемента → failed + retry; остальные элементы применяются."""
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    source = graph.add_node(
        Node("источник", owner_id=user, scope=SCOPE_USER, origin=ORIGIN_USER)
    )
    target = graph.add_node(
        Node("цель", owner_id=user, scope=SCOPE_USER, origin=ORIGIN_USER)
    )
    bad = _canon_edge(source, target, user)
    good = _canon_edge(source, target, user)
    fail_ids = {bad.id}
    original_save = storage.save_edge

    def flaky_save(edge):
        if edge.id in fail_ids:
            raise RuntimeError("disk full")
        return original_save(edge)

    storage.save_edge = flaky_save  # type: ignore[method-assign]
    service = EdgeService(graph, load_config())
    changes = [
        EdgeChange(kind="upsert", edge=bad, action="test"),
        EdgeChange(kind="upsert", edge=good, action="test"),
    ]

    result = service.sync_batch(changes)

    assert result.applied == [good.id]
    assert len(result.failed) == 1
    assert result.failed[0]["id"] == str(bad.id)
    assert "disk full" in result.failed[0]["error"]
    assert result.retry == [changes[0]]
    assert good.id in storage.edges
    assert bad.id not in storage.edges


def test_sync_batch_stop_on_error_stops_batch():
    """stop_on_error=True прекращает пакет после первой ошибки."""
    storage = MemoryStorage()
    user = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=user)
    source = graph.add_node(Node("s", owner_id=user, scope=SCOPE_USER))
    target = graph.add_node(Node("t", owner_id=user, scope=SCOPE_USER))
    bad = _canon_edge(source, target, user)
    good = _canon_edge(source, target, user)
    original_save = storage.save_edge

    def flaky_save(edge):
        if edge.id == bad.id:
            raise RuntimeError("boom")
        return original_save(edge)

    storage.save_edge = flaky_save  # type: ignore[method-assign]
    service = EdgeService(graph, load_config())
    result = service.sync_batch(
        [
            EdgeChange(kind="upsert", edge=bad),
            EdgeChange(kind="upsert", edge=good),
        ],
        stop_on_error=True,
    )

    assert result.applied == []
    assert len(result.failed) == 1
    assert len(result.retry) == 1
    assert good.id not in storage.edges


def test_reconcile_mirrors_syncs_weight_status_and_is_idempotent():
    """reconcile_mirrors подтягивает зеркало к канону и повторно ничего не делает."""
    storage, graph, service, user, source, target = _setup()
    canon = service.add_edge(_canon_edge(source, target, user))
    mirror = service.ensure_mirror(canon, scope=SCOPE_GLOBAL)
    assert mirror.effective_scope == SCOPE_GLOBAL

    # Расхождение создаём в обход сервиса: канон изменился, зеркало — нет.
    canon.weight = 0.9
    canon.metadata["status"] = "retracted"
    storage.save_edge(canon)

    first = service.reconcile_mirrors()
    assert first.applied == [mirror.id]
    assert not first.failed and not first.retry
    reconciled = storage.edges[mirror.id]
    assert abs(reconciled.weight - 0.9) < 1e-6
    assert reconciled.status == "retracted"

    # Повторный reconcile — без изменений (идемпотентен).
    second = service.reconcile_mirrors()
    assert second.applied == []
    assert not second.failed and not second.retry


def test_reconcile_mirrors_ignores_orphan_mirror():
    """Зеркало без канона не трогается reconcile_mirrors."""
    storage, graph, service, user, source, target = _setup()
    orphan = Edge(
        source.id,
        target.id,
        RelationType.RELATED_TO,
        owner_id=user,
        metadata={"mirror_of": str(uuid.uuid4()), "scope": SCOPE_USER},
        scope=SCOPE_USER,
        origin=ORIGIN_USER,
    )
    storage.save_edge(orphan)
    result = service.reconcile_mirrors()
    assert result.applied == []
    assert not result.failed and not result.retry
