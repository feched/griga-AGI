"""DEBT-015: каскадное удаление персональных данных пользователя (право на забвение).

Удаляются все узлы/рёбра владельца, его audit-события (по owner_id,
entity_id и session_id), персональный ключ ``trust_sources user:<id>``,
сессии, квота и слоты пула; строка ``users`` — последней. Общие
``origin:*``, чужие данные и анонимные глобальные агрегаты остаются.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

from griga.graph.graph import KnowledgeGraph


@dataclass(frozen=True)
class DeleteUserReport:
    user_id: uuid.UUID
    dry_run: bool = False
    nodes: int = 0
    edges: int = 0
    graph_events: int = 0
    sessions: int = 0
    quotas: int = 0
    trust_sources: int = 0
    pool_slots_released: int = 0
    remaining_orphans: int = 0


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _storage_of(storage_or_graph: Any) -> tuple[Any, KnowledgeGraph | None]:
    if isinstance(storage_or_graph, KnowledgeGraph):
        return storage_or_graph.storage, storage_or_graph
    return storage_or_graph, None


def _load_nodes(storage: Any, uid: uuid.UUID) -> list[Any]:
    try:
        return list(
            storage.load_all_nodes(
                uid,
                include_global=False,
                include_self=True,
                include_quarantine=True,
            )
        )
    except TypeError:
        return [
            node
            for node in storage.load_all_nodes(uid)
            if getattr(node, "owner_id", None) == uid
        ]


def _load_all_edges(storage: Any) -> list[Any]:
    try:
        return list(
            storage.load_all_edges(
                None, include_self=True, include_quarantine=True
            )
        )
    except TypeError:
        return list(storage.load_all_edges(None))


def _load_sessions(storage: Any, uid: uuid.UUID) -> list[Any]:
    try:
        return list(storage.load_sessions(uid, limit=1_000_000))
    except TypeError:
        return [
            session
            for session in storage.load_sessions(None)
            if session.user_id == uid
        ]


def _all_events(storage: Any) -> list[dict[str, Any]]:
    loader = getattr(storage, "load_events", None)
    if not callable(loader):
        return []
    try:
        return list(loader(limit=10_000_000))
    except TypeError:
        return list(loader())


def _event_matches(
    event: dict[str, Any],
    *,
    owner: uuid.UUID,
    entity_ids: set[str],
    session_ids: set[str],
) -> bool:
    event_owner = event.get("owner_id")
    if event_owner is not None:
        try:
            if _as_uuid(event_owner) == owner:
                return True
        except (ValueError, TypeError):
            pass
    if str(event.get("entity_id")) in entity_ids:
        return True
    session_id = event.get("session_id")
    return session_id is not None and str(session_id) in session_ids


def _trust_keys_for(uid: uuid.UUID) -> tuple[str, ...]:
    return (f"user:{uid}",)


def _count_trust_sources(storage: Any, uid: uuid.UUID) -> int:
    loader = getattr(storage, "load_trust_source", None)
    count = 0
    for key in _trust_keys_for(uid):
        if callable(loader):
            try:
                if loader(key) is not None:
                    count += 1
            except Exception:  # noqa: BLE001 - storage may be a test double
                pass
    return count


@contextmanager
def _postgres_transaction(storage: Any, *, enabled: bool) -> Iterator[None]:
    """Единая транзакция для PostgresStorage (MemoryStorage — no-op)."""
    conn = getattr(storage, "conn", None) if enabled else None
    if conn is None:
        yield
        return
    previous = conn.autocommit
    try:
        conn.autocommit = False
        yield
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            conn.autocommit = previous
        except Exception:  # noqa: BLE001 - соединение могло закрыться
            pass


def delete_user_data(
    storage_or_graph: Any,
    user_id: uuid.UUID | str,
    *,
    dry_run: bool = False,
) -> DeleteUserReport:
    """Удаляет все персональные данные владельца.

    ``dry_run=True`` возвращает план и ничего не меняет.
    """
    uid = _as_uuid(user_id)
    storage, graph = _storage_of(storage_or_graph)
    nodes = _load_nodes(storage, uid)
    node_ids = {node.id for node in nodes}
    node_id_strs = {str(item) for item in node_ids}

    all_edges = _load_all_edges(storage)
    owned_edges = [
        edge
        for edge in all_edges
        if getattr(edge, "owner_id", None) == uid
        or edge.source_id in node_ids
        or edge.target_id in node_ids
    ]
    edge_ids = {edge.id for edge in owned_edges}
    entity_id_strs = node_id_strs | {str(item) for item in edge_ids}

    sessions = _load_sessions(storage, uid)
    session_ids = {session.session_id for session in sessions}

    quota_row = None
    load_quota = getattr(storage, "load_quota", None)
    if callable(load_quota):
        quota_row = storage.load_quota(uid)
    # D-09-02/03: освобождаем пул только по фактически удерживаемой
    # квоте пользователя (closed-сессии уже освобождены), а не по сумме
    # бюджетов всех сессий. Без строки user_quotas удерживаемого нет.
    quota_slots = (
        max(0, int((quota_row or {}).get("slots_used", 0)))
        if quota_row is not None
        else 0
    )
    quota_disk = (
        max(0.0, float((quota_row or {}).get("disk_used_mb", 0.0)))
        if quota_row is not None
        else 0.0
    )
    pool_before = None
    load_pool = getattr(storage, "load_pool", None)
    if callable(load_pool):
        pool_before = storage.load_pool("global")
    if pool_before is not None:
        slots_to_release = min(
            quota_slots, max(0, int(pool_before.get("slots_used", 0)))
        )
        disk_to_release = min(
            quota_disk, max(0.0, float(pool_before.get("disk_used_mb", 0.0)))
        )
    else:
        slots_to_release = quota_slots
        disk_to_release = quota_disk
    trust_count = _count_trust_sources(storage, uid)

    events = _all_events(storage)
    event_count = sum(
        1
        for event in events
        if _event_matches(
            event,
            owner=uid,
            entity_ids=entity_id_strs,
            session_ids=session_ids,
        )
    )

    if dry_run:
        return DeleteUserReport(
            user_id=uid,
            dry_run=True,
            nodes=len(nodes),
            edges=len(owned_edges),
            graph_events=event_count,
            sessions=len(sessions),
            quotas=1 if quota_row is not None else 0,
            trust_sources=trust_count,
            pool_slots_released=slots_to_release,
            remaining_orphans=0,
        )

    removed_events = 0
    with _postgres_transaction(storage, enabled=True):
        # 1. Освобождаем слоты/диск пула по фактической квоте.
        release_pool = getattr(storage, "release_pool", None)
        if callable(release_pool) and (
            slots_to_release or disk_to_release
        ):
            release_pool("global", slots_to_release, disk_to_release)

        # 2. Удаляем узлы (и инцидентные рёбра) владельца.
        deleter = getattr(graph, "delete_node", None) if graph is not None else None
        if callable(deleter):
            for node_id in list(node_ids):
                deleter(node_id)
        else:
            storage_node_delete = getattr(storage, "delete_node", None)
            if callable(storage_node_delete):
                for node_id in list(node_ids):
                    storage_node_delete(node_id)
            storage_edge_delete = getattr(storage, "delete_edge", None)
            if callable(storage_edge_delete):
                for edge in owned_edges:
                    storage_edge_delete(edge.id)

        # 3. Добиваем оставшиеся рёбра владельца (например, если узлов не было).
        storage_edge_delete = getattr(storage, "delete_edge", None)
        if callable(storage_edge_delete):
            for edge in owned_edges:
                storage_edge_delete(edge.id)

        # 4. Audit-события: owner_id, entity_id, session_id.
        event_deleter = getattr(storage, "delete_graph_events", None)
        if callable(event_deleter):
            removed_events += int(event_deleter(owner_id=uid) or 0)
            if entity_id_strs:
                removed_events += int(
                    event_deleter(
                        entity_ids=[
                            uuid.UUID(item) for item in sorted(entity_id_strs)
                        ]
                    )
                    or 0
                )
            for session_id in sorted(session_ids):
                removed_events += int(
                    event_deleter(session_id=session_id) or 0
                )

        # 5. Персональный ключ trust_sources user:<id>.
        trust_deleter = getattr(storage, "delete_trust_source", None)
        if callable(trust_deleter):
            for key in _trust_keys_for(uid):
                trust_deleter(key)

        # 6. Сессии, квота, слоты пула.
        session_deleter = getattr(storage, "delete_sessions_for_user", None)
        sessions_removed = 0
        if callable(session_deleter):
            sessions_removed = int(session_deleter(uid) or 0)
        quota_deleter = getattr(storage, "delete_quota", None)
        quotas_removed = 0
        if callable(quota_deleter):
            quotas_removed = int(quota_deleter(uid) or 0)

        # 7. Строка users — последней (после events/sessions).
        user_deleter = getattr(storage, "delete_user", None)
        if callable(user_deleter):
            user_deleter(uid)

    orphans = _count_orphans(
        storage,
        uid,
        entity_ids=entity_id_strs,
        session_ids=session_ids,
    )
    return DeleteUserReport(
        user_id=uid,
        dry_run=False,
        nodes=len(nodes),
        edges=len(owned_edges),
        graph_events=removed_events,
        sessions=sessions_removed,
        quotas=quotas_removed,
        trust_sources=trust_count,
        pool_slots_released=slots_to_release,
        remaining_orphans=orphans,
    )


def _count_orphans(
    storage: Any,
    uid: uuid.UUID,
    *,
    entity_ids: set[str],
    session_ids: set[str],
) -> int:
    remaining = 0
    remaining += len(_load_nodes(storage, uid))
    remaining += sum(
        1
        for edge in _load_all_edges(storage)
        if getattr(edge, "owner_id", None) == uid
    )
    remaining += len(_load_sessions(storage, uid))
    load_quota = getattr(storage, "load_quota", None)
    if callable(load_quota) and storage.load_quota(uid) is not None:
        remaining += 1
    remaining += _count_trust_sources(storage, uid)
    remaining += sum(
        1
        for event in _all_events(storage)
        if _event_matches(
            event,
            owner=uid,
            entity_ids=entity_ids,
            session_ids=session_ids,
        )
    )
    loader = getattr(storage, "load_users", None)
    if callable(loader):
        for row in storage.load_users():
            try:
                if _as_uuid(row.get("id")) == uid:
                    remaining += 1
            except (ValueError, TypeError):
                continue
    return remaining


__all__ = ["DeleteUserReport", "delete_user_data"]
