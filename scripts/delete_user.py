"""DEBT-015: удаление пользователя и его персональных данных.

По умолчанию выполняется dry-run (план без изменений). Применяет
удаление только явный флаг ``--apply``. На рабочей БД в блоке 0.9 не
запускается; для проверок используются MemoryStorage/тестовая БД.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from griga.memory.retention import delete_user_data  # noqa: E402
from griga.memory.users import UserDirectory  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Удаление пользователя и его персональных данных (dry-run по умолчанию)"
    )
    parser.add_argument("--user", required=True, help="имя или uuid пользователя")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="выполнить удаление (без флага — только план dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="только план (значение по умолчанию)",
    )
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    parser.add_argument("--dsn", default=None, help="DSN PostgreSQL (по умолчанию env)")
    return parser


def run(args: argparse.Namespace, *, storage=None) -> int:
    if storage is None:
        from griga.storage.postgres import PostgresStorage

        storage = PostgresStorage(args.dsn)
    dry_run = bool(args.dry_run) or not bool(args.apply)
    directory = UserDirectory(storage)
    target = args.user
    try:
        maybe_uuid = uuid.UUID(str(target))
    except ValueError:
        maybe_uuid = None
    user = None
    if maybe_uuid is not None:
        user = directory.get(maybe_uuid)
    if user is None:
        user = directory.find(str(target))
    if user is None:
        print(f"Пользователь не найден: {target}", file=sys.stderr)
        return 1
    report = delete_user_data(storage, user.id, dry_run=dry_run)
    payload = {
        "user_id": str(report.user_id),
        "user_name": user.name,
        "dry_run": report.dry_run,
        "nodes": report.nodes,
        "edges": report.edges,
        "graph_events": report.graph_events,
        "sessions": report.sessions,
        "quotas": report.quotas,
        "trust_sources": report.trust_sources,
        "pool_slots_released": report.pool_slots_released,
        "remaining_orphans": report.remaining_orphans,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        mode = "DRY-RUN" if report.dry_run else "APPLY"
        print(f"[{mode}] user={report.user_id} ({user.name})")
        print(
            "  nodes={nodes} edges={edges} events={graph_events} "
            "sessions={sessions} quotas={quotas} trust={trust_sources} "
            "pool_slots={pool_slots_released} orphans={remaining_orphans}".format(
                **payload
            )
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
