"""Запись, чтение и каскадное удаление узлов ``answer_trace`` (блоки 0.6 P2–P3)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from griga.graph.edge import ORIGIN_INFERRED, SCOPE_USER
from griga.graph.node import Node, NodeType
from griga.session.time_provider import SystemTimeProvider, TimeProvider
from griga.tracing.builder import AnswerTrace
from griga.tracing.marks import ANSWER_TRACE_KIND

TRACE_SOURCE = "answer_trace"

_REQUIRED_METADATA_KEYS = (
    "schema",
    "kind",
    "service",
    "source",
    "owner_id",
    "session_id",
    "scope",
    "turn_id",
    "intent",
    "construction_id",
    "claims_total",
    "claims_supported",
    "claims_unsupported",
    "claims_contradicted",
    "claims_stale",
    "claims_soft",
    "claims_dropped",
    "has_unsupported",
    "epistemic_counts",
    "claims",
    "created_at",
)


def answer_trace_node_name(session_id: str, turn_id: int) -> str:
    return f"answer_trace_{session_id}_{turn_id}"


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _normalize_moment(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class AnswerTraceWriter:
    """Единственная точка записи узла answer_trace в граф (P2)."""

    def __init__(
        self,
        graph: Any,
        config: Any,
        *,
        clock: TimeProvider | None = None,
    ) -> None:
        self.graph = graph
        self.config = config
        self.clock = clock or SystemTimeProvider()

    def write(self, trace: AnswerTrace) -> Node | None:
        """Пишет узел только в пользовательском контексте (owner_id != None)."""
        if not self.config.tracing.enabled:
            return None
        if trace is None or trace.owner_id is None:
            return None
        if trace.scope != "user":
            return None
        if (
            not isinstance(trace.owner_id, uuid.UUID)
            or not isinstance(trace.session_id, str)
            or not trace.session_id.strip()
            or isinstance(trace.turn_id, bool)
            or not isinstance(trace.turn_id, int)
        ):
            raise ValueError(
                "answer_trace node requires owner_id, session_id, scope and turn_id"
            )

        created = trace.with_created_at(self.clock.now().isoformat())
        metadata = created.to_metadata(
            max_trace_claims=self.config.tracing.max_trace_claims
        )
        metadata["max_trace_claims"] = int(
            self.config.tracing.max_trace_claims
        )
        for key in _REQUIRED_METADATA_KEYS:
            if key not in metadata or metadata.get(key) is None:
                raise ValueError(f"answer_trace metadata is invalid: {key}")

        name = answer_trace_node_name(trace.session_id, int(trace.turn_id))
        existing = self.graph.find_node(name, NodeType.EVENT, trace.owner_id)
        if existing is not None:
            existing.metadata.clear()
            existing.metadata.update(metadata)
            self.graph.storage.save_node(existing)
            return existing
        node = Node(
            name,
            NodeType.EVENT,
            metadata=metadata,
            owner_id=trace.owner_id,
            scope=SCOPE_USER,
            origin=ORIGIN_INFERRED,
            confidence=1.0,
        )
        return self.graph.add_node(node, session_id=trace.session_id)


def load_answer_trace(node: Node) -> AnswerTrace:
    if node is None:
        raise ValueError("answer_trace metadata is invalid: node")
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, dict):
        raise ValueError("answer_trace metadata is invalid: metadata")
    return AnswerTrace.from_metadata(metadata)


def _is_answer_trace_node(node: Any) -> bool:
    if getattr(node, "node_type", None) is not NodeType.EVENT:
        return False
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, dict):
        return False
    return metadata.get("kind") == ANSWER_TRACE_KIND


def list_answer_traces(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> list[Node]:
    nodes: list[Node] = []
    for node in graph.nodes.values():
        if not _is_answer_trace_node(node):
            continue
        if owner_id is not None and node.owner_id != owner_id:
            continue
        metadata = node.metadata or {}
        if session_id is not None and metadata.get("session_id") != session_id:
            continue
        nodes.append(node)

    def sort_key(node: Node) -> tuple[str, int]:
        metadata = node.metadata or {}
        created = str(metadata.get("created_at") or "")
        turn = metadata.get("turn_id")
        try:
            turn_value = int(turn) if not isinstance(turn, bool) else 0
        except (TypeError, ValueError):
            turn_value = 0
        return (created, turn_value)

    nodes.sort(key=sort_key)
    return nodes


def latest_answer_trace_node(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> Node | None:
    matches = list_answer_traces(
        graph, owner_id=owner_id, session_id=session_id
    )
    if not matches:
        return None
    # Последний по turn_id; при равенстве — последний в графе (порядок
    # list_answer_traces для равных created_at сохраняет порядок узлов).
    order = {id(node): index for index, node in enumerate(matches)}
    return max(
        matches,
        key=lambda node: (
            _turn_value(node),
            order.get(id(node), 0),
        ),
    )


def _turn_value(node: Node) -> int:
    metadata = node.metadata or {}
    try:
        value = metadata.get("turn_id")
        return int(value) if not isinstance(value, bool) else 0
    except (TypeError, ValueError):
        return 0


def _delete_trace_nodes(
    graph: Any,
    nodes: list[Node],
    *,
    owner_id: uuid.UUID | None = None,
    wipe_owner_source: bool = False,
) -> int:
    if not nodes:
        if wipe_owner_source and owner_id is not None:
            storage = getattr(graph, "storage", None)
            deleter = getattr(storage, "delete_graph_events", None)
            if callable(deleter):
                deleter(owner_id=owner_id, source=TRACE_SOURCE)
        return 0
    node_ids = [node.id for node in nodes]
    storage = getattr(graph, "storage", None)
    deleter = getattr(storage, "delete_graph_events", None)
    if callable(deleter):
        try:
            deleter(entity_ids=node_ids)
        except TypeError:
            pass
        if wipe_owner_source and owner_id is not None:
            try:
                deleter(owner_id=owner_id, source=TRACE_SOURCE)
            except TypeError:
                pass
    count = 0
    for node in nodes:
        graph.delete_node(node.id)
        count += 1
    return count


def purge_answer_traces(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> int:
    """Удаляет узлы answer_trace (по owner_id/session_id) и их graph_events."""
    selected: list[Node] = []
    for node in list(graph.nodes.values()):
        if not _is_answer_trace_node(node):
            continue
        if owner_id is not None and node.owner_id != owner_id:
            continue
        metadata = node.metadata or {}
        if session_id is not None and metadata.get("session_id") != session_id:
            continue
        selected.append(node)
    return _delete_trace_nodes(
        graph,
        selected,
        owner_id=owner_id,
        wipe_owner_source=owner_id is not None,
    )


def purge_answer_traces_for_user(graph: Any, owner_id: uuid.UUID) -> int:
    """Хук DEBT-015: purge_answer_traces(graph, owner_id=owner_id)."""
    return purge_answer_traces(graph, owner_id=owner_id)


def purge_expired_answer_traces(
    graph: Any,
    *,
    now: datetime,
    retention_days: int,
    owner_id: uuid.UUID | None = None,
) -> int:
    """Удаляет answer_trace с created_at + retention_days < now (и их события)."""
    now_utc = _normalize_moment(now)
    cutoff = now_utc - timedelta(days=int(retention_days))
    expired: list[Node] = []
    for node in list(graph.nodes.values()):
        if not _is_answer_trace_node(node):
            continue
        if owner_id is not None and node.owner_id != owner_id:
            continue
        metadata = node.metadata or {}
        raw = metadata.get("created_at")
        should_delete = False
        if not isinstance(raw, str) or not raw.strip():
            should_delete = True
        else:
            try:
                created = _normalize_moment(datetime.fromisoformat(raw))
            except ValueError:
                should_delete = True
            else:
                should_delete = created < cutoff
        if should_delete:
            expired.append(node)
    return _delete_trace_nodes(graph, expired)
