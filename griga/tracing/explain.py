"""Объяснение последнего ответа по трассе answer_trace (блок 0.6).

Шаблоны — данные ``explain_templates.json``; код без русских фраз-шаблонов.
Никаких обращений к сети/часам/генератору; рендер детерминирован.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from griga.graph.relations import RelationType
from griga.tracing.builder import (
    LEGACY_GENERATED_SOURCE,
    AnswerTrace,
    TraceClaim,
)

EXPLAIN_INTENT = "explain_answer"
EXPLAIN_CONSTRUCTION_ID = "explain_answer_trace"
DEFAULT_EXPLAIN_TEMPLATES_PATH = (
    Path(__file__).resolve().parent / "explain_templates.json"
)

_REQUIRED_TEMPLATE_KEYS = (
    "schema",
    "intro",
    "edges_title",
    "edge_item",
    "edge_missing",
    "no_edges",
    "claims_title",
    "claim_item",
    "claim_unknown",
    "claim_hash_only",
    "verdict_unsupported",
    "verdict_contradicted",
    "verdict_dropped",
    "epistemic",
    "status",
    "other_claims",
    "no_trace",
    "source_note",
)

_EXPLAIN_RE = re.compile(
    r"^(?:/why\b|"
    r"(?:(?:объясни|поясни|скажи)(?:,\s*)?(?:пожалуйста[,\s]+)?)?"
    r"(?:почему|зачем)\s+ты(?:\s+(?:так|это|этот|об\s+этом))?\s+"
    r"(?:сказал[а]?|ответил[а]?|говорил[а]?|говоришь|скажешь)\b.*)$"
)

_EDGE_PUNCTUATION = " \t\r\n.,!?;:…«»\"'()[]{}—–-"


def load_explain_templates(path: str | Path | None = None) -> dict[str, Any]:
    target = (
        Path(path) if path is not None else DEFAULT_EXPLAIN_TEMPLATES_PATH
    )
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("explain templates: missing key schema")
    for key in _REQUIRED_TEMPLATE_KEYS:
        if key not in data or data.get(key) is None:
            raise ValueError(f"explain templates: missing key {key}")
    epistemic = data.get("epistemic")
    if not isinstance(epistemic, dict):
        raise ValueError("explain templates: missing key epistemic")
    for item in ("know", "suppose", "unknown"):
        if item not in epistemic or not isinstance(epistemic.get(item), str):
            raise ValueError(f"explain templates: missing key epistemic.{item}")
    return data


def is_explain_answer_request(text: str) -> bool:
    if not isinstance(text, str):
        return False
    normalized = " ".join(text.casefold().replace("ё", "е").split())
    normalized = normalized.strip(_EDGE_PUNCTUATION)
    if not normalized:
        return False
    return bool(_EXPLAIN_RE.match(normalized))


def format_no_trace(templates: dict | None = None) -> str:
    tmpl = templates if templates is not None else load_explain_templates()
    return str(tmpl["no_trace"])


def _find_edge(graph: Any, edge_id: Any) -> Any:
    if graph is None:
        return None
    edges = getattr(graph, "edges", None) or {}
    edge = edges.get(edge_id)
    if edge is None:
        all_edges = getattr(graph, "_all_edges", None) or {}
        edge = all_edges.get(edge_id)
    return edge


def _node_name(graph: Any, node_id: Any, fallback: str = "?") -> str:
    if graph is None or node_id is None:
        return fallback
    nodes = getattr(graph, "nodes", None) or {}
    node = nodes.get(node_id)
    if node is None:
        return fallback
    return str(getattr(node, "name", fallback))


def _edge_label(edge: Any) -> str:
    metadata = getattr(edge, "metadata", None) or {}
    label = metadata.get("label")
    if label:
        return str(label)
    relation_type = getattr(edge, "relation_type", None)
    label_ru = getattr(relation_type, "label_ru", None)
    if label_ru:
        return str(label_ru)
    return str(getattr(relation_type, "value", relation_type) or "—")


def _relation_label(code: str) -> str:
    try:
        return str(RelationType(code).label_ru)
    except Exception:  # noqa: BLE001 - неизвестный код показываем как есть
        return str(code)


def _claim_order_key(claim: TraceClaim) -> tuple[bool, int, str]:
    index = int(claim.sentence_index)
    return (index < 0, index if index >= 0 else 0, claim.claim_hash)


def _verdict_suffix(claim: TraceClaim, tmpl: dict[str, Any]) -> str:
    if claim.verdict in {"unsupported", "contradicted", "dropped"}:
        key = f"verdict_{claim.verdict}"
        if key in tmpl:
            return str(tmpl[key])
    if claim.dropped and "verdict_dropped" in tmpl:
        return str(tmpl["verdict_dropped"])
    return ""


def _format_claim(
    graph: Any,
    claim: TraceClaim,
    tmpl: dict[str, Any],
    epistemic_labels: dict[str, str],
) -> str:
    epistemic_label = str(
        epistemic_labels.get(claim.epistemic, claim.epistemic)
    )
    suffix = _verdict_suffix(claim, tmpl)
    if claim.edge_ids:
        edge = _find_edge(graph, claim.edge_ids[0])
        if edge is not None:
            subject = _node_name(graph, getattr(edge, "source_id", None))
            obj = _node_name(graph, getattr(edge, "target_id", None))
            relation = _edge_label(edge)
        elif claim.node_ids:
            subject = _node_name(graph, claim.node_ids[0])
            obj = (
                _node_name(graph, claim.node_ids[1])
                if len(claim.node_ids) > 1
                else "?"
            )
            relation = _relation_label(claim.relation)
        else:
            subject = "?"
            obj = "?"
            relation = _relation_label(claim.relation)
        line = str(tmpl["claim_item"]).format(
            subject=subject,
            relation=relation,
            object=obj,
            epistemic_label=epistemic_label,
        )
        return line + suffix
    if claim.relation == "—":
        subject = (
            _node_name(graph, claim.node_ids[0])
            if claim.node_ids
            else "—"
        )
        line = str(tmpl["claim_unknown"]).format(
            subject=subject,
            epistemic_label=epistemic_label,
        )
        return line + suffix
    if claim.node_ids:
        subject = _node_name(graph, claim.node_ids[0])
        obj = (
            _node_name(graph, claim.node_ids[1])
            if len(claim.node_ids) > 1
            else "?"
        )
        line = str(tmpl["claim_item"]).format(
            subject=subject,
            relation=_relation_label(claim.relation),
            object=obj,
            epistemic_label=epistemic_label,
        )
        return line + suffix
    short = claim.claim_hash[:12]
    line = str(tmpl["claim_hash_only"]).format(claim_hash_short=short)
    return line + suffix


def format_answer_explanation(
    graph: Any,
    trace: AnswerTrace,
    *,
    templates: dict | None = None,
) -> str:
    tmpl = templates if templates is not None else load_explain_templates()
    epistemic_labels = tmpl["epistemic"]
    lines: list[str] = [
        str(tmpl["intro"]).format(turn_id=trace.turn_id)
    ]

    claims = list(trace.claims)
    lines.append(str(tmpl["edges_title"]))
    edge_lines: list[str] = []
    seen_edges: set[Any] = set()
    for claim in claims:
        for edge_id in claim.edge_ids:
            if edge_id in seen_edges:
                continue
            seen_edges.add(edge_id)
            edge = _find_edge(graph, edge_id)
            if edge is None:
                edge_lines.append(
                    str(tmpl["edge_missing"]).format(edge_id=edge_id)
                )
                continue
            subject = _node_name(graph, getattr(edge, "source_id", None))
            obj = _node_name(graph, getattr(edge, "target_id", None))
            relation = _edge_label(edge)
            try:
                weight = f"{float(getattr(edge, 'weight', 0.0)):.2f}"
            except (TypeError, ValueError):
                weight = "0.00"
            edge_lines.append(
                str(tmpl["edge_item"]).format(
                    subject=subject,
                    relation=relation,
                    object=obj,
                    weight=weight,
                )
            )
    if edge_lines:
        lines.extend(edge_lines)
    else:
        lines.append(str(tmpl["no_edges"]))

    lines.append(str(tmpl["claims_title"]))
    for claim in sorted(claims, key=_claim_order_key):
        lines.append(_format_claim(graph, claim, tmpl, epistemic_labels))
    other_count = max(0, int(trace.claims_total) - len(claims))
    if other_count > 0:
        lines.append(str(tmpl["other_claims"]).format(count=other_count))

    counts = trace.epistemic_counts_dict
    lines.append(
        str(tmpl["status"]).format(
            claims_total=int(trace.claims_total),
            claims_supported=int(trace.claims_supported),
            claims_unsupported=int(trace.claims_unsupported),
            know=counts.get("know", 0),
            suppose=counts.get("suppose", 0),
            unknown=counts.get("unknown", 0),
        )
    )
    source_value = trace.answer_source
    if source_value == LEGACY_GENERATED_SOURCE:
        source_value = str(tmpl.get("source_legacy", source_value))
    lines.append(str(tmpl["source_note"]).format(answer_source=source_value))
    return "\n".join(lines)
