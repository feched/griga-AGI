"""Блок 0.8: миграция trust по origin и агрегатов trust_sources.

Режимы:
  --backup      pg_dump (или JSON-fallback) в %TEMP%/griga/backup-0.8/
  --dry-run     только SELECT, план и счётчики (по умолчанию)
  --apply       проставить trust по origin и строки trust_sources
                (требует бэкап: --backup или --backup-file)
  --check       проверка инвариантов (код 0/1)

Меняет только edges.metadata->'trust' (JSONB) и строки trust_sources.
graph_events/nodes/sessions/user_quotas/resource_pool/answer_trace не трогает.
В отчёты не пишет имена/сырые тексты: только счётчики, ключи и хэши.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from griga.config import TrustPolicy, load_config  # noqa: E402
from griga.env import load_dotenv  # noqa: E402
from griga.graph.edge import VALID_ORIGINS  # noqa: E402

DASHA_ID = "d4b6fc2d-940e-4c40-8d75-3eeb7717d608"
ORIGINS = ("system", "user", "legacy", "promoted", "inferred")
USER_PROFILE_NAME = "Пользователь"
BACKUP_TABLES = (
    "users",
    "nodes",
    "edges",
    "graph_events",
    "sessions",
    "user_quotas",
    "resource_pool",
)


def _default_policy() -> TrustPolicy:
    try:
        return load_config().trust
    except Exception:  # noqa: BLE001
        return TrustPolicy()


def _initial_map(policy: TrustPolicy | None = None) -> dict[str, float]:
    policy = policy or _default_policy()
    return {
        "system": round(float(policy.initial_system), 6),
        "user": round(float(policy.initial_user), 6),
        "legacy": round(float(policy.initial_legacy), 6),
        "promoted": round(float(policy.initial_promoted), 6),
        "inferred": round(float(policy.initial_inferred), 6),
    }


def _is_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _parse_metadata(meta: Any) -> dict[str, Any]:
    if isinstance(meta, dict):
        return meta
    if isinstance(meta, str):
        try:
            parsed = json.loads(meta)
        except Exception:  # noqa: BLE001
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _valid_trust(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number < 0.0 or number > 1.0:
        return None
    return round(number, 6)


def trust_origin_row(edge: dict[str, Any]) -> str:
    """origin ребра для trust (metadata.inferred -> inferred; колонка -> legacy)."""
    metadata = _parse_metadata(edge.get("metadata"))
    if metadata.get("inferred") is True:
        return "inferred"
    origin = edge.get("origin")
    if origin in VALID_ORIGINS:
        return str(origin)
    return "legacy"


def _plan_edges_0_8(
    edges: list[dict[str, Any]],
    policy: TrustPolicy | None = None,
) -> dict[str, Any]:
    """Планирует trust для рёбер: начальное значение по trust_origin."""
    initial = _initial_map(policy)
    by_origin = {origin: 0 for origin in ORIGINS}
    missing = 0
    with_existing = 0
    to_set = 0
    updates: list[dict[str, Any]] = []
    for edge in edges:
        origin = trust_origin_row(edge)
        expected = initial[origin]
        metadata = _parse_metadata(edge.get("metadata"))
        current = _valid_trust(metadata.get("trust"))
        by_origin[origin] = by_origin.get(origin, 0) + 1
        if current is None:
            missing += 1
        else:
            with_existing += 1
        if current is None or abs(current - expected) > 1e-9:
            to_set += 1
            updates.append(
                {
                    "id": edge.get("id"),
                    "origin": origin,
                    "before": current,
                    "after": expected,
                }
            )
    return {
        "edges_total": len(edges),
        "edges_by_origin": by_origin,
        "edges_missing_trust": missing,
        "edges_with_existing_trust": with_existing,
        "edges_to_set_trust": to_set,
        "_updates": updates,
    }


def _plan_sources(
    users: list[dict[str, Any]],
    existing_keys: set[str] | None = None,
    policy: TrustPolicy | None = None,
) -> dict[str, Any]:
    """Планирует 5 origin-строк и user:<uuid> для каждого users.id."""
    initial = _initial_map(policy)
    planned: list[dict[str, Any]] = []
    for origin in ORIGINS:
        planned.append(
            {
                "source_key": f"origin:{origin}",
                "trust": initial[origin],
                "kind": "origin",
            }
        )
    user_ids: list[str] = []
    for user in users:
        raw = user.get("id") if isinstance(user, dict) else user
        if not _is_uuid(raw):
            continue
        normalized = str(uuid.UUID(str(raw)))
        if normalized not in user_ids:
            user_ids.append(normalized)
    for user_id in user_ids:
        planned.append(
            {
                "source_key": f"user:{user_id}",
                "trust": initial["user"],
                "kind": "user",
            }
        )
    existing = existing_keys or set()
    to_create = [
        item for item in planned if item["source_key"] not in existing
    ]
    return {
        "users_total": len(user_ids),
        "origin_sources": len(ORIGINS),
        "user_sources": len(user_ids),
        "trust_sources_total": len(planned),
        "trust_sources_to_create": len(to_create),
        "_planned": planned,
        "_to_create": to_create,
        "_existing_keys": sorted(existing),
    }


def _dsn_info(dsn: str) -> dict[str, str]:
    try:
        parsed = urlparse(dsn)
        return {
            "host": parsed.hostname or "",
            "dbname": parsed.path.lstrip("/"),
        }
    except Exception:  # noqa: BLE001
        return {"host": "", "dbname": ""}


def _connect(dsn: str):
    import psycopg2
    from psycopg2.extras import RealDictCursor, register_uuid

    register_uuid()
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    return conn, RealDictCursor


def _table_names(cur) -> list[str]:
    cur.execute(
        """
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """
    )
    return [str(row["table_name"]) for row in cur.fetchall()]


def _table_exists(cur, name: str) -> bool:
    cur.execute(
        """
        SELECT count(*) AS c FROM information_schema.tables
        WHERE table_schema = current_schema() AND table_name = %s
        """,
        (name,),
    )
    return int(cur.fetchone()["c"]) > 0


def _count(cur, sql: str, params: tuple | None = None) -> int:
    cur.execute(sql, params or ())
    return int(cur.fetchone()["c"])


def _profile_counts(cur, user_lookup: str | None = None) -> dict[str, int] | None:
    if user_lookup == "dasha":
        user_id = DASHA_ID
    elif user_lookup == "user":
        cur.execute(
            "SELECT id FROM users WHERE lower(name) = lower(%s) LIMIT 1",
            (USER_PROFILE_NAME,),
        )
        row = cur.fetchone()
        if not row:
            return None
        user_id = str(row["id"])
    else:
        return None
    return {
        "nodes": _count(
            cur, "SELECT count(*) AS c FROM nodes WHERE owner_id = %s", (user_id,)
        ),
        "edges": _count(
            cur, "SELECT count(*) AS c FROM edges WHERE owner_id = %s", (user_id,)
        ),
    }


def _base_totals(cur) -> dict[str, int]:
    totals = {
        "users": _count(cur, "SELECT count(*) AS c FROM users"),
        "nodes": _count(cur, "SELECT count(*) AS c FROM nodes"),
        "edges": _count(cur, "SELECT count(*) AS c FROM edges"),
        "graph_events": _count(cur, "SELECT count(*) AS c FROM graph_events"),
        "sessions": _count(cur, "SELECT count(*) AS c FROM sessions"),
        "user_quotas": _count(cur, "SELECT count(*) AS c FROM user_quotas"),
        "resource_pool": _count(cur, "SELECT count(*) AS c FROM resource_pool"),
        "answer_trace": _count(
            cur,
            "SELECT count(*) AS c FROM nodes "
            "WHERE metadata IS NOT NULL AND metadata->>'kind' = 'answer_trace'",
        ),
    }
    return totals


def compute_plan(conn, cursor_factory) -> dict[str, Any]:
    policy = _default_policy()
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        tables = _table_names(cur)
        totals = _base_totals(cur)
        cur.execute(
            "SELECT id, metadata, origin FROM edges ORDER BY id"
        )
        edges = [dict(row) for row in cur.fetchall()]
        cur.execute("SELECT id FROM users ORDER BY id")
        users = [dict(row) for row in cur.fetchall()]
        existing_keys: set[str] = set()
        existing_rows: list[dict[str, Any]] = []
        if "trust_sources" in tables:
            cur.execute(
                "SELECT source_key, trust, confirmation_count, conflict_count "
                "FROM trust_sources ORDER BY source_key"
            )
            existing_rows = [dict(row) for row in cur.fetchall()]
            existing_keys = {
                str(row["source_key"]) for row in existing_rows
            }
        dasha = _profile_counts(cur, "dasha") or {"nodes": 0, "edges": 0}
        user_profile = _profile_counts(cur, "user")
    edge_plan = _plan_edges_0_8(edges, policy)
    source_plan = _plan_sources(users, existing_keys, policy)
    invalid_meta = 0
    invalid_existing = 0
    for edge in edges:
        metadata = _parse_metadata(edge.get("metadata"))
        if not isinstance(edge.get("metadata"), (dict, str, type(None))):
            invalid_meta += 1
        if "trust" in metadata and _valid_trust(metadata.get("trust")) is None:
            invalid_existing += 1
    warnings: list[dict[str, Any]] = []
    if invalid_meta:
        warnings.append({"code": "edges_invalid_metadata", "count": invalid_meta})
    if invalid_existing:
        warnings.append(
            {"code": "edges_invalid_existing_trust", "count": invalid_existing}
        )
    planned = {
        "edges_total": edge_plan["edges_total"],
        "edges_by_origin": edge_plan["edges_by_origin"],
        "edges_missing_trust": edge_plan["edges_missing_trust"],
        "edges_with_existing_trust": edge_plan["edges_with_existing_trust"],
        "edges_to_set_trust": edge_plan["edges_to_set_trust"],
        "trust_sources_to_create": source_plan["trust_sources_to_create"],
        "origin_sources": source_plan["origin_sources"],
        "user_sources": source_plan["user_sources"],
        "trust_sources_total": source_plan["trust_sources_total"],
        "users_total": source_plan["users_total"],
    }
    user_info = (
        {"nodes": int(user_profile["nodes"]), "edges": int(user_profile["edges"])}
        if user_profile
        else None
    )
    return {
        "schema": "migration_0_8_dryrun_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "db": _dsn_info(os.environ.get("GRIGA_DATABASE_URL", "")),
        "totals": totals,
        "planned": planned,
        "tables": tables,
        "tables_count": len(tables),
        "trust_sources_count": len(existing_rows),
        "dasha": {
            "nodes": int(dasha["nodes"]),
            "edges": int(dasha["edges"]),
        },
        "user_profile": user_info,
        "warnings": warnings,
        "ok": True,
        "_edge_plan": edge_plan,
        "_source_plan": source_plan,
    }


def _public(report: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in report.items()
        if not key.startswith("_")
    }


def _file_info(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "name": path.name,
        "path": str(path),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _backup(conn, dsn: str, cursor_factory) -> Path:
    out_dir = Path(tempfile.gettempdir()) / "griga" / "backup-0.8"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    files: list[dict[str, Any]] = []
    format_name = None
    pg_dump = shutil.which("pg_dump")
    dumped = False
    if pg_dump:
        target = out_dir / f"0.8-{ts}.dump"
        try:
            env = dict(os.environ)
            parsed = urlparse(dsn)
            if parsed.password:
                env["PGPASSWORD"] = parsed.password
            result = subprocess.run(
                [pg_dump, "-Fc", "-f", str(target), dsn],
                capture_output=True,
                text=True,
                timeout=300,
                env=env,
            )
            if (
                result.returncode == 0
                and target.exists()
                and target.stat().st_size > 0
            ):
                format_name = "pg_dump_custom"
                files.append(_file_info(target))
                dumped = True
        except Exception:  # noqa: BLE001
            dumped = False
    if not dumped:
        target = out_dir / f"0.8-{ts}.json"
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            tables = _table_names(cur)
            payload: dict[str, Any] = {}
            export_tables = list(BACKUP_TABLES)
            if "trust_sources" in tables:
                export_tables.append("trust_sources")
            for table in export_tables:
                if table not in tables:
                    payload[table] = []
                    continue
                cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                rows = [dict(row) for row in cur.fetchall()]
                payload[table] = [
                    {
                        key: (
                            str(value)
                            if isinstance(value, (uuid.UUID, datetime))
                            else value
                        )
                        for key, value in row.items()
                    }
                    for row in rows
                ]
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8",
        )
        format_name = "json_tables"
        files.append(_file_info(target))
    plan = compute_plan(conn, cursor_factory)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "format": format_name,
        "db": _dsn_info(dsn),
        "files": files,
        "totals": plan["totals"],
        "dasha": plan["dasha"],
        "user_profile": plan.get("user_profile"),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return manifest_path


def _apply(conn, dsn: str, cursor_factory) -> dict[str, Any]:
    plan = compute_plan(conn, cursor_factory)
    edge_updates = plan["_edge_plan"]["_updates"]
    source_plan = plan["_source_plan"]
    applied = {
        "edges_trust": 0,
        "trust_sources": 0,
        "trust_sources_origin": 0,
        "trust_sources_user": 0,
    }
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        for item in edge_updates:
            cur.execute(
                """
                UPDATE edges
                SET metadata = jsonb_set(
                    COALESCE(metadata, '{}'::jsonb),
                    '{trust}',
                    to_jsonb(%s::double precision),
                    true
                )
                WHERE id = %s
                """,
                (float(item["after"]), item["id"]),
            )
            applied["edges_trust"] += 1
        for item in source_plan["_planned"]:
            cur.execute(
                """
                INSERT INTO trust_sources (
                    source_key, trust, confirmation_count, conflict_count
                )
                VALUES (%s, %s, 0, 0)
                ON CONFLICT (source_key) DO NOTHING
                """,
                (item["source_key"], float(item["trust"])),
            )
            inserted = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            if inserted:
                applied["trust_sources"] += inserted
                if item["kind"] == "origin":
                    applied["trust_sources_origin"] += inserted
                else:
                    applied["trust_sources_user"] += inserted
    after = compute_plan(conn, cursor_factory)
    return {
        "before": plan["totals"],
        "after": after["totals"],
        "applied": applied,
        "plan_before": _public(plan)["planned"],
        "plan_after": _public(after)["planned"],
        "dasha": after["dasha"],
        "user_profile": after.get("user_profile"),
    }


def _check(
    conn,
    cursor_factory,
    *,
    allow_test_db: bool = False,
) -> tuple[bool, list[str], dict[str, Any]]:
    violations: list[str] = []
    info: dict[str, Any] = {}
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        tables = _table_names(cur)
        totals = _base_totals(cur)
        info["nodes_total"] = totals["nodes"]
        info["edges_total"] = totals["edges"]
        info["users_total"] = totals["users"]
        info["graph_events_total"] = totals["graph_events"]
        info["sessions_total"] = totals["sessions"]
        info["user_quotas_count"] = totals["user_quotas"]
        info["resource_pool_count"] = totals["resource_pool"]
        info["answer_trace_total"] = totals["answer_trace"]
        info["tables"] = tables
        info["tables_count"] = len(tables)
        info["dasha"] = _profile_counts(cur, "dasha") or {
            "nodes": 0,
            "edges": 0,
        }
        info["user_profile"] = _profile_counts(cur, "user")
        if not allow_test_db and (
            info["dasha"]["nodes"] != 18 or info["dasha"]["edges"] != 6
        ):
            violations.append(
                "dasha counts changed: "
                f"nodes={info['dasha']['nodes']} edges={info['dasha']['edges']}"
            )
        null_nodes = _count(
            cur,
            "SELECT count(*) AS c FROM nodes WHERE scope IS NULL OR origin IS NULL",
        )
        null_edges = _count(
            cur,
            "SELECT count(*) AS c FROM edges WHERE scope IS NULL OR origin IS NULL",
        )
        info["scope_origin_null_nodes"] = null_nodes
        info["scope_origin_null_edges"] = null_edges
        if null_nodes:
            violations.append("nodes have NULL scope/origin")
        if null_edges:
            violations.append("edges have NULL scope/origin")
        missing_trust = _count(
            cur,
            "SELECT count(*) AS c FROM edges "
            "WHERE metadata IS NULL OR NOT (metadata ? 'trust')",
        )
        info["edges_missing_trust"] = missing_trust
        if missing_trust:
            violations.append(f"edges missing trust: {missing_trust}")
        invalid_type = _count(
            cur,
            "SELECT count(*) AS c FROM edges "
            "WHERE metadata ? 'trust' "
            "AND jsonb_typeof(metadata->'trust') <> 'number'",
        )
        info["edges_invalid_trust_type"] = invalid_type
        if invalid_type:
            violations.append(f"edges trust is not a number: {invalid_type}")
        out_of_range = _count(
            cur,
            "SELECT count(*) AS c FROM edges "
            "WHERE metadata ? 'trust' "
            "AND jsonb_typeof(metadata->'trust') = 'number' "
            "AND ((metadata->>'trust')::double precision < 0.0 "
            "OR (metadata->>'trust')::double precision > 1.0)",
        )
        info["edges_trust_out_of_range"] = out_of_range
        if out_of_range:
            violations.append(f"edges trust out of range: {out_of_range}")
        if "trust_sources" not in tables:
            violations.append("trust_sources table missing")
            info["trust_sources_count"] = 0
            info["origin_sources"] = []
        else:
            cur.execute(
                "SELECT source_key, trust, confirmation_count, conflict_count "
                "FROM trust_sources ORDER BY source_key"
            )
            rows = [dict(row) for row in cur.fetchall()]
            info["trust_sources_count"] = len(rows)
            keys = {str(row["source_key"]) for row in rows}
            origin_keys = sorted(
                key for key in keys if key.startswith("origin:")
            )
            info["origin_sources"] = origin_keys
            missing_origins = [
                f"origin:{origin}"
                for origin in ORIGINS
                if f"origin:{origin}" not in keys
            ]
            if missing_origins and not allow_test_db:
                violations.append(
                    "trust_sources missing origin keys: "
                    f"{len(missing_origins)}"
                )
            cur.execute("SELECT id FROM users ORDER BY id")
            user_ids = [
                str(uuid.UUID(str(row["id"])))
                for row in cur.fetchall()
                if _is_uuid(row["id"])
            ]
            missing_users = [
                user_id
                for user_id in user_ids
                if f"user:{user_id}" not in keys
            ]
            info["missing_user_sources"] = len(missing_users)
            if missing_users and not allow_test_db:
                violations.append(
                    "trust_sources missing user keys: "
                    f"{len(missing_users)}"
                )
            bad_values = 0
            bad_counts = 0
            for row in rows:
                value = _valid_trust(row.get("trust"))
                if value is None:
                    bad_values += 1
                confirmations = row.get("confirmation_count")
                conflicts = row.get("conflict_count")
                if (
                    not isinstance(confirmations, int)
                    or isinstance(confirmations, bool)
                    or confirmations < 0
                    or not isinstance(conflicts, int)
                    or isinstance(conflicts, bool)
                    or conflicts < 0
                ):
                    bad_counts += 1
            info["trust_sources_invalid_values"] = bad_values
            info["trust_sources_invalid_counts"] = bad_counts
            if bad_values:
                violations.append(
                    f"trust_sources invalid trust values: {bad_values}"
                )
            if bad_counts:
                violations.append(
                    f"trust_sources invalid counters: {bad_counts}"
                )
    info["ok"] = not violations
    return not violations, violations, info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Griga 0.8 trust migration")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--allow-test-db",
        action="store_true",
        help="не требовать рабочие профили (Даша 18/6) и origin/user-ключи trust_sources в тестовой БД",
    )
    parser.add_argument("--backup-file", default=None)
    args = parser.parse_args(argv)
    if not any((args.dry_run, args.backup, args.apply, args.check)):
        args.dry_run = True

    load_dotenv()
    dsn = os.environ.get("GRIGA_DATABASE_URL")
    if not dsn:
        print("GRIGA_DATABASE_URL is not set")
        return 1
    try:
        conn, cursor_factory = _connect(dsn)
    except Exception as exc:  # noqa: BLE001
        print(f"DB connection failed: {exc}")
        return 1
    try:
        backup_manifest: str | None = args.backup_file
        if args.backup:
            manifest = _backup(conn, dsn, cursor_factory)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            print(f"BACKUP OK: {manifest}")
            print(json.dumps(data, ensure_ascii=False))
            backup_manifest = str(manifest)
            if not (args.dry_run or args.apply or args.check):
                return 0
        if args.dry_run:
            report = _public(compute_plan(conn, cursor_factory))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            print("DRY-RUN OK")
            if not (args.apply or args.check):
                return 0
        if args.apply:
            if not backup_manifest:
                print(
                    "APPLY refused: backup required "
                    "(--backup or --backup-file)"
                )
                return 2
            manifest_path = Path(backup_manifest)
            if not manifest_path.exists():
                print(f"Backup manifest not found: {manifest_path}")
                return 2
            manifest_data = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
            for item in manifest_data.get("files", []):
                file_path = Path(item.get("path") or "")
                if not file_path.exists():
                    file_path = manifest_path.parent / item["name"]
                if not file_path.exists():
                    print(f"Backup file missing: {item.get('name')}")
                    return 2
                digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
                if digest != item.get("sha256"):
                    print(f"Backup sha256 mismatch: {item.get('name')}")
                    return 2
            from griga.storage.postgres import PostgresStorage

            storage = PostgresStorage(dsn)
            try:
                storage.init_schema()
            finally:
                storage.close()
            conn.close()
            conn, cursor_factory = _connect(dsn)
            result = _apply(conn, dsn, cursor_factory)
            result["backup_manifest"] = backup_manifest
            ok_check, violations, info = _check(
                conn, cursor_factory, allow_test_db=args.allow_test_db
            )
            result["check"] = {
                "ok": ok_check,
                "violations": violations,
                "info": info,
            }
            print(json.dumps(result, ensure_ascii=False, indent=2))
            print("APPLY OK" if ok_check else "APPLY DONE WITH CHECK FAILED")
            if not ok_check:
                return 1
        if args.check:
            ok, violations, info = _check(
                conn, cursor_factory, allow_test_db=args.allow_test_db
            )
            print(
                json.dumps(
                    {"ok": ok, "violations": violations, "info": info},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            if ok:
                print("CHECK OK")
                return 0
            print("CHECK FAILED")
            return 1
        return 0
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    sys.exit(main())
