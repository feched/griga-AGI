"""Блок 0.4: CLI-диалог, команды, история, возврат сессии (P5)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from griga.config import Config, SessionConfig
from griga.dialogue import Dialogue
from griga.environment import ManualEnvironment, NoopBackgroundLoop
from griga.graph.graph import KnowledgeGraph
from griga.interfaces.agent import (
    AgentCommand as AgentCommandReexport,
    parse_command as agent_parse_command,
)
from griga.interfaces.cli import (
    _run_chat,
    build_parser,
    format_chat_status,
    format_dialogue_history,
    format_sessions,
    format_state_line,
    select_resume_session,
)
from griga.interfaces.commands import AgentCommand, parse_command
from griga.learning.episode import (
    EpisodeJournal,
    SessionEpisode,
    load_episode,
)
from griga.logger import SessionLogger
from griga.memory import UserDirectory
from griga.session.models import (
    Channel,
    SessionBudget,
    SessionMeta,
)
from griga.session.registry import SessionRegistry
from griga.session.resources import ResourceManager
from griga.session.time_provider import FakeTimeProvider, SystemTimeProvider
from griga.storage.memory import MemoryStorage


UTC = timezone.utc
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _cfg() -> Config:
    return Config(sessions=SessionConfig(idle_threshold_seconds=1800.0))


def _meta(session_id: str, owner, **overrides) -> SessionMeta:
    data = dict(
        user_id=owner,
        session_id=session_id,
        channel=Channel.CLI,
        timestamp=START,
        last_activity_at=START,
        idle_threshold_seconds=1800.0,
    )
    data.update(overrides)
    return SessionMeta(**data)


def test_parse_command_shared_and_reexported():
    command = parse_command("/status 5")
    assert command == AgentCommand("/status", "5")
    assert parse_command("обычный текст") is None
    assert agent_parse_command("/history 3") == command.__class__("/history", "3")
    assert AgentCommandReexport is AgentCommand


def test_cli_parser_has_resume_and_session_flags():
    args = build_parser().parse_args(["chat", "--resume"])
    assert args.resume is True
    assert args.session is None
    specific = build_parser().parse_args(["chat", "--session", "abc"])
    assert specific.session == "abc"
    assert specific.resume is False
    default = build_parser().parse_args(["chat"])
    assert default.resume is False


def test_select_resume_session_rules():
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    registry = SessionRegistry(storage, _cfg(), clock)
    alice = uuid.uuid4()
    bob = uuid.uuid4()
    registry.register(_meta("aaaa1111", alice))
    clock.advance(100)
    registry.register(_meta("bbbb2222", alice, timestamp=clock.now(), last_activity_at=clock.now()))
    registry.register(_meta("cccc3333", alice, channel=Channel.AGENT, timestamp=clock.now(), last_activity_at=clock.now()))
    registry.register(_meta("dddd4444", bob, timestamp=clock.now(), last_activity_at=clock.now()))
    registry.register(_meta("eeee5555", alice, timestamp=clock.now(), last_activity_at=clock.now()))
    registry.close("eeee5555", at=clock.now())

    latest = select_resume_session(registry, alice)
    assert latest is not None and latest.session_id == "bbbb2222"
    assert select_resume_session(registry, alice, session_id="aaaa1111").session_id == "aaaa1111"
    assert select_resume_session(registry, alice, session_id="eeee5555") is None
    assert select_resume_session(registry, alice, session_id="dddd4444") is None
    assert select_resume_session(registry, alice, session_id="cccc3333") is None
    assert select_resume_session(registry, alice, channel=Channel.AGENT).session_id == "cccc3333"
    assert select_resume_session(registry, bob).session_id == "dddd4444"


def test_format_helpers():
    line = format_state_line(
        session_id="abc12345deadbeef",
        turn_index=3,
        budget=SessionBudget(4, 1, 512.0, 0.0),
        active_names=["трава", "растение", "кофе", "лишний"],
        max_names=3,
    )
    assert line == (
        "[ход 3 · сессия abc12345 · слоты 1/4 · "
        "активные: трава, растение, кофе]"
    )
    no_budget = format_state_line(
        session_id="abc12345", turn_index=1, budget=None, active_names=()
    )
    assert "слоты" not in no_budget
    assert "активные: —" in no_budget

    assert format_dialogue_history([]) == ["История диалога пуста."]
    history = [("a", "A"), ("b", "B"), ("c", "C")]
    assert format_dialogue_history(history, limit=2) == [
        "Вы: b",
        "Гриша: B",
        "Вы: c",
        "Гриша: C",
    ]

    clock = FakeTimeProvider(START)
    five_minutes_ago = datetime(2026, 1, 1, 11, 55, tzinfo=UTC)
    session = SessionMeta(
        user_id=uuid.uuid4(),
        session_id="abc12345ffff",
        channel=Channel.CLI,
        timestamp=five_minutes_ago,
        last_activity_at=five_minutes_ago,
    )
    lines = format_sessions([session], clock)
    assert lines[0].startswith("abc12345  cli  open  активность: ")
    assert "минут назад" in lines[0]


def test_format_chat_status_contains_contract_fields(tmp_path):
    storage = MemoryStorage()
    clock = FakeTimeProvider(START)
    user = UserDirectory(storage).ensure("Алиса")
    cfg = _cfg()
    manager = ResourceManager(storage, cfg, clock)
    budget = manager.acquire(user.id, Channel.CLI, slots=1)
    registry = SessionRegistry(storage, cfg, clock)
    meta = registry.register(
        SessionMeta(
            user_id=user.id,
            session_id="status01",
            channel=Channel.CLI,
            timestamp=START,
            last_activity_at=START,
            budget=budget,
        )
    )
    graph = KnowledgeGraph(storage, owner_id=user.id, session_meta=meta)
    logger = SessionLogger(
        tmp_path, clock=clock, session_id=meta.session_id, channel="cli"
    )
    dialogue = Dialogue(
        graph,
        cfg,
        owner_id=user.id,
        session_id=meta.session_id,
        session_meta=meta,
        registry=registry,
        learning=False,
        trace_logger=logger,
    )
    dialogue.turn("привет")
    text = format_chat_status(
        dialogue=dialogue,
        user=user,
        budget=budget,
        clock=clock,
        background_loop=NoopBackgroundLoop(ManualEnvironment(clock)),
        trace_paths=(str(logger.filepath), str(logger.jsonl_path)),
    )
    for needle in (
        "пользователь: Алиса",
        "язык: ru",
        "session_id: status01",
        "канал: cli",
        "статус: open",
        "старт: ",
        "ходов в сессии: 1",
        "слоты лимит 4",
        "использовано 1",
        "свободно 3",
        "диск MB",
        "последнее намерение:",
        "активные:",
        "логи:",
        ".txt",
        ".jsonl",
        "фон: выкл (Phase 1/3)",
    ):
        assert needle in text, needle


def test_episode_journal_with_ready_episode():
    episode = SessionEpisode(session_id="s1", owner_id=uuid.uuid4())
    journal = EpisodeJournal("s1", episode=episode)
    assert journal.episode is episode
    assert episode.ended_at is None
    with pytest.raises(ValueError):
        EpisodeJournal("other", episode=episode)


def test_dialogue_resume_episode_restores_history_and_not_activation():
    storage = MemoryStorage()
    cfg = _cfg()
    owner = uuid.uuid4()
    clock = FakeTimeProvider(START)
    meta = _meta("resume-1", owner)
    graph = KnowledgeGraph(storage, owner_id=owner, session_meta=meta)
    first = Dialogue(
        graph,
        cfg,
        owner_id=owner,
        session_id=meta.session_id,
        session_meta=meta,
        learning=False,
    )
    first.turn("привет")
    expected_history = list(first.history)
    expected_response = first.last_response
    first.episode_journal.close()
    first.episode_journal.persist(graph)
    episode = load_episode(KnowledgeGraph(storage, owner_id=owner), meta.session_id)
    assert episode is not None and len(episode.turns) == 1

    graph2 = KnowledgeGraph(storage, owner_id=owner, session_meta=meta)
    second = Dialogue(
        graph2,
        cfg,
        owner_id=owner,
        session_id=meta.session_id,
        session_meta=meta,
        learning=False,
        resume_episode=episode,
    )
    assert second.resumed is True
    assert second.history == expected_history
    assert second.turn_index == 1
    assert second.last_response == expected_response
    assert second.session_history == []
    assert second.activation_state == {}
    second.turn("привет")
    assert second.turn_index == 2
    assert len(second.history) == 2

    with pytest.raises(ValueError, match="resume_episode mismatch"):
        Dialogue(
            KnowledgeGraph(storage, system_context=True),
            cfg,
            session_id="other",
            resume_episode=episode,
        )


def test_dialogue_legacy_without_meta_still_works():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        _cfg(),
        session_id="legacy-04",
        learning=False,
    )
    assert dialogue.session_meta.channel is Channel.TEST
    assert dialogue.session_meta.budget == SessionBudget(0, 0, 0.0, 0.0)
    assert dialogue.resumed is False


def test_run_chat_interactive_commands_and_session_lifecycle(
    monkeypatch, capsys
):
    storage = MemoryStorage()
    cfg = _cfg()
    answers = iter(
        ["Привет", "", "/status", "/history", "/help", "/sessions", "/foo", "/exit"]
    )
    monkeypatch.setattr(
        "builtins.input", lambda prompt="": next(answers)
    )
    rc = _run_chat(cfg, user_name="Алиса", storage=storage)
    captured = capsys.readouterr()
    out = captured.out
    assert rc == 0
    assert "Пользователь: Алиса" in out
    assert "Сессия:" in out
    assert "/help" in out
    assert "Гриша:" in out
    assert "[ход 1" in out
    assert "фон: выкл (Phase 1/3)" in out
    assert "Вы: Привет" in out
    assert "Неизвестная команда: /foo" in out
    assert "До встречи." in out
    assert "сессий" in out.lower() or "cli  open  активность:" in out

    sessions = list(storage.sessions.values())
    assert len(sessions) == 1
    row = sessions[0]
    assert row["channel"] == "cli"
    assert row["status"] == "closed"
    assert row["closed_at"] is not None
    assert len(storage.users) == 1
    owner = next(iter(storage.users))
    assert storage.user_quotas[owner]["slots_used"] == 0
    episodes = [
        node
        for node in storage.nodes.values()
        if node.metadata.get("kind") == "session_episode"
    ]
    assert len(episodes) == 1
    assert len(episodes[0].metadata["turns"]) == 1


def test_run_chat_text_has_no_state_line(monkeypatch, capsys):
    storage = MemoryStorage()
    cfg = _cfg()
    rc = _run_chat(
        cfg, once_text="Привет", user_name="Боб", storage=storage
    )
    captured = capsys.readouterr()
    assert rc == 0
    lines = [line for line in captured.out.splitlines() if line.strip()]
    assert lines
    assert lines[0].startswith("Гриша: ")
    assert all(
        line.startswith("Гриша: ") or line.startswith("  (заметка")
        for line in lines
    )
    assert "[ход" not in captured.out
    row = next(iter(storage.sessions.values()))
    assert row["status"] == "closed"
    owner = next(iter(storage.users))
    assert storage.user_quotas[owner]["slots_used"] == 0


def test_run_chat_bad_session_ids_return_2(capsys):
    storage = MemoryStorage()
    cfg = _cfg()
    alice = UserDirectory(storage).ensure("Алиса")
    bob = UserDirectory(storage).ensure("Боб")
    registry = SessionRegistry(storage, cfg, SystemTimeProvider())
    now = datetime.now(UTC)

    registry.register(
        SessionMeta(
            user_id=alice.id,
            session_id="closed-cli",
            channel=Channel.CLI,
            timestamp=now,
            last_activity_at=now,
        )
    )
    registry.close("closed-cli", at=now)
    registry.register(
        SessionMeta(
            user_id=alice.id,
            session_id="open-agent",
            channel=Channel.AGENT,
            timestamp=now,
            last_activity_at=now,
        )
    )
    registry.register(
        SessionMeta(
            user_id=alice.id,
            session_id="open-cli",
            channel=Channel.CLI,
            timestamp=now,
            last_activity_at=now,
        )
    )
    before_sessions = len(storage.sessions)

    for user_name, session_id in (
        ("Алиса", "closed-cli"),
        ("Алиса", "open-agent"),
        ("Боб", "open-cli"),
        ("Алиса", "missing"),
    ):
        rc = _run_chat(
            cfg, user_name=user_name, session_id=session_id, storage=storage
        )
        assert rc == 2, (user_name, session_id)
        out = capsys.readouterr().out
        assert "не найдена" in out.lower() or "не открыта" in out.lower()
    assert len(storage.sessions) == before_sessions
    assert storage.user_quotas.get(alice.id) is None or (
        storage.user_quotas[alice.id]["slots_used"] == 0
    )

    rc = _run_chat(cfg, user_name="Новый", resume=True, storage=storage)
    assert rc == 2
    assert "возобновления" in capsys.readouterr().out


def _prepare_open_session_with_episode(storage, cfg, user_name, session_id):
    user = UserDirectory(storage).ensure(user_name)
    clock = SystemTimeProvider()
    manager = ResourceManager(storage, cfg, clock)
    budget = manager.acquire(user.id, Channel.CLI, slots=1)
    registry = SessionRegistry(storage, cfg, clock)
    now = clock.now()
    meta = registry.register(
        SessionMeta(
            user_id=user.id,
            session_id=session_id,
            channel=Channel.CLI,
            timestamp=now,
            last_activity_at=now,
            budget=budget,
        )
    )
    graph = KnowledgeGraph(storage, owner_id=user.id, session_meta=meta)
    dialogue = Dialogue(
        graph,
        cfg,
        owner_id=user.id,
        session_id=meta.session_id,
        session_meta=meta,
        registry=registry,
        learning=False,
    )
    dialogue.turn("привет")
    dialogue.episode_journal.close()
    dialogue.episode_journal.persist(graph)
    return user, meta


def test_run_chat_resume_restores_history_without_second_slot(
    monkeypatch, capsys
):
    storage = MemoryStorage()
    cfg = _cfg()
    user, meta = _prepare_open_session_with_episode(
        storage, cfg, "Алиса", "resume-cli-1"
    )
    observed_slots: list[int] = []
    answers = iter(
        ["/history", "/status", "Что такое трава?", "/status", "/exit"]
    )

    def fake_input(prompt=""):
        observed_slots.append(
            storage.user_quotas[user.id]["slots_used"]
        )
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)
    rc = _run_chat(
        cfg, user_name="Алиса", resume=True, storage=storage
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "(возобновлена)" in out
    assert meta.session_id in out
    assert "Вы: привет" in out
    assert "Гриша:" in out
    assert "сессия возобновлена" in out
    assert "ходов в сессии: 2" in out
    assert observed_slots == [1, 1, 1, 1, 1]
    assert storage.user_quotas[user.id]["slots_used"] == 0
    assert storage.sessions[meta.session_id]["status"] == "closed"

    episode = load_episode(
        KnowledgeGraph(storage, owner_id=user.id), meta.session_id
    )
    assert episode is not None
    assert len(episode.turns) == 2
    reflections = [
        node
        for node in storage.nodes.values()
        if node.metadata.get("kind") == "reflection"
        and node.metadata.get("episode_id") == episode.episode_id
    ]
    assert len(reflections) == 1


def test_run_chat_session_specific_has_priority_over_resume(
    monkeypatch, capsys
):
    storage = MemoryStorage()
    cfg = _cfg()
    user = UserDirectory(storage).ensure("Алиса")
    clock = SystemTimeProvider()
    manager = ResourceManager(storage, cfg, clock)
    manager.acquire(user.id, Channel.CLI, slots=2)
    registry = SessionRegistry(storage, cfg, clock)
    now = clock.now()
    older = registry.register(
        SessionMeta(
            user_id=user.id,
            session_id="older-session",
            channel=Channel.CLI,
            timestamp=now,
            last_activity_at=now,
        )
    )
    registry.register(
        SessionMeta(
            user_id=user.id,
            session_id="newer-session",
            channel=Channel.CLI,
            timestamp=now,
            last_activity_at=now,
        )
    )
    answers = iter(["/exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    rc = _run_chat(
        cfg,
        user_name="Алиса",
        resume=True,
        session_id=older.session_id,
        storage=storage,
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert older.session_id in out
    assert "(возобновлена)" in out
    assert storage.sessions[older.session_id]["status"] == "closed"
    assert storage.sessions["newer-session"]["status"] == "open"
    assert storage.user_quotas[user.id]["slots_used"] == 1


def test_run_chat_graph_command_uses_live_visualizer_helper(
    monkeypatch, capsys
):
    storage = MemoryStorage()
    cfg = _cfg()
    calls = []

    def fake_open(graph, cfg_arg, *, memory=None, open_browser=True, **kwargs):
        calls.append(memory)
        return None, "http://127.0.0.1:8765/?owner_id=live"

    monkeypatch.setattr(
        "griga.interfaces.graph_view.open_live_visualizer", fake_open
    )
    answers = iter(["/graph", "/exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    rc = _run_chat(cfg, user_name="Алиса", storage=storage)
    out = capsys.readouterr().out
    assert rc == 0
    assert calls
    assert "http://127.0.0.1:8765/?owner_id=live" in out
    assert "Визуализатор:" in out


def test_run_chat_quota_exceeded_returns_2(monkeypatch, capsys):
    storage = MemoryStorage()
    cfg = Config(sessions=SessionConfig(default_slots_limit=1, global_slots_limit=4))
    user = UserDirectory(storage).ensure("Алиса")
    manager = ResourceManager(storage, cfg, SystemTimeProvider())
    manager.acquire(user.id, Channel.CLI, slots=1)

    def fail_input(prompt=""):
        raise AssertionError("input must not be called")

    monkeypatch.setattr("builtins.input", fail_input)
    rc = _run_chat(cfg, user_name="Алиса", storage=storage)
    out = capsys.readouterr().out
    assert rc == 2
    assert "Недоступно" in out
    assert storage.sessions == {}
