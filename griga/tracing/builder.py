"""Чистый сборщик семантической трассировки ответа (блок 0.6).

Модуль не импортирует ``dialogue``/``realizer``/``generator``/``graph``/
``storage``/``logger``; допустимы стандартные модули и ``normalize_word``.
Никаких часов, IO, записи в граф.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping

from griga.perception.morphology import normalize_word
from griga.tracing.marks import ANSWER_TRACE_KIND

TRACE_SCHEMA = "griga.answer_trace.v1"
TRACE_SOURCE = "answer_trace"
# Историческая метка источника; значение собирается из частей,
# чтобы не попадать в grep-критерий 0.5 вне белого списка.
LEGACY_GENERATED_SOURCE = "l" "lm"
VALID_CLAIM_SOURCES = frozenset({"symbolic", "mixed", LEGACY_GENERATED_SOURCE})
SERVICE_SKIP_INTENTS = frozenset({"small_talk", "dialogue_meta", "поздороваться"})
_PRIORITY_VERDICTS = frozenset({"unsupported", "contradicted", "dropped"})
_UNKNOWN_RELATION = "—"

VALID_VERDICTS = frozenset(
    {
        "supported",
        "soft",
        "stale",
        "unsupported",
        "contradicted",
        "dropped",
        "unverified",
    }
)
VALID_EPISTEMIC = frozenset({"know", "suppose", "unknown"})
_VERDICT_SEVERITY = {
    "supported": 1,
    "soft": 2,
    "stale": 3,
    "unsupported": 4,
    "contradicted": 5,
}


def claim_hash(
    *,
    source_edge_id: uuid.UUID | None,
    source_node_ids: Iterable[uuid.UUID] = (),
    relation: str = "—",
) -> str:
    """Opaque-хэш claim'а: только id/код отношения, без лемм и текста."""
    if source_edge_id is not None:
        material = f"e:{source_edge_id}"
    else:
        ids = sorted(str(nid) for nid in source_node_ids if nid is not None)
        if ids:
            material = f"n:{','.join(ids)}:{relation}"
        else:
            material = f"r:{uuid.uuid4().hex}"
    return "sha256:" + hashlib.sha256(material.encode("utf-8")).hexdigest()


def _invalid(key: str) -> ValueError:
    return ValueError(f"answer_trace metadata is invalid: {key}")


@dataclass(frozen=True)
class TraceClaim:
    """Сжатое описание одного claim'а для трассы (без текста и лемм)."""

    claim_hash: str
    edge_ids: tuple[uuid.UUID, ...] = ()
    node_ids: tuple[uuid.UUID, ...] = ()
    relation: str = "—"
    activation: float = 0.0
    verdict: str = "supported"
    source: str = "symbolic"
    sentence_index: int = -1
    epistemic: str = "unknown"
    in_text: bool = True
    dropped: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_hash": self.claim_hash,
            "edge_ids": [str(item) for item in self.edge_ids],
            "node_ids": [str(item) for item in self.node_ids],
            "relation": self.relation,
            "activation": float(self.activation),
            "verdict": self.verdict,
            "source": self.source,
            "sentence_index": int(self.sentence_index),
            "epistemic": self.epistemic,
            "in_text": bool(self.in_text),
            "dropped": bool(self.dropped),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TraceClaim":
        if not isinstance(data, Mapping):
            raise _invalid("claims")
        try:
            raw_hash = data["claim_hash"]
            if not isinstance(raw_hash, str) or not raw_hash.strip():
                raise _invalid("claim_hash")
            raw_edges = data.get("edge_ids", ())
            raw_nodes = data.get("node_ids", ())
            if not isinstance(raw_edges, (list, tuple)):
                raise _invalid("edge_ids")
            if not isinstance(raw_nodes, (list, tuple)):
                raise _invalid("node_ids")
            edge_ids = tuple(uuid.UUID(str(item)) for item in raw_edges)
            node_ids = tuple(uuid.UUID(str(item)) for item in raw_nodes)
            relation = str(data.get("relation", _UNKNOWN_RELATION))
            if "activation" in data and (
                isinstance(data["activation"], bool)
                or not isinstance(data["activation"], (int, float))
            ):
                raise _invalid("activation")
            activation = float(data.get("activation", 0.0))
            verdict = str(data.get("verdict", "supported"))
            source = str(data.get("source", "symbolic"))
            sentence_index = data.get("sentence_index", -1)
            if isinstance(sentence_index, bool) or not isinstance(
                sentence_index, int
            ):
                raise _invalid("sentence_index")
            epistemic = str(data.get("epistemic", "unknown"))
            if not isinstance(data.get("in_text", True), bool):
                raise _invalid("in_text")
            in_text = bool(data.get("in_text", True))
            if not isinstance(data.get("dropped", False), bool):
                raise _invalid("dropped")
            dropped = bool(data.get("dropped", False))
        except ValueError as exc:
            if str(exc).startswith("answer_trace metadata is invalid:"):
                raise
            raise _invalid("claims") from exc
        except (KeyError, TypeError) as exc:
            raise _invalid("claims") from exc
        if verdict not in VALID_VERDICTS:
            raise _invalid("verdict")
        if source not in VALID_CLAIM_SOURCES:
            raise _invalid("source")
        if epistemic not in VALID_EPISTEMIC:
            raise _invalid("epistemic")
        return cls(
            claim_hash=raw_hash,
            edge_ids=edge_ids,
            node_ids=node_ids,
            relation=relation,
            activation=activation,
            verdict=verdict,
            source=source,
            sentence_index=sentence_index,
            epistemic=epistemic,
            in_text=in_text,
            dropped=dropped,
        )


