"""Блок 0.9 (DEBT-328): pattern-узлы декларативного банка парсера."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from griga.graph.edge import ORIGIN_SYSTEM, SCOPE_GLOBAL
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.storage.memory import MemoryStorage

PATTERN_BANK_VERSION = "parser-patterns.v1"
PATTERN_SCHEMA = "griga.parser_pattern.v1"
PATTERNS_SCHEMA = "griga.parser_patterns.v1"
PATTERN_SOURCE = "parser_patterns.json"
DEFAULT_PATTERNS_PATH = Path(__file__).resolve().parent / PATTERN_SOURCE
PATTERN_METADATA_KEYS = (
    "schema",
    "pattern_id",
    "kind",
    "language",
    "priority",
    "enabled",
    "match",
    "emit",
    "bank_version",
    "source",
    "order",
    "service",
)
PATTERN_ID_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)*$")
PATTERN_KINDS = frozenset({"lexicon", "regex", "syntax", "ontology", "frame"})


@dataclass(frozen=True)
class PatternSpec:
    id: str
    kind: str
    language: str
    priority: int
    enabled: bool
    match: dict[str, Any]
    emit: dict[str, Any]
    example: str | None = None
    order: int = 0


@dataclass(frozen=True)
class PatternSyncReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    total: int = 0


def _validate_spec(spec: PatternSpec) -> None:
    pid = spec.id if isinstance(spec.id, str) and spec.id else "<empty>"
    if not isinstance(spec.id, str) or not PATTERN_ID_RE.match(spec.id):
        raise ValueError(f"parser pattern {pid}: invalid id")
    if spec.kind not in PATTERN_KINDS:
        raise ValueError(f"parser pattern {pid}: invalid kind {spec.kind!r}")
    if not isinstance(spec.language, str) or not spec.language.strip():
        raise ValueError(f"parser pattern {pid}: language is required")
    if not isinstance(spec.priority, int) or isinstance(spec.priority, bool):
        raise ValueError(f"parser pattern {pid}: priority must be int")
    if not isinstance(spec.enabled, bool):
        raise ValueError(f"parser pattern {pid}: enabled must be bool")
    if not isinstance(spec.match, dict) or not isinstance(spec.emit, dict):
        raise ValueError(f"parser pattern {pid}: match/emit must be objects")
    if spec.kind == "regex":
        pattern = spec.match.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise ValueError(f"parser pattern {pid}: regex pattern is required")
        flags = _compile_flags(spec.match.get("flags") or [])
        try:
            re.compile(pattern, flags)
        except re.error as exc:
            raise ValueError(f"parser pattern {pid}: invalid regex: {exc}") from exc


def _compile_flags(flags: Any) -> int:
    if isinstance(flags, int):
        return flags
    value = 0
    if isinstance(flags, (list, tuple)):
        mapping = {
            "IGNORECASE": re.IGNORECASE,
            "MULTILINE": re.MULTILINE,
            "DOTALL": re.DOTALL,
            "VERBOSE": re.VERBOSE,
        }
        for name in flags:
            if name not in mapping:
                raise ValueError(f"parser pattern: unknown regex flag {name!r}")
            value |= mapping[str(name)]
    return value


def pattern_to_metadata(spec: PatternSpec, *, order: int = 0) -> dict[str, Any]:
    _validate_spec(spec)
    metadata: dict[str, Any] = {
        "schema": PATTERN_SCHEMA,
        "pattern_id": spec.id,
        "kind": spec.kind,
        "language": spec.language,
        "priority": int(spec.priority),
        "enabled": bool(spec.enabled),
        "match": dict(spec.match),
        "emit": dict(spec.emit),
        "bank_version": PATTERN_BANK_VERSION,
        "source": PATTERN_SOURCE,
        "order": int(spec.order if spec.order else order),
        "service": True,
    }
    if spec.example is not None:
        metadata["example"] = spec.example
    return metadata


def pattern_from_node(node: Node) -> PatternSpec:
    if not isinstance(node, Node) or node.node_type is not NodeType.PATTERN:
        raise ValueError("parser pattern node: expected NodeType.PATTERN")
    metadata = node.metadata if isinstance(node.metadata, dict) else {}
    required = (
        "schema",
        "pattern_id",
        "kind",
        "language",
        "priority",
        "enabled",
        "match",
        "emit",
    )
    pid = metadata.get("pattern_id") or getattr(node, "name", "") or "<empty>"
    for key in required:
        if key not in metadata:
            raise ValueError(f"parser pattern {pid}: missing {key}")
    spec = PatternSpec(
        id=str(metadata["pattern_id"]),
        kind=str(metadata["kind"]),
        language=str(metadata["language"]),
        priority=metadata["priority"],
        enabled=metadata["enabled"],
        match=metadata["match"],
        emit=metadata["emit"],
        example=metadata.get("example"),
        order=int(metadata.get("order", 0) or 0),
    )
    _validate_spec(spec)
    return spec


def _read_pattern_file(path: str | Path | None) -> list[PatternSpec]:
    file_path = Path(path) if path is not None else DEFAULT_PATTERNS_PATH
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"parser patterns file is invalid: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("parser pattern file: root must be an object")
    if raw.get("schema") != PATTERNS_SCHEMA:
        raise ValueError(
            f"parser pattern file: expected schema {PATTERNS_SCHEMA}"
        )
    items = raw.get("patterns")
    if not isinstance(items, list) or not items:
        raise ValueError("parser pattern file: patterns must be a non-empty list")
    specs: list[PatternSpec] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"parser pattern #{index}: must be an object")
        pid = item.get("id")
        if not isinstance(pid, str) or not pid:
            raise ValueError(f"parser pattern #{index}: empty id")
        if pid in seen:
            raise ValueError(f"parser pattern {pid}: duplicate id")
        seen.add(pid)
        spec = PatternSpec(
            id=pid,
            kind=item.get("kind"),
            language=item.get("language", raw.get("language", "ru")),
            priority=item.get("priority"),
            enabled=item.get("enabled"),
            match=item.get("match"),
            emit=item.get("emit"),
            example=item.get("example"),
            order=index,
        )
        _validate_spec(spec)
        specs.append(spec)
    return specs


def sync_pattern_nodes(
    graph: KnowledgeGraph,
    path: str | Path | None = None,
    *,
    specs: list[PatternSpec] | None = None,
) -> PatternSyncReport:
    rows = list(specs) if specs is not None else _read_pattern_file(path)
    created = updated = unchanged = 0
    for order, spec in enumerate(rows):
        metadata = pattern_to_metadata(spec, order=order)
        existing = None
        for node in graph.nodes.values():
            if (
                node.node_type is NodeType.PATTERN
                and (node.metadata or {}).get("pattern_id") == spec.id
            ):
                existing = node
                break
        if existing is None:
            node = Node(
                spec.id,
                NodeType.PATTERN,
                metadata=metadata,
                owner_id=None,
                scope=SCOPE_GLOBAL,
                origin=ORIGIN_SYSTEM,
                confidence=1.0,
            )
            graph.add_node(node)
            created += 1
        elif existing.metadata != metadata:
            existing.metadata.clear()
            existing.metadata.update(metadata)
            existing.name = spec.id
            graph.storage.save_node(existing)
            updated += 1
        else:
            unchanged += 1
    return PatternSyncReport(
        created=created,
        updated=updated,
        unchanged=unchanged,
        total=len(rows),
    )


def load_pattern_graph(path: str | Path | None = None) -> KnowledgeGraph:
    """Системный in-memory граф с pattern-узлами (не пишется в PostgreSQL)."""
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    sync_pattern_nodes(graph, path)
    graph.reload()
    return graph


def load_patterns_from_graph(graph: KnowledgeGraph) -> tuple[PatternSpec, ...]:
    specs: list[PatternSpec] = []
    for node in graph.nodes.values():
        if node.node_type is not NodeType.PATTERN:
            continue
        if node.scope != SCOPE_GLOBAL or node.origin != ORIGIN_SYSTEM:
            continue
        specs.append(pattern_from_node(node))
    if not specs:
        raise ValueError(
            "pattern graph is empty: expected NodeType.PATTERN nodes"
        )
    specs.sort(key=lambda item: (item.order, item.id))
    return tuple(specs)


__all__ = [
    "DEFAULT_PATTERNS_PATH",
    "PATTERN_BANK_VERSION",
    "PATTERN_KINDS",
    "PATTERN_METADATA_KEYS",
    "PATTERN_SCHEMA",
    "PATTERN_SOURCE",
    "PatternSpec",
    "PatternSyncReport",
    "load_pattern_graph",
    "load_patterns_from_graph",
    "pattern_from_node",
    "pattern_to_metadata",
    "sync_pattern_nodes",
]
