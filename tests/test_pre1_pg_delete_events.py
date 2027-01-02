"""Pre-Phase 1 (пункт 5): [pg]-тест PostgresStorage.delete_graph_events.

Тест работает только с ``GRIGA_TEST_DATABASE_URL`` (без fallback на
``GRIGA_DATABASE_URL``) и не вызывает ``truncate_all``. Уборка — только
своими строками по уникальному ``source`` и временным пользователям.
"""

from __future__ import annotations

import os
import uuid

import pytest


def _pg_test_storage():
    from griga.env import load_dotenv
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    dsn = os.environ.get("GRIGA_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("GRIGA_TEST_DATABASE_URL is not set")
    storage = None
    try:
        storage = PostgresStorage(dsn)
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - tests must skip on no DB
        if storage is not None:
            try:
                storage.close()
            except Exception:  # noqa: BLE001
                pass
        pytest.skip(f"PostgreSQL test database is not available: {exc}")
    return storage


def _event_ids(storage, source: str) -> set[int]:
    with storage._cursor() as cur:
        cur.execute(
            "SELECT id FROM graph_events WHERE source = %s ORDER BY id",
            (source,),
        )
        return {int(row["id"]) for row in cur.fetchall()}


def _users_present(storage, user_ids) -> int:
    with storage._cursor() as cur:
        cur.execute(
            "SELECT id FROM users WHERE id = ANY(%s)",
            (list(user_ids),),
        )
        return len(cur.fetchall())


@pytest.mark.pg
def test_pg_delete_graph_events_filters_and_idempotency():
    storage = _pg_test_storage()
    tag = f"pre1_{uuid.uuid4().hex[:12]}"
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    n1, n2, n3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    remaining_events = None
    remaining_users = None
    try:
        storage.save_user(user_a, f"tmp_{tag}_a")
        storage.save_user(user_b, f"tmp_{tag}_b")

        # e1: A, n1, s1; e2: A, n2, s2; e3: B, n1, s1;
        # e4: без владельца, n3, s3; e5: A, n3, s1.
        e1 = storage.log_event(
            "node", n1, "create", source=tag, session_id="s1",
            owner_id=user_a, scope="user",
        )
        e2 = storage.log_event(
            "node", n2, "create", source=tag, session_id="s2",
            owner_id=user_a, scope="user",
        )
        e3 = storage.log_event(
            "node", n1, "create", source=tag, session_id="s1",
            owner_id=user_b, scope="user",
        )
        e4 = storage.log_event(
            "node", n3, "create", source=tag, session_id="s3",
            owner_id=None, scope=None,
        )
        e5 = storage.log_event(
            "node", n3, "create", source=tag, session_id="s1",
            owner_id=user_a, scope="user",
        )
        assert _event_ids(storage, tag) == {e1, e2, e3, e4, e5}

        # 1. Без фильтров и с пустым entity_ids — 0, события целы.
        assert storage.delete_graph_events() == 0
        assert storage.delete_graph_events(entity_ids=[]) == 0
        assert _event_ids(storage, tag) == {e1, e2, e3, e4, e5}

        # 2. owner_id=A удаляет только события A (e1, e2, e5).
        assert storage.delete_graph_events(owner_id=user_a) == 3
        assert _event_ids(storage, tag) == {e3, e4}

        # 3. source удаляет оставшиеся события тега; повтор даёт 0.
        assert storage.delete_graph_events(source=tag) == 2
        assert _event_ids(storage, tag) == set()
        assert storage.delete_graph_events(source=tag) == 0

        # 4. AND-семантика entity_ids + session_id и отдельные фильтры.
        g1 = storage.log_event(
            "node", n1, "create", source=tag, session_id="s1",
            owner_id=user_a, scope="user",
        )
        g2 = storage.log_event(
            "node", n2, "create", source=tag, session_id="s1",
            owner_id=user_a, scope="user",
        )
        g3 = storage.log_event(
            "node", n1, "create", source=tag, session_id="s2",
            owner_id=user_a, scope="user",
        )
        g4 = storage.log_event(
            "node", n3, "create", source=tag, session_id="s3",
            owner_id=user_b, scope="user",
        )
        assert _event_ids(storage, tag) == {g1, g2, g3, g4}

        assert (
            storage.delete_graph_events(entity_ids=[n1], session_id="s1")
            == 1
        )
        assert _event_ids(storage, tag) == {g2, g3, g4}
        assert (
            storage.delete_graph_events(entity_ids=[n1], session_id="s1")
            == 0
        )

        # Отдельный фильтр entity_ids.
        assert storage.delete_graph_events(entity_ids=[n2]) == 1
        assert _event_ids(storage, tag) == {g3, g4}

        # Отдельный фильтр session_id.
        assert storage.delete_graph_events(session_id="s2") == 1
        assert _event_ids(storage, tag) == {g4}

        # Комбинация entity_ids + owner_id.
        assert (
            storage.delete_graph_events(
                entity_ids=[n3], owner_id=user_b
            )
            == 1
        )
        assert _event_ids(storage, tag) == set()

        # Повторная уборка по source после пустого набора — 0.
        assert storage.delete_graph_events(source=tag) == 0
    finally:
        try:
            storage.delete_graph_events(source=tag)
            storage.delete_user(user_a)
            storage.delete_user(user_b)
            remaining_events = len(_event_ids(storage, tag))
            remaining_users = _users_present(storage, (user_a, user_b))
        finally:
            storage.close()
    assert remaining_events == 0
    assert remaining_users == 0
