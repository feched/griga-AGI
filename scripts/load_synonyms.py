"""Загрузка базовых синонимов в общий граф (M40).

Синонимы живут в данных (``data/synonyms.json``), а не в коде
Верификатора. Скрипт создаёт узлы (если их ещё нет) и двусторонние рёбра
``synonym_of``. Повторный запуск идемпотентен.

Пример:
    python -m scripts.load_synonyms --dry-run
    python -m scripts.load_synonyms
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.postgres import PostgresStorage


DEFAULT_SYNONYMS_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "synonyms.json"
)


def load_pairs(path: str | Path) -> list[tuple[str, str]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("synonyms", [])
    pairs: list[tuple[str, str]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        left, right = (str(item[0]).strip(), str(item[1]).strip())
        if left and right and left.casefold() != right.casefold():
            pairs.append((left, right))
    return pairs


def _ensure_node(graph: KnowledgeGraph, name: str) -> Node:
    existing = graph.find_node(name, None, None)
    if existing is not None:
        return existing
    return graph.add_node(
        Node(
            name,
            NodeType.CONCEPT,
            metadata={"pos": "NOUN", "source": "synonyms.json"},
        )
    )


def apply_synonyms(
    graph: KnowledgeGraph,
    pairs: list[tuple[str, str]],
    *,
    dry_run: bool = False,
) -> tuple[int, int]:
    """Возвращает (создано рёбер, пропущено существующих)."""
    created = 0
    skipped = 0
    for left, right in pairs:
        if dry_run:
            source = graph.find_node(left, None, None)
            target = graph.find_node(right, None, None)
            if source is not None and target is not None:
                exists = (
                    graph.find_edge(
                        source.id, target.id, RelationType.SYNONYM
                    )
                    is not None
                )
                skipped += int(exists)
                created += int(not exists)
            else:
                created += 1
            continue

        source = _ensure_node(graph, left)
        target = _ensure_node(graph, right)
        for a, b in ((source, target), (target, source)):
            if (
                graph.find_edge(a.id, b.id, RelationType.SYNONYM)
                is not None
            ):
                skipped += 1
                continue
            graph.add_edge(
                Edge(
                    source_id=a.id,
                    target_id=b.id,
                    relation_type=RelationType.SYNONYM,
                    weight=1.0,
                    metadata={
                        "label": RelationType.SYNONYM.label_ru,
                        "source": "synonyms.json",
                    },
                )
            )
            created += 1
    return created, skipped


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="load_synonyms",
        description="Создать рёбра synonym_of из data/synonyms.json.",
    )
    parser.add_argument(
        "--path",
        default=str(DEFAULT_SYNONYMS_PATH),
        help="путь к JSON со списком пар синонимов",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="только показать, сколько рёбер будет создано",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pairs = load_pairs(args.path)
    print(f"Пар синонимов в файле: {len(pairs)}")

    with PostgresStorage() as storage:
        graph = KnowledgeGraph(storage)
        created, skipped = apply_synonyms(
            graph, pairs, dry_run=args.dry_run
        )

    verb = "будет создано" if args.dry_run else "создано"
    print(f"Рёбер {verb}: {created}; уже существовало: {skipped}.")
    if args.dry_run:
        print("Dry-run: ничего не изменено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
