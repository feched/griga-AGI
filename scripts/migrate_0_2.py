"""Блок 0.2: аддитивная миграция данных scope/origin и graph_events.

Режимы:
  --backup      pg_dump (или JSON-fallback) в %TEMP%/griga/backup-0.2/
  --dry-run     только SELECT, план и счётчики (по умолчанию)
  --apply       backfill (требует бэкап: --backup или --backup-file)
  --check       проверка инвариантов (код 0/1)

Скрипт не пишет ПДн в JSON-отчёты: только счётчики и коды предупреждений.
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
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from griga.env import load_dotenv  # noqa: E402

REPORT_DIR = ROOT / "bug-reports" / "phase0-02"
DEFAULT_SYSTEM_SOURCES = ("self_model", "azbuka", "synonyms", "seed")
DASHA_ID = "d4b6fc2d-940e-4c40-8d75-3eeb7717d608"
UUID_RE = (
    "00000000-0000-0000-0000-000000000000"
)
VALID_SCOPES = {"global", "user", "session", "self", "quarantine", "shared"}
VALID_ORIGINS = {"system", "legacy", "user", "promoted", "inferred"}


def _is_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _system_sources() -> set[str]:
    path = ROOT / "config.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        values = data.get("promotion", {}).get(
            "system_sources", list(DEFAULT_SYSTEM_SOURCES)
        )
        if isinstance(values, list) and values:
            return {str(item) for item in values}
    except Exception:  # noqa: BLE001
        pass
    return set(DEFAULT_SYSTEM_SOURCES)


def _is_system(metadata: dict, sources: set[str]) -> bool:
    if not isinstance(metadata, dict):
        return False
    seed = str(metadata.get("seed") or "").strip()
    source = str(metadata.get("source") or "").strip()
    origin = str(metadata.get("origin") or "").strip()
    if seed == "self_model":
        return True
    if seed and seed in sources:
        return True
    if bool(metadata.get("azbuka")):
        return True
    if source and source in sources:
        return True
    if origin and origin in sources:
        return True
    return False


def _dsn_info(dsn: str) -> dict:
    try:
        parsed = urlparse(dsn)
        return {
            "host": parsed.hostname or "",
            "dbname": parsed.path.lstrip("/"),
        }
    except Exception:  # noqa: BLE001
        return {"host": "", "dbname": ""}


def _sanitized_dsn(dsn: str) -> str:
    """DSN без пароля (для pg_dump/манифеста)."""
    parsed = urlparse(dsn)
    if parsed.password is None:
        return dsn
    netloc = parsed.hostname or ""
    if parsed.username:
        netloc = f"{parsed.username}:@{netloc}"
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=netloc))


def _connect(dsn: str):
    import psycopg2
    from psycopg2.extras import RealDictCursor, register_uuid

    register_uuid()
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    return conn, RealDictCursor


def _columns(cur, table: str) -> set[str]:
    cur.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = %s
        """,
        (table,),
    )
    return {row["column_name"] for row in cur.fetchall()}


def _fetch(cur, table: str, cols: set[str]) -> list[dict]:
    select = ["id", "owner_id", "metadata"]
    if table == "nodes":
        select = ["id", "name", "type", "owner_id", "metadata"]
    elif table == "edges":
        select = [
            "id", "source_id", "target_id", "relation_type",
            "owner_id", "metadata",
        ]
    if "scope" in cols:
        select.append("scope")
    if "origin" in cols:
        select.append("origin")
    cur.execute(f"SELECT {', '.join(select)} FROM {table} ORDER BY id")
    return [dict(row) for row in cur.fetchall()]


