"""Явный свип просроченных узлов answer_trace (блок 0.6/0.7 retention).

По умолчанию --dry-run: только считает кандидатов, ничего не меняет.
Удаление выполняет только --apply. Автосвипа нет: скрипт запускается
вручную/командой. На рабочей БД в блоке 0.9 не запускать.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from griga.config import load_config  # noqa: E402
from griga.graph.graph import KnowledgeGraph  # noqa: E402
from griga.session.time_provider import SystemTimeProvider  # noqa: E402
from griga.tracing.service import (  # noqa: E402
    _is_answer_trace_node,
    purge_expired_answer_traces,
)


def _normalize_now(raw: str | None) -> datetime:
    if raw is None:
        return SystemTimeProvider().now()
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


def _parse_uuid(raw: str | None) -> uuid.UUID | None:
    if raw is None:
        return None
    return uuid.UUID(raw)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Свип просроченных answer_trace (dry-run по умолчанию)"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="выполнить удаление (без флага — только dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="только посчитать кандидатов (по умолчанию)",
    )
    parser.add_argument("--now", default=None, help="ISO8601 момент (для воспроизводимости)")
    parser.add_argument(
        "--retention-days",
        type=int,
        default=None,
        help="срок хранения в днях (по умолчанию из [tracing])",
    )
    parser.add_argument("--owner-id", default=None, help="UUID владельца (опционально)")
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    parser.add_argument("--dsn", default=None, help="DSN PostgreSQL")
    parser.add_argument(
        "--storage",
        choices=("postgres", "memory"),
        default="postgres",
        help="хранилище (memory — только для внутренних проверок)",
    )
    return parser


def _candidates(
    graph: KnowledgeGraph,
    *,
    now: datetime,
    retention_days: int,
    owner_id: uuid.UUID | None,
) -> int:
    from datetime import timedelta

    cutoff = now.astimezone(timezone.utc) - timedelta(days=int(retention_days))
    count = 0
    for node in list(graph.nodes.values()):
        if not _is_answer_trace_node(node):
            continue
        if owner_id is not None and node.owner_id != owner_id:
            continue
        raw = (node.metadata or {}).get("created_at")
        if not isinstance(raw, str) or not raw.strip():
            count += 1
            continue
        try:
            created = datetime.fromisoformat(raw)
        except ValueError:
            count += 1
            continue
        if created.tzinfo is None or created.utcoffset() is None:
            created = created.replace(tzinfo=timezone.utc)
        else:
            created = created.astimezone(timezone.utc)
        if created < cutoff:
            count += 1
    return count


def run(args: argparse.Namespace, *, storage=None, graph: KnowledgeGraph | None = None) -> int:
    cfg = load_config()
    retention_days = (
        int(args.retention_days)
        if args.retention_days is not None
        else int(cfg.tracing.retention_days)
    )
    if retention_days < 1:
        print("retention-days должен быть >= 1", file=sys.stderr)
        return 2
    now = _normalize_now(args.now)
    owner_id = _parse_uuid(args.owner_id)
    apply = bool(args.apply) and not bool(args.dry_run)

    if graph is None:
        if storage is None:
            if args.storage == "memory":
                from griga.storage.memory import MemoryStorage

                storage = MemoryStorage()
            else:
                from griga.storage.postgres import PostgresStorage

                storage = PostgresStorage(args.dsn)
        graph = KnowledgeGraph(storage, owner_id=None, system_context=True)

    if apply:
        removed = purge_expired_answer_traces(
            graph,
            now=now,
            retention_days=retention_days,
            owner_id=owner_id,
        )
        payload = {
            "mode": "apply",
            "removed": removed,
            "retention_days": retention_days,
            "now": now.isoformat(),
            "owner_id": str(owner_id) if owner_id else None,
        }
    else:
        count = _candidates(
            graph,
            now=now,
            retention_days=retention_days,
            owner_id=owner_id,
        )
        payload = {
            "mode": "dry-run",
            "candidates": count,
            "retention_days": retention_days,
            "now": now.isoformat(),
            "owner_id": str(owner_id) if owner_id else None,
        }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif apply:
        print(f"Удалено просроченных answer_trace: {payload['removed']}")
    else:
        print(f"DRY-RUN: просроченных answer_trace к удалению: {payload['candidates']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
