"""Блок 0.7: хранение, открытие и закрытие гештальтов (рефлексия v1).

Гештальт — обычный узел графа ``NodeType.EVENT`` с
``metadata["kind"] == "gestalt"``, ``scope="user"``, ``owner_id`` и
``origin="inferred"``. Текст/леммы/имена в metadata не пишутся: только
opaque-хэши, id, коды отношений, числа и ISO-время.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime
from typing import Any, Iterable, Mapping

from griga.graph.edge import ORIGIN_INFERRED, SCOPE_USER
from griga.graph.node import Node, NodeType
from griga.reflection.models import (
    GESTALT_KIND,
    RESOLVED_VERDICTS,
    UNRESOLVED_VERDICTS,
    VALID_GESTALT_CLOSE_REASONS,
    VALID_GESTALT_SOURCE_KINDS,
    Gestalt,
    MomentReport,
    gestalt_dedup_key,
    gestalt_opaque_id,
    require_aware,
)

_UNKNOWN_RELATION = "—"


def gestalt_node_name(dedup_key: str) -> str:
    """Opaque-имя узла: "gestalt_" + 16 hex после "sha256:" (без текста)."""
    raw = (
        dedup_key.split(":", 1)[1]
        if dedup_key.startswith("sha256:")
        else dedup_key
    )
    return "gestalt_" + raw[:16]


def is_gestalt_node(node: Any) -> bool:
    """NodeType.EVENT and metadata.kind == "gestalt"."""
    if getattr(node, "node_type", None) is not NodeType.EVENT:
        return False
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, dict):
        return False
    return metadata.get("kind") == GESTALT_KIND


def load_gestalt(node: Any) -> Gestalt:
    if node is None:
        raise ValueError("gestalt metadata is invalid: node")
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, Mapping):
        raise ValueError("gestalt metadata is invalid: metadata")
    return Gestalt.from_metadata(metadata)


def list_gestalts(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[Node]:
    nodes: list[Node] = []
    for node in graph.nodes.values():
        if not is_gestalt_node(node):
            continue
        if owner_id is not None and node.owner_id != owner_id:
            continue
        metadata = node.metadata or {}
        if status is not None and metadata.get("status") != status:
            continue
        nodes.append(node)
    nodes.sort(
        key=lambda node: (
            str((node.metadata or {}).get("dedup_key") or ""),
            str(node.id),
        )
    )
    return nodes


def find_open_gestalts(graph: Any, *, owner_id: uuid.UUID) -> list[Node]:
    return list_gestalts(graph, owner_id=owner_id, status="open")


def find_gestalt_by_dedup(
    graph: Any, *, owner_id: uuid.UUID, dedup_key: str
) -> Node | None:
    matches: list[Node] = []
    for node in list_gestalts(graph, owner_id=owner_id):
        metadata = node.metadata or {}
        if metadata.get("dedup_key") == dedup_key:
            matches.append(node)
    if not matches:
        return None
    for node in matches:
        if (node.metadata or {}).get("status") == "open":
            return node
    return matches[0]


def _resolve_node(graph: Any, node_or_id: Any) -> Node | None:
    if isinstance(node_or_id, Node):
        return node_or_id
    if isinstance(node_or_id, uuid.UUID):
        return graph.nodes.get(node_or_id)
    text = str(node_or_id)
    try:
        found = graph.nodes.get(uuid.UUID(text))
    except (ValueError, TypeError):
        found = None
    if found is not None:
        return found
    for node in graph.nodes.values():
        if node.name == text:
            return node
        if is_gestalt_node(node) and (node.metadata or {}).get(
            "gestalt_id"
        ) == text:
            return node
    return None


def _save_node(graph: Any, node: Node) -> None:
    storage = getattr(graph, "storage", None)
    saver = getattr(storage, "save_node", None)
    if callable(saver):
        saver(node)
    else:
        graph._index_node(node)


def open_gestalt(
    graph: Any,
    *,
    owner_id: uuid.UUID | None,
    dedup_key: str,
    claim_hashes: Iterable[str] = (),
    edge_ids: Iterable[uuid.UUID] = (),
    node_ids: Iterable[uuid.UUID] = (),
    relation: str = _UNKNOWN_RELATION,
    source_kind: str = "answer_trace",
    session_id: str,
    turn_id: int = 0,
    now: datetime,
    config: Any,
) -> tuple[Node | None, str]:
    """Открывает или усиливает гештальт (идемпотентно).

    Возвращает (узел, "created"|"updated"|"capped"|"skipped").
    """
    if owner_id is None or not config.reflection.enabled:
        return None, "skipped"
    moment = require_aware(now)
    key = str(dedup_key or "")
    if not key:
        raise ValueError("dedup_key is required")
    if source_kind not in VALID_GESTALT_SOURCE_KINDS:
        raise ValueError(f"invalid gestalt source kind: {source_kind!r}")
    ref = f"{session_id}:{int(turn_id)}"
    existing = find_gestalt_by_dedup(
        graph, owner_id=owner_id, dedup_key=key
    )
    if existing is not None:
        current = load_gestalt(existing)
        if current.status == "open":
            if current.last_seen_ref == ref:
                return existing, "updated"
            updated = replace(
                current,
                occurrences=current.occurrences + 1,
                tension=current.tension + 1.0,
                last_seen_at=moment.isoformat(),
                last_seen_ref=ref,
                session_id=str(session_id),
                turn_id=int(turn_id),
            )
        else:
            # Переоткрытие закрытого узла тоже упирается в лимит открытых.
            if len(find_open_gestalts(graph, owner_id=owner_id)) >= int(
                config.reflection.max_open_gestalts
            ):
                return None, "capped"
            # Повторное открытие закрытого гештальта без дубля узла.
            updated = replace(
                current,
                status="open",
                closed_at=None,
                closed_reason=None,
                occurrences=current.occurrences + 1,
                tension=current.tension + 1.0,
                last_seen_at=moment.isoformat(),
                last_seen_ref=ref,
                session_id=str(session_id),
                turn_id=int(turn_id),
            )
        existing.metadata.clear()
        existing.metadata.update(updated.to_metadata())
        _save_node(graph, existing)
        return existing, "updated"

    open_nodes = find_open_gestalts(graph, owner_id=owner_id)
    if len(open_nodes) >= int(config.reflection.max_open_gestalts):
        return None, "capped"

    claims_tuple = tuple(str(item) for item in claim_hashes if item)
    edges_tuple = tuple(
        item if isinstance(item, uuid.UUID) else uuid.UUID(str(item))
        for item in edge_ids
        if item is not None
    )
    nodes_tuple = tuple(
        item if isinstance(item, uuid.UUID) else uuid.UUID(str(item))
        for item in node_ids
        if item is not None
    )
    gestalt = Gestalt(
        gestalt_id=gestalt_opaque_id(owner_id, key),
        owner_id=owner_id,
        dedup_key=key,
        status="open",
        claim_hashes=claims_tuple,
        edge_ids=edges_tuple,
        node_ids=nodes_tuple,
        relation=str(relation or _UNKNOWN_RELATION),
        source_kind=str(source_kind),
        tension=1.0,
        occurrences=1,
        session_id=str(session_id),
        turn_id=int(turn_id),
        last_seen_ref=ref,
        opened_at=moment.isoformat(),
        last_seen_at=moment.isoformat(),
        closed_at=None,
        closed_reason=None,
        reviews=0,
        last_reviewed_at=None,
    )
    node = Node(
        gestalt_node_name(key),
        NodeType.EVENT,
        metadata=gestalt.to_metadata(),
        owner_id=owner_id,
        scope=SCOPE_USER,
        origin=ORIGIN_INFERRED,
        confidence=1.0,
    )
    created = graph.add_node(node, session_id=session_id)
    return created, "created"


def close_gestalt(
    graph: Any,
    node_or_id: Any,
    *,
    reason: str,
    now: datetime,
    config: Any | None = None,
) -> bool:
    """Переводит open → closed (resolved|confirmed), ставит closed_at."""
    if reason not in VALID_GESTALT_CLOSE_REASONS:
        raise ValueError(f"invalid gestalt close reason: {reason!r}")
    if config is not None and not config.reflection.enabled:
        return False
    moment = require_aware(now)
    node = _resolve_node(graph, node_or_id)
    if node is None or not is_gestalt_node(node):
        return False
    current = load_gestalt(node)
    if current.status == "closed":
        return False
    closed = replace(
        current,
        status="closed",
        closed_at=moment.isoformat(),
        closed_reason=reason,
    )
    node.metadata.clear()
    node.metadata.update(closed.to_metadata())
    _save_node(graph, node)
    return True


def _claim_value(claim: Any, key: str, default: Any = None) -> Any:
    if isinstance(claim, Mapping):
        return claim.get(key, default)
    return getattr(claim, key, default)


def _claim_dedup_key(claim: Any) -> str:
    return gestalt_dedup_key(
        claim_hashes=(str(_claim_value(claim, "claim_hash", "") or ""),),
        edge_ids=tuple(_claim_value(claim, "edge_ids", ()) or ()),
        node_ids=tuple(_claim_value(claim, "node_ids", ()) or ()),
        relation=str(
            _claim_value(claim, "relation", _UNKNOWN_RELATION)
            or _UNKNOWN_RELATION
        ),
    )


def apply_trace_to_gestalts(
    graph: Any,
    trace: Any,
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    turn_id: int,
    now: datetime,
    config: Any,
) -> MomentReport:
    """Фаза A и пост-сессионная сверка по одной AnswerTrace."""
    if trace is None:
        return MomentReport(skipped=True, reason="no_trace")
    if owner_id is None:
        return MomentReport(skipped=True, reason="no_owner")
    if not config.reflection.enabled:
        return MomentReport(skipped=True, reason="disabled")
    scope = _claim_value(trace, "scope", "session")
    if scope != "user":
        return MomentReport(skipped=True, reason="legacy_scope")
    moment = require_aware(now)
    claims = list(_claim_value(trace, "claims", ()) or ())
    resolved_claims: list[Any] = []
    unresolved_claims: list[Any] = []
    for claim in claims:
        verdict = str(_claim_value(claim, "verdict", "") or "")
        dropped = bool(_claim_value(claim, "dropped", False))
        if verdict in UNRESOLVED_VERDICTS or dropped:
            unresolved_claims.append(claim)
        elif verdict in RESOLVED_VERDICTS:
            resolved_claims.append(claim)

    closed: list[str] = []
    opened: list[str] = []
    updated: list[str] = []
    capped = 0

    # Сначала закрытия по resolved/soft, затем открытия/усиления.
    for claim in resolved_claims:
        dedup_key = _claim_dedup_key(claim)
        node = find_gestalt_by_dedup(
            graph, owner_id=owner_id, dedup_key=dedup_key
        )
        if node is None:
            continue
        current = load_gestalt(node)
        if current.status != "open":
            continue
        if close_gestalt(
            graph, node, reason="resolved", now=moment, config=config
        ):
            closed.append(current.gestalt_id)

    for claim in unresolved_claims:
        dedup_key = _claim_dedup_key(claim)
        node, status = open_gestalt(
            graph,
            owner_id=owner_id,
            dedup_key=dedup_key,
            claim_hashes=(str(_claim_value(claim, "claim_hash", "") or ""),),
            edge_ids=tuple(_claim_value(claim, "edge_ids", ()) or ()),
            node_ids=tuple(_claim_value(claim, "node_ids", ()) or ()),
            relation=str(
                _claim_value(claim, "relation", _UNKNOWN_RELATION)
                or _UNKNOWN_RELATION
            ),
            source_kind="answer_trace",
            session_id=session_id,
            turn_id=turn_id,
            now=moment,
            config=config,
        )
        if status == "capped":
            capped += 1
            continue
        if node is None:
            continue
        gestalt_id = str((node.metadata or {}).get("gestalt_id") or "")
        if status == "created":
            opened.append(gestalt_id)
        elif status == "updated":
            updated.append(gestalt_id)

    has_unsupported = bool(_claim_value(trace, "has_unsupported", False))
    if has_unsupported and not claims:
        intent = str(_claim_value(trace, "intent", "") or "")
        fallback_key = gestalt_dedup_key(
            fallback_code=f"unsupported:{intent}"
        )
        node, status = open_gestalt(
            graph,
            owner_id=owner_id,
            dedup_key=fallback_key,
            relation=_UNKNOWN_RELATION,
            source_kind="answer_trace",
            session_id=session_id,
            turn_id=turn_id,
            now=moment,
            config=config,
        )
        if status == "capped":
            capped += 1
        elif node is not None:
            gestalt_id = str((node.metadata or {}).get("gestalt_id") or "")
            if status == "created":
                opened.append(gestalt_id)
            elif status == "updated":
                updated.append(gestalt_id)

    return MomentReport(
        opened=tuple(opened),
        updated=tuple(updated),
        closed=tuple(closed),
        capped=capped,
    )


def _edge_relation(graph: Any, edge_id: uuid.UUID) -> str:
    edge = graph.edges.get(edge_id)
    if edge is None:
        edge = getattr(graph, "_all_edges", {}).get(edge_id)
    if edge is None:
        return _UNKNOWN_RELATION
    try:
        return str(edge.relation_type.value)
    except AttributeError:
        return str(edge.relation_type)


def _change_value(change: Any, key: str, default: Any = None) -> Any:
    if isinstance(change, Mapping):
        return change.get(key, default)
    return getattr(change, key, default)


def apply_reflection_report_to_gestalts(
    graph: Any,
    report: Any,
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    now: datetime,
    config: Any,
) -> MomentReport:
    """Пост-сессия по ReflectionReport (M51): конфликты и подтверждения."""
    if report is None:
        return MomentReport(skipped=True, reason="no_report")
    if owner_id is None:
        return MomentReport(skipped=True, reason="no_owner")
    if not config.reflection.enabled:
        return MomentReport(skipped=True, reason="disabled")
    moment = require_aware(now)
    modified = list(_change_value(report, "modified", ()) or ())
    created = list(_change_value(report, "created", ()) or ())

    closed: list[str] = []
    opened: list[str] = []
    updated: list[str] = []
    closed_ids: set[str] = set()
    capped = 0

    for change in modified:
        operation = str(_change_value(change, "operation", "") or "")
        after_status = _change_value(change, "after_status", None)
        if operation not in {"repeat", "conflict_slot"}:
            continue
        if after_status != "confirmed":
            continue
        raw_edge = _change_value(change, "edge_id", None)
        if raw_edge is None:
            continue
        try:
            edge_id = (
                raw_edge
                if isinstance(raw_edge, uuid.UUID)
                else uuid.UUID(str(raw_edge))
            )
        except (TypeError, ValueError):
            continue
        for node in list_gestalts(graph, owner_id=owner_id, status="open"):
            metadata = node.metadata or {}
            raw_edges = metadata.get("edge_ids") or []
            if str(edge_id) not in {str(item) for item in raw_edges}:
                continue
            current = load_gestalt(node)
            if current.gestalt_id in closed_ids:
                continue
            if close_gestalt(
                graph, node, reason="confirmed", now=moment, config=config
            ):
                closed_ids.add(current.gestalt_id)
                closed.append(current.gestalt_id)

    seen_dedup: set[str] = set()
    for change in (*modified, *created):
        operation = str(_change_value(change, "operation", "") or "")
        if operation != "conflict_triple":
            continue
        raw_edge = _change_value(change, "edge_id", None)
        if raw_edge is None:
            continue
        try:
            edge_id = (
                raw_edge
                if isinstance(raw_edge, uuid.UUID)
                else uuid.UUID(str(raw_edge))
            )
        except (TypeError, ValueError):
            continue
        relation = _edge_relation(graph, edge_id)
        dedup_key = gestalt_dedup_key(
            edge_ids=(edge_id,), relation=relation
        )
        if dedup_key in seen_dedup:
            continue
        seen_dedup.add(dedup_key)
        node, status = open_gestalt(
            graph,
            owner_id=owner_id,
            dedup_key=dedup_key,
            edge_ids=(edge_id,),
            relation=relation,
            source_kind="reflection",
            session_id=session_id,
            turn_id=0,
            now=moment,
            config=config,
        )
        if status == "capped":
            capped += 1
            continue
        if node is None:
            continue
        gestalt_id = str((node.metadata or {}).get("gestalt_id") or "")
        if status == "created":
            opened.append(gestalt_id)
        elif status == "updated":
            updated.append(gestalt_id)

    return MomentReport(
        opened=tuple(opened),
        updated=tuple(updated),
        closed=tuple(closed),
        capped=capped,
    )


def purge_gestalts_for_user(graph: Any, owner_id: uuid.UUID) -> int:
    """Удаляет gestalt-узлы владельца и их graph_events; возвращает счётчик."""
    selected = [
        node
        for node in list(graph.nodes.values())
        if is_gestalt_node(node) and node.owner_id == owner_id
    ]
    if not selected:
        return 0
    node_ids = [node.id for node in selected]
    storage = getattr(graph, "storage", None)
    deleter = getattr(storage, "delete_graph_events", None)
    if callable(deleter):
        try:
            deleter(entity_ids=node_ids)
        except TypeError:
            pass
    for node in selected:
        graph.delete_node(node.id)
    return len(selected)
