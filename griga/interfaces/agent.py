"""Agent-style CLI для Гриши v0.1.

Интерактивная оболочка в духе агентских CLI: баннер, подсказка, слэш-команды
(`/status`, `/history`, `/graph`, `/export`, `/user`), компактная строка
трассировки после каждого ответа. Только стандартная библиотека.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from griga import __version__
from griga.config import Config, load_config
from griga.interfaces.commands import AgentCommand, parse_command

__all__ = ["AgentCommand", "parse_command"]

DEFAULT_USER_NAME = "пользователь"
INTERFACES_DIR = Path(__file__).resolve().parent.parent.parent / "interfaces"

# Фоновый визуализатор живёт, пока жив процесс CLI.
_ACTIVE_VISUALIZER = None

HELP_LINES = (
    ("/help", "эта справка"),
    ("/status", "узлы, рёбра, ходы, последнее намерение"),
    ("/history [N]", "последние N событий audit-log (по умолчанию 10)"),
    ("/graph", "открыть живой D3-визуализатор (не блокирует чат)"),
    ("/export [путь]", "сохранить снимок графа в JSON"),
    ("/user <имя>", "переключиться на личный подграф пользователя"),
    ("/language [код]", "показать или сменить язык профиля (ru, en, zh)"),
    ("/verbose on|off", "показывать трассировку ответа"),
    ("/clear", "очистить экран"),
    ("/quit", "выйти"),
)


def format_banner(
    user_name: str,
    node_count: int,
    edge_count: int,
    *,
    version: str = __version__,
    language: str | None = None,
) -> str:
    title = f"Гриша v{version}"
    subtitle = "граф знаний · активация · конструкции"
    stats = f"пользователь: {user_name} · узлов: {node_count} · рёбер: {edge_count}"
    if language:
        stats += f" · язык: {language}"
    width = max(len(title), len(subtitle), len(stats)) + 2
    line = "─" * width
    return "\n".join(
        [
            f"╭{line}╮",
            f"│ {title.ljust(width - 1)}│",
            f"│ {subtitle.ljust(width - 1)}│",
            f"│ {stats.ljust(width - 1)}│",
            f"╰{line}╯",
            "Введи факт или вопрос. /help — команды, /quit — выход.",
        ]
    )


def format_status(
    *,
    node_count: int,
    edge_count: int,
    turn_index: int,
    user_name: str,
    last_intent: str | None,
    learning: bool,
    conflicts: int = 0,
    anomalies: int = 0,
    language: str | None = None,
    session_id: str | None = None,
    budget=None,
    background: bool = False,
) -> str:
    lines = [
        f"пользователь:      {user_name}",
        f"узлы / рёбра:      {node_count} / {edge_count}",
        f"ходов в сессии:    {turn_index}",
        f"последнее желание: {last_intent or '—'}",
        f"обучение:          {'вкл' if learning else 'выкл'}",
        f"конфликты / аномалии: {conflicts} / {anomalies}",
    ]
    if language:
        lines.insert(1, f"язык:              {language}")
    if session_id:
        lines.append(f"сессия:            {session_id}")
    if budget is not None:
        lines.append(
            f"слоты:             {budget.slots_used}/{budget.slots_limit} "
            f"(свободно {budget.slots_free})"
        )
    lines.append("фон: выкл (Phase 1/3)" if not background else "фон: вкл")
    return "\n".join(lines)


def format_history(events: Iterable[dict[str, Any]]) -> str:
    rows: list[str] = []
    for event in events:
        created = event.get("created_at")
        stamp = (
            created.strftime("%Y-%m-%d %H:%M:%S")
            if isinstance(created, datetime)
            else str(created or "—")
        )
        source = event.get("source") or ""
        rows.append(
            f"{stamp}  {event.get('action', '?'):<14} "
            f"{event.get('entity_type', '?'):<6} "
            f"{event.get('entity_id', '?')}  {source}"
        )
    return "\n".join(rows) if rows else "История изменений пуста."


def _plural(value: int, one: str, few: str, many: str) -> str:
    number = abs(value)
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many


def format_trace(turn) -> str:
    """Компактная строка «как рассуждал агент»."""
    notes: list[str] = [
        f"намерение: {turn.intent}",
        f"конструкция: {turn.construction_id}",
        f"попыток: {turn.attempts}",
    ]
    stats = getattr(turn, "stats", None) or {}
    if stats:
        added_nodes = int(stats.get("nodes_added", 0))
        added_edges = int(stats.get("edges_added", 0))
        activated = int(stats.get("nodes_activated", 0))
        notes.append(
            f"[граф: +{added_nodes} "
            f"{_plural(added_nodes, 'узел', 'узла', 'узлов')}, "
            f"+{added_edges} "
            f"{_plural(added_edges, 'связь', 'связи', 'связей')} "
            f"· активно: {activated}]"
        )
    if turn.conflicts:
        notes.append(f"конфликтов: {turn.conflicts}")
    if turn.anomalies:
        notes.append(f"аномалий: {len(turn.anomalies)}")
    return " · ".join(notes)


def _resolve_user_name(name: str | None) -> str:
    return name or os.environ.get("GRIGA_USER_NAME") or DEFAULT_USER_NAME


def _export_snapshot(graph, path: str | None) -> Path:
    from griga.visualization import build_snapshot

    target = (
        Path(path).expanduser()
        if path
        else INTERFACES_DIR / "graph_snapshot.json"
    )
    if not target.is_absolute():
        target = (Path.cwd() / target).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(build_snapshot(graph).to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def _visualizer_is_running(url: str) -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(
            url + "api/health", timeout=1.5
        ) as response:
            return response.status == 200
    except OSError:
        return False


def _open_visualizer(graph, cfg: Config) -> None:
    global _ACTIVE_VISUALIZER

    from griga.interfaces.graph_view import open_live_visualizer

    server, url = open_live_visualizer(graph, cfg)
    if url is None:
        print("Не удалось запустить визуализатор: порт занят")
        return
    if server is None:
        print(f"Визуализатор уже запущен: {url}")
        return
    # Фоновый сервер, чтобы чат и граф работали одновременно.
    _ACTIVE_VISUALIZER = server
    print(
        f"Визуализатор: {url} "
        "(обновляется сам, чат можно продолжать)"
    )


def _clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _print_help() -> None:
    width = max(len(name) for name, _ in HELP_LINES)
    print("Команды:")
    for name, description in HELP_LINES:
        print(f"  {name:<{width}}  {description}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="griga-agent",
        description="Интерактивная CLI-оболочка Гриши (agent style).",
    )
    parser.add_argument("--user", default=None, help="имя пользователя")
    parser.add_argument(
        "--language",
        default=None,
        metavar="ru|en|zh",
        help="язык профиля (обновляет профиль пользователя)",
    )
    parser.add_argument(
        "--no-learning",
        action="store_true",
        help="отключить Хебба и забывание в этой сессии",
    )
    parser.add_argument(
        "--llm-stylist",
        nargs="?",
        const="on",
        default=None,
        choices=("on", "off"),
        metavar="on|off",
        help=(
            "оформлять ответ через Ollama и проверять его Верификатором "
            "(по умолчанию — значение из config.toml)"
        ),
    )
    return parser


def _new_dialogue(
    graph,
    cfg,
    user,
    *,
    learning: bool,
    use_llm_stylist: bool | None,
    session_meta=None,
    registry=None,
    trace_logger=None,
):
    """M47.3: каждая сессия agent CLI получает явный ``session_id``.

    Без него ``KnowledgeGraph`` остаётся в legacy-режиме без фильтрации
    session-рёбер, и asserted-идентичность («я саша») протекает в
    следующую сессию или после ``/user``.
    """
    from griga.dialogue import Dialogue

    return Dialogue(
        graph,
        cfg,
        owner_id=user.id,
        session_id=(
            session_meta.session_id
            if session_meta is not None
            else uuid.uuid4().hex
        ),
        session_meta=session_meta,
        registry=registry,
        learning=learning,
        use_llm_stylist=use_llm_stylist,
        trace=True if trace_logger is None else False,
        trace_logger=trace_logger,
        language=user.language,
    )


def _finish_session(dialogue) -> None:
    """M51 (ADR-051): закрывает сессию и печатает итог рефлексии."""
    if dialogue is None or not getattr(dialogue, "episode", None) or not dialogue.episode.turns:
        return
    try:
        report = dialogue.close_session()
    except Exception as exc:  # noqa: BLE001 - выход не должен падать из-за рефлексии
        print(f"Рефлексия сессии не выполнена: {exc}")
        return
    ops = ", ".join(
        f"{name}={count}"
        for name, count in report.operations.items()
        if count
    )
    print(
        f"Сессия {dialogue.session_id} закрыта: {ops or 'без изменений'}; "
        f"изменено {len(report.modified)}, создано {len(report.created)}."
    )
    print(
        "Повторить рефлексию: python -m griga reflect "
        f"--session {dialogue.session_id}"
    )


def main(argv: list[str] | None = None) -> int:
    from griga.body import BodyStub
    from griga.env import load_dotenv
    from griga.environment import ManualEnvironment, NoopBackgroundLoop
    from griga.graph.graph import KnowledgeGraph
    from griga.logger import SessionLogger
    from griga.memory import UserDirectory
    from griga.session import (
        Channel,
        QuotaExceededError,
        ResourceManager,
        SessionMeta,
        SessionRegistry,
        SystemTimeProvider,
    )
    from griga.storage.postgres import PostgresStorage

    args = build_parser().parse_args(argv)
    load_dotenv()

    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти: python -m scripts.init_db")
        return 1

    with storage:
        directory = UserDirectory(storage)
        user = directory.ensure(_resolve_user_name(args.user))
        if args.language:
            try:
                user = directory.set_language(user, args.language)
            except ValueError as exc:
                print(f"Не удалось сменить язык: {exc}")
                return 2
        cfg = load_config()
        clock = SystemTimeProvider()
        registry = SessionRegistry(storage, cfg, clock)
        resources = ResourceManager(storage, cfg, clock)
        environment = ManualEnvironment(clock)
        background_loop = NoopBackgroundLoop(environment)
        body = BodyStub(resources, environment)
        try:
            budget = body.acquire(
                user.id, Channel.AGENT, slots=1, disk_mb=0.0
            )
        except QuotaExceededError as exc:
            print(f"Недоступно: {exc}")
            return 2
        meta = SessionMeta(
            user_id=user.id,
            session_id=uuid.uuid4().hex,
            channel=Channel.AGENT,
            timestamp=clock.now(),
            language=user.language,
            budget=budget,
            last_activity_at=clock.now(),
            idle_threshold_seconds=cfg.sessions.idle_threshold_seconds,
        )
        meta = registry.register(meta)
        graph = KnowledgeGraph(storage, owner_id=user.id, session_meta=meta)
        use_llm = (
            None
            if args.llm_stylist is None
            else args.llm_stylist == "on"
        )
        logger = SessionLogger(
            clock=clock,
            session_id=meta.session_id,
            channel=Channel.AGENT.value,
            include_text=cfg.logging.include_text,
            max_event_chars=cfg.logging.max_event_chars,
        )
        dialogue = _new_dialogue(
            graph,
            cfg,
            user,
            learning=not args.no_learning,
            use_llm_stylist=use_llm,
            session_meta=meta,
            registry=registry,
            trace_logger=logger,
        )

        verbose = True
        conflicts = 0
        anomalies = 0
        last_intent: str | None = None

        print(
            format_banner(
                user.name,
                graph.node_count,
                graph.edge_count,
                language=user.language,
            )
        )
        if dialogue.logger is not None:
            print(f"Трассировка: {dialogue.logger.filepath}")
            jsonl_path = getattr(dialogue.logger, "jsonl_path", None)
            if jsonl_path is not None:
                print(f"JSONL: {jsonl_path}")
        while True:
            try:
                raw = input("\nвы › ")
            except (EOFError, KeyboardInterrupt):
                print("\nДо встречи.")
                _finish_session(dialogue)
                break

            text = raw.strip()
            if not text:
                continue

            command = parse_command(text)
            if command is None:
                turn = dialogue.turn(text)
                conflicts += turn.conflicts
                anomalies += len(turn.anomalies)
                last_intent = turn.intent
                print(f"Гриша › {turn.response}")
                if verbose:
                    print(f"        {format_trace(turn)}")
                continue

            name = command.name
            if name in {"/quit", "/exit"}:
                print("До встречи.")
                _finish_session(dialogue)
                break
            if name in {"/help", "/?"}:
                _print_help()
                continue
            if name == "/status":
                print(
                    format_status(
                        node_count=graph.node_count,
                        edge_count=graph.edge_count,
                        turn_index=dialogue.turn_index,
                        user_name=user.name,
                        last_intent=last_intent,
                        learning=dialogue.learning_enabled,
                        conflicts=conflicts,
                        anomalies=anomalies,
                        language=user.language,
                        session_id=dialogue.session_id,
                        budget=budget,
                        background=background_loop.is_running,
                    )
                )
                continue
            if name == "/history":
                try:
                    limit = int(command.argument or 10)
                except ValueError:
                    print("Нужно число: /history 20")
                    continue
                print(format_history(storage.load_events(max(1, limit))))
                continue
            if name == "/graph":
                _open_visualizer(graph, cfg)
                continue
            if name == "/export":
                target = _export_snapshot(graph, command.argument or None)
                print(f"Снимок графа: {target}")
                continue
            if name == "/user":
                if not command.argument:
                    print("Укажи имя: /user Алиса")
                    continue
                new_user = directory.ensure(command.argument)
                try:
                    new_budget = body.acquire(
                        new_user.id, Channel.AGENT, slots=1, disk_mb=0.0
                    )
                except QuotaExceededError as exc:
                    print(f"Недоступно: {exc}")
                    continue
                _finish_session(dialogue)
                try:
                    registry.close(meta.session_id)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    body.release(user.id, slots=1, disk_mb=0.0)
                except Exception:  # noqa: BLE001
                    pass
                user = new_user
                budget = new_budget
                meta = SessionMeta(
                    user_id=user.id,
                    session_id=uuid.uuid4().hex,
                    channel=Channel.AGENT,
                    timestamp=clock.now(),
                    language=user.language,
                    budget=new_budget,
                    last_activity_at=clock.now(),
                    idle_threshold_seconds=(
                        cfg.sessions.idle_threshold_seconds
                    ),
                )
                meta = registry.register(meta)
                graph = KnowledgeGraph(
                    storage, owner_id=user.id, session_meta=meta
                )
                logger = SessionLogger(
                    clock=clock,
                    session_id=meta.session_id,
                    channel=Channel.AGENT.value,
                    include_text=cfg.logging.include_text,
                    max_event_chars=cfg.logging.max_event_chars,
                )
                dialogue = _new_dialogue(
                    graph,
                    cfg,
                    user,
                    learning=not args.no_learning,
                    use_llm_stylist=use_llm,
                    session_meta=meta,
                    registry=registry,
                    trace_logger=logger,
                )
                conflicts = 0
                anomalies = 0
                last_intent = None
                print(
                    f"Пользователь: {user.name} · "
                    f"узлов: {graph.node_count} · рёбер: {graph.edge_count}"
                )
                if dialogue.logger is not None:
                    print(f"Трассировка: {dialogue.logger.filepath}")
                    jsonl_path = getattr(
                        dialogue.logger, "jsonl_path", None
                    )
                    if jsonl_path is not None:
                        print(f"JSONL: {jsonl_path}")
                continue
            if name == "/language":
                if not command.argument:
                    print(
                        f"Язык пользователя {user.name}: {user.language}"
                    )
                    continue
                try:
                    user = directory.set_language(user, command.argument)
                except ValueError as exc:
                    print(f"Не удалось сменить язык: {exc}")
                    continue
                dialogue.language = user.language
                print(
                    f"Язык пользователя {user.name}: {user.language}"
                )
                continue
            if name == "/verbose":
                value = command.argument.casefold()
                if value in {"on", "вкл", "1"}:
                    verbose = True
                elif value in {"off", "выкл", "0"}:
                    verbose = False
                else:
                    print("Использование: /verbose on|off")
                    continue
                print(f"Трассировка: {'вкл' if verbose else 'выкл'}")
                continue
            if name == "/clear":
                _clear_screen()
                continue

            print(f"Неизвестная команда: {name}. /help — список.")

        try:
            registry.close(meta.session_id)
        except Exception:  # noqa: BLE001
            pass
        try:
            body.release(user.id, slots=1, disk_mb=0.0)
        except Exception:  # noqa: BLE001
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
