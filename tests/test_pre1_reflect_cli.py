"""Pre-Phase 1 (пункт 2): интерактивная команда /reflect в CLI и agent."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone

from griga.config import (
    Config,
    MemoryConfig,
    ReflectionConfig,
    SessionConfig,
)
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.interfaces import agent as agent_module
from griga.interfaces.agent import HELP_LINES as AGENT_HELP_LINES
from griga.interfaces.cli import CHAT_HELP_LINES, _run_chat
from griga.interfaces.reflect_cli import (
    REFLECT_USAGE,
    handle_reflect_command,
)
from griga.reflection.aggregates import (
    AGGREGATE_NODE_NAME,
    GENERAL_NODE_NAME,
)
from griga.reflection.gestalt import gestalt_dedup_key, open_gestalt
from griga.session.models import (
    Channel,
    SessionBudget,
    SessionMeta,
)
from griga.session.registry import SessionRegistry
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.tracing.builder import AnswerTrace
from griga.tracing.service import AnswerTraceWriter

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def _config(**reflection) -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        sessions=SessionConfig(idle_threshold_seconds=60.0),
        reflection=(
            ReflectionConfig(**reflection)
            if reflection
            else ReflectionConfig()
        ),
    )


def _setup_dialogue(
    *,
    storage=None,
    config=None,
    owner_id=None,
    session_id="s-reflect",
    last_activity_at=NOW,
    registry_enabled=True,
):
    cfg = config or _config()
    storage = storage if storage is not None else MemoryStorage()
    owner = owner_id or uuid.uuid4()
    storage.save_user(owner, "tmp_pre1_user")
    clock = FakeTimeProvider(NOW)
    registry = SessionRegistry(storage, cfg, clock)
    meta = SessionMeta(
        user_id=owner,
        session_id=session_id,
        channel=Channel.CLI,
        timestamp=NOW,
        budget=SessionBudget(4, 0, 100.0, 0.0),
        last_activity_at=last_activity_at,
        idle_threshold_seconds=60.0,
    )
    if registry_enabled:
        meta = registry.register(meta)
    graph = KnowledgeGraph(storage, owner_id=owner, session_meta=meta)
    dialogue = Dialogue(
        graph,
        cfg,
        owner_id=owner,
        session_id=session_id,
        session_meta=meta,
        registry=registry if registry_enabled else None,
        learning=False,
    )
    return dialogue, storage, owner, cfg


def _counts(storage) -> tuple[int, int, int]:
    return len(storage.nodes), len(storage.edges), len(storage.events)


def _seed_trace_and_gestalt(dialogue, owner, session_id, config):
    open_gestalt(
        dialogue.graph,
        owner_id=owner,
        dedup_key=gestalt_dedup_key(claim_hashes=("sha256:pre1",)),
        claim_hashes=("sha256:pre1",),
        relation="related_to",
        session_id=session_id,
        turn_id=0,
        now=NOW,
        config=config,
    )
    trace = AnswerTrace(
        owner_id=owner,
        session_id=session_id,
        scope="user",
        turn_id=0,
        intent="ответить_прямо",
        construction_id="answer_is_a",
        claims_total=0,
        has_unsupported=False,
    )
    AnswerTraceWriter(
        dialogue.graph, config, clock=FakeTimeProvider(NOW)
    ).write(trace)


def _dream_replay_nodes(dialogue) -> list:
    return [
        node
        for node in dialogue.graph.nodes.values()
        if node.metadata.get("kind") == "dream_replay"
    ]


def test_reflect_summary_read_only_and_no_personal_text():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-summary"
    )
    text = "я люблю кофе тайна-7812"
    dialogue.turn(text)
    before = _counts(storage)
    state: dict = {}
    out = handle_reflect_command(
        dialogue, cfg, "", state=state, now=NOW
    )
    assert "ходов=1" in out
    assert "claims total=1" in out
    assert "supported=1" in out
    assert "вердикты:" in out and "supported=1" in out
    assert "отношения:" in out and "related_to=1" in out
    assert "подкоманды: sleep, background, aggregate, general." in out
    assert "кофе" not in out
    assert "тайна-7812" not in out
    assert text not in out
    assert str(owner) not in out
    assert "s-reflect-summary" not in out
    assert UUID_RE.search(out) is None
    assert _counts(storage) == before
    assert storage.sessions["s-reflect-summary"]["status"] == "open"
    assert state == {}
    # Повторный вызов тоже ничего не пишет.
    again = handle_reflect_command(
        dialogue, cfg, "", state=state, now=NOW
    )
    assert again == out
    assert _counts(storage) == before


def test_reflect_legacy_without_meta_or_registry_is_noop():
    cfg = _config()
    cases = []
    storage_a = MemoryStorage()
    graph_a = KnowledgeGraph(storage_a, system_context=True)
    cases.append(
        (Dialogue(graph_a, cfg, learning=False), storage_a)
    )
    storage_b = MemoryStorage()
    owner_b = uuid.uuid4()
    graph_b = KnowledgeGraph(storage_b, system_context=True)
    cases.append(
        (
            Dialogue(graph_b, cfg, owner_id=owner_b, learning=False),
            storage_b,
        )
    )
    for dialogue, storage in cases:
        assert dialogue.session_meta.channel is Channel.TEST
        assert dialogue.session_meta.last_activity_at is None
        assert dialogue.registry is None
        before = _counts(storage)
        for argument in (
            "",
            "sleep",
            "background",
            "aggregate",
            "general",
            "help",
        ):
            out = handle_reflect_command(
                dialogue, cfg, argument, state={}, now=NOW
            )
            assert "легаси-сессия" in out
            assert UUID_RE.search(out) is None
        assert _counts(storage) == before


def test_reflect_disabled_in_config_is_noop():
    cfg = _config(enabled=False)
    dialogue, storage, owner, _ = _setup_dialogue(
        config=cfg, session_id="s-reflect-off"
    )
    before = _counts(storage)
    for argument in (
        "",
        "sleep",
        "background",
        "aggregate",
        "general",
        "help",
    ):
        out = handle_reflect_command(
            dialogue, cfg, argument, state={}, now=NOW
        )
        assert "Рефлексия выключена" in out
    assert _counts(storage) == before


def test_reflect_sleep_runs_once_and_reports_counters():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-sleep"
    )
    _seed_trace_and_gestalt(dialogue, owner, "s-reflect-sleep", cfg)
    state: dict = {}
    out = handle_reflect_command(
        dialogue, cfg, "sleep", state=state, now=NOW
    )
    assert "Сон-реплей (reason=explicit):" in out
    assert "трасс=1" in out
    assert "claims=0" in out
    assert "гештальты открыто=" in out and "закрыто=" in out
    assert "рёбра усилено=0 ослаблено=0" in out
    assert "пропущено=0" in out
    assert str(owner) not in out
    assert "s-reflect-sleep" not in out
    assert UUID_RE.search(out) is None
    assert len(dialogue.dream_reports) == 1
    assert len(_dream_replay_nodes(dialogue)) == 1

    after_first = _counts(storage)
    again = handle_reflect_command(
        dialogue, cfg, "sleep", state=state, now=NOW
    )
    assert again == "Сон-реплей уже выполнен в этой сессии."
    assert len(dialogue.dream_reports) == 1
    assert len(_dream_replay_nodes(dialogue)) == 1
    assert _counts(storage) == after_first


def test_reflect_background_checks_idle_without_timer():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-bg"
    )
    _seed_trace_and_gestalt(dialogue, owner, "s-reflect-bg", cfg)
    idle_now = NOW + timedelta(seconds=100)
    out = handle_reflect_command(
        dialogue, cfg, "background", state={}, now=idle_now
    )
    assert "Фон: проверено=1;" in out
    assert "простаивает=1;" in out
    assert "переиграно=1;" in out
    assert "пропущено=нет;" in out
    assert "причины=—." in out
    assert str(owner) not in out
    assert "s-reflect-bg" not in out
    assert UUID_RE.search(out) is None
    dream_nodes = _dream_replay_nodes(dialogue)
    assert len(dream_nodes) == 1
    assert dream_nodes[0].metadata.get("reason") == "idle"

    # Без простоя — skipped, граф/события не меняются.
    dialogue2, storage2, owner2, cfg2 = _setup_dialogue(
        session_id="s-reflect-bg-active"
    )
    before = _counts(storage2)
    out2 = handle_reflect_command(
        dialogue2, cfg2, "background", state={}, now=NOW
    )
    assert "проверено=0;" in out2
    assert "простаивает=0;" in out2
    assert "переиграно=0;" in out2
    assert "пропущено=да;" in out2
    assert "причины=—." in out2
    assert _counts(storage2) == before

    # Явная SessionMeta без реестра и без простоя → no_source, no-op.
    dialogue3, storage3, owner3, cfg3 = _setup_dialogue(
        session_id="s-reflect-bg-noreg", registry_enabled=False
    )
    before3 = _counts(storage3)
    out3 = handle_reflect_command(
        dialogue3, cfg3, "background", state={}, now=NOW
    )
    assert "пропущено=да;" in out3
    assert "причины=no_source." in out3
    assert _counts(storage3) == before3


def test_reflect_aggregate_writes_anonymous_bucket_once():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-agg"
    )
    dialogue.turn("я люблю кофе")
    state: dict = {}
    out = handle_reflect_command(
        dialogue, cfg, "aggregate", state=state, now=NOW
    )
    assert "Агрегат записан: узел " in out
    assert "claims=1;" in out
    assert "сон-реплеев=0;" in out
    assert "кофе" not in out
    assert str(owner) not in out
    assert "s-reflect-agg" not in out
    assert UUID_RE.search(out) is None
    assert state.get("aggregate_recorded") is True
    nodes = [
        node
        for node in storage.nodes.values()
        if node.name == AGGREGATE_NODE_NAME
    ]
    assert len(nodes) == 1
    node = nodes[0]
    assert node.owner_id is None
    assert node.scope == "global"
    assert node.metadata.get("service") is True
    assert node.metadata.get("kind") == "reflection_aggregate"
    assert node.metadata.get("scope") == "global"
    assert str(node.id)[:8] in out
    assert str(node.id) not in out
    serialized = str(node.metadata)
    assert str(owner) not in serialized
    assert UUID_RE.search(serialized) is None
    assert "кофе" not in serialized
    assert "claim_hash" not in serialized
    assert "claim_hashes" not in serialized
    assert "session_id" not in node.metadata
    counters = dict(node.metadata.get("counters") or {})
    assert counters.get("claims_total") == 1

    before = _counts(storage)
    again = handle_reflect_command(
        dialogue, cfg, "aggregate", state=state, now=NOW
    )
    assert again == "Агрегат этой сессии уже записан."
    assert _counts(storage) == before
    assert len(
        [
            item
            for item in storage.nodes.values()
            if item.name == AGGREGATE_NODE_NAME
        ]
    ) == 1
    assert node.metadata.get("counters", {}).get("claims_total") == 1


def test_reflect_general_writes_only_global_service_node():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-gen"
    )
    dialogue.turn("я люблю кофе")
    user_ids = {
        node.id
        for node in storage.nodes.values()
        if node.owner_id == owner
    }
    state: dict = {}
    handle_reflect_command(
        dialogue, cfg, "aggregate", state=state, now=NOW
    )
    out = handle_reflect_command(
        dialogue, cfg, "general", state=state, now=NOW
    )
    assert "Общая рефлексия: бакетов=1;" in out
    assert "claims total=1 supported=1;" in out
    assert "доля supported=" in out
    assert "топ-отношение=related_to;" in out
    assert "узел=не записан" not in out
    assert str(owner) not in out
    assert "кофе" not in out
    assert UUID_RE.search(out) is None
    assert {
        node.id
        for node in storage.nodes.values()
        if node.owner_id == owner
    } == user_ids
    nodes = [
        node
        for node in storage.nodes.values()
        if node.name == GENERAL_NODE_NAME
    ]
    assert len(nodes) == 1
    node = nodes[0]
    assert node.owner_id is None
    assert node.scope == "global"
    assert node.metadata.get("service") is True
    assert node.metadata.get("kind") == "general_reflection"
    assert str(node.id)[:8] in out
    assert str(node.id) not in out
    serialized = str(node.metadata)
    assert UUID_RE.search(serialized) is None
    assert str(owner) not in serialized
    assert "кофе" not in serialized

    cfg_off = _config(general_enabled=False)
    dialogue2, storage2, owner2, cfg2 = _setup_dialogue(
        config=cfg_off, session_id="s-reflect-gen-off"
    )
    dialogue2.turn("я люблю кофе")
    state2: dict = {}
    handle_reflect_command(
        dialogue2, cfg2, "aggregate", state=state2, now=NOW
    )
    out2 = handle_reflect_command(
        dialogue2, cfg2, "general", state=state2, now=NOW
    )
    assert "Общая рефлексия: бакетов=1;" in out2
    assert "узел=не записан." in out2
    assert not any(
        item.name == GENERAL_NODE_NAME
        for item in storage2.nodes.values()
    )


def test_reflect_command_error_is_contained(monkeypatch):
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-err"
    )
    before = _counts(storage)

    def boom(*args, **kwargs):
        raise RuntimeError("секретный текст ошибки")

    monkeypatch.setattr(dialogue, "sleep_replay", boom)
    state: dict = {}
    out = handle_reflect_command(
        dialogue, cfg, "sleep", state=state, now=NOW
    )
    assert out == "Не удалось выполнить /reflect sleep: RuntimeError."
    assert "секретный" not in out
    assert state == {}
    assert _counts(storage) == before

    monkeypatch.setattr(
        "griga.interfaces.reflect_cli.record_reflection_aggregate", boom
    )
    out2 = handle_reflect_command(
        dialogue, cfg, "aggregate", state=state, now=NOW
    )
    assert out2 == "Не удалось выполнить /reflect aggregate: RuntimeError."
    assert "секретный" not in out2
    assert state == {}
    assert not any(
        item.name == AGGREGATE_NODE_NAME
        for item in storage.nodes.values()
    )

    monkeypatch.setattr(
        dialogue,
        "reflection_aggregate_delta",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            KeyError("секретный текст")
        ),
    )
    out3 = handle_reflect_command(
        dialogue, cfg, "", state=state, now=NOW
    )
    assert out3 == "Не удалось выполнить /reflect summary: KeyError."
    assert "секретный" not in out3


def test_reflect_help_and_unknown_arguments():
    dialogue, storage, owner, cfg = _setup_dialogue(
        session_id="s-reflect-help"
    )
    before = _counts(storage)
    for argument in ("help", "unknown-subcommand"):
        out = handle_reflect_command(
            dialogue, cfg, argument, state={}, now=NOW
        )
        assert REFLECT_USAGE in out
        assert "Подкоманды:" in out
    assert _counts(storage) == before


def test_reflect_in_cli_chat_and_agent_help(monkeypatch, capsys):
    assert any(name.startswith("/reflect") for name, _ in CHAT_HELP_LINES)
    assert any(
        name.startswith("/reflect") for name, _ in AGENT_HELP_LINES
    )

    answers = iter(
        [
            "/help",
            "/reflect",
            "/reflect help",
            "/reflect unknown",
            "/reflect sleep",
            "/foo",
            "/exit",
        ]
    )
    monkeypatch.setattr(
        "builtins.input", lambda prompt="": next(answers)
    )
    rc = _run_chat(
        _config(), user_name="Алиса", storage=MemoryStorage()
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "/reflect [подкоманда]" in out
    assert "Рефлексия 0.7 (сессия):" in out
    assert REFLECT_USAGE in out
    assert "Неизвестная команда: /reflect" not in out
    assert "Неизвестная команда: /foo" in out
    assert "До встречи." in out


class _AgentMemoryStorage(MemoryStorage):
    def init_schema(self) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def test_reflect_in_agent_branch_and_user_reset(monkeypatch, capsys):
    storage = _AgentMemoryStorage()
    monkeypatch.setattr(
        "griga.storage.postgres.PostgresStorage",
        lambda *args, **kwargs: storage,
    )
    answers = iter(
        [
            "/help",
            "/reflect",
            "/reflect help",
            "/reflect unknown",
            "/reflect aggregate",
            "/reflect aggregate",
            "/user Боб",
            "/reflect aggregate",
            "/quit",
        ]
    )
    monkeypatch.setattr(
        "builtins.input", lambda prompt="": next(answers)
    )
    rc = agent_module.main([])
    out = capsys.readouterr().out
    assert rc == 0
    assert "/reflect [подкоманда]" in out
    assert "Рефлексия 0.7 (сессия):" in out
    assert REFLECT_USAGE in out
    assert "Неизвестная команда: /reflect" not in out
    assert out.count("Агрегат записан:") == 2
    assert out.count("Агрегат этой сессии уже записан.") == 1
    assert UUID_RE.search(
        "\n".join(
            line
            for line in out.splitlines()
            if "Рефлексия 0.7" in line
            or "Агрегат" in line
            or "Использование: /reflect" in line
            or "Подкоманды:" in line
        )
    ) is None