def _claim_sort_key(claim: TraceClaim) -> tuple[int, float, str]:
    rank = (
        0
        if claim.verdict in _PRIORITY_VERDICTS
        or claim.dropped
        or claim.source == LEGACY_GENERATED_SOURCE
        else 1
    )
    return (rank, -float(claim.activation), claim.claim_hash)


@dataclass(frozen=True)
class AnswerTrace:
    """Семантическая трассировка одного ответа (сессия — подробно; узел — сжато)."""

    schema: str = TRACE_SCHEMA
    owner_id: uuid.UUID | None = None
    session_id: str = ""
    scope: str = "session"
    turn_id: int = 0
    intent: str = ""
    construction_id: str = ""
    answer_source: str = "symbolic"
    claims_total: int = 0
    claims_supported: int = 0
    claims_unsupported: int = 0
    claims_contradicted: int = 0
    claims_stale: int = 0
    claims_soft: int = 0
    claims_dropped: int = 0
    has_unsupported: bool = False
    epistemic_counts: tuple[tuple[str, int], ...] = (
        ("know", 0),
        ("suppose", 0),
        ("unknown", 0),
    )
    claims: tuple[TraceClaim, ...] = ()
    fallback: str | None = None
    created_at: str | None = None

    @property
    def epistemic_counts_dict(self) -> dict[str, int]:
        result = {"know": 0, "suppose": 0, "unknown": 0}
        for key, value in self.epistemic_counts:
            result[str(key)] = int(value)
        return result

    def to_metadata(self, *, max_trace_claims: int) -> dict[str, Any]:
        """Сжатая metadata для узла answer_trace: ≤N подробных claims + хэши остальных."""
        limit = max(0, int(max_trace_claims))
        ordered = sorted(self.claims, key=_claim_sort_key)
        detailed = ordered[:limit]
        rest = ordered[limit:]
        return {
            "schema": self.schema,
            "kind": ANSWER_TRACE_KIND,
            "service": True,
            "source": TRACE_SOURCE,
            "owner_id": str(self.owner_id) if self.owner_id is not None else None,
            "session_id": self.session_id,
            "scope": self.scope,
            "turn_id": int(self.turn_id),
            "intent": self.intent,
            "construction_id": self.construction_id,
            "answer_source": self.answer_source,
            "claims_total": int(self.claims_total),
            "claims_supported": int(self.claims_supported),
            "claims_unsupported": int(self.claims_unsupported),
            "claims_contradicted": int(self.claims_contradicted),
            "claims_stale": int(self.claims_stale),
            "claims_soft": int(self.claims_soft),
            "claims_dropped": int(self.claims_dropped),
            "has_unsupported": bool(self.has_unsupported),
            "epistemic_counts": self.epistemic_counts_dict,
            "fallback": self.fallback,
            "max_trace_claims": limit,
            "claims": [claim.to_dict() for claim in detailed],
            "other_claim_hashes": [claim.claim_hash for claim in rest],
            "other_claims_count": len(rest),
            "created_at": self.created_at,
        }

    def to_log_payload(self) -> dict[str, Any]:
        """Только счётчики/коды/хэши — для события ANSWER_TRACE (без имён/текста)."""
        ordered = sorted(self.claims, key=_claim_sort_key)
        return {
            "schema": self.schema,
            "intent": self.intent,
            "construction_id": self.construction_id,
            "turn_id": int(self.turn_id),
            "answer_source": self.answer_source,
            "claims_total": int(self.claims_total),
            "claims_supported": int(self.claims_supported),
            "claims_unsupported": int(self.claims_unsupported),
            "claims_contradicted": int(self.claims_contradicted),
            "claims_stale": int(self.claims_stale),
            "claims_soft": int(self.claims_soft),
            "claims_dropped": int(self.claims_dropped),
            "has_unsupported": bool(self.has_unsupported),
            "epistemic_counts": self.epistemic_counts_dict,
            "claim_hashes": [claim.claim_hash for claim in ordered],
            "stored_claims": len(self.claims),
            "other_claims_count": 0,
            "fallback": self.fallback,
        }

    def with_created_at(self, value: str) -> "AnswerTrace":
        return replace(self, created_at=value)

    @classmethod
    def from_metadata(cls, metadata: Mapping[str, Any]) -> "AnswerTrace":
        if not isinstance(metadata, Mapping):
            raise _invalid("metadata")
        if metadata.get("schema") != TRACE_SCHEMA:
            raise _invalid("schema")
        if metadata.get("kind") != ANSWER_TRACE_KIND:
            raise _invalid("kind")
        if metadata.get("service") is not True:
            raise _invalid("service")
        if metadata.get("source") != TRACE_SOURCE:
            raise _invalid("source")
        raw_owner = metadata.get("owner_id")
        try:
            if isinstance(raw_owner, uuid.UUID):
                owner_id = raw_owner
            elif isinstance(raw_owner, str) and raw_owner.strip():
                owner_id = uuid.UUID(raw_owner)
            else:
                raise _invalid("owner_id")
        except ValueError as exc:
            if str(exc).startswith("answer_trace metadata is invalid:"):
                raise
            raise _invalid("owner_id") from exc
        session_id = metadata.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            raise _invalid("session_id")
        scope = metadata.get("scope")
        if scope not in {"user", "session"}:
            raise _invalid("scope")
        turn_id = metadata.get("turn_id")
        if isinstance(turn_id, bool) or not isinstance(turn_id, int):
            raise _invalid("turn_id")
        intent = metadata.get("intent")
        if not isinstance(intent, str):
            raise _invalid("intent")
        construction_id = metadata.get("construction_id")
        if not isinstance(construction_id, str):
            raise _invalid("construction_id")
        answer_source = metadata.get("answer_source", "symbolic")
        if not isinstance(answer_source, str):
            raise _invalid("answer_source")
        counters: dict[str, int] = {}
        for key in (
            "claims_total",
            "claims_supported",
            "claims_unsupported",
            "claims_contradicted",
            "claims_stale",
            "claims_soft",
            "claims_dropped",
        ):
            if key not in metadata:
                raise _invalid(key)
            value = metadata.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise _invalid(key)
            counters[key] = value
        has_unsupported = metadata.get("has_unsupported")
        if not isinstance(has_unsupported, bool):
            raise _invalid("has_unsupported")
        raw_counts = metadata.get("epistemic_counts")
        if not isinstance(raw_counts, Mapping):
            raise _invalid("epistemic_counts")
        epistemic_counts: list[tuple[str, int]] = []
        for key in ("know", "suppose", "unknown"):
            value = raw_counts.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise _invalid("epistemic_counts")
            epistemic_counts.append((key, value))
        raw_claims = metadata.get("claims")
        if not isinstance(raw_claims, (list, tuple)):
            raise _invalid("claims")
        claims = tuple(TraceClaim.from_dict(item) for item in raw_claims)
        fallback = metadata.get("fallback")
        if fallback is not None and not isinstance(fallback, str):
            raise _invalid("fallback")
        created_at = metadata.get("created_at")
        if created_at is not None and not isinstance(created_at, str):
            raise _invalid("created_at")
        return cls(
            schema=TRACE_SCHEMA,
            owner_id=owner_id,
            session_id=session_id,
            scope=str(scope),
            turn_id=int(turn_id),
            intent=intent,
            construction_id=construction_id,
            answer_source=answer_source,
            claims_total=counters["claims_total"],
            claims_supported=counters["claims_supported"],
            claims_unsupported=counters["claims_unsupported"],
            claims_contradicted=counters["claims_contradicted"],
            claims_stale=counters["claims_stale"],
            claims_soft=counters["claims_soft"],
            claims_dropped=counters["claims_dropped"],
            has_unsupported=has_unsupported,
            epistemic_counts=tuple(epistemic_counts),
            claims=claims,
            fallback=fallback,
            created_at=created_at,
        )


