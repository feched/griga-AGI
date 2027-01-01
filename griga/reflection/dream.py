"""Блок 0.7: сон-реплей по answer_trace без генеративной модели.

DreamReplay читает трассы ответа (до purge в ``close_session``), меняет
веса/статусы существующих рёбер и статусы гештальтов, пишет служебное
событие ``kind="dream_replay"`` (``service=True``). Операции M51
(``griga/learning/reflection.py``) не дублируются: рёбра, изменённые или
созданные M51 в этой сессии, исключаются.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import replace
from datetime import datetime
from typing import Any, Iterable, Mapping

from griga.graph.edge import (
    ORIGIN_INFERRED,
    SCOPE_USER,
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.node import Node, NodeType
from griga.reflection.gestalt import (
    close_gestalt,
    find_open_gestalts,
    load_gestalt,
)
from griga.reflection.models import (
    DREAM_KIND,
    DREAM_SCHEMA,
    DREAM_SOURCE,
    RESOLVED_VERDICTS,
    DreamReport,
    gestalt_dedup_key,
    require_aware,
    should_run_dream,
)
from griga.session.time_provider import SystemTimeProvider, TimeProvider
from griga.tracing.service import list_answer_traces, load_answer_trace

_UNKNOWN_RELATION = "—"


def _clamp_weight(weight: float) -> float:
    return round(
        min(Edge.MAX_WEIGHT, max(Edge.MIN_WEIGHT, float(weight))), 6
    )


def _claim_value(claim: Any, key: str, default: Any = None) -> Any:
    if isinstance(claim, Mapping):
        return claim.get(key, default)
    return getattr(claim, key, default)


def _as_uuid(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _int_meta(metadata: Mapping[str, Any], key: str, default: int = 0) -> int:
    value = metadata.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value


class DreamDecision:
    """Простое правило «запускать ли сон-реплей» (не таймер, не расписание)."""

    @staticmethod
    def should_run(
        graph: Any,
        *,
        owner_id: uuid.UUID | None,
        session_id: str | None,
        now: datetime,
        config: Any,
    ) -> bool:
        if (
            owner_id is None
            or not config.reflection.enabled
            or not config.reflection.dream_enabled
        ):
            return False
        moment = require_aware(now)
        open_gestalts = [
            load_gestalt(node)
            for node in find_open_gestalts(graph, owner_id=owner_id)
        ]
        traces = list_answer_traces(
            graph, owner_id=owner_id, session_id=session_id
        )
        return should_run_dream(
            open_gestalts, len(traces), now=moment, config=config
        )


def has_dream_replay(
    graph: Any, *, owner_id: uuid.UUID, session_id: str
) -> Node | None:
    """Узел kind=="dream_replay" этого владельца/сессии или None."""
    candidates: list[Node] = []
    for node in graph.nodes.values():
        if getattr(node, "node_type", None) is not NodeType.EVENT:
            continue
        if node.owner_id != owner_id:
            continue
        metadata = getattr(node, "metadata", None)
        if not isinstance(metadata, dict):
            continue
        if metadata.get("kind") != DREAM_KIND:
            continue
        if str(metadata.get("session_id") or "") != str(session_id or ""):
            continue
        candidates.append(node)
    if not candidates:
        return None
    candidates.sort(
        key=lambda node: (
            str((node.metadata or {}).get("created_at") or ""),
            str(node.id),
        )
    )
    return candidates[-1]


def _report_from_metadata(
    node: Node, *, owner_id: uuid.UUID, session_id: str | None, reason: str
) -> DreamReport:
    metadata = node.metadata or {}
    return DreamReport(
        owner_id=str(owner_id),
        session_id=str(metadata.get("session_id") or session_id or ""),
        reason=str(metadata.get("reason") or reason),
        traces=_int_meta(metadata, "traces", 0),
        claims_reviewed=_int_meta(metadata, "claims_reviewed", 0),
        gestalts_opened=_int_meta(metadata, "gestalts_opened", 0),
        gestalts_closed=_int_meta(metadata, "gestalts_closed", 0),
        edges_reinforced=_int_meta(metadata, "edges_reinforced", 0),
        edges_softened=_int_meta(metadata, "edges_softened", 0),
        event_id=str(node.id),
        skipped_excluded=_int_meta(metadata, "skipped_excluded", 0),
    )


class DreamReplay:
    """Пересмотр весов/статусов по answer_trace без генеративной модели."""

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
        self.edge_service = EdgeService(self.graph, self.config)

    def _edge(self, edge_id: uuid.UUID) -> Edge | None:
        edge = self.graph.edges.get(edge_id)
        if edge is not None:
            return edge
        return getattr(self.graph, "_all_edges", {}).get(edge_id)

    def _m51_excluded(
        self, owner_id: uuid.UUID, session_id: str | None
    ) -> set[uuid.UUID]:
        excluded: set[uuid.UUID] = set()
        for node in self.graph.nodes.values():
            if getattr(node, "node_type", None) is not NodeType.EVENT:
                continue
            metadata = getattr(node, "metadata", None)
            if not isinstance(metadata, dict):
                continue
            if metadata.get("kind") != "reflection":
                continue
            if (
                session_id is not None
                and str(metadata.get("session_id") or "") != str(session_id)
            ):
                continue
            if node.owner_id is not None and node.owner_id != owner_id:
                continue
            for key in ("modified_edge_ids", "created_edge_ids"):
                for raw in metadata.get(key) or []:
                    edge_id = _as_uuid(raw)
                    if edge_id is not None:
                        excluded.add(edge_id)
        return excluded

    @staticmethod
    def _resolved_claims(traces: list[Any]) -> list[tuple[str, set[uuid.UUID]]]:
        result: list[tuple[str, set[uuid.UUID]]] = []
        for trace in traces:
            for claim in getattr(trace, "claims", ()) or ():
                verdict = str(_claim_value(claim, "verdict", "") or "")
                if verdict not in RESOLVED_VERDICTS:
                    continue
                dedup_key = gestalt_dedup_key(
                    claim_hashes=(
                        str(_claim_value(claim, "claim_hash", "") or ""),
                    ),
                    edge_ids=tuple(
                        _claim_value(claim, "edge_ids", ()) or ()
                    ),
                    node_ids=tuple(
                        _claim_value(claim, "node_ids", ()) or ()
                    ),
                    relation=str(
                        _claim_value(claim, "relation", _UNKNOWN_RELATION)
                        or _UNKNOWN_RELATION
                    ),
                )
                edges = {
                    edge_id
                    for edge_id in (
                        _as_uuid(item)
                        for item in (_claim_value(claim, "edge_ids", ()) or ())
                    )
                    if edge_id is not None
                }
                result.append((dedup_key, edges))
        return result

    def _gestalt_review(
        self,
        *,
        owner_id: uuid.UUID,
        traces: list[Any],
        now: datetime,
        closed_gestalt_ids: list[str],
    ) -> int:
        resolved = self._resolved_claims(traces)
        closed_count = 0
        for node in find_open_gestalts(self.graph, owner_id=owner_id):
            current = load_gestalt(node)
            node_edges = set(current.edge_ids)
            matched = False
            for dedup_key, claim_edges in resolved:
                if dedup_key == current.dedup_key:
                    matched = True
                    break
                if node_edges and claim_edges & node_edges:
                    matched = True
                    break
            if matched:
                if close_gestalt(
                    self.graph,
                    node,
                    reason="resolved",
                    now=now,
                    config=self.config,
                ):
                    closed_count += 1
                    closed_gestalt_ids.append(current.gestalt_id)
                continue
            reviewed = replace(
                current,
                reviews=current.reviews + 1,
                last_reviewed_at=now.isoformat(),
            )
            node.metadata.clear()
            node.metadata.update(reviewed.to_metadata())
            storage = getattr(self.graph, "storage", None)
            saver = getattr(storage, "save_node", None)
            if callable(saver):
                saver(node)
            else:
                self.graph._index_node(node)
        return closed_count

    def _collect_edge_mentions(
        self, traces: list[Any], verdicts: frozenset[str]
    ) -> dict[uuid.UUID, set[tuple[str, int]]]:
        mentions: dict[uuid.UUID, set[tuple[str, int]]] = {}
        for trace in traces:
            ref = (
                str(getattr(trace, "session_id", "") or ""),
                int(getattr(trace, "turn_id", 0) or 0),
            )
            for claim in getattr(trace, "claims", ()) or ():
                verdict = str(_claim_value(claim, "verdict", "") or "")
                if verdict not in verdicts:
                    continue
                source = str(_claim_value(claim, "source", "") or "")
                if source != "symbolic":
                    continue
                for raw in _claim_value(claim, "edge_ids", ()) or ():
                    edge_id = _as_uuid(raw)
                    if edge_id is None:
                        continue
                    mentions.setdefault(edge_id, set()).add(ref)
        return mentions

    def run(
        self,
        *,
        owner_id: uuid.UUID | None,
        session_id: str | None = None,
        reason: str = "decision",
        exclude_edge_ids: Iterable[uuid.UUID] = (),
        now: datetime | None = None,
    ) -> DreamReport | None:
        if (
            owner_id is None
            or not self.config.reflection.enabled
            or not self.config.reflection.dream_enabled
        ):
            return None
        existing = has_dream_replay(
            self.graph,
            owner_id=owner_id,
            session_id=str(session_id or ""),
        )
        if existing is not None:
            return _report_from_metadata(
                existing,
                owner_id=owner_id,
                session_id=session_id,
                reason=reason,
            )
        moment = now if now is not None else self.clock.now()
        moment = require_aware(moment)
        trace_nodes = list_answer_traces(
            self.graph, owner_id=owner_id, session_id=session_id
        )
        if not trace_nodes:
            return None
        traces: list[Any] = []
        for node in trace_nodes:
            try:
                traces.append(load_answer_trace(node))
            except ValueError:
                continue
        if not traces:
            return None
        open_nodes = find_open_gestalts(self.graph, owner_id=owner_id)
        open_gestalts = [load_gestalt(node) for node in open_nodes]
        if reason == "decision":
            if not should_run_dream(
                open_gestalts,
                len(traces),
                now=moment,
                config=self.config,
            ):
                return None
        elif not open_gestalts:
            return None

        reflection = self.config.reflection
        excluded: set[uuid.UUID] = set()
        for raw in exclude_edge_ids or ():
            edge_id = _as_uuid(raw)
            if edge_id is not None:
                excluded.add(edge_id)
        excluded |= self._m51_excluded(owner_id, session_id)

        max_ops = int(reflection.dream_max_ops)
        ops = 0
        skip_seen: set[uuid.UUID] = set()
        skipped_excluded = 0
        changed_edge_ids: list[uuid.UUID] = []
        changed_seen: set[uuid.UUID] = set()

        def note_changed(edge_id: uuid.UUID) -> None:
            if edge_id not in changed_seen:
                changed_seen.add(edge_id)
                changed_edge_ids.append(edge_id)

        claims_reviewed = 0
        for trace in traces:
            claims_reviewed += len(getattr(trace, "claims", ()) or ())

        closed_gestalt_ids: list[str] = []
        gestalts_closed = self._gestalt_review(
            owner_id=owner_id,
            traces=traces,
            now=moment,
            closed_gestalt_ids=closed_gestalt_ids,
        )
        gestalts_opened = 0

        # --- reinforce_supported -------------------------------------
        supported = self._collect_edge_mentions(
            traces, frozenset({"supported", "soft"})
        )
        edges_reinforced = 0
        min_mentions = int(reflection.dream_min_supported_mentions)
        for edge_id in sorted(supported.keys(), key=str):
            if ops >= max_ops:
                break
            if edge_id in excluded:
                if edge_id not in skip_seen:
                    skip_seen.add(edge_id)
                    skipped_excluded += 1
                continue
            edge = self._edge(edge_id)
            if edge is None or not edge.is_active:
                continue
            changed = False
            before = edge.weight
            after = _clamp_weight(
                before * float(reflection.dream_supported_boost)
            )
            if after != before:
                self.edge_service.update_weight(edge, after)
                changed = True
                ops += 1
                note_changed(edge_id)
            if ops >= max_ops:
                if changed:
                    edges_reinforced += 1
                break
            if (
                edge.status == STATUS_ASSERTED
                and len(supported[edge_id]) >= min_mentions
            ):
                self.graph.set_status(
                    edge, STATUS_CONFIRMED, source="reflection:dream"
                )
                changed = True
                ops += 1
                note_changed(edge_id)
            if changed:
                edges_reinforced += 1

        # --- soften_contradicted -------------------------------------
        contradicted = self._collect_edge_mentions(
            traces, frozenset({"contradicted"})
        )
        edges_softened = 0
        for edge_id in sorted(contradicted.keys(), key=str):
            if ops >= max_ops:
                break
            if edge_id in excluded:
                if edge_id not in skip_seen:
                    skip_seen.add(edge_id)
                    skipped_excluded += 1
                continue
            edge = self._edge(edge_id)
            if edge is None or not edge.is_active:
                continue
            before = edge.weight
            after = _clamp_weight(
                before * float(reflection.dream_contradiction_penalty)
            )
            if after == before:
                continue
            self.edge_service.update_weight(edge, after)
            edges_softened += 1
            ops += 1
            note_changed(edge_id)

        base_session = str(session_id or "")
        replay_key = "sha256:" + hashlib.sha256(
            f"{owner_id}|{base_session}".encode("utf-8")
        ).hexdigest()
        metadata = {
            "schema": DREAM_SCHEMA,
            "kind": DREAM_KIND,
            "service": True,
            "source": DREAM_SOURCE,
            "owner_id": str(owner_id),
            "session_id": base_session,
            "scope": SCOPE_USER,
            "origin": ORIGIN_INFERRED,
            "reason": str(reason),
            "replay_key": replay_key,
            "created_at": moment.isoformat(),
            "traces": len(traces),
            "claims_reviewed": claims_reviewed,
            "gestalts_opened": gestalts_opened,
            "gestalts_closed": gestalts_closed,
            "edges_reinforced": edges_reinforced,
            "edges_softened": edges_softened,
            "skipped_excluded": skipped_excluded,
            "changed_edge_ids": [str(item) for item in changed_edge_ids],
            "closed_gestalt_ids": list(closed_gestalt_ids),
        }
        node = Node(
            f"dream_replay_{base_session or 'all'}",
            NodeType.EVENT,
            metadata=metadata,
            owner_id=owner_id,
            scope=SCOPE_USER,
            origin=ORIGIN_INFERRED,
            confidence=1.0,
        )
        event = self.graph.add_node(node, session_id=session_id)
        return DreamReport(
            owner_id=str(owner_id),
            session_id=base_session,
            reason=str(reason),
            traces=len(traces),
            claims_reviewed=claims_reviewed,
            gestalts_opened=gestalts_opened,
            gestalts_closed=gestalts_closed,
            edges_reinforced=edges_reinforced,
            edges_softened=edges_softened,
            event_id=str(event.id),
            skipped_excluded=skipped_excluded,
        )
