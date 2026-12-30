"""CLI v0.3: статус проекта и интерактивный диалог."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from griga import __version__
from griga.config import load_config


def _switch(value: str) -> bool:
    """Разбирает значение флага: `--llm-stylist=on/off`."""
    normalized = value.strip().casefold()
    if normalized in {"on", "1", "true", "yes", "да", "вкл"}:
        return True
    if normalized in {"off", "0", "false", "no", "нет", "выкл"}:
        return False
    raise argparse.ArgumentTypeError("ожидалось on или off")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="griga",
        description=(
            f"Griga AGI v{__version__} — граф знаний, "
            "символическое ядро и LLM-стилист."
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
        "--llm-stylist",
        nargs="?",
        const=True,
        default=None,
        type=_switch,
        metavar="on|off",
        help=(
            "оформлять ответ через Ollama и проверять его Верификатором "
            "(по умолчанию выключено)"
        ),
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
        help="id сессии для команды reflect",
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


def _run_chat(
    cfg,
    once_text: str | None = None,
    user_name: str | None = None,
    use_llm_stylist: bool | None = None,
    language: str | None = None,
) -> int:
    from griga.dialogue import Dialogue
    from griga.env import load_dotenv
    from griga.graph.graph import KnowledgeGraph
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
    import uuid as uuid_module

    load_dotenv()
    try:
        storage = PostgresStorage()
        storage.init_schema()
    except Exception as exc:  # noqa: BLE001 - CLI должен объяснить сбой
        print(f"Не удалось подключиться к PostgreSQL: {exc}")
        print("Проверь .env и запусти .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with storage:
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
        try:
            budget = resources.acquire(
                user.id, Channel.CLI, slots=1, disk_mb=0.0
            )
        except QuotaExceededError as exc:
            print(f"Недоступно: {exc}")
            return 2
        now = clock.now()
        meta = SessionMeta(
            user_id=user.id,
            session_id=uuid_module.uuid4().hex,
            channel=Channel.CLI,
            timestamp=now,
            language=user.language,
            budget=budget,
            last_activity_at=now,
            idle_threshold_seconds=cfg.sessions.idle_threshold_seconds,
        )
        meta = registry.register(meta)
        try:
            graph = KnowledgeGraph(
                storage, owner_id=user.id, session_meta=meta
            )
            dialogue = Dialogue(
                graph,
                cfg,
                owner_id=user.id,
                session_id=meta.session_id,
                session_meta=meta,
                registry=registry,
                use_llm_stylist=use_llm_stylist,
                trace=True,
                language=user.language,
            )
            if dialogue.logger is not None:
                print(
                    f"Трассировка: {dialogue.logger.filepath}",
                    file=sys.stderr,
                )

            if once_text:
                turn = dialogue.turn(once_text)
                _report_turn(turn)
                # M51: одноразовый запуск — тоже завершённая сессия.
                dialogue.close_session()
                return 0

            print(f"Пользователь: {user.name}")
            print(f"Сессия: {dialogue.session_id}")
            print(
                "Гриша v0.3. Пиши факты или вопросы. "
                "Выход: «выход»; рефлексия: python -m griga reflect "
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

                turn = dialogue.turn(text)
                _report_turn(turn)

            # M51 (ADR-051): закрытие сессии сохраняет эпизод и запускает
            # пост-сессионную рефлексию (идемпотентно, если «пока» уже закрыло).
            if dialogue.episode.turns:
                dialogue.close_session()
        finally:
            try:
                registry.close(meta.session_id)
            except Exception:  # noqa: BLE001 - выход не должен падать
                pass
            try:
                resources.release(user.id, slots=1, disk_mb=0.0)
            except Exception:  # noqa: BLE001 - выход не должен падать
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

    # Только UDPipe + pymorphy2: LLM и Ollama здесь не вызываются.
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

    graph = KnowledgeGraph(storage)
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
            open_browser=not args.no_browser, admin=args.admin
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
            use_llm_stylist=args.llm_stylist,
            language=args.language,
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