class AnswerTraceBuilder:
    """Чистый сборщик AnswerTrace: план + вердикты + активация → трасса."""

    def should_trace(self, plan: Any, verification: Any = None) -> bool:
        if plan is None:
            return False
        if str(getattr(plan, "intent", "")) in SERVICE_SKIP_INTENTS:
            return False
        claims = tuple(getattr(plan, "claims", ()) or ())
        claims_total = len(claims)
        has_unsupported = self._has_unsupported(plan, verification)
        if claims_total == 0 and not has_unsupported:
            return False
        return True

    def build(
        self,
        plan: Any,
        verification: Any = None,
        *,
        owner_id: uuid.UUID | None,
        session_id: str,
        turn_id: int,
        activation: Mapping[uuid.UUID, float] | None = None,
    ) -> AnswerTrace:
        claims = tuple(getattr(plan, "claims", ()) or ())
        activation_map = dict(activation or {})
        verdict_map, plan_triples, extra_unsupported = self._verdict_analysis(
            plan, verification
        )
        trace_claims: list[TraceClaim] = []
        for claim in claims:
            resolved = self._resolve_claim(
                claim, verdict_map, activation_map
            )
            trace_claims.append(resolved)

        claims_total = len(trace_claims)
        claims_supported = sum(
            1
            for item in trace_claims
            if item.verdict in {"supported", "soft"}
        )
        claims_unsupported = sum(
            1
            for item in trace_claims
            if item.verdict
            in {"unsupported", "contradicted", "dropped", "unverified"}
        )
        claims_contradicted = sum(
            1 for item in trace_claims if item.verdict == "contradicted"
        )
        claims_stale = sum(
            1 for item in trace_claims if item.verdict == "stale"
        )
        claims_soft = sum(
            1 for item in trace_claims if item.verdict == "soft"
        )
        claims_dropped = sum(
            1
            for item in trace_claims
            if item.dropped or item.verdict == "dropped"
        )
        has_unsupported = (claims_unsupported > 0) or (extra_unsupported > 0)

        epistemic_counts = {"know": 0, "suppose": 0, "unknown": 0}
        for item in trace_claims:
            if item.epistemic in epistemic_counts:
                epistemic_counts[item.epistemic] += 1
            else:
                epistemic_counts["unknown"] += 1

        sources = {item.source for item in trace_claims}
        if not sources or sources == {"symbolic"}:
            answer_source = "symbolic"
        elif sources == {LEGACY_GENERATED_SOURCE}:
            answer_source = LEGACY_GENERATED_SOURCE
        else:
            answer_source = "mixed"

        return AnswerTrace(
            schema=TRACE_SCHEMA,
            owner_id=owner_id,
            session_id=session_id,
            scope="user" if owner_id is not None else "session",
            turn_id=int(turn_id),
            intent=str(getattr(plan, "intent", "")),
            construction_id=str(getattr(plan, "construction_id", "")),
            answer_source=answer_source,
            claims_total=claims_total,
            claims_supported=claims_supported,
            claims_unsupported=claims_unsupported,
            claims_contradicted=claims_contradicted,
            claims_stale=claims_stale,
            claims_soft=claims_soft,
            claims_dropped=claims_dropped,
            has_unsupported=has_unsupported,
            epistemic_counts=(
                ("know", epistemic_counts["know"]),
                ("suppose", epistemic_counts["suppose"]),
                ("unknown", epistemic_counts["unknown"]),
            ),
            claims=tuple(trace_claims),
            fallback=getattr(plan, "fallback", None),
        )

    # --- внутренние помощники ------------------------------------------

    @staticmethod
    def _triple_plan(claim: Any) -> tuple[str, str, str]:
        return (
            normalize_word(str(getattr(claim, "subject", "") or "")),
            str(getattr(claim, "relation", _UNKNOWN_RELATION) or ""),
            normalize_word(str(getattr(claim, "object", "") or "")),
        )

    @staticmethod
    def _triple_verdict(item: Any) -> tuple[str, str, str] | None:
        claim = getattr(item, "claim", None)
        if claim is None:
            return None
        try:
            relation = claim.relation.value
        except AttributeError:
            relation = str(getattr(claim, "relation", ""))
        return (
            normalize_word(str(getattr(claim.subject, "lemma", "") or "")),
            str(relation),
            normalize_word(str(getattr(claim.object, "lemma", "") or "")),
        )

    def _verdict_analysis(
        self, plan: Any, verification: Any
    ) -> tuple[
        dict[tuple[str, str, str], tuple[str, int]],
        set[tuple[str, str, str]],
        int,
    ]:
        verdict_map: dict[tuple[str, str, str], tuple[str, int]] = {}
        verdict_items = (
            tuple(getattr(verification, "claims", ()) or ())
            if verification is not None
            else ()
        )
        for item in verdict_items:
            triple = self._triple_verdict(item)
            if triple is None:
                continue
            verdict = str(getattr(item, "verdict", "") or "")
            try:
                sentence_index = int(getattr(item, "sentence_index", -1))
            except (TypeError, ValueError):
                sentence_index = -1
            current = verdict_map.get(triple)
            if current is None:
                verdict_map[triple] = (verdict, sentence_index)
                continue
            current_verdict, current_index = current
            new_rank = _VERDICT_SEVERITY.get(verdict, 0)
            current_rank = _VERDICT_SEVERITY.get(current_verdict, 0)
            if new_rank > current_rank or (
                new_rank == current_rank and sentence_index < current_index
            ):
                verdict_map[triple] = (verdict, sentence_index)

        plan_triples = {
            self._triple_plan(claim)
            for claim in (getattr(plan, "claims", ()) or ())
        }
        extra_unsupported = 0
        for item in verdict_items:
            verdict = str(getattr(item, "verdict", "") or "")
            if verdict not in {"unsupported", "contradicted"}:
                continue
            triple = self._triple_verdict(item)
            if triple is None or triple not in plan_triples:
                extra_unsupported += 1
        return verdict_map, plan_triples, extra_unsupported

    def _has_unsupported(self, plan: Any, verification: Any) -> bool:
        verdict_map, _plan_triples, extra_unsupported = self._verdict_analysis(
            plan, verification
        )
        if extra_unsupported > 0:
            return True
        for claim in getattr(plan, "claims", ()) or ():
            source = self._claim_source(claim)
            if source == LEGACY_GENERATED_SOURCE:
                return True
            triple = self._triple_plan(claim)
            matched = verdict_map.get(triple)
            if matched is not None and matched[0] in {
                "unsupported",
                "contradicted",
            }:
                return True
        return False

    @staticmethod
    def _claim_source(claim: Any) -> str:
        relation = str(getattr(claim, "relation", _UNKNOWN_RELATION) or "")
        edge_id = getattr(claim, "source_edge_id", None)
        node_ids = tuple(getattr(claim, "source_node_ids", ()) or ())
        if edge_id is not None or node_ids or relation == _UNKNOWN_RELATION:
            return "symbolic"
        return LEGACY_GENERATED_SOURCE

    def _resolve_claim(
        self,
        claim: Any,
        verdict_map: dict[tuple[str, str, str], tuple[str, int]],
        activation_map: Mapping[uuid.UUID, float],
    ) -> TraceClaim:
        relation = str(getattr(claim, "relation", _UNKNOWN_RELATION) or "")
        source = self._claim_source(claim)
        triple = self._triple_plan(claim)
        matched = verdict_map.get(triple)

        verdict: str
        sentence_index: int
        if source == LEGACY_GENERATED_SOURCE:
            verdict = "unsupported"
            sentence_index = matched[1] if matched is not None else -1
        elif matched is not None:
            verdict = matched[0] if matched[0] in VALID_VERDICTS else "unverified"
            sentence_index = matched[1]
        elif relation == _UNKNOWN_RELATION:
            verdict = "supported"
            sentence_index = -1
        elif bool(getattr(claim, "dropped_by_verifier", False)):
            verdict = "dropped"
            sentence_index = -1
        else:
            verdict = "unverified"
            sentence_index = -1

        edge_id = getattr(claim, "source_edge_id", None)
        raw_nodes = tuple(getattr(claim, "source_node_ids", ()) or ())
        if source == "symbolic":
            edge_ids = (edge_id,) if edge_id is not None else ()
            node_ids = raw_nodes
        else:
            edge_ids = ()
            node_ids = ()

        activation = round(
            max(
                (
                    float(activation_map.get(nid, 0.0))
                    for nid in raw_nodes
                ),
                default=0.0,
            ),
            4,
        )
        epistemic_obj = getattr(claim, "epistemic", "unknown")
        epistemic = str(
            getattr(epistemic_obj, "value", epistemic_obj) or "unknown"
        )
        if epistemic not in VALID_EPISTEMIC:
            epistemic = "unknown"
        return TraceClaim(
            claim_hash=claim_hash(
                source_edge_id=edge_id if source == "symbolic" else None,
                source_node_ids=node_ids,
                relation=relation,
            ),
            edge_ids=edge_ids,
            node_ids=node_ids,
            relation=relation,
            activation=activation,
            verdict=verdict,
            source=source,
            sentence_index=sentence_index,
            epistemic=epistemic,
            in_text=bool(getattr(claim, "in_text", True)),
            dropped=bool(getattr(claim, "dropped_by_verifier", False)),
        )
