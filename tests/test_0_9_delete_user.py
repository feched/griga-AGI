"""Блок 0.9 (P2, DEBT-015): полный каскад удаления пользователя."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest

from griga.graph.edge import Edge, RelationType
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.memory.retention import DeleteUserReport, delete_user_data
from griga.memory.users import UserDirectory
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.storage.memory import MemoryStorage

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def _user_graph(storage: MemoryStorage, owner: uuid.UUID):
    return KnowledgeGraph(storage, owner_id=owner, system_context=False)


def _seed_owner(storage: MemoryStorage, owner: uuid.UUID, name: str):
    storage.save_user(owner, name, {"role": "owner"})
    graph = _user_graph(storage, owner)
    user = graph.add_node(
        Node(
            f"пользователь {name}",
            NodeType.USER,
            owner_id=owner,
            scope="user",
            origin="user",
        )
    )
    fact = graph.add_node(
        Node(
            f"факт_{name}",
            NodeType.CONCEPT,
            owner_id=owner,
            scope="user",
            origin="user",
        )
    )
    graph.add_edge(
        Edge(
            source_id=user.id,
            target_id=fact.id,
            relation_type=RelationType.RELATED_TO,
            owner_id=owner,
            scope="user",
            origin="user",
            metadata={"source": "сырая личная фраза", "phrase": "ещё текст"},
        )
    )
    for kind, source in (
        ("gestalt", "gestalt"),
        ("answer_trace", "answer_trace"),
        ("dream_replay", "dream_replay"),
        ("reflection", "reflection"),
        ("session_episode", "session_episode"),
    ):
        graph.add_node(
            Node(
                f"{kind}_{name}",
                NodeType.EVENT,
                owner_id=owner,
                scope="user",
                origin="inferred",
                metadata={"kind": kind, "source": source},
            )
        )
    session_id = f"s-{name}"
    storage.save_session(
        SessionMeta(
            user_id=owner,
            session_id=session_id,
            channel=Channel.CLI,
            timestamp=NOW,
            budget=SessionBudget(
                slots_limit=4,
                slots_used=1,
                disk_limit_mb=100.0,
                disk_used_mb=10.0,
            ),
        )
    )
    storage.save_quota(
        owner,
        slots_limit=4,
        slots_used=1,
        disk_limit_mb=100.0,
        disk_used_mb=10.0,
    )
    storage.save_trust_source(f"user:{owner}", trust=0.5)
    # pre-existing create-аудит 0.2 с сырым metadata/source
    storage.log_event(
        "node",
        fact.id,
        "create",
        after={"metadata": {"source": "сырая личная фраза"}},
        source="сырая личная фраза",
        owner_id=owner,
        scope="user",
    )
    storage.log_event(
        "edge", uuid.uuid4(), "trust_change", owner_id=owner, scope="user"
    )
    storage.log_event(
        "node",
        uuid.uuid4(),
        "create",
        owner_id=None,
        session_id=session_id,
        scope="user",
    )
    return graph


def _seed_globals(storage: MemoryStorage):
    system = KnowledgeGraph(storage, system_context=True)
    for name, kind in (
        ("reflection_aggregate_global", "reflection_aggregate"),
        ("general_reflection_global", "general_reflection"),
    ):
        system.add_node(
            Node(
                name,
                NodeType.EVENT,
                metadata={
                    "kind": kind,
                    "service": True,
                    "source": "reflection",
                    "counters": {"turns": 1},
                },
                owner_id=None,
                scope="global",
                origin="inferred",
            )
        )
    for origin in ("system", "user", "legacy", "promoted", "inferred"):
        storage.save_trust_source(f"origin:{origin}", trust=0.5)


def test_delete_user_full_cascade_and_idempotency():
    storage = MemoryStorage()
    a = uuid.uuid4()
    b = uuid.uuid4()
    _seed_globals(storage)
    _seed_owner(storage, a, "alice")
    _seed_owner(storage, b, "bob")
    storage.sync_pool("global", 16, 4096.0)
    storage.reserve_pool("global", 2, 20.0)
    storage.save_trust_source("user:" + str(b), trust=0.5)

    nodes_before = {key: len(storage.nodes) for key in ("n",)}
    edges_before = len(storage.edges)
    events_before = len(storage.events)
    sessions_before = len(storage.sessions)
    trust_before = len(storage.trust_sources)
    assert nodes_before["n"] > 0

    dry = delete_user_data(storage, a, dry_run=True)
    assert isinstance(dry, DeleteUserReport)
    assert dry.dry_run is True
    assert dry.nodes > 0 and dry.edges > 0 and dry.graph_events > 0
    assert dry.sessions == 1 and dry.quotas == 1 and dry.trust_sources == 1
    assert len(storage.nodes) == nodes_before["n"]
    assert len(storage.edges) == edges_before
    assert len(storage.events) == events_before
    assert len(storage.sessions) == sessions_before
    assert len(storage.trust_sources) == trust_before
    assert storage.load_quota(a) is not None
    assert a in storage.users

    report = delete_user_data(storage, a, dry_run=False)
    assert report.dry_run is False
    assert report.remaining_orphans == 0
    assert report.nodes > 0 and report.edges > 0 and report.graph_events > 0
    assert report.sessions == 1 and report.quotas == 1 and report.trust_sources == 1
    assert report.pool_slots_released == 1

    assert all(node.owner_id != a for node in storage.nodes.values())
    assert all(edge.owner_id != a for edge in storage.edges.values())
    assert storage.load_quota(a) is None
    assert storage.load_sessions(a) == []
    assert storage.load_trust_source(f"user:{a}") is None
    assert storage.load_trust_source("user:" + str(b)) is not None
    for origin in ("system", "user", "legacy", "promoted", "inferred"):
        assert storage.load_trust_source(f"origin:{origin}") is not None
    assert a not in storage.users
    assert b in storage.users
    assert not any(event.get("owner_id") == a for event in storage.events)
    assert not any(
        "сырая личная фраза" in json.dumps(event, ensure_ascii=False, default=str)
        and event.get("owner_id") == a
        for event in storage.events
    )
    assert not any(event.get("session_id") == "s-alice" for event in storage.events)
    pool = storage.load_pool("global")
    # После удаления A в пуле остаётся только фактическая квота B (1/10).
    assert pool["slots_used"] == 1
    assert pool["disk_used_mb"] == pytest.approx(10.0)
    # Чужие данные/глобальные агрегаты на месте, UUID пользователя не светится.
    assert any(node.owner_id == b for node in storage.nodes.values())
    assert any(edge.owner_id == b for edge in storage.edges.values())
    assert any(event.get("owner_id") == b for event in storage.events)
    for name in ("reflection_aggregate_global", "general_reflection_global"):
        assert any(node.name == name for node in storage.nodes.values())
        node = next(node for node in storage.nodes.values() if node.name == name)
        assert str(a) not in json.dumps(node.metadata, ensure_ascii=False)

    again = delete_user_data(storage, a, dry_run=False)
    assert again.nodes == 0 and again.edges == 0 and again.graph_events == 0
    assert again.sessions == 0 and again.quotas == 0 and again.trust_sources == 0
    assert again.remaining_orphans == 0


def test_delete_user_does_not_release_closed_session_budget_again():
    """D-09-02: закрытая сессия уже освобождена; пул B не трогаем."""
    storage = MemoryStorage()
    a, b = uuid.uuid4(), uuid.uuid4()
    storage.save_user(a, "a")
    storage.save_user(b, "b")
    storage.save_session(
        SessionMeta(
            user_id=a,
            session_id="s-a",
            channel=Channel.CLI,
            timestamp=NOW,
            budget=SessionBudget(4, 1, 100.0, 10.0),
        )
    )
    storage.close_session("s-a", NOW)
    storage.save_session(
        SessionMeta(
            user_id=b,
            session_id="s-b",
            channel=Channel.CLI,
            timestamp=NOW,
            budget=SessionBudget(4, 1, 100.0, 10.0),
        )
    )
    storage.save_quota(
        a, slots_limit=4, slots_used=0, disk_limit_mb=100.0, disk_used_mb=0.0
    )
    storage.save_quota(
        b, slots_limit=4, slots_used=1, disk_limit_mb=100.0, disk_used_mb=10.0
    )
    storage.sync_pool("global", 16, 4096.0)
    storage.reserve_pool("global", 1, 10.0)
    report = delete_user_data(storage, a, dry_run=False)
    assert report.sessions == 1
    assert report.pool_slots_released == 0
    pool = storage.load_pool("global")
    assert pool["slots_used"] == 1
    assert pool["disk_used_mb"] == pytest.approx(10.0)
    assert storage.load_quota(b)["slots_used"] == 1
    assert report.remaining_orphans == 0


def test_delete_user_releases_quota_without_sessions():
    """D-09-03: user_quotas без сессий — пул освобождается на 2 слота/20 MB."""
    storage = MemoryStorage()
    a, b = uuid.uuid4(), uuid.uuid4()
    storage.save_user(a, "a")
    storage.save_user(b, "b")
    storage.save_quota(
        a, slots_limit=4, slots_used=2, disk_limit_mb=100.0, disk_used_mb=20.0
    )
    storage.save_quota(
        b, slots_limit=4, slots_used=1, disk_limit_mb=100.0, disk_used_mb=10.0
    )
    storage.sync_pool("global", 16, 4096.0)
    storage.reserve_pool("global", 3, 30.0)
    report = delete_user_data(storage, a, dry_run=False)
    assert report.sessions == 0
    assert report.pool_slots_released == 2
    pool = storage.load_pool("global")
    assert pool["slots_used"] == 1
    assert pool["disk_used_mb"] == pytest.approx(10.0)
    assert report.remaining_orphans == 0
    again = delete_user_data(storage, a, dry_run=False)
    assert again.pool_slots_released == 0
    assert storage.load_pool("global")["slots_used"] == 1


def test_delete_user_cli_dry_run_wins_over_apply(capsys):
    from scripts import delete_user

    storage = MemoryStorage()
    owner = uuid.uuid4()
    storage.save_user(owner, "alice", {"role": "owner"})
    graph = KnowledgeGraph(storage, owner_id=owner)
    graph.add_node(
        Node("пользователь alice", NodeType.USER, owner_id=owner, scope="user", origin="user")
    )
    args = delete_user.build_parser().parse_args(
        ["--user", "alice", "--apply", "--dry-run", "--json"]
    )
    assert delete_user.run(args, storage=storage) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert owner in storage.users

    args_apply = delete_user.build_parser().parse_args(
        ["--user", "alice", "--apply", "--json"]
    )
    assert delete_user.run(args_apply, storage=storage) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is False
    assert owner not in storage.users


def test_user_directory_delete_user_works_on_memory_storage():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    storage.save_user(owner, "carol", {"role": "owner"})
    graph = KnowledgeGraph(storage, owner_id=owner)
    graph.add_node(
        Node("пользователь carol", NodeType.USER, owner_id=owner, scope="user", origin="user")
    )
    directory = UserDirectory(storage)
    plan = directory.delete_user("carol", dry_run=True)
    assert plan.dry_run is True and plan.nodes == 1
    assert owner in storage.users
    report = directory.delete_user("carol", dry_run=False)
    assert report.remaining_orphans == 0
    assert owner not in storage.users
    assert directory.find("carol") is None
