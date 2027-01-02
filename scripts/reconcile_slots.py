"""DEBT-101: сверка квот и пула с фактическими открытыми сессиями.

По умолчанию --dry-run (только отчёт). Применяет --apply. На рабочей БД
в блоке 0.9 не запускать.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from griga.config import load_config  # noqa: E402
from griga.session.resources import ResourceManager  # noqa: E402
from griga.session.time_provider import SystemTimeProvider  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Сверка квот/пула с открытыми сессиями (dry-run по умолчанию)"
    )
    parser.add_argument("--apply", action="store_true", help="применить исправления")
    parser.add_argument("--dry-run", action="store_true", help="только отчёт (по умолчанию)")
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    parser.add_argument("--dsn", default=None, help="DSN PostgreSQL")
    parser.add_argument(
        "--storage",
        choices=("postgres", "memory"),
        default="postgres",
        help="хранилище (memory — только для внутренних проверок)",
    )
    return parser


def run(args: argparse.Namespace, *, storage=None, manager=None, report=None) -> int:
    if manager is None:
        if storage is None:
            if args.storage == "memory":
                from griga.storage.memory import MemoryStorage

                storage = MemoryStorage()
            else:
                from griga.storage.postgres import PostgresStorage

                storage = PostgresStorage(args.dsn)
        manager = ResourceManager(storage, load_config(), SystemTimeProvider())
    dry_run = bool(args.dry_run) or not bool(args.apply)
    if report is None:
        report = manager.reconcile(dry_run=dry_run)
    payload = {
        "mode": "apply" if not report.dry_run else "dry-run",
        "users_checked": report.users_checked,
        "slots_released": report.slots_released,
        "disk_released_mb": report.disk_released_mb,
        "pool_slots_released": report.pool_slots_released,
        "pool_disk_released_mb": report.pool_disk_released_mb,
        "changes": report.changes,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"[{payload['mode']}] users={report.users_checked} "
            f"slots_released={report.slots_released} "
            f"disk_released_mb={report.disk_released_mb} "
            f"pool_slots_released={report.pool_slots_released} "
            f"pool_disk_released_mb={report.pool_disk_released_mb}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
