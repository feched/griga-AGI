"""Блок 0.3: запрет прямых чтений времени/диска/канала (сканер + runtime)."""

from __future__ import annotations

import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.config import Config, SessionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.session.models import Channel, SessionMeta
from griga.session.registry import SessionRegistry
from griga.session.resources import ResourceManager
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parent.parent
GRIGA = ROOT / "griga"

FORBIDDEN = (
    "time.time(",
    "datetime.now(",
    "datetime.utcnow(",
    "date.today(",
    "os.statvfs(",
    "shutil.disk_usage(",
    "time.monotonic(",
)

# Белый список: реализация провайдера и аудит/логирование/артефакты.
# Каждая запись — разрешённый фрагмент строки в конкретном файле.
ALLOWLIST: dict[str, tuple[str, ...]] = {
    "griga/session/time_provider.py": FORBIDDEN,
    "griga/logger.py": ("datetime.now()",),
    "griga/visualization/snapshot.py": ("datetime.now(timezone.utc)",),
    "griga/storage/memory.py": ("datetime.now()",),
    "griga/learning/reflection.py": ("datetime.now()",),
    "griga/graph/edge_service.py": ("datetime.now(timezone.utc)",),
}


def _iter_sources():
    for path in sorted(GRIGA.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        yield rel, path.read_text(encoding="utf-8")


def test_no_direct_time_or_disk_reads():
    violations: list[str] = []
    for rel, source in _iter_sources():
        allowed = ALLOWLIST.get(rel, ())
        for number, line in enumerate(source.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for pattern in FORBIDDEN:
                if pattern not in line:
                    continue
                if any(snippet in line for snippet in allowed):
                    continue
                violations.append(f"{rel}:{number}: {pattern} -> {stripped}")
    assert not violations, "Прямые чтения времени/диска:\n" + "\n".join(
        violations
    )


def test_channel_only_from_session_contract_and_not_env_or_args():
    violations: list[str] = []
    import_re = re.compile(r"^\s*(from|import)\s+.*\bChannel\b")
    for rel, source in _iter_sources():
        for number, line in enumerate(source.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if import_re.search(line):
                if not (
                    rel.startswith("griga/session/")
                    or rel.startswith("griga/interfaces/")
                ):
                    violations.append(f"{rel}:{number}: Channel import")
            lower = line.casefold()
            if "channel" in lower and (
                "os.environ" in lower
                or "getenv" in lower
                or "add_argument" in lower
            ):
                violations.append(f"{rel}:{number}: channel from env/args")
    assert not violations, "Нарушения правила channel:\n" + "\n".join(
        violations
    )


def test_session_package_has_no_upward_imports():
    forbidden_imports = (
        "griga.dialogue",
        "griga.graph",
        "griga.learning",
        "griga.perception",
        "griga.storage",
        "griga.thinking",
    )
    for path in sorted((GRIGA / "session").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for target in forbidden_imports:
            assert target not in source, f"{path.name} imports {target}"


def test_no_global_session_meta_in_dialogue_graph_spreader_parser():
    for rel in (
        "griga/dialogue.py",
        "griga/graph/graph.py",
        "griga/thinking/spreader.py",
        "griga/perception/parser.py",
        "griga/perception/deep_parser.py",
    ):
        source = (ROOT / rel).read_text(encoding="utf-8")
        assert "ContextVar" not in source
    # SessionMeta — атрибут экземпляра, не модульная переменная.
    for rel in (
        "griga/graph/graph.py",
        "griga/thinking/spreader.py",
        "griga/perception/parser.py",
    ):
        source = (ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"^[A-Z_]*SESSION_META\s*=", source, re.M)


def test_0_4_new_packages_have_no_upward_imports():
    checks = {
        "griga/environment": (
            "griga.dialogue",
            "griga.graph",
            "griga.storage",
            "griga.learning",
            "griga.perception",
            "griga.thinking",
        ),
        "griga/body": (
            "griga.dialogue",
            "griga.graph",
            "griga.storage",
            "griga.learning",
            "griga.perception",
            "griga.thinking",
        ),
    }
    for folder, forbidden in checks.items():
        for path in sorted((ROOT / folder).glob("*.py")):
            source = path.read_text(encoding="utf-8")
            for target in forbidden:
                assert target not in source, f"{path.name} imports {target}"
    relative = (GRIGA / "session" / "relative_time.py").read_text(
        encoding="utf-8"
    )
    for target in (
        "griga.dialogue",
        "griga.graph",
        "griga.storage",
        "griga.learning",
        "griga.perception",
        "griga.thinking",
        "griga.interfaces",
    ):
        assert target not in relative


def test_runtime_no_disk_or_clock_reads_and_fake_time(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("direct disk/time read is forbidden")

    monkeypatch.setattr(os, "statvfs", fail, raising=False)
    monkeypatch.setattr(shutil, "disk_usage", fail)

    storage = MemoryStorage()
    clock = FakeTimeProvider(
        datetime(2026, 3, 3, 10, 0, tzinfo=timezone.utc)
    )
    cfg = Config(sessions=SessionConfig(idle_threshold_seconds=60.0))
    owner_id = storage.save_user(
        __import__("uuid").uuid4(), "runtime_user"
    )
    manager = ResourceManager(storage, cfg, clock)
    budget = manager.acquire(owner_id, Channel.CLI, slots=1)
    released = manager.release(owner_id, slots=1)
    assert released.slots_used == 0

    registry = SessionRegistry(storage, cfg, clock)
    meta = SessionMeta(
        user_id=owner_id,
        session_id="runtime-session",
        channel=Channel.CLI,
        timestamp=clock.now(),
        budget=budget,
        last_activity_at=clock.now(),
        idle_threshold_seconds=cfg.sessions.idle_threshold_seconds,
    )
    registered = registry.register(meta)
    assert registered.timestamp == clock.now()
    graph = KnowledgeGraph(storage, owner_id=owner_id, session_meta=meta)
    dialogue = Dialogue(
        graph,
        cfg,
        owner_id=owner_id,
        session_meta=meta,
        registry=registry,
    )
    clock.advance(5)
    dialogue.turn("я люблю яблоки")
    assert dialogue.session_meta.last_activity_at == clock.now()
    assert dialogue.session_meta.timestamp == clock.now()
    dialogue.close_session()

    # Блок 0.4: BodyStub/ManualEnvironment/NoopBackgroundLoop не читают
    # диск/время напрямую (только переданный clock).
    from griga.body import BodyStub
    from griga.environment import ManualEnvironment, NoopBackgroundLoop

    environment = ManualEnvironment(clock)
    loop = NoopBackgroundLoop(environment)
    body = BodyStub(manager, environment)
    try:
        acquired = body.acquire(owner_id, Channel.CLI, slots=1)
        assert acquired.slots_used >= 1
        body.release(owner_id, slots=1)
        assert loop.tick(now=clock.now()).ticks == 0
        assert environment.now() == clock.now()
    finally:
        # Слоты ResourceManager — один экземпляр; вернуть в ноль.
        current = manager.available(owner_id)
        if current.slots_used:
            manager.release(owner_id, slots=current.slots_used)
