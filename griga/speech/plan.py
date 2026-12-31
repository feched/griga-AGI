"""План ответа realizer'а (блок 0.5).

Модуль без тяжёлых импортов: только контракт данных плана и эпистемического
статуса. Не импортирует ``dialogue``/``realizer``/``generator``, чтобы не
создавать циклов. ``ResponsePlan`` — фундамент 0.6 (``answer_trace``).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable

from griga.graph.relations import RelationType
from griga.perception.models import Mention, Statement


PLAN_SCHEMA = "griga.response_plan.v1"


class EpistemicStatus(str, Enum):
    """Эпистемический статус утверждения в плане ответа (0.5)."""

    KNOW = "know"
    SUPPOSE = "suppose"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PlanClaim:
    """Одно утверждение плана ответа.

    ``subject``/``object`` — леммы (как в Statement/графе); ``relation`` —
    значение RelationType либо "—" для не-графового/незнание-claim'а.
    """

    subject: str
    relation: str
    object: str
    label: str = ""
    epistemic: EpistemicStatus = EpistemicStatus.UNKNOWN
    status: str = "none"          # asserted|confirmed|none (статус опорного ребра)
    origin: str | None = None     # system|legacy|user|promoted|inferred|None
    scope: str | None = None      # global|user|session|...
    confidence: float = 0.0       # edge.weight или statement.confidence
    source_edge_id: uuid.UUID | None = None
    source_node_ids: tuple[uuid.UUID, ...] = ()
    in_text: bool = True          # утверждение отражено в plan.text
    dropped_by_verifier: bool = False

    def to_statement(self) -> Statement:
        """Statement для белого списка Verifier.verify(allowed_facts=...).

        Для relation="—" (незнание/уточнение) не вызывается: unknown-claim'ы
        в белый список не входят (см. ResponsePlan.allowed_statements()).
        """
        return Statement(
            subject=Mention(self.subject, self.subject, "NOUN"),
            relation=RelationType(self.relation),
            object=Mention(self.object, self.object, "NOUN"),
            label=self.label or RelationType(self.relation).label_ru,
            confidence=self.confidence,
            metadata={"status": self.status},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "relation": self.relation,
            "object": self.object,
            "label": self.label,
            "epistemic": self.epistemic.value,
            "status": self.status,
            "origin": self.origin,
            "scope": self.scope,
            "confidence": round(float(self.confidence), 4),
            "source_edge_id": str(self.source_edge_id) if self.source_edge_id else None,
            "source_node_ids": [str(item) for item in self.source_node_ids],
            "in_text": self.in_text,
            "dropped_by_verifier": self.dropped_by_verifier,
        }


@dataclass(frozen=True)
class ResponsePlan:
    """План ответа realizer'а — фундамент 0.6 (answer_trace)."""

    schema: str = PLAN_SCHEMA
    turn_index: int = 0
    intent: str = ""
    construction_id: str = ""
    backend: str = "realizer"          # после P4 — только realizer
    text: str = ""
    claims: tuple[PlanClaim, ...] = ()
    tone: str | None = None            # резерв 0.6/Phase 2: parse.markers.emotion или None
    effort: int = 1                    # резерв: attempts/число шагов построения (>= 1)
    fallback: str | None = None        # None | "node_template" | "unknown"

    @property
    def epistemic_counts(self) -> dict[str, int]:
        counts = {"know": 0, "suppose": 0, "unknown": 0}
        for claim in self.claims:
            counts[claim.epistemic.value] += 1
        return counts

    @property
    def in_text_count(self) -> int:
        return sum(1 for claim in self.claims if claim.in_text)

    @property
    def dropped_count(self) -> int:
        return sum(1 for claim in self.claims if claim.dropped_by_verifier)

    def allowed_statements(self) -> tuple[Statement, ...]:
        """Белый список Verifier'а: claims кроме unknown и relation="—"."""
        return tuple(
            claim.to_statement()
            for claim in self.claims
            if claim.epistemic is not EpistemicStatus.UNKNOWN
            and claim.relation != "—"
            and not claim.dropped_by_verifier
        )

    def with_claims(self, claims: Iterable[PlanClaim]) -> "ResponsePlan":
        from dataclasses import replace
        return replace(self, claims=tuple(claims))

    def with_text(self, text: str) -> "ResponsePlan":
        from dataclasses import replace
        return replace(self, text=text)

    def to_log_payload(self, *, include_text: bool = False) -> dict[str, Any]:
        payload = {
            "schema": self.schema,
            "intent": self.intent,
            "construction_id": self.construction_id,
            "backend": self.backend,
            "fallback": self.fallback,
            "claims_count": len(self.claims),
            "epistemic_counts": self.epistemic_counts,
            "in_text_count": self.in_text_count,
            "dropped_count": self.dropped_count,
            "tone": self.tone,
            "effort": self.effort,
        }
        if include_text:
            payload["text"] = self.text
            payload["claims"] = [claim.to_dict() for claim in self.claims]
        return payload