def _plan_nodes(nodes: list[dict], sources: set[str]) -> tuple[list[dict], dict]:
    planned: dict[str, int] = Counter()
    updates: list[dict] = []
    for node in nodes:
        meta = node.get("metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:  # noqa: BLE001
                meta = {}
        existing_scope = node.get("scope")
        existing_origin = node.get("origin")
        ntype = node.get("type")
        seed = str(meta.get("seed") or "")
        system = _is_system(meta, sources)
        if ntype == "self" or seed == "self_model" or system and node.get("owner_id") is None:
            scope = "global"
            origin = "system"
            planned["nodes_self_core_global_system"] += 1
        elif node.get("owner_id") is not None:
            scope = "user"
            origin = "system" if system else "legacy"
            planned["nodes_user_scope"] += 1
        else:
            scope = "global"
            origin = "system" if system else "legacy"
            planned["nodes_global_legacy"] += 1
        if existing_scope is not None and existing_scope != "shared":
            scope = existing_scope
        if existing_origin is not None:
            origin = existing_origin
        if scope not in VALID_SCOPES or scope == "shared":
            scope = "global"
        if origin not in VALID_ORIGINS:
            origin = "legacy"
        if existing_scope != scope or existing_origin != origin:
            updates.append({"id": node["id"], "scope": scope, "origin": origin})
    return updates, planned


def _plan_edges(
    edges: list[dict], nodes_by_id: dict[str, dict], sources: set[str]
) -> tuple[list[dict], dict, Counter]:
    planned: dict[str, int] = Counter()
    warnings: Counter = Counter()
    updates: list[dict] = []
    self_ids = {
        str(node["id"])
        for node in nodes_by_id.values()
        if node.get("type") == "self"
    }
    for edge in edges:
        meta = edge.get("metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:  # noqa: BLE001
                meta = {}
        existing_scope = edge.get("scope")
        existing_origin = edge.get("origin")
        owner = edge.get("owner_id")
        system = _is_system(meta, sources)
        meta_scope = meta.get("scope")
        seed = str(meta.get("seed") or "")
        touches_self = (
            str(edge.get("source_id")) in self_ids
            or str(edge.get("target_id")) in self_ids
        )
        if existing_scope is not None and existing_scope != "shared":
            scope = existing_scope
            origin = existing_origin if existing_origin in VALID_ORIGINS else (
                "system" if system else "legacy"
            )
        elif seed == "self_model":
            scope = "global"
            origin = "system"
            planned["edges_self_core_global_system"] += 1
        elif touches_self:
            scope = "self"
            origin = "system" if system else "legacy"
            planned["edges_dynamic_self"] += 1
        elif meta_scope == "shared":
            has_provenance = bool(
                meta.get("source")
                or meta.get("asserted_by")
                or meta.get("seed")
                or meta.get("azbuka")
                or meta.get("origin")
            )
            if has_provenance:
                scope = "global"
                origin = "system" if system else "legacy"
                planned["edges_shared_to_global"] += 1
            else:
                scope = "quarantine"
                origin = "legacy"
                planned["edges_shared_to_quarantine"] += 1
        elif meta_scope == "user":
            if owner is not None:
                scope = "user"
                origin = "system" if system else "legacy"
                planned["edges_scope_from_metadata"] += 1
            else:
                scope = "quarantine"
                origin = "legacy"
                warnings["user_scope_without_owner"] += 1
                planned["edges_scope_from_metadata"] += 1
        elif meta_scope == "session":
            if meta.get("session_id"):
                scope = "session"
                planned["edges_scope_from_metadata"] += 1
            elif owner is not None:
                scope = "user"
                planned["edges_scope_from_metadata"] += 1
            else:
                scope = "quarantine"
                warnings["session_scope_without_session_id"] += 1
                planned["edges_scope_from_metadata"] += 1
            origin = "system" if system else "legacy"
        elif meta_scope in {"global", "self", "quarantine"}:
            scope = meta_scope
            origin = "system" if system else "legacy"
            planned["edges_scope_from_metadata"] += 1
        else:
            if owner is not None:
                scope = "user"
            else:
                scope = "global"
            origin = "system" if system else "legacy"
            planned["edges_scope_legacy_default"] += 1
        if existing_scope is not None and existing_scope != "shared":
            scope = existing_scope
        if existing_origin is not None:
            origin = existing_origin
        if scope not in VALID_SCOPES or scope == "shared":
            scope = "global"
        if origin not in VALID_ORIGINS:
            origin = "legacy"
        planned["origin_system" if origin == "system" else "origin_legacy"] += 1
        if existing_scope != scope or existing_origin != origin:
            updates.append({"id": edge["id"], "scope": scope, "origin": origin})
    return updates, planned, warnings


def _plan_events(
    events: list[dict],
    cols: set[str],
    valid_user_ids: set[str] | None = None,
) -> tuple[dict, list[dict]]:
    planned = {
        "events_owner_backfilled": 0,
        "events_scope_backfilled": 0,
        "events_left_null": 0,
    }
    updates: list[dict] = []
    for event in events:
        current_owner = event.get("owner_id") if "owner_id" in cols else None
        current_scope = event.get("scope") if "scope" in cols else None
        if current_owner is not None and current_scope is not None:
            continue
        before = event.get("before") or {}
        after = event.get("after") or {}
        if isinstance(before, str):
            try:
                before = json.loads(before)
            except Exception:  # noqa: BLE001
                before = {}
        if isinstance(after, str):
            try:
                after = json.loads(after)
            except Exception:  # noqa: BLE001
                after = {}
        snap = after if after else before
        owner_val = None
        before_owner = before.get("owner_id") if isinstance(before, dict) else None
        after_owner = after.get("owner_id") if isinstance(after, dict) else None
        candidates_owner = [v for v in (after_owner, before_owner) if v]
        if candidates_owner and all(v == candidates_owner[0] for v in candidates_owner):
            if _is_uuid(candidates_owner[0]):
                owner_val = candidates_owner[0]
        elif not candidates_owner and isinstance(snap, dict):
            if _is_uuid(snap.get("owner_id")):
                owner_val = snap.get("owner_id")
        # FK graph_events.owner_id -> users: только существующие владельцы.
        if owner_val is not None and valid_user_ids is not None:
            if str(owner_val) not in valid_user_ids:
                owner_val = None
        scope_val = None
        before_scope = None
        after_scope = None
        if isinstance(before, dict):
            bm = before.get("metadata") if isinstance(before.get("metadata"), dict) else {}
            before_scope = bm.get("scope") or before.get("scope")
        if isinstance(after, dict):
            am = after.get("metadata") if isinstance(after.get("metadata"), dict) else {}
            after_scope = am.get("scope") or after.get("scope")
        scope_candidates = [v for v in (after_scope, before_scope) if v]
        if scope_candidates and all(v == scope_candidates[0] for v in scope_candidates):
            scope_val = scope_candidates[0]
        if scope_val not in VALID_SCOPES:
            scope_val = None
        new_owner = current_owner or owner_val
        new_scope = current_scope or scope_val
        if new_owner is not None and current_owner is None:
            planned["events_owner_backfilled"] += 1
        if new_scope is not None and current_scope is None:
            planned["events_scope_backfilled"] += 1
        if new_owner is None and new_scope is None:
            planned["events_left_null"] += 1
        if new_owner != current_owner or new_scope != current_scope:
            updates.append(
                {"id": event["id"], "owner_id": new_owner, "scope": new_scope}
            )
    return planned, updates


def compute_plan(conn, cursor_factory) -> dict:
    sources = _system_sources()
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        node_cols = _columns(cur, "nodes")
        edge_cols = _columns(cur, "edges")
        event_cols = _columns(cur, "graph_events")
        cur.execute("SELECT count(*) AS c FROM users")
        users_total = int(cur.fetchone()["c"])
        cur.execute("SELECT id FROM users")
        valid_user_ids = {str(row["id"]) for row in cur.fetchall()}
        nodes = _fetch(cur, "nodes", node_cols)
        edges = _fetch(cur, "edges", edge_cols)
        # events
        ev_cols = ["id", "entity_type", "entity_id", "action", "before", "after", "source", "session_id"]
        if "owner_id" in event_cols:
            ev_cols.append("owner_id")
        if "scope" in event_cols:
            ev_cols.append("scope")
        cur.execute(f"SELECT {', '.join(ev_cols)} FROM graph_events ORDER BY id")
        events = [dict(row) for row in cur.fetchall()]

    nodes_by_id = {str(node["id"]): node for node in nodes}
    node_updates, node_planned = _plan_nodes(nodes, sources)
    edge_updates, edge_planned, warnings = _plan_edges(edges, nodes_by_id, sources)
    event_planned, event_updates = _plan_events(
        events, event_cols, valid_user_ids
    )

    planned = {
        "nodes_self_core_global_system": node_planned.get("nodes_self_core_global_system", 0),
        "nodes_user_scope": node_planned.get("nodes_user_scope", 0),
        "nodes_global_legacy": node_planned.get("nodes_global_legacy", 0),
        "edges_self_core_global_system": edge_planned.get("edges_self_core_global_system", 0),
        "edges_dynamic_self": edge_planned.get("edges_dynamic_self", 0),
        "edges_shared_to_global": edge_planned.get("edges_shared_to_global", 0),
        "edges_shared_to_quarantine": edge_planned.get("edges_shared_to_quarantine", 0),
        "edges_scope_from_metadata": edge_planned.get("edges_scope_from_metadata", 0),
        "edges_scope_legacy_default": edge_planned.get("edges_scope_legacy_default", 0),
        "origin_system": edge_planned.get("origin_system", 0),
        "origin_legacy": edge_planned.get("origin_legacy", 0),
        **event_planned,
    }
    # duplicates under future partial unique indexes
    edge_groups = Counter()
    for edge in edges:
        planned_scope = next(
            (u["scope"] for u in edge_updates if u["id"] == edge["id"]),
            edge.get("scope") or "global",
        )
        edge_groups[
            (
                planned_scope,
                str(edge["source_id"]),
                str(edge["target_id"]),
                str(edge.get("relation_type")),
                str(edge["owner_id"]) if planned_scope == "user" else "",
            )
        ] += 1
    node_groups = Counter()
    for node in nodes:
        planned_scope = next(
            (u["scope"] for u in node_updates if u["id"] == node["id"]),
            node.get("scope") or "global",
        )
        # Учитываем owner_id в ключе: частичные индексы global/self/
        # quarantine действуют только при owner_id IS NULL.
        key_owner = (
            str(node["owner_id"]) if node.get("owner_id") is not None else ""
        )
        node_groups[
            (planned_scope, key_owner, str(node.get("name", "")).casefold(), str(node.get("type")))
        ] += 1
    dasha = _dasha_counts(nodes, edges)
    return {
        "schema": "migration_0_2_dryrun_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "db": _dsn_info(os.environ.get("GRIGA_DATABASE_URL", "")),
        "totals": {
            "users": users_total,
            "nodes": len(nodes),
            "edges": len(edges),
            "graph_events": len(events),
        },
        "planned": planned,
        "warnings": [
            {"code": code, "entity": "edge", "count": count}
            for code, count in sorted(warnings.items())
        ],
        "duplicates": {
            "edges_triple_by_scope": sum(
                1 for count in edge_groups.values() if count > 1
            ),
            "nodes_name_type_by_scope": sum(
                1 for count in node_groups.values() if count > 1
            ),
        },
        "dasha": dasha,
        "ok": True,
        "_updates": {
            "nodes": node_updates,
            "edges": edge_updates,
            "events": event_updates,
        },
        "_events_without_owner": sum(
            1 for event in events if event.get("owner_id") is None
        ),
        "_events_without_scope": sum(
            1 for event in events if event.get("scope") is None
        ),
        "_tables": {
            "nodes": nodes,
            "edges": edges,
            "events": events,
        },
    }


def _dasha_counts(nodes: list[dict], edges: list[dict]) -> dict:
    # Dasha user id fixed; count owned nodes/edges.
    nodes_count = sum(
        1 for node in nodes if str(node.get("owner_id")) == DASHA_ID
    )
    edges_count = sum(
        1 for edge in edges if str(edge.get("owner_id")) == DASHA_ID
    )
    return {"nodes": nodes_count, "edges": edges_count}


def _public(report: dict) -> dict:
    return {key: value for key, value in report.items() if not key.startswith("_")}


def _backup(conn, dsn: str, cursor_factory) -> Path:
    out_dir = Path(tempfile.gettempdir()) / "griga" / "backup-0.2"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    files: list[dict] = []
    format_name = None
    pg_dump = shutil.which("pg_dump")
    dumped = False
    if pg_dump:
        target = out_dir / f"0.2-{ts}.dump"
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
            if result.returncode == 0 and target.exists() and target.stat().st_size > 0:
                format_name = "pg_dump_custom"
                files.append(_file_info(target))
                dumped = True
        except Exception:  # noqa: BLE001
            dumped = False
    if not dumped:
        target = out_dir / f"0.2-{ts}.json"
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            payload = {}
            for table in ("users", "nodes", "edges", "graph_events"):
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
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return manifest_path


def _file_info(path: Path) -> dict:
    data = path.read_bytes()
    return {
        "name": path.name,
        "path": str(path),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _apply(conn, dsn: str, cursor_factory) -> dict:
    plan = compute_plan(conn, cursor_factory)
    if plan["duplicates"]["edges_triple_by_scope"] or plan["duplicates"][
        "nodes_name_type_by_scope"
    ]:
        raise RuntimeError(
            "duplicates detected; resolve before apply: "
            f"{plan['duplicates']}"
        )
    updates = plan["_updates"]
    applied = {"nodes": 0, "edges": 0, "graph_events": 0}
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        for item in updates["nodes"]:
            cur.execute(
                "UPDATE nodes SET scope=%s, origin=%s WHERE id=%s",
                (item["scope"], item["origin"], item["id"]),
            )
            applied["nodes"] += 1
        for item in updates["edges"]:
            cur.execute(
                "UPDATE edges SET scope=%s, origin=%s WHERE id=%s",
                (item["scope"], item["origin"], item["id"]),
            )
            applied["edges"] += 1
        for item in updates["events"]:
            cur.execute(
                "UPDATE graph_events SET owner_id=%s, scope=%s WHERE id=%s",
                (item["owner_id"], item["scope"], item["id"]),
            )
            applied["graph_events"] += 1
    after = compute_plan(conn, cursor_factory)
    return {
        "before": plan["totals"],
        "after": after["totals"],
        "applied": applied,
        "plan_before": _public(plan),
        "plan_after": _public(after),
    }


def _check(conn, cursor_factory) -> tuple[bool, list[str], dict]:
    violations: list[str] = []
    with conn.cursor(cursor_factory=cursor_factory) as cur:
        for table in ("nodes", "edges"):
            cols = _columns(cur, table)
            for column in ("scope", "origin"):
                if column not in cols:
                    violations.append(f"{table}.{column} missing")
        if violations:
            return False, violations, {}
        cur.execute(
            "SELECT count(*) AS c FROM nodes WHERE scope IS NULL OR origin IS NULL"
        )
        if int(cur.fetchone()["c"]):
            violations.append("nodes have NULL scope/origin")
        cur.execute(
            "SELECT count(*) AS c FROM edges WHERE scope IS NULL OR origin IS NULL"
        )
        if int(cur.fetchone()["c"]):
            violations.append("edges have NULL scope/origin")
        cur.execute("SELECT count(*) AS c FROM edges WHERE scope='shared'")
        if int(cur.fetchone()["c"]):
            violations.append("edges still have scope='shared'")
        cur.execute("SELECT count(*) AS c FROM nodes WHERE scope='shared'")
        if int(cur.fetchone()["c"]):
            violations.append("nodes have scope='shared'")
        # duplicates in layer
        cur.execute(
            """
            SELECT count(*) AS c FROM (
                SELECT source_id, target_id, relation_type
                FROM edges
                WHERE scope='global' AND owner_id IS NULL
                GROUP BY source_id, target_id, relation_type
                HAVING count(*) > 1
            ) dup
            """
        )
        if int(cur.fetchone()["c"]):
            violations.append("duplicate global edges")
        # indexes check
        cur.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
        )
        indexes = {row["indexname"] for row in cur.fetchall()}
        required = {
            "ux_edges_global_triple",
            "ux_edges_user_triple",
            "ux_edges_self_triple",
            "ux_edges_quarantine_triple",
            "idx_nodes_owner_type",
            "idx_nodes_owner_scope",
            "idx_edges_owner_scope",
            "idx_edges_owner_relation",
        }
        missing = sorted(required - indexes)
        if missing:
            violations.append(f"missing indexes: {', '.join(missing)}")
        if "ux_edges_triple" in indexes:
            violations.append("old ux_edges_triple still exists")
        # dasha
        cur.execute(
            "SELECT count(*) AS c FROM nodes WHERE owner_id=%s", (DASHA_ID,)
        )
        dasha_nodes = int(cur.fetchone()["c"])
        cur.execute(
            "SELECT count(*) AS c FROM edges WHERE owner_id=%s", (DASHA_ID,)
        )
        dasha_edges = int(cur.fetchone()["c"])
        info = {
            "events_without_owner": None,
            "events_without_scope": None,
            "dasha": {"nodes": dasha_nodes, "edges": dasha_edges},
        }
        event_cols = _columns(cur, "graph_events")
        if "owner_id" in event_cols:
            cur.execute(
                "SELECT count(*) AS c FROM graph_events WHERE owner_id IS NULL"
            )
            info["events_without_owner"] = int(cur.fetchone()["c"])
            cur.execute(
                """
                SELECT count(*) AS c FROM graph_events ge
                LEFT JOIN users u ON u.id = ge.owner_id
                WHERE ge.owner_id IS NOT NULL AND u.id IS NULL
                """
            )
            if int(cur.fetchone()["c"]):
                violations.append("graph_events.owner_id references missing user")
        if "scope" in event_cols:
            cur.execute(
                "SELECT count(*) AS c FROM graph_events WHERE scope IS NULL"
            )
            info["events_without_scope"] = int(cur.fetchone()["c"])
    return not violations, violations, info


def _write_json(name: str, data: dict) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / name
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Griga 0.2 migration")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check", action="store_true")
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
        if args.backup:
            manifest = _backup(conn, dsn, cursor_factory)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            print(f"BACKUP OK: {manifest}")
            print(json.dumps(data, ensure_ascii=False))
            if not (args.dry_run or args.apply or args.check):
                return 0
        if args.dry_run:
            report = compute_plan(conn, cursor_factory)
            path = _write_json("11-migration-dryrun.json", _public(report))
            print(json.dumps(_public(report), ensure_ascii=False, indent=2))
            print(f"DRY-RUN OK: {path}")
            if not (args.apply or args.check):
                return 0
        if args.apply:
            backup_manifest = args.backup_file
            if not backup_manifest and not args.backup:
                print("APPLY refused: backup required (--backup or --backup-file)")
                return 2
            if backup_manifest:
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
            # ensure schema columns/indexes exist (additive, idempotent)
            from griga.storage.postgres import PostgresStorage

            storage = PostgresStorage(dsn)
            try:
                storage.init_schema()
            finally:
                storage.close()
            # new connection after init_schema
            conn.close()
            conn, cursor_factory = _connect(dsn)
            result = _apply(conn, dsn, cursor_factory)
            result["backup_manifest"] = str(backup_manifest) if backup_manifest else None
            ok_check, violations, info = _check(conn, cursor_factory)
            result["check"] = {"ok": ok_check, "violations": violations, "info": info}
            path = _write_json("11-migration-apply.json", result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            print(f"APPLY OK: {path}")
            if not ok_check:
                return 1
        if args.check:
            ok, violations, info = _check(conn, cursor_factory)
            print(json.dumps({"ok": ok, "violations": violations, "info": info}, ensure_ascii=False, indent=2))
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
