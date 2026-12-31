"""Системный in-memory граф construction-узлов (блок 0.5).

Банк конструкций (``griga/speech/constructions.json``: 175 конструкций)
загружается в отдельный ``KnowledgeGraph(MemoryStorage())`` узлами
``NodeType.CONSTRUCTION`` (``scope="global"``, ``origin="system"``,
``owner_id=None``). В пользовательский граф/PostgreSQL эти узлы **не**
пишутся: ``load_construction_graph`` создаёт собственный системный граф,
а ``sync_construction_nodes`` вызывается только явно (тесты/будущий
админ-скрипт), не из ``Dialogue``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.speech.constructions import (
    Construction,
    DEFAULT_CONSTRUCTIONS_PATH,
    GraphPattern,
    SlotSpec,
    _DIRECTIONS,
    _PLACEHOLDER_RE,
    _SLOT_CASES,
    _SLOT_POS,
    _SPECIAL_PLACEHOLDERS,
    load_constructions,
)
from griga.storage.memory import MemoryStorage


CONSTRUCTION_BANK_VERSION = "constructions.v1"
CONSTRUCTION_SOURCE = "constructions.json"
CONSTRUCTION_METADATA_KEYS = (
    "intent", "template", "graph_pattern", "slots", "weight",
    "emotion", "yes_no", "label", "user_only", "greeting",
    "bank_version", "source", "order",
)


@dataclass(frozen=True)
class ConstructionSyncReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    total: int = 0


def construction_to_metadata(
    construction: Construction, *, order: int = 0
) -> dict:
    """Construction → metadata construction-узла (JSON-совместимо)."""
    relation = construction.graph_pattern.relation
    return {
        "intent": construction.intent.value,
        "template": construction.template,
        "graph_pattern": {
            "relation": relation.value if relation is not None else None,
            "direction": construction.graph_pattern.direction,
        },
        "slots": {
            str(name): {
                "pos": spec.pos,
                "case": spec.case,
                "agree_with": spec.agree_with,
            }
            for name, spec in construction.slots.items()
        },
        "weight": float(construction.weight),
        "emotion": construction.emotion,
        "yes_no": bool(construction.yes_no),
        "label": construction.label,
        "user_only": bool(construction.user_only),
        "greeting": bool(construction.greeting),
        "bank_version": CONSTRUCTION_BANK_VERSION,
        "source": CONSTRUCTION_SOURCE,
        "order": int(order),
    }


def _validate_construction_id(construction_id: str, node: Node) -> None:
    if not construction_id:
        raise ValueError(f"{node.name!r}: construction id is required")


def construction_from_node(node: Node) -> Construction:
    """Node(NodeType.CONSTRUCTION) → Construction; ValueError при невалидных данных.

    Валидация та же, что constructions._load_cached: id, intent, template,
    placeholders = slots ∪ {VERB_PRES, PREP, EMOTION_ADV}, слоты/кейсы/pos,
    relation/direction, weight и т.д.
    """
    if not isinstance(node, Node):
        raise ValueError("construction_from_node expects Node")
    if node.node_type is not NodeType.CONSTRUCTION:
        raise ValueError(
            f"{node.name!r}: node type must be construction, "
            f"got {node.node_type.value!r}"
        )
    metadata = dict(node.metadata or {})
    construction_id = str(node.name or "").strip()
    _validate_construction_id(construction_id, node)

    raw_intent = metadata.get("intent")
    from griga.speech.intents import Intent
    try:
        intent = Intent(raw_intent)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"construction {construction_id!r}: unknown intent {raw_intent!r}"
        ) from exc

    template = str(metadata.get("template", "")).strip()
    if not template:
        raise ValueError(
            f"construction {construction_id!r}: template is required"
        )

    pattern_raw = metadata.get("graph_pattern") or {}
    if not isinstance(pattern_raw, dict):
        raise ValueError(
            f"construction {construction_id!r}: graph_pattern must be an object"
        )
    relation_raw = pattern_raw.get("relation")
    relation = None
    if relation_raw:
        from griga.graph.relations import RelationType
        try:
            relation = RelationType(str(relation_raw))
        except ValueError as exc:
            raise ValueError(
                f"construction {construction_id!r}: unknown relation "
                f"{relation_raw!r}"
            ) from exc
    direction = str(pattern_raw.get("direction", "forward"))
    if direction not in _DIRECTIONS:
        raise ValueError(
            f"construction {construction_id!r}: direction must be "
            f"one of {sorted(_DIRECTIONS)}"
        )

    slots_raw = metadata.get("slots") or {}
    if not isinstance(slots_raw, dict):
        raise ValueError(
            f"construction {construction_id!r}: slots must be an object"
        )
    slots: dict[str, SlotSpec] = {}
    for name, spec_raw in slots_raw.items():
        spec_raw = spec_raw or {}
        if not isinstance(spec_raw, dict):
            raise ValueError(
                f"construction {construction_id!r}: slot {name}: "
                "spec must be an object"
            )
        pos = str(spec_raw.get("pos", "noun"))
        case = str(spec_raw.get("case", "nominative"))
        if pos not in _SLOT_POS:
            raise ValueError(
                f"construction {construction_id!r}: slot {name}: bad pos {pos!r}"
            )
        if case not in _SLOT_CASES:
            raise ValueError(
                f"construction {construction_id!r}: slot {name}: bad case {case!r}"
            )
        slots[str(name)] = SlotSpec(
            pos=pos,
            case=case,
            agree_with=spec_raw.get("agree_with"),
        )

    try:
        weight = float(metadata.get("weight", 1.0))
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"construction {construction_id!r}: weight must be a number"
        ) from exc

    label_raw = metadata.get("label")
    construction = Construction(
        id=construction_id,
        intent=intent,
        template=template,
        graph_pattern=GraphPattern(relation=relation, direction=direction),
        slots=slots,
        weight=weight,
        emotion=metadata.get("emotion"),
        yes_no=bool(metadata.get("yes_no", False)),
        label=(str(label_raw).strip() or None) if label_raw else None,
        user_only=bool(metadata.get("user_only", False)),
        greeting=bool(metadata.get("greeting", False)),
    )

    placeholders = construction.placeholders
    unknown = placeholders - set(slots) - _SPECIAL_PLACEHOLDERS
    if unknown:
        raise ValueError(
            f"construction {construction_id!r}: placeholders without slots: "
            f"{sorted(unknown)}"
        )
    unused = set(slots) - placeholders
    if unused:
        raise ValueError(
            f"construction {construction_id!r}: slots not used in template: "
            f"{sorted(unused)}"
        )
    # Симметричный контроль: все плейсхолдеры шаблона должны быть известны.
    if not _PLACEHOLDER_RE.findall(template):
        # Шаблон без плейсхолдеров валиден (slotless-конструкции).
        pass
    return construction


def load_construction_graph(path: str | Path | None = None) -> KnowledgeGraph:
    """Отдельный системный граф конструкций (in-memory, без БД/сети).

    Создаёт KnowledgeGraph(MemoryStorage()), синхронизирует узлы из JSON
    (``path`` или DEFAULT_CONSTRUCTIONS_PATH) через sync_construction_nodes.
    Ничего не пишет в пользовательские графы/PostgreSQL.
    """
    graph = KnowledgeGraph(MemoryStorage())
    sync_construction_nodes(graph, path)
    return graph


def _node_order(node: Node) -> tuple[int, str]:
    try:
        order = int(node.metadata.get("order", 10**9))
    except (TypeError, ValueError):
        order = 10**9
    return (order, node.name)


def load_constructions_from_graph(
    graph: KnowledgeGraph,
) -> tuple[Construction, ...]:
    """Читает NodeType.CONSTRUCTION-узлы (scope=global, origin=system) → Construction.

    Порядок сохраняется по ``metadata["order"]`` (как в JSON). Пустой или
    невалидный банк → ValueError.
    """
    nodes = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.CONSTRUCTION
        and node.effective_scope == "global"
        and node.origin == "system"
    ]
    if not nodes:
        raise ValueError(
            "construction graph is empty: expected NodeType.CONSTRUCTION nodes"
        )
    nodes.sort(key=_node_order)
    constructions = tuple(construction_from_node(node) for node in nodes)
    if not constructions:
        raise ValueError("construction graph is empty")
    return constructions


def sync_construction_nodes(
    graph: KnowledgeGraph, path: str | Path | None = None
) -> ConstructionSyncReport:
    """Идемпотентно приводит construction-узлы графа к JSON-банку (create/update).

    Не удаляет лишние узлы других типов; для узлов NodeType.CONSTRUCTION,
    отсутствующих в JSON, — не трогает (stale-пометка вне 0.5).
    """
    target = Path(path) if path is not None else DEFAULT_CONSTRUCTIONS_PATH
    constructions = load_constructions(target)
    created = updated = unchanged = 0
    for order, construction in enumerate(constructions):
        metadata = construction_to_metadata(construction, order=order)
        existing = graph.find_node(
            construction.id, NodeType.CONSTRUCTION, None
        )
        if existing is None:
            node = Node(
                name=construction.id,
                node_type=NodeType.CONSTRUCTION,
                owner_id=None,
                scope="global",
                origin="system",
                confidence=1.0,
                metadata=metadata,
            )
            graph.add_node(node)
            created += 1
            continue
        changed = False
        if existing.metadata != metadata:
            existing.metadata = metadata
            changed = True
        if existing.scope != "global":
            existing.scope = "global"
            changed = True
        if existing.origin != "system":
            existing.origin = "system"
            changed = True
        if existing.owner_id is not None:
            existing.owner_id = None
            changed = True
        if changed:
            storage = getattr(graph, "storage", None)
            save = getattr(storage, "save_node", None)
            if callable(save):
                save(existing)
            updated += 1
        else:
            unchanged += 1
    return ConstructionSyncReport(
        created=created,
        updated=updated,
        unchanged=unchanged,
        total=len(constructions),
    )
