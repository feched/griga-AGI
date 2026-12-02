"""Чистка дублей USER-узлов в PostgreSQL (M13).

Оставляет по одному узлу-центру на пользователя, переносит рёбра дублей
на канонический узел и удаляет лишние. Скрипт идемпотентен: повторный
запуск ничего не меняет.

Пример:
    python -m scripts.cleanup_user_nodes
    python -m scripts.cleanup_user_nodes --user Саша --dry-run
"""

from __future__ import annotations

import argparse

from griga.memory.users import UserDirectory
from griga.storage.postgres import PostgresStorage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cleanup_user_nodes",
        description="Удалить дубли USER-узлов и слить их рёбра.",
    )
    parser.add_argument(
        "--user",
        default=None,
        help="имя пользователя; без него чистятся все пользователи",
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
        directory = UserDirectory(storage)
        users = directory.list_users()
        if args.user:
            user = directory.find(args.user)
            if user is None:
                print(f"Пользователь {args.user!r} не найден.")
                return 1
            users = [user]

        for user in users:
            loaded = storage.load_all_nodes(user.id, include_global=True)
            nodes = [
                node for node in loaded if node.node_type.value == "user"
            ]
            clones = [
                node
                for node in loaded
                if node.node_type.value == "concept"
                and (
                    node.name.casefold() == "пользователь"
                    or node.name.casefold().startswith("пользователь ")
                )
            ]
            print(
                f"{user.name}: USER-узлов {len(nodes)}, "
                f"старых концептов «пользователь» {len(clones)} "
                f"(канонический {user.node_name!r})"
            )
            if args.dry_run:
                for node in nodes:
                    if node.name != user.node_name:
                        print(f"  будет удалён дубль {node.name!r}")
                for node in clones:
                    print(f"  будет слит концепт {node.name!r}")
                continue
            removed = directory.cleanup_user_nodes(user)
            print(f"  удалено дублей: {removed}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
