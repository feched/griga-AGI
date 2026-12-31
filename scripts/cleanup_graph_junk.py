"""Чистка мусорных рёбер и узлов графа (M33 cleanup).

Убирает артефакты старых прогонов парсера, которые портят визуализатор
и контекст ответа:

* ``part_of``-дубль, если для той же пары уже есть possession-ребро
  ``related_to`` («спутник — часть Марса» рядом с «спутник связан с Марсом»);
* обратное «спутник — Фобос» (``related_to`` с меткой «называться»),
  когда есть правильное ``Фобос --IS_A--> спутник``;
* узлы-опечатки имён («фобосой», «демос»), которые остались только
  входящими ``IS_A`` и похожи на канонический узел («фобос», «деймос»).

Скрипт идемпотентен: повторный запуск ничего не меняет.

Пример:
    python -m scripts.cleanup_graph_junk --dry-run
    python -m scripts.cleanup_graph_junk
"""

from __future__ import annotations

import argparse
import uuid
from dataclasses import dataclass
from difflib import SequenceMatcher

from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception.morphology import normalize_word
from griga.storage.postgres import PostgresStorage


POSSESSION_LABELS = frozenset(
    {"есть_у", "иметь", "имеется", "имеются", "обладать", "включать"}
)
NAME_LABELS = ("называ",)
SIMILARITY_THRESHOLD = 0.8


@dataclass(frozen=True)
class CleanupPlan:
    """Что будет удалено. Узлы удаляются после рёбер."""

    edges: tuple[Edge, ...] = ()
    nodes: tuple[Node, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.edges and not self.nodes


def _label(edge: Edge) -> str:
    return normalize_word(str(edge.metadata.get("label") or ""))


def _is_possession_edge(edge: Edge) -> bool:
    return (
        edge.relation_type is RelationType.RELATED_TO
        and (
            edge.metadata.get("rule") == "possession"
            or _label(edge) in POSSESSION_LABELS
        )
    )


def _is_leftover_naming(edge: Edge) -> bool:
    return (
        edge.relation_type is RelationType.RELATED_TO
        and _label(edge).startswith(NAME_LABELS)
    )


def _node_keys(node: Node) -> set[str]:
    keys = {normalize_word(node.name)}
    form = node.metadata.get("form")
    if form:
        keys.add(normalize_word(str(form)))
    return {key for key in keys if key}


def _similarity(node: Node, key: str) -> float:
    keys = _node_keys(node)
    if key in keys:
        return 1.0
    target = normalize_word(node.name)
    if not key or not target or key[0] != target[0]:
        return 0.0
    return SequenceMatcher(None, key, target).ratio()


def _typo_canonical(
    graph: KnowledgeGraph,
    node: Node,
    parents: set[uuid.UUID],
    concepts: list[Node],
) -> Node | None:
    """Ищет канонический узел, экземпляром которого уже является родитель."""
    key = normalize_word(str(node.metadata.get("form") or node.name))
    best: Node | None = None
    best_score = 0.0
    for other in concepts:
        if other.id == node.id:
            continue
        if any(
            graph.find_edge(other.id, parent, RelationType.IS_A) is None
            for parent in parents
        ):
            continue
        score = _similarity(other, key)
        if score < SIMILARITY_THRESHOLD or score <= best_score:
            continue
        best = other
        best_score = score
    return best


def build_plan(graph: KnowledgeGraph) -> CleanupPlan:
    """Строит план очистки, ничего не меняя в графе."""
    edges = list(graph.edges.values())
    doomed_edges: dict[uuid.UUID, Edge] = {}

    # 1. Дубль part_of рядом с possession-ребром той же пары.
    possession_pairs = {
        (edge.source_id, edge.target_id)
        for edge in edges
        if _is_possession_edge(edge)
    }
    for edge in edges:
        if (
            edge.relation_type is RelationType.PART_OF
            and (edge.source_id, edge.target_id) in possession_pairs
        ):
            doomed_edges[edge.id] = edge

    # 2. Обратное «спутник — Фобос», если есть «Фобос — это спутник».
    for edge in edges:
        if not _is_leftover_naming(edge):
            continue
        if (
            graph.find_edge(
                edge.target_id, edge.source_id, RelationType.IS_A
            )
            is not None
        ):
            doomed_edges[edge.id] = edge

    # 3. Узлы-опечатки: только входящие IS_A и похожее каноническое имя.
    concepts = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.CONCEPT
    ]
    doomed_nodes: dict[uuid.UUID, Node] = {}
    for node in concepts:
        pos = str(node.metadata.get("pos") or "")
        if pos not in {"PROPN", "ADJF", "ADJS"}:
            continue
        if graph.get_out_edges(node.id):
            continue
        incoming = [
            edge
            for edge in graph.get_in_edges(node.id)
            if edge.id not in doomed_edges
        ]
        if not incoming:
            continue
        if any(
            edge.relation_type is not RelationType.IS_A
            for edge in incoming
        ):
            continue
        parents = {edge.source_id for edge in incoming}
        canonical = _typo_canonical(graph, node, parents, concepts)
        if canonical is None:
            continue
        doomed_nodes[node.id] = node
        for edge in incoming:
            doomed_edges[edge.id] = edge

    return CleanupPlan(
        edges=tuple(doomed_edges.values()),
        nodes=tuple(doomed_nodes.values()),
    )


def apply_plan(graph: KnowledgeGraph, plan: CleanupPlan) -> None:
    """Удаляет рёбра, затем узлы (оставшиеся рёбра уходят каскадом)."""
    for edge in plan.edges:
        graph.storage.delete_edge(edge.id)
    for node in plan.nodes:
        graph.storage.delete_node(node.id)


def _describe_edge(graph: KnowledgeGraph, edge: Edge) -> str:
    source = graph.nodes.get(edge.source_id)
    target = graph.nodes.get(edge.target_id)
    source_name = source.name if source is not None else str(edge.source_id)
    target_name = target.name if target is not None else str(edge.target_id)
    return f"{source_name} --{edge.relation_type.value}--> {target_name}"


def _print_plan(graph: KnowledgeGraph, plan: CleanupPlan) -> None:
    print(f"Рёбер к удалению: {len(plan.edges)}")
    for edge in plan.edges:
        print(f"  ребро: {_describe_edge(graph, edge)}")
    print(f"Узлов к удалению: {len(plan.nodes)}")
    for node in plan.nodes:
        print(f"  узел: {node.name} ({node.node_type.value})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cleanup_graph_junk",
        description="Удалить мусорные рёбра и узлы-опечатки.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="только показать, что будет удалено",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    with PostgresStorage() as storage:
        graph = KnowledgeGraph(storage)
        plan = build_plan(graph)
        _print_plan(graph, plan)
        if plan.empty:
            print("Граф уже чистый.")
            return 0
        if args.dry_run:
            print("Dry-run: ничего не изменено.")
            return 0
        apply_plan(graph, plan)
        print(
            f"Удалено: рёбер {len(plan.edges)}, узлов {len(plan.nodes)}."
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
