"""Блок 0.7: чистые модели и правила рефлексии v1 (гештальты, зуд, агрегаты).

Модуль не импортирует ``graph``/``dialogue``/``storage``/``tracing``/
``learning`` и не читает часы/диск/сеть. Только stdlib, dataclasses,
typing и hashlib.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

GESTALT_SCHEMA = "griga.gestalt.v1"
GESTALT_KIND = "gestalt"
GESTALT_SOURCE = "gestalt"
DREAM_SCHEMA = "griga.dream_replay.v1"
DREAM_KIND = "dream_replay"
DREAM_SOURCE = "dream_replay"
AGGREGATE_SCHEMA = "griga.reflection_aggregate.v1"
AGGREGATE_KIND = "reflection_aggregate"
GENERAL_SCHEMA = "griga.general_reflection.v1"
GENERAL_KIND = "general_reflection"
MOMENT_SOURCE = "reflection_moment"

VALID_GESTALT_STATUSES = frozenset({"open", "closed"})
VALID_GESTALT_CLOSE_REASONS = frozenset({"resolved", "confirmed"})
VALID_GESTALT_SOURCE_KINDS = frozenset({"answer_trace", "reflection", "dream"})
UNRESOLVED_VERDICTS = frozenset(
    {"unsupported", "contradicted", "unverified", "dropped"}
)
RESOLVED_VERDICTS = frozenset({"supported", "soft"})

# Коды RelationType (схемные строки) и «—» для неизвестной связи.
VALID_RELATION_CODES = frozenset(
    {
        "is_a",
        "part_of",
        "has_property",
        "related_to",
        "synonym_of",
        "causes",
        "can",
        "cannot",
        "works_as",
        "works_in",
        "includes",
        "excludes",
        "—",
    }
)

_UNKNOWN_RELATION = "—"


def require_aware(now: Any) -> datetime:
    """Проверяет, что момент — timezone-aware datetime."""
    if (
        not isinstance(now, datetime)
        or now.tzinfo is None
        or now.utcoffset() is None
    ):
        raise ValueError("now must be timezone-aware")
    return now


def _gestalt_invalid(key: str) -> ValueError:
    return ValueError(f"gestalt metadata is invalid: {key}")


def _aggregate_invalid(key: str) -> ValueError:
    return ValueError(f"aggregate metadata is invalid: {key}")


def _parse_iso(value: Any, key: str, *, error_factory: Any = _gestalt_invalid) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise error_factory(key)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise error_factory(key) from exc
    return parsed


def _parse_optional_iso(
    value: Any, key: str, *, error_factory: Any = _gestalt_invalid
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise error_factory(key)
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise error_factory(key) from exc
    return value


@dataclass(frozen=True)
class Gestalt:
    gestalt_id: str
    owner_id: uuid.UUID
    dedup_key: str
    status: str
    claim_hashes: tuple[str, ...] = ()
    edge_ids: tuple[uuid.UUID, ...] = ()
    node_ids: tuple[uuid.UUID, ...] = ()
    relation: str = _UNKNOWN_RELATION
    source_kind: str = "answer_trace"
    tension: float = 1.0
    occurrences: int = 1
    session_id: str = ""
    turn_id: int = 0
    last_seen_ref: str = ""
    opened_at: str = ""
    last_seen_at: str = ""
    closed_at: str | None = None
    closed_reason: str | None = None
    reviews: int = 0
    last_reviewed_at: str | None = None

    def to_metadata(self) -> dict[str, Any]:
        return {
            "schema": GESTALT_SCHEMA,
            "kind": GESTALT_KIND,
            "source": GESTALT_SOURCE,
            "service": False,
            "owner_id": str(self.owner_id),
            "session_id": self.session_id,
            "scope": "user",
            "gestalt_id": self.gestalt_id,
            "dedup_key": self.dedup_key,
            "status": self.status,
            "claim_hashes": list(self.claim_hashes),
            "edge_ids": [str(item) for item in self.edge_ids],
            "node_ids": [str(item) for item in self.node_ids],
            "relation": self.relation,
            "source_kind": self.source_kind,
            "tension": float(self.tension),
            "occurrences": int(self.occurrences),
            "last_seen_ref": self.last_seen_ref,
            "turn_id": int(self.turn_id),
            "opened_at": self.opened_at,
            "last_seen_at": self.last_seen_at,
            "closed_at": self.closed_at,
            "closed_reason": self.closed_reason,
            "reviews": int(self.reviews),
            "last_reviewed_at": self.last_reviewed_at,
        }

    @classmethod
    def from_metadata(cls, metadata: Mapping[str, Any]) -> "Gestalt":
        if not isinstance(metadata, Mapping):
            raise _gestalt_invalid("metadata")
        if metadata.get("schema") != GESTALT_SCHEMA:
            raise _gestalt_invalid("schema")
        if metadata.get("kind") != GESTALT_KIND:
            raise _gestalt_invalid("kind")
        if metadata.get("source") != GESTALT_SOURCE:
            raise _gestalt_invalid("source")
        if metadata.get("service") is not False:
            raise _gestalt_invalid("service")
        if metadata.get("scope") != "user":
            raise _gestalt_invalid("scope")
        raw_owner = metadata.get("owner_id")
        try:
            if isinstance(raw_owner, uuid.UUID):
                owner_id = raw_owner
            elif isinstance(raw_owner, str) and raw_owner.strip():
                owner_id = uuid.UUID(raw_owner)
            else:
                raise _gestalt_invalid("owner_id")
        except ValueError as exc:
            if str(exc).startswith("gestalt metadata is invalid:"):
                raise
            raise _gestalt_invalid("owner_id") from exc
        session_id = metadata.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            raise _gestalt_invalid("session_id")
        gestalt_id = metadata.get("gestalt_id")
        if not isinstance(gestalt_id, str) or not gestalt_id.strip():
            raise _gestalt_invalid("gestalt_id")
        dedup_key = metadata.get("dedup_key")
        if not isinstance(dedup_key, str) or not dedup_key.strip():
            raise _gestalt_invalid("dedup_key")
        status = metadata.get("status")
        if status not in VALID_GESTALT_STATUSES:
            raise _gestalt_invalid("status")
        raw_hashes = metadata.get("claim_hashes", ())
        if not isinstance(raw_hashes, (list, tuple)) or not all(
            isinstance(item, str) for item in raw_hashes
        ):
            raise _gestalt_invalid("claim_hashes")
        claim_hashes = tuple(raw_hashes)
        raw_edges = metadata.get("edge_ids", ())
        raw_nodes = metadata.get("node_ids", ())
        if not isinstance(raw_edges, (list, tuple)):
            raise _gestalt_invalid("edge_ids")
        if not isinstance(raw_nodes, (list, tuple)):
            raise _gestalt_invalid("node_ids")
        try:
            edge_ids = tuple(uuid.UUID(str(item)) for item in raw_edges)
            node_ids = tuple(uuid.UUID(str(item)) for item in raw_nodes)
        except (ValueError, TypeError) as exc:
            raise _gestalt_invalid("edge_ids") from exc
        relation = metadata.get("relation")
        if not isinstance(relation, str) or not relation:
            raise _gestalt_invalid("relation")
        source_kind = metadata.get("source_kind")
        if source_kind not in VALID_GESTALT_SOURCE_KINDS:
            raise _gestalt_invalid("source_kind")
        raw_tension = metadata.get("tension")
        if (
            isinstance(raw_tension, bool)
            or not isinstance(raw_tension, (int, float))
            or float(raw_tension) < 0.0
        ):
            raise _gestalt_invalid("tension")
        occurrences = metadata.get("occurrences")
        if (
            isinstance(occurrences, bool)
            or not isinstance(occurrences, int)
            or occurrences < 1
        ):
            raise _gestalt_invalid("occurrences")
        turn_id = metadata.get("turn_id")
        if isinstance(turn_id, bool) or not isinstance(turn_id, int):
            raise _gestalt_invalid("turn_id")
        reviews = metadata.get("reviews", 0)
        if (
            isinstance(reviews, bool)
            or not isinstance(reviews, int)
            or reviews < 0
        ):
            raise _gestalt_invalid("reviews")
        last_seen_ref = metadata.get("last_seen_ref", "")
        if not isinstance(last_seen_ref, str):
            raise _gestalt_invalid("last_seen_ref")
        opened_raw = metadata.get("opened_at")
        _parse_iso(opened_raw, "opened_at")
        last_seen_at = metadata.get("last_seen_at")
        _parse_iso(last_seen_at, "last_seen_at")
        closed_at = _parse_optional_iso(metadata.get("closed_at"), "closed_at")
        closed_reason = metadata.get("closed_reason")
        if closed_reason is not None:
            if closed_reason not in VALID_GESTALT_CLOSE_REASONS:
                raise _gestalt_invalid("closed_reason")
        last_reviewed_at = _parse_optional_iso(
            metadata.get("last_reviewed_at"), "last_reviewed_at"
        )
        return cls(
            gestalt_id=gestalt_id,
            owner_id=owner_id,
            dedup_key=dedup_key,
            status=str(status),
            claim_hashes=claim_hashes,
            edge_ids=edge_ids,
            node_ids=node_ids,
            relation=relation,
            source_kind=str(source_kind),
            tension=float(raw_tension),
            occurrences=int(occurrences),
            session_id=session_id,
            turn_id=int(turn_id),
            last_seen_ref=last_seen_ref,
            opened_at=opened_raw,
            last_seen_at=str(last_seen_at),
            closed_at=closed_at,
            closed_reason=closed_reason,
            reviews=int(reviews),
            last_reviewed_at=last_reviewed_at,
        )


@dataclass(frozen=True)
class MomentReport:
    opened: tuple[str, ...] = ()
    updated: tuple[str, ...] = ()
    closed: tuple[str, ...] = ()
    skipped: bool = False
    reason: str = ""
    # Счётчик отказов по лимиту max_open_gestalts (включая переоткрытие).
    capped: int = 0


@dataclass(frozen=True)
class BackgroundReport:
    checked_sessions: int = 0
    idle_sessions: tuple[str, ...] = ()
    replayed_sessions: tuple[str, ...] = ()
    skipped: bool = False
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class DreamReport:
    owner_id: str
    session_id: str
    reason: str
    traces: int = 0
    claims_reviewed: int = 0
    gestalts_opened: int = 0
    gestalts_closed: int = 0
    edges_reinforced: int = 0
    edges_softened: int = 0
    event_id: str | None = None
    skipped_excluded: int = 0


@dataclass(frozen=True)
class AggregateDelta:
    turns: int = 0
    claims_total: int = 0
    claims_supported: int = 0
    claims_unsupported: int = 0
    claims_contradicted: int = 0
    claims_stale: int = 0
    claims_soft: int = 0
    claims_dropped: int = 0
    claims_unverified: int = 0
    epistemic_know: int = 0
    epistemic_suppose: int = 0
    epistemic_unknown: int = 0
    gestalts_opened: int = 0
    gestalts_closed: int = 0
    gestalts_resolved: int = 0
    gestalts_confirmed: int = 0
    dream_runs: int = 0
    edges_reinforced: int = 0
    edges_softened: int = 0
    verdict_counts: tuple[tuple[str, int], ...] = ()
    relation_counts: tuple[tuple[str, int], ...] = ()

    SCALAR_FIELDS: tuple[str, ...] = (
        "turns",
        "claims_total",
        "claims_supported",
        "claims_unsupported",
        "claims_contradicted",
        "claims_stale",
        "claims_soft",
        "claims_dropped",
        "claims_unverified",
        "epistemic_know",
        "epistemic_suppose",
        "epistemic_unknown",
        "gestalts_opened",
        "gestalts_closed",
        "gestalts_resolved",
        "gestalts_confirmed",
        "dream_runs",
        "edges_reinforced",
        "edges_softened",
    )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            name: int(getattr(self, name)) for name in self.SCALAR_FIELDS
        }
        data["verdict_counts"] = [
            [str(name), int(value)] for name, value in self.verdict_counts
        ]
        data["relation_counts"] = [
            [str(name), int(value)] for name, value in self.relation_counts
        ]
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AggregateDelta":
        if not isinstance(data, Mapping):
            raise _aggregate_invalid("metadata")
        values: dict[str, int] = {}
        for name in cls.SCALAR_FIELDS:
            raw = data.get(name, 0)
            if (
                isinstance(raw, bool)
                or not isinstance(raw, int)
                or raw < 0
            ):
                raise _aggregate_invalid(name)
            values[name] = raw
        verdict_counts = _parse_counts(
            data.get("verdict_counts", ()), "verdict_counts"
        )
        relation_counts = _parse_counts(
            data.get("relation_counts", ()), "relation_counts"
        )
        return cls(
            **values,
            verdict_counts=verdict_counts,
            relation_counts=relation_counts,
        )


def _parse_counts(value: Any, key: str) -> tuple[tuple[str, int], ...]:
    if not isinstance(value, (list, tuple)):
        raise _aggregate_invalid(key)
    result: list[tuple[str, int]] = []
    for item in value:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise _aggregate_invalid(key)
        name, count = item
        if not isinstance(name, str) or not name:
            raise _aggregate_invalid(key)
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            raise _aggregate_invalid(key)
        result.append((name, int(count)))
    return tuple(result)


@dataclass(frozen=True)
class AggregateSnapshot:
    buckets: int = 0
    updated_at: str | None = None
    delta: AggregateDelta = field(default_factory=AggregateDelta)


@dataclass(frozen=True)
class GeneralReport:
    buckets: int = 0
    bucket_updated_at: str | None = None
    totals: dict[str, int] = field(default_factory=dict)
    ratios: dict[str, float] = field(default_factory=dict)
    top_relation_code: str | None = None
    event_id: str | None = None
    skipped: bool = False
    reason: str = ""


# --- чистые функции -----------------------------------------------------


def gestalt_dedup_key(
    *,
    claim_hashes: Iterable[str] = (),
    edge_ids: Iterable[uuid.UUID] = (),
    node_ids: Iterable[uuid.UUID] = (),
    relation: str = _UNKNOWN_RELATION,
    fallback_code: str = "",
) -> str:
    """Opaque-ключ гештальта: только хэши/id/код отношения, без текста/лемм."""
    claims = sorted(str(item) for item in claim_hashes if item)
    if claims:
        material = "claims:" + ",".join(claims)
    else:
        edges = sorted(str(item) for item in edge_ids if item is not None)
        if edges:
            material = "edges:" + ",".join(edges)
        else:
            nodes = sorted(str(item) for item in node_ids if item is not None)
            if nodes:
                material = f"nodes:{','.join(nodes)}:{relation}"
            elif fallback_code:
                material = f"code:{fallback_code}:{relation}"
            else:
                material = f"relation:{relation}"
    return "sha256:" + hashlib.sha256(material.encode("utf-8")).hexdigest()


def gestalt_opaque_id(owner_id: uuid.UUID, dedup_key: str) -> str:
    """Opaque-id гештальта: sha256("gestalt:<owner>:<dedup_key>")."""
    material = f"gestalt:{owner_id}:{dedup_key}"
    return "sha256:" + hashlib.sha256(material.encode("utf-8")).hexdigest()


def itch_score(
    gestalt: Gestalt, *, now: datetime, config: Any
) -> float:
    """Вычисляемый «зуд» (Зейгарник) открытого гештальта.

    Не пишется в metadata. При naive ``now`` — ValueError.
    """
    moment = require_aware(now)
    if gestalt.status != "open":
        return 0.0
    opened = datetime.fromisoformat(gestalt.opened_at)
    if opened.tzinfo is None:
        opened = opened.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (moment - opened).total_seconds() / 3600.0)
    reflection = config.reflection
    capped_age = min(age_hours, float(reflection.itch_age_cap_hours))
    capped_occ = min(max(0, int(gestalt.occurrences)), 12)
    score = (
        float(gestalt.tension) * float(reflection.itch_tension_weight)
        + capped_occ * float(reflection.itch_occurrence_weight)
        + capped_age * float(reflection.itch_age_weight)
    )
    return round(max(0.0, score), 6)


def decide_priority(
    gestalts: Iterable[Gestalt], *, now: datetime, config: Any
) -> list[tuple[float, Gestalt]]:
    """Простое правило «Гриша сам решает, что важнее»: сортировка по зуду."""
    moment = require_aware(now)
    scored = [
        (itch_score(item, now=moment, config=config), item)
        for item in gestalts
        if item.status == "open"
    ]
    scored.sort(
        key=lambda pair: (-pair[0], pair[1].opened_at, pair[1].gestalt_id)
    )
    return scored


def should_act(top: tuple[float, Gestalt] | None, *, config: Any) -> bool:
    return top is not None and top[0] >= float(
        config.reflection.priority_threshold
    )


def should_run_dream(
    open_gestalts: Sequence[Gestalt],
    trace_count: int,
    *,
    now: datetime,
    config: Any,
) -> bool:
    reflection = config.reflection
    if not reflection.enabled or not reflection.dream_enabled:
        return False
    if len(open_gestalts) < int(reflection.dream_min_open_gestalts):
        return False
    if int(trace_count) <= 0:
        return False
    top = decide_priority(open_gestalts, now=now, config=config)
    top_item = top[0] if top else None
    return should_act(top_item, config=config)


# --- агрегаты -----------------------------------------------------------


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _as_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value


def _epistemic_dict(trace: Any) -> dict[str, int]:
    raw = _attr(trace, "epistemic_counts", None)
    result = {"know": 0, "suppose": 0, "unknown": 0}
    if isinstance(raw, Mapping):
        for key in result:
            value = raw.get(key, 0)
            if (
                isinstance(value, int)
                and not isinstance(value, bool)
                and value >= 0
            ):
                result[key] = value
        return result
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                key, value = item
                if key in result and (
                    isinstance(value, int)
                    and not isinstance(value, bool)
                    and value >= 0
                ):
                    result[str(key)] = value
    return result


def build_aggregate_delta(
    *,
    turns: int = 0,
    traces: Sequence[Any] = (),
    moment_reports: Sequence[MomentReport] = (),
    dream_reports: Sequence[DreamReport] = (),
    closed_gestalts: Sequence[Gestalt] = (),
) -> AggregateDelta:
    """Чистая функция: суммирует только счётчики/коды (без id/имён/текста)."""
    claims_total = 0
    claims_supported = 0
    claims_unsupported = 0
    claims_contradicted = 0
    claims_stale = 0
    claims_soft = 0
    claims_dropped = 0
    claims_unverified = 0
    epistemic_know = 0
    epistemic_suppose = 0
    epistemic_unknown = 0
    verdict_counts: dict[str, int] = {}
    relation_counts: dict[str, int] = {}

    for trace in traces:
        if trace is None:
            continue
        claims = list(_attr(trace, "claims", ()) or ())
        total = _as_int(_attr(trace, "claims_total", None), len(claims))
        if total < len(claims):
            total = len(claims)
        claims_total += total
        complete = bool(claims) and total == len(claims)
        if complete:
            local: dict[str, int] = {}
            for claim in claims:
                verdict = str(_attr(claim, "verdict", "unknown") or "unknown")
                local[verdict] = local.get(verdict, 0) + 1
                verdict_counts[verdict] = verdict_counts.get(verdict, 0) + 1
                relation = str(_attr(claim, "relation", _UNKNOWN_RELATION) or "")
                if relation not in VALID_RELATION_CODES:
                    relation = _UNKNOWN_RELATION
                relation_counts[relation] = relation_counts.get(relation, 0) + 1
            claims_supported += local.get("supported", 0)
            claims_soft += local.get("soft", 0)
            claims_unsupported += local.get("unsupported", 0)
            claims_contradicted += local.get("contradicted", 0)
            claims_stale += local.get("stale", 0)
            claims_dropped += local.get("dropped", 0)
            claims_unverified += local.get("unverified", 0)
        else:
            supported_raw = _as_int(_attr(trace, "claims_supported", 0), 0)
            soft = _as_int(_attr(trace, "claims_soft", 0), 0)
            contradicted = _as_int(
                _attr(trace, "claims_contradicted", 0), 0
            )
            stale = _as_int(_attr(trace, "claims_stale", 0), 0)
            dropped = _as_int(_attr(trace, "claims_dropped", 0), 0)
            unsupported_raw = _as_int(
                _attr(trace, "claims_unsupported", 0), 0
            )
            unverified = 0
            for claim in claims:
                verdict = str(_attr(claim, "verdict", "") or "")
                if verdict == "unverified":
                    unverified += 1
                if verdict:
                    verdict_counts[verdict] = (
                        verdict_counts.get(verdict, 0) + 1
                    )
                relation = str(_attr(claim, "relation", _UNKNOWN_RELATION) or "")
                if relation not in VALID_RELATION_CODES:
                    relation = _UNKNOWN_RELATION
                relation_counts[relation] = relation_counts.get(relation, 0) + 1
            supported = max(0, supported_raw - soft)
            unsupported = max(
                0,
                unsupported_raw - contradicted - dropped - unverified,
            )
            claims_supported += supported
            claims_soft += soft
            claims_contradicted += contradicted
            claims_stale += stale
            claims_dropped += dropped
            claims_unverified += unverified
            claims_unsupported += unsupported
            if not claims:
                for name, value in (
                    ("supported", supported),
                    ("soft", soft),
                    ("unsupported", unsupported),
                    ("contradicted", contradicted),
                    ("stale", stale),
                    ("dropped", dropped),
                    ("unverified", unverified),
                ):
                    if value:
                        verdict_counts[name] = (
                            verdict_counts.get(name, 0) + value
                        )
        epistemic = _epistemic_dict(trace)
        epistemic_know += epistemic["know"]
        epistemic_suppose += epistemic["suppose"]
        epistemic_unknown += epistemic["unknown"]

    gestalts_opened = 0
    gestalts_closed = 0
    for report in moment_reports:
        if report is None:
            continue
        gestalts_opened += len(report.opened)
        gestalts_closed += len(report.closed)

    dream_runs = 0
    edges_reinforced = 0
    edges_softened = 0
    for report in dream_reports:
        if report is None:
            continue
        dream_runs += 1
        gestalts_opened += int(getattr(report, "gestalts_opened", 0) or 0)
        gestalts_closed += int(getattr(report, "gestalts_closed", 0) or 0)
        edges_reinforced += int(
            getattr(report, "edges_reinforced", 0) or 0
        )
        edges_softened += int(getattr(report, "edges_softened", 0) or 0)

    gestalts_resolved = 0
    gestalts_confirmed = 0
    for gestalt in closed_gestalts:
        if gestalt is None:
            continue
        if gestalt.closed_reason == "resolved":
            gestalts_resolved += 1
        elif gestalt.closed_reason == "confirmed":
            gestalts_confirmed += 1

    return AggregateDelta(
        turns=max(0, int(turns)),
        claims_total=claims_total,
        claims_supported=claims_supported,
        claims_unsupported=claims_unsupported,
        claims_contradicted=claims_contradicted,
        claims_stale=claims_stale,
        claims_soft=claims_soft,
        claims_dropped=claims_dropped,
        claims_unverified=claims_unverified,
        epistemic_know=epistemic_know,
        epistemic_suppose=epistemic_suppose,
        epistemic_unknown=epistemic_unknown,
        gestalts_opened=gestalts_opened,
        gestalts_closed=gestalts_closed,
        gestalts_resolved=gestalts_resolved,
        gestalts_confirmed=gestalts_confirmed,
        dream_runs=dream_runs,
        edges_reinforced=edges_reinforced,
        edges_softened=edges_softened,
        verdict_counts=tuple(sorted(verdict_counts.items())),
        relation_counts=tuple(sorted(relation_counts.items())),
    )


def merge_aggregate_deltas(
    first: AggregateDelta, second: AggregateDelta
) -> AggregateDelta:
    """Складывает два дельта-снимка (только счётчики/коды)."""
    values: dict[str, int] = {}
    for name in AggregateDelta.SCALAR_FIELDS:
        values[name] = int(getattr(first, name)) + int(
            getattr(second, name)
        )
    verdicts: dict[str, int] = {}
    for source in (first.verdict_counts, second.verdict_counts):
        for name, value in source:
            verdicts[name] = verdicts.get(name, 0) + int(value)
    relations: dict[str, int] = {}
    for source in (first.relation_counts, second.relation_counts):
        for name, value in source:
            relations[name] = relations.get(name, 0) + int(value)
    return AggregateDelta(
        **values,
        verdict_counts=tuple(sorted(verdicts.items())),
        relation_counts=tuple(sorted(relations.items())),
    )
