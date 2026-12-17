"""Загрузка азбуки M48 в общий граф.

Азбука живёт в ``data/azbuka.json`` и загружается как доверенные факты
(``asserted_by=azbuka``). Повторный запуск идемпотентен.

Пример:
    python -m scripts.load_azbuka
    python -m scripts.load_azbuka --path data/azbuka.json
"""

from __future__ import annotations

import argparse

from griga.graph.azbuka import DEFAULT_AZBUKA_PATH, load_azbuka
from griga.graph.graph import KnowledgeGraph
from griga.storage.postgres import PostgresStorage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="load_azbuka",
        description="Загрузить базовые знания о языке из data/azbuka.json.",
    )
    parser.add_argument(
        "--path",
        default=str(DEFAULT_AZBUKA_PATH),
        help="путь к JSON с азбукой",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with PostgresStorage() as storage:
        graph = KnowledgeGraph(storage)
        result = load_azbuka(graph, args.path)

    print(
        f"Азбука: фактов {result.facts_total}; "
        f"узлов создано {result.nodes_created}; "
        f"рёбер создано {result.edges_created}; "
        f"уже было {result.edges_skipped}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
