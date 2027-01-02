"""CLI v0.3: статус проекта и интерактивный диалог."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from griga import __version__
from griga.config import load_config
from griga.session.models import Channel, SessionBudget, SessionMeta
from griga.session.time_provider import TimeProvider


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="griga",
        description=(
            f"Griga AGI v{__version__} — граф знаний, "
            "символическое ядро и realizer."
        ),
    )
    parser.add_argument("--version", action="store_true", help="показать версию")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="путь к config.toml (по умолчанию — в корне проекта)",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="одна реплика для chat, без интерактивного цикла",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="адрес визуализатора (по умолчанию 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="порт визуализатора (по умолчанию 8765, 0 — свободный)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="не открывать браузер автоматически",
    )
    parser.add_argument(
        "--admin",
        action="store_true",
        help="открыть визуализатор с админ-панелью (?admin=true)",
    )
    parser.add_argument(
        "--scope",
        choices=("global", "all"),
        default="global",
        help="стартовый мир визуализатора: global — общий мир, all — весь граф",
    )
    parser.add_argument(
        "--node",
        default=None,
        help="узел для стартовой активации в визуализаторе",
    )
    parser.add_argument(
        "--user",
        default=None,
        help=(
            "имя пользователя для личного подграфа "
            "(по умолчанию GRIGA_USER_NAME или «пользователь»)"
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="сколько событий истории показать (по умолчанию 20)",
    )
    parser.add_argument(
        "--language",
        default=None,
        metavar="ru|en|zh",
        help=(
            "язык профиля для chat/agent: ru, en или zh "
            "(обновляет профиль пользователя)"
        ),
    )
    parser.add_argument(
        "--file",
        default=None,
        help="текстовый файл для команды ingest (UTF-8)",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="id сессии для команды reflect или chat --session (возобновить)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="chat: возобновить последнюю открытую CLI-сессию пользователя",
    )
    parser.add_argument(
        "--reason",
        default=None,
        help="причина ручного promote/unpromote (для аудита)",
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=[
            "chat",
            "ingest",
            "status",
            "visualize",
            "users",
            "history",
            "safety",
            "language",
            "reflect",
            "promote",
            "unpromote",
        ],
        default="status",
        help=(
            "chat — диалог, ingest — прочитать текст в граф, "
            "visualize — граф в браузере, users — пользователи, "
            "history — аудит изменений, safety — политика безопасности, "
            "language — сменить язык профиля (ru|en|zh), "
            "reflect — пост-сессионная рефлексия по сессии, "
            "promote/unpromote — поднять/вернуть ребро из карантина, "
            "status — состояние"
        ),
    )
    parser.add_argument(
        "value",
        nargs="?",
        default=None,
        help=(
            "код языка для language (ru|en|zh) или edge_id для "
            "promote/unpromote"
        ),
    )
    return parser


def _resolve_user(storage, name: str | None):
    from griga.memory import DEFAULT_USER_NAME, UserDirectory

    chosen = name or os.environ.get("GRIGA_USER_NAME") or DEFAULT_USER_NAME
    return UserDirectory(storage).ensure(chosen)


CHAT_HELP_LINES = (
    ("/help, /?", "эта справка"),
    ("/status", "состояние сессии, бюджета, логов и активных узлов"),
    ("/why", "объяснить последний ответ"),
    ("/history [N]", "последние N реплик (по умолчанию 10)"),
    ("/sessions", "сессии пользователя (open/closed)"),
    ("/graph", "открыть D3-визуализатор активного среза"),
    ("/reflect [подкоманда]", "рефлексия 0.7: сводка, сон, фон, агрегат, общая"),
    ("/exit, /quit", "выйти и закрыть сессию"),
)


def select_resume_session(
    registry,
    owner_id,
    *,
    channel: Channel = Channel.CLI,
    session_id: str | None = None,
) -> SessionMeta | None:
    """Открытая сессия владельца (и канала cli): конкретная или последняя."""
    sessions = registry.list(
        owner_id=owner_id, status="open", limit=200, refresh=True
    )
    candidates = [meta for meta in sessions if meta.channel == channel]
    if session_id is not None:
        for meta in candidates:
            if meta.session_id == session_id:
                return meta
        return None
    if not candidates:
        return None
    candidates.sort(
        key=lambda meta: meta.last_activity_at or meta.timestamp,
        reverse=True,
    )
    return candidates[0]


def format_dialogue_history(
    history: list[tuple[str, str]], limit: int = 10
) -> list[str]:
    """Последние ``limit`` пар реплик в формате «Вы: … / Гриша: …»."""
    pairs = list(history)
    if limit > 0:
        pairs = pairs[-limit:]
    if not pairs:
        return ["История диалога пуста."]
    lines: list[str] = []
    for user_text, assistant_text in pairs:
        lines.append(f"Вы: {user_text}")
        lines.append(f"Гриша: {assistant_text}")
    return lines


def format_state_line(
    *,
    session_id: str,
    turn_index: int,
    budget: SessionBudget | None = None,
    active_names=(),
    max_names: int = 3,
) -> str:
    """Компактная строка состояния после хода."""
    parts = [f"ход {turn_index}", f"сессия {str(session_id)[:8]}"]
    if budget is not None:
        parts.append(f"слоты {budget.slots_used}/{budget.slots_limit}")
    names = [
        str(name) for name in list(active_names)[:max_names] if str(name)
    ]
    active = ", ".join(names) if names else "—"
    parts.append(f"активные: {active}")
    return "[" + " · ".join(parts) + "]"


def _active_names_with_activation(dialogue) -> list[str]:
    history = getattr(dialogue, "session_history", None) or []
    graph = getattr(dialogue, "graph", None)
    nodes = getattr(graph, "nodes", {}) if graph is not None else {}
    config = getattr(dialogue, "config", None)
    top_k = getattr(getattr(config, "memory", None), "top_k", 5)
    parts: list[str] = []
    if history:
        snapshot = history[-1]
        activation = getattr(snapshot, "activation", {}) or {}
        names = list(getattr(snapshot, "active_node_names", ()) or ())
        for index, node_id in enumerate(
            list(getattr(snapshot, "active_node_ids", ()) or ())[:top_k]
        ):
            node = nodes.get(node_id)
            if node is not None:
                name = node.name
            elif index < len(names):
                name = names[index]
            else:
                name = str(node_id)
            level = float(activation.get(node_id, 0.0) or 0.0)
            parts.append(f"{name} ({level:.2f})")
        return parts
    activation_state = getattr(dialogue, "activation_state", None) or {}
    ranked = sorted(
        activation_state.items(), key=lambda item: item[1], reverse=True
    )
    for node_id, level in ranked[:top_k]:
        node = nodes.get(node_id)
        name = node.name if node is not None else str(node_id)
        parts.append(f"{name} ({float(level):.2f})")
    return parts


def format_chat_status(
    *,
    dialogue,
    user,
    budget: SessionBudget | None,
    clock: TimeProvider,
    background_loop=None,
    trace_paths: tuple[str, ...] = (),
) -> str:
    """Расширенная карточка состояния сессии для ``/status``."""
    from griga.session.relative_time import (
        describe_relative,
        format_moment,
    )

    now = clock.now()
    meta = getattr(dialogue, "session_meta", None)
    language = getattr(user, "language", None) or getattr(
        dialogue, "language", "ru"
    )
    channel = (
        meta.channel.value
        if meta is not None and hasattr(meta.channel, "value")
        else str(getattr(meta, "channel", "—"))
    )
    lines = [
        f"пользователь: {getattr(user, 'name', '—')}",
        f"язык: {language}",
        f"session_id: {getattr(dialogue, 'session_id', '—')}",
        f"канал: {channel}",
        "статус: open",
    ]
    if meta is not None:
        started = meta.timestamp
        try:
            started_text = (
                f"{format_moment(started, now)} "
                f"({describe_relative(started, now)})"
            )
        except ValueError:
            started_text = started.isoformat()
        lines.append(f"старт: {started_text}")
    else:
        lines.append("старт: —")
    lines.append(f"ходов в сессии: {getattr(dialogue, 'turn_index', 0)}")
    if budget is None:
        lines.append("бюджет: —")
    else:
        lines.append(
            "бюджет: "
            f"слоты лимит {budget.slots_limit}, "
            f"использовано {budget.slots_used}, "
            f"свободно {budget.slots_free}; "
            f"диск MB лимит {budget.disk_limit_mb}, "
            f"использовано {budget.disk_used_mb}, "
            f"свободно {budget.disk_free_mb}"
        )
    history = getattr(dialogue, "session_history", None) or []
    last_intent = None
    if history:
        last_intent = getattr(history[-1], "intent", None)
    episode = getattr(dialogue, "episode", None)
    if last_intent is None and episode is not None and episode.turns:
        last_intent = episode.turns[-1].intent or None
    lines.append(f"последнее намерение: {last_intent or '—'}")
    active = _active_names_with_activation(dialogue)
    lines.append(f"активные: {', '.join(active) if active else '—'}")
    paths = list(trace_paths)
    if not paths:
        logger = getattr(dialogue, "logger", None)
        if logger is not None:
            filepath = getattr(logger, "filepath", None)
            if filepath is not None:
                paths.append(str(filepath))
            jsonl_path = getattr(logger, "jsonl_path", None)
            if jsonl_path is not None:
                paths.append(str(jsonl_path))
    lines.append(f"логи: {', '.join(paths) if paths else '—'}")
    running = bool(getattr(background_loop, "is_running", False))
    lines.append("фон: выкл (Phase 1/3)" if not running else "фон: вкл")
    if getattr(dialogue, "resumed", False):
        lines.append("сессия возобновлена")
    return "\n".join(lines)


class _LabelledSession:
    """Обёртка SessionMeta со статусом для ``/sessions`` (без правки 0.3)."""

    def __init__(self, meta: SessionMeta, status: str) -> None:
        self._meta = meta
        self.status = status

    def __getattr__(self, name):
        return getattr(self._meta, name)


def format_sessions(
    sessions: list[SessionMeta], clock: TimeProvider, *, limit: int = 10
) -> list[str]:
    """Список сессий: короткий id, канал, статус, относительная активность."""
    from griga.session.relative_time import describe_relative

    now = clock.now()
    items = list(sessions)
    if limit > 0:
        items = items[:limit]
    lines: list[str] = []
    for meta in items:
        short = str(getattr(meta, "session_id", ""))[:8]
        channel = getattr(meta, "channel", "")
        channel_value = getattr(channel, "value", str(channel))
        status = getattr(meta, "status", None) or "open"
        moment = getattr(meta, "last_activity_at", None) or getattr(
            meta, "timestamp", None
        )
        try:
            relative = (
                describe_relative(moment, now)
                if moment is not None
                else "—"
            )
        except ValueError:
            relative = "—"
        lines.append(
            f"{short}  {channel_value}  {status}  активность: {relative}"
        )
    if not lines:
        return ["Сессий нет."]
    return lines


def _print_chat_help() -> None:
    width = max(len(name) for name, _ in CHAT_HELP_LINES)
    print("Команды:")
    for name, description in CHAT_HELP_LINES:
        print(f"  {name:<{width}}  {description}")


def _run_chat(
    cfg,
    once_text: str | None = None,
    user_name: str | None = None,
    language: str | None = None,
    *,
    resume: bool = False,
    session_id: str | None = None,
    storage=None,
) -> int:
    from griga.body import BodyStub
    from griga.dialogue import Dialogue
    from griga.env import load_dotenv
    from griga.environment import ManualEnvironment, NoopBackgroundLoop
    from griga.graph.graph import KnowledgeGraph
    from griga.interfaces.commands import parse_command
    from griga.interfaces.graph_view import open_live_visualizer
    from griga.interfaces.reflect_cli import handle_reflect_command
    from griga.learning.episode import load_episode
    from griga.logger import SessionLogger
    from griga.memory import UserDirectory
    from griga.session import (
        Channel as SessionChannel,
        QuotaExceededError,
        ResourceManager,
        SessionMeta,
        SessionRegistry,
        SystemTimeProvider,
    )
    from griga.storage.postgres import PostgresStorage
    import uuid as uuid_module

    load_dotenv()
    owns_storage = storage is None
    if owns_storage:
        try:
            storage = PostgresStorage()
            storage.init_schema()
        except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
            print(f"Не удалось подключиться к PostgreSQL: {exc}")
            print(
                "Проверь .env и запусти "
                ".\\.venv\\Scripts\\python.exe -m scripts.init_db"
            )
            return 1

    try:
        user = _resolve_user(storage, user_name)
        if language is not None:
            try:
                user = UserDirectory(storage).set_language(user, language)
            except ValueError as exc:
                print(f"Не удалось сменить язык: {exc}")
                return 2
        clock = SystemTimeProvider()
        registry = SessionRegistry(storage, cfg, clock)
        resources = ResourceManager(storage, cfg, clock)
        environment = ManualEnvironment(clock)
        background_loop = NoopBackgroundLoop(environment)
        body = BodyStub(resources, environment)

        requested_resume = bool(resume) or session_id is not None
        resumed = False
        held_slot = False
        budget = None
        meta = None
        if requested_resume:
            target = select_resume_session(
                registry,
                user.id,
                channel=SessionChannel.CLI,
                session_id=session_id,
            )
            if target is None:
                if session_id is not None:
                    print(
                        f"Сессия не найдена или не открыта: {session_id}"
                    )
                else:
                    print("Нет открытой CLI-сессии для возобновления.")
                return 2
            meta = target
            budget = meta.budget
            held_slot = True
            resumed = True
        else:
            try:
                budget = body.acquire(
                    user.id, SessionChannel.CLI, slots=1, disk_mb=0.0
                )
            except QuotaExceededError as exc:
                print(f"Недоступно: {exc}")
                return 2
            now = clock.now()
            meta = SessionMeta(
                user_id=user.id,
                session_id=uuid_module.uuid4().hex,
                channel=SessionChannel.CLI,
                timestamp=now,
                language=user.language,
                budget=budget,
                last_activity_at=now,
                idle_threshold_seconds=cfg.sessions.idle_threshold_seconds,
            )
            meta = registry.register(meta)
            held_slot = True

        graph = KnowledgeGraph(
            storage, owner_id=user.id, session_meta=meta
        )
        resume_episode = (
            load_episode(graph, meta.session_id) if resumed else None
        )
        logger = SessionLogger(
            clock=clock,
            session_id=meta.session_id,
            channel=SessionChannel.CLI.value,
            include_text=cfg.logging.include_text,
            max_event_chars=cfg.logging.max_event_chars,
        )
        try:
            dialogue = Dialogue(
                graph,
                cfg,
                owner_id=user.id,
                session_id=meta.session_id,
                session_meta=meta,
                registry=registry,
                trace_logger=logger,
                language=user.language,
                resume_episode=resume_episode,
            )
            if dialogue.logger is not None:
                print(
                    f"Трассировка: {dialogue.logger.filepath}",
                    file=sys.stderr,
                )
                jsonl_path = getattr(dialogue.logger, "jsonl_path", None)
                if jsonl_path is not None:
                    print(f"JSONL: {jsonl_path}", file=sys.stderr)

            last_memory = None
            reflect_state: dict = {}
            live_server = None
            if once_text:
                turn = dialogue.turn(once_text)
                _report_turn(turn)
                # M51: одноразовый запуск — тоже завершённая сессия.
                dialogue.close_session()
                return 0

            print(f"Пользователь: {user.name}")
            print(
                f"Сессия: {dialogue.session_id}"
                + (" (возобновлена)" if resumed else "")
            )
            print(f"Язык: {user.language}")
            if budget is not None:
                print(f"Слоты: {budget.slots_used}/{budget.slots_limit}")
            print(
                "Гриша v0.3. Пиши факты или вопросы. "
                "/help — команды, «выход» или /exit — выход; "
                "рефлексия: python -m griga reflect "
                f"--session {dialogue.session_id}."
            )
            while True:
                try:
                    raw = input("Вы: ")
                except (EOFError, KeyboardInterrupt):
                    print()
                    break

                text = raw.strip()
                if not text:
                    continue
                if text.lower() in {
                    "выход",
                    "exit",
                    "quit",
                    "пока",
                    "спать",
                }:
                    print("Гриша: До встречи.")
                    break

                command = parse_command(text)
                if command is not None:
                    name = command.name
                    if name in {"/exit", "/quit"}:
                        print("Гриша: До встречи.")
                        break
                    if name in {"/help", "/?"}:
                        _print_chat_help()
                        continue
                    if name == "/status":
                        print(
                            format_chat_status(
                                dialogue=dialogue,
                                user=user,
                                budget=budget,
                                clock=clock,
                                background_loop=background_loop,
                                trace_paths=(
                                    str(logger.filepath),
                                    str(logger.jsonl_path),
                                ),
                            )
                        )
                        continue
                    if name == "/why":
                        print(dialogue.explain_last_answer())
                        continue
                    if name == "/history":
                        argument = command.argument.strip()
                        if argument:
                            try:
                                limit = int(argument)
                            except ValueError:
                                print("Нужно число: /history 10")
                                continue
                            if limit < 1:
                                print("Нужно число: /history 10")
                                continue
                        else:
                            limit = 10
                        print(
                            "\n".join(
                                format_dialogue_history(
                                    dialogue.history, limit
                                )
                            )
                        )
                        continue
                    if name == "/sessions":
                        all_sessions = registry.list(
                            owner_id=user.id, limit=20
                        )
                        open_sessions = registry.list(
                            owner_id=user.id, status="open", limit=200
                        )
                        open_ids = {
                            item.session_id for item in open_sessions
                        }
                        labelled = [
                            _LabelledSession(
                                item,
                                (
                                    "open"
                                    if item.session_id in open_ids
                                    else "closed"
                                ),
                            )
                            for item in all_sessions
                        ]
                        print(
                            "\n".join(
                                format_sessions(labelled, clock, limit=20)
                            )
                        )
                        continue
                    if name == "/graph":
                        try:
                            server, url = open_live_visualizer(
                                graph, cfg, memory=last_memory
                            )
                        except Exception as exc:  # noqa: BLE001
                            server, url = None, None
                            print(
                                f"Не удалось запустить визуализатор: {exc}"
                            )
                            continue
                        if server is not None:
                            live_server = server
                        if url:
                            print(
                                f"Визуализатор: {url} "
                                "(обновляется сам, чат можно продолжать)"
                            )
                        else:
                            print("Не удалось запустить визуализатор.")
                        continue
                    if name == "/reflect":
                        print(
                            handle_reflect_command(
                                dialogue,
                                cfg,
                                command.argument,
                                state=reflect_state,
                            )
                        )
                        continue
                    print(f"Неизвестная команда: {name}. /help — список.")
                    continue

                turn = dialogue.turn(text)
                _report_turn(turn)
                last_memory = turn.memory
                if live_server is not None:
                    try:
                        live_server.set_memory(turn.memory)
                    except Exception:  # noqa: BLE001
                        pass
                print(
                    format_state_line(
                        session_id=dialogue.session_id,
                        turn_index=dialogue.turn_index,
                        budget=budget,
                        active_names=[
                            item.name for item in turn.memory.items
                        ],
                    )
                )

            # M51 (ADR-051): закрытие сессии сохраняет эпизод и запускает
            # пост-сессионную рефлексию (идемпотентно, если «пока» уже закрыло).
            if dialogue.episode.turns or resumed:
                dialogue.close_session()
        finally:
            if live_server is not None:
                try:
                    live_server.shutdown()
                except Exception:  # noqa: BLE001
                    pass
            try:
                registry.close(meta.session_id)
            except Exception:  # noqa: BLE001 - выход не должен падать
                pass
            if held_slot:
                try:
                    body.release(user.id, slots=1, disk_mb=0.0)
                except Exception:  # noqa: BLE001 - выход не должен падать
                    pass
    finally:
        if owns_storage:
            try:
                storage.close()
            except Exception:  # noqa: BLE001
                pass

    return 0


def _report_turn(turn) -> None:
    print(f"Гриша: {turn.response}")
    if turn.conflicts:
        print(
            "  (заметка: факт противоречит уже известному — "
            "сохранён с низкой уверенностью)"
        )


def _run_ingest(cfg, file_path: str | None, storage=None) -> int:
    """Читает текст и пишет извлечённые факты в общий граф (M31)."""
    from griga.graph.graph import KnowledgeGraph
    from griga.perception.deep_parser import DeepParser
    from griga.perception.materialize import apply_parse

    if not file_path:
        print("Укажи файл: python -m griga ingest --file <путь>")
        return 2

    path = Path(file_path)
    if not path.is_file():
        print(f"Файл не найден: {path}")
        return 1
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Не удалось прочитать {path}: {exc}")
        return 1

    # Только UDPipe + pymorphy2: внешние сервисы не вызываются.
    parser = DeepParser(cfg)
    result = parser.parse_deep(text, source="ingest")
    facts = result.facts()

    owns_storage = storage is None
    if owns_storage:
        from griga.env import load_dotenv
        from griga.storage.postgres import PostgresStorage

        load_dotenv()
        try:
            storage = PostgresStorage()
            storage.init_schema()
        except Exception as exc:  # noqa: BLE001 - CLI объясняет сбой
            print(f"Не удалось подключиться к PostgreSQL: {exc}")
            print(
                "Проверь .env и запусти "
                ".\\.venv\\Scripts\\python.exe -m scripts.init_db"
            )
            return 1

    graph = KnowledgeGraph(storage, system_context=True)
    before_nodes = len(graph.nodes)
    before_edges = len(graph.edges)
    try:
        applied = apply_parse(result, graph, owner_id=None)
        new_nodes = len(graph.nodes) - before_nodes
        new_edges = len(graph.edges) - before_edges
    finally:
        if owns_storage:
            storage.close()

    print(
        f"Прочитано {len(result.sentences)} предложений. "
        f"Извлечено {len(facts)} фактов. "
        f"Добавлено в граф: {new_edges} новых."
    )
    print(
        f"Новых узлов: {new_nodes}; "
        f"дубликатов: {applied.duplicate_edges}; "
        f"пропущено: {applied.skipped_statements}; "
        f"конфликтов: {applied.conflicting_edges}."
    )
    return 0


def _run_visualize(cfg, args) -> int:
    from griga.env import load_dotenv
    from griga.graph.graph import KnowledgeGraph
    from griga.storage.postgres import PostgresStorage
    from griga.visualization import VisualizerServer

    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with storage:
        user = _resolve_user(storage, args.user)
        graph = KnowledgeGraph(storage, owner_id=user.id)
        print(f"Пользователь: {user.name}")
        server = VisualizerServer(
            graph, cfg, host=args.host, port=args.port
        )
        if args.node:
            if server.activate(args.node) is None:
                print(f"Узел {args.node!r} не найден в графе.")
                return 1
        server.serve_forever(
            open_browser=not args.no_browser,
            admin=args.admin,
            scope=args.scope,
        )

    return 0


def _run_users(cfg) -> int:
    from griga.env import load_dotenv
    from griga.memory import UserDirectory
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with storage:
        users = UserDirectory(storage).list_users()
        if not users:
            print("Пользователей пока нет. Первый появится после `griga chat`.")
            return 0
        for user in users:
            print(f"{user.id}  {user.name}  [{user.language}]")

    return 0


def _run_language(user_name: str | None, code: str | None) -> int:
    """M49: меняет язык профиля пользователя и печатает результат."""
    from griga.env import load_dotenv
    from griga.memory import UserDirectory
    from griga.speech.language import language_name, normalize_language
    from griga.storage.postgres import PostgresStorage

    if not code:
        print("Укажи язык: griga language ru|en|zh --user <имя>")
        return 2
    try:
        normalize_language(code)
    except ValueError as exc:
        print(f"Не удалось сменить язык: {exc}")
        return 2

    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with storage:
        directory = UserDirectory(storage)
        try:
            user = _resolve_user(storage, user_name)
            user = directory.set_language(user, code)
        except ValueError as exc:
            print(f"Не удалось сменить язык: {exc}")
            return 2
        print(
            f"Язык пользователя {user.name}: "
            f"{user.language} ({language_name(user.language)})"
        )
    return 0


def _run_reflect(cfg, session_id: str | None, storage=None) -> int:
    """M51 (ADR-051): ручной запуск рефлексии по сохранённому эпизоду."""
    from griga.env import load_dotenv
    from griga.graph.graph import KnowledgeGraph
    from griga.learning.episode import load_episode, save_episode
    from griga.learning.reflection import Reflection
    from griga.storage.postgres import PostgresStorage

    if not session_id:
        print("Укажи сессию: python -m griga reflect --session <id>")
        return 2

    owns_storage = storage is None
    if owns_storage:
        load_dotenv()
        try:
            storage = PostgresStorage()
            storage.init_schema()
        except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
            print(f"Не удалось подключиться к PostgreSQL: {exc}")
            print(
                "Проверь .env и запусти "
                ".\\.venv\\Scripts\\python.exe -m scripts.init_db"
            )
            return 1

    try:
        graph = KnowledgeGraph(storage)
        episode = load_episode(graph, session_id)
        if episode is None:
            print(f"Эпизод сессии {session_id!r} не найден.")
            return 1
        if episode.ended_at is None:
            episode.close()
        save_episode(graph, episode)
        report = Reflection(graph).run(episode)
    finally:
        if owns_storage:
            storage.close()

    print(
        f"ReflectionReport: episode={report.episode_id} "
        f"event={report.event_id}"
    )
    print(
        "операции: "
        + ", ".join(
            f"{name}={count}" for name, count in report.operations.items()
        )
    )
    print(
        f"изменено рёбер: {len(report.modified)}; "
        f"создано: {len(report.created)}"
    )
    for change in report.modified + report.created:
        print(
            f"  {change.operation}: {change.edge_id} "
            f"w {change.before_weight:.4f} -> {change.after_weight:.4f}, "
            f"status {change.before_status} -> {change.after_status}"
        )
    return 0


def _run_promote(
    cfg,
    command: str,
    edge_id: str | None,
    user_name: str | None = None,
    *,
    reason: str | None = None,
    admin: bool = False,
) -> int:
    """Блок 0.2: ручной promote/unpromote ребра карантина (CLI)."""
    from griga.env import load_dotenv
    from griga.graph.edge_service import EdgeService
    from griga.graph.graph import KnowledgeGraph
    from griga.memory import UserDirectory
    from griga.storage.postgres import PostgresStorage

    if not edge_id:
        print(f"Укажи edge_id: griga {command} <edge_id> --user <имя>")
        return 2
    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        return 1
    with storage:
        directory = UserDirectory(storage)
        chosen = user_name or os.environ.get("GRIGA_USER_NAME")
        user = directory.find(chosen) if chosen else None
        if user is None and chosen:
            print(f"Пользователь не найден: {chosen}")
            return 2
        if user is None:
            users = directory.list_users()
            if len(users) == 1:
                user = users[0]
        if user is None:
            print("Укажи профиль: --user <имя>")
            return 2
        graph = KnowledgeGraph(
            storage,
            owner_id=user.id,
            include_quarantine=True,
            include_self=True,
        )
        service = EdgeService(graph, cfg, session_id=None)
        try:
            if command == "promote":
                edge = service.promote(
                    edge_id,
                    promoter_id=user.id,
                    source="cli:promote",
                    admin=admin,
                )
            else:
                edge = service.unpromote(
                    edge_id,
                    actor_id=user.id,
                    source="cli:unpromote",
                    admin=admin,
                )
        except (ValueError, PermissionError, KeyError) as exc:
            print(f"Отказано: {exc}")
            return 2
        print(
            f"Готово: {edge.id} scope={edge.effective_scope} "
            f"origin={edge.origin}"
        )
        if reason:
            print(f"Причина: {reason}")
    return 0


def _run_history(cfg, limit: int = 20) -> int:
    from griga.env import load_dotenv
    from griga.storage.postgres import PostgresStorage

    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with storage:
        events = storage.load_events(max(1, limit))
        if not events:
            print("История изменений пуста.")
            return 0
        for event in events:
            source = event.get("source") or ""
            print(
                f"{event['created_at']:%Y-%m-%d %H:%M:%S}  "
                f"{event['action']:<14} {event['entity_type']:<5} "
                f"{event['entity_id']}  {source}"
            )

    return 0


def _run_safety(cfg) -> int:
    from griga.shell import ActionClass

    safety = cfg.safety
    print("Safety shell v0.1 (ADR-010)")
    print("  safe:      чтение графа, генерация ответа")
    print("  guarded:   запись факта, обновление веса (аудируется)")
    print("  approval:  удаление, отправка сообщений (нет approver — запрещено)")
    print("  forbidden: код, веб, файлы, самоизменение (ADR-015)")
    print(
        "  пороги: "
        f"nodes<={safety.max_new_nodes_per_turn}, "
        f"edges<={safety.max_new_edges_per_turn}, "
        f"conflicts<={safety.max_conflicts_per_turn}, "
        f"forbidden_attempts<{safety.max_forbidden_attempts}"
    )
    print(f"  классы действий: {', '.join(item.value for item in ActionClass)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        print(f"griga {__version__}")
        return 0

    cfg = load_config(args.config)

    if args.command == "chat":
        return _run_chat(
            cfg,
            args.text,
            args.user,
            language=args.language,
            resume=args.resume,
            session_id=args.session,
        )

    if args.command == "ingest":
        return _run_ingest(cfg, args.file)

    if args.command == "visualize":
        return _run_visualize(cfg, args)

    if args.command == "users":
        return _run_users(cfg)

    if args.command == "history":
        return _run_history(cfg, args.limit)

    if args.command == "safety":
        return _run_safety(cfg)

    if args.command == "language":
        return _run_language(args.user, args.value or args.language)

    if args.command == "reflect":
        return _run_reflect(cfg, args.session)

    if args.command in {"promote", "unpromote"}:
        return _run_promote(
            cfg,
            args.command,
            args.value,
            args.user,
            reason=args.reason,
            admin=args.admin,
        )

    print(f"Griga AGI v{__version__} — каркас проекта.")
    print(f"storage: {cfg.storage.backend} ({cfg.storage.database_url_env})")
    print(
        "activation: "
        f"D={cfg.activation.decay}, T={cfg.activation.threshold}, "
        f"max_depth={cfg.activation.max_depth}, top_k={cfg.memory.top_k}"
    )
    print(
        "learning: "
        f"eta={cfg.learning.eta}, supervised_delta={cfg.learning.supervised_delta}, "
        f"forgetting={cfg.learning.forgetting_factor}"
    )
    print(
        "perception: "
        f"udpipe={'on' if cfg.perception.use_syntax else 'off'}, "
        f"model={cfg.perception.udpipe_model}"
    )
    print(f"generation: max_attempts={cfg.generation.max_attempts}")
    print(
        "safety: "
        f"nodes<={cfg.safety.max_new_nodes_per_turn}, "
        f"edges<={cfg.safety.max_new_edges_per_turn}, "
        f"conflicts<={cfg.safety.max_conflicts_per_turn}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
