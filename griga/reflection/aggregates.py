"""Блок 0.7: частная/общая рефлексия и анонимные агрегаты.

Общая рефлексия (:class:`GeneralReflection`) принимает только
:class:`AggregateSnapshot` (счётчики/коды) и не читает ``user:{id}``,
``self`` или ``quarantine``. Глобальные узлы пишутся через безвладельческий
системный контекст (``KnowledgeGraph(storage, owner_id=None)``), ACL не
ослабляется.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any, Mapping

from griga.config import load_config
from griga.graph.edge import ORIGIN_INFERRED, SCOPE_GLOBAL
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.reflection.models import (
    AGGREGATE_KIND,
    AGGREGATE_SCHEMA,
    GENERAL_KIND,
    GENERAL_SCHEMA,
    AggregateDelta,
    AggregateSnapshot,
    GeneralReport,
    build_aggregate_delta,
    merge_aggregate_deltas,
    require_aware,
)
from griga.session.time_provider import SystemTimeProvider, TimeProvider

AGGREGATE_NODE_NAME = "reflection_aggregate_global"
GENERAL_NODE_NAME = "general_reflection_global"
_AGGREGATE_SOURCE = "reflection"


def _storage_of(storage_or_graph: Any) -> Any:
    if isinstance(storage_or_graph, KnowledgeGraph):
        return storage_or_graph.storage
    return storage_or_graph


def _system_graph(storage_or_graph: Any) -> KnowledgeGraph:
    if (
        isinstance(storage_or_graph, KnowledgeGraph)
        and storage_or_graph.owner_id is None
        and storage_or_graph.system_context
    ):
        return storage_or_graph
    return KnowledgeGraph(
        _storage_of(storage_or_graph), owner_id=None, system_context=True
    )


def _aggregate_metadata(
    delta: AggregateDelta, *, updated_at: str
) -> dict[str, Any]:
    return {
        "schema": AGGREGATE_SCHEMA,
        "kind": AGGREGATE_KIND,
        "service": True,
        "source": _AGGREGATE_SOURCE,
        "owner_id": None,
        "scope": SCOPE_GLOBAL,
        "origin": ORIGIN_INFERRED,
        "counters": delta.to_dict(),
        "buckets": 1,
        "updated_at": updated_at,
    }


class AggregateStore:
    """Запись/чтение глобальных агрегат-бакетов (service=True, global)."""

    def __init__(
        self,
        storage_or_graph: Any,
        config: Any,
        *,
        clock: TimeProvider | None = None,
    ) -> None:
        self.source = storage_or_graph
        self.config = config
        self.clock = clock or SystemTimeProvider()

    def record(
        self, delta: AggregateDelta, *, now: datetime | None = None
    ) -> Node:
        if not isinstance(delta, AggregateDelta):
            raise TypeError("AggregateStore.record requires AggregateDelta")
        moment = require_aware(
            now if now is not None else self.clock.now()
        )
        graph = _system_graph(self.source)
        existing = graph.find_node(
            AGGREGATE_NODE_NAME, NodeType.EVENT, None
        )
        if (
            existing is not None
            and existing.owner_id is None
            and existing.scope == SCOPE_GLOBAL
            and (existing.metadata or {}).get("kind") == AGGREGATE_KIND
        ):
            current = AggregateDelta.from_dict(
                (existing.metadata or {}).get("counters") or {}
            )
            merged = merge_aggregate_deltas(current, delta)
            metadata = _aggregate_metadata(
                merged, updated_at=moment.isoformat()
            )
            existing.metadata.clear()
            existing.metadata.update(metadata)
            graph.storage.save_node(existing)
            return existing
        metadata = _aggregate_metadata(delta, updated_at=moment.isoformat())
        node = Node(
            AGGREGATE_NODE_NAME,
            NodeType.EVENT,
            metadata=metadata,
            owner_id=None,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_INFERRED,
            confidence=1.0,
        )
        return graph.add_node(node)

    def snapshot(self) -> AggregateSnapshot:
        graph = _system_graph(self.source)
        merged = AggregateDelta()
        buckets = 0
        updated_at: str | None = None
        for node in graph.nodes.values():
            # Проверки owner/scope/type — ДО обращения к metadata.
            if getattr(node, "owner_id", None) is not None:
                continue
            if getattr(node, "scope", None) != SCOPE_GLOBAL:
                continue
            if getattr(node, "node_type", None) is not NodeType.EVENT:
                continue
            metadata = getattr(node, "metadata", None)
            if not isinstance(metadata, Mapping):
                continue
            if metadata.get("kind") != AGGREGATE_KIND:
                continue
            counters = metadata.get("counters")
            if not isinstance(counters, Mapping):
                continue
            delta = AggregateDelta.from_dict(counters)
            merged = merge_aggregate_deltas(merged, delta)
            buckets += 1
            stamp = metadata.get("updated_at")
            if isinstance(stamp, str) and (
                updated_at is None or stamp > updated_at
            ):
                updated_at = stamp
        return AggregateSnapshot(
            buckets=buckets, updated_at=updated_at, delta=merged
        )


class GeneralReflection:
    """Общая рефлексия: принимает ТОЛЬКО AggregateSnapshot."""

    def __init__(
        self, config: Any, *, clock: TimeProvider | None = None
    ) -> None:
        self.config = config
        self.clock = clock or SystemTimeProvider()

    def run(
        self, snapshot: AggregateSnapshot, *, now: datetime | None = None
    ) -> GeneralReport:
        if not isinstance(snapshot, AggregateSnapshot):
            raise TypeError(
                "GeneralReflection.run requires AggregateSnapshot"
            )
        if now is not None:
            require_aware(now)
        delta = snapshot.delta
        raw = delta.to_dict()
        totals = {
            name: int(raw[name]) for name in AggregateDelta.SCALAR_FIELDS
        }
        ratios: dict[str, float] = {}
        total_claims = int(delta.claims_total)
        if total_claims > 0:
            for name in (
                "claims_supported",
                "claims_unsupported",
                "claims_contradicted",
                "claims_stale",
                "claims_soft",
                "claims_dropped",
                "claims_unverified",
            ):
                ratios[name] = round(
                    int(getattr(delta, name)) / total_claims, 4
                )
        epistemic_total = (
            int(delta.epistemic_know)
            + int(delta.epistemic_suppose)
            + int(delta.epistemic_unknown)
        )
        if epistemic_total > 0:
            for name in (
                "epistemic_know",
                "epistemic_suppose",
                "epistemic_unknown",
            ):
                ratios[name] = round(
                    int(getattr(delta, name)) / epistemic_total, 4
                )
        top_relation_code: str | None = None
        if delta.relation_counts:
            ordered = sorted(
                delta.relation_counts, key=lambda pair: (-pair[1], pair[0])
            )
            if ordered and ordered[0][1] > 0:
                top_relation_code = ordered[0][0]
        return GeneralReport(
            buckets=int(snapshot.buckets),
            bucket_updated_at=snapshot.updated_at,
            totals=totals,
            ratios=ratios,
            top_relation_code=top_relation_code,
            event_id=None,
        )


def record_reflection_aggregate(
    storage_or_graph: Any,
    delta: AggregateDelta,
    *,
    config: Any | None = None,
    now: datetime | None = None,
) -> Node:
    cfg = config or load_config()
    return AggregateStore(storage_or_graph, cfg).record(delta, now=now)


def load_aggregate_snapshot(
    storage_or_graph: Any, *, config: Any | None = None
) -> AggregateSnapshot:
    cfg = config or load_config()
    return AggregateStore(storage_or_graph, cfg).snapshot()


def run_general_reflection(
    storage_or_graph: Any,
    config: Any,
    *,
    now: datetime | None = None,
) -> GeneralReport:
    moment = require_aware(
        now if now is not None else SystemTimeProvider().now()
    )
    snapshot = load_aggregate_snapshot(storage_or_graph, config=config)
    report = GeneralReflection(config).run(snapshot, now=moment)
    if not config.reflection.general_enabled:
        return report
    graph = _system_graph(storage_or_graph)
    metadata = {
        "schema": GENERAL_SCHEMA,
        "kind": GENERAL_KIND,
        "service": True,
        "source": _AGGREGATE_SOURCE,
        "owner_id": None,
        "scope": SCOPE_GLOBAL,
        "origin": ORIGIN_INFERRED,
        "buckets": int(report.buckets),
        "bucket_updated_at": report.bucket_updated_at,
        "totals": dict(report.totals),
        "ratios": dict(report.ratios),
        "top_relation_code": report.top_relation_code,
        "updated_at": moment.isoformat(),
    }
    existing = graph.find_node(GENERAL_NODE_NAME, NodeType.EVENT, None)
    if (
        existing is not None
        and existing.owner_id is None
        and existing.scope == SCOPE_GLOBAL
        and (existing.metadata or {}).get("kind") == GENERAL_KIND
    ):
        existing.metadata.clear()
        existing.metadata.update(metadata)
        graph.storage.save_node(existing)
        node = existing
    else:
        node = Node(
            GENERAL_NODE_NAME,
            NodeType.EVENT,
            metadata=metadata,
            owner_id=None,
            scope=SCOPE_GLOBAL,
            origin=ORIGIN_INFERRED,
            confidence=1.0,
        )
        node = graph.add_node(node)
    return replace(report, event_id=str(node.id))


__all__ = [
    "AGGREGATE_NODE_NAME",
    "GENERAL_NODE_NAME",
    "AggregateStore",
    "GeneralReflection",
    "build_aggregate_delta",
    "record_reflection_aggregate",
    "load_aggregate_snapshot",
    "run_general_reflection",
]
