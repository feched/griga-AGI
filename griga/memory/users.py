"""Пользователи и личные подграфы (ADR-014).

Общий граф читают все, личные факты привязаны к ``owner_id``. Каждый
пользователь получает узел ``[пользователь <имя>]`` — центр его личного
подграфа.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from griga.graph.edge import (
    ORIGIN_SYSTEM,
    SCOPE_GLOBAL,
    SCOPE_USER,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.layers import default_edge_layer
from griga.graph.node import Node, NodeType
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    coerce_language,
    normalize_language,
)
from griga.storage.postgres import PostgresStorage

if TYPE_CHECKING:
    from griga.memory.retention import DeleteUserReport


DEFAULT_USER_NAME = "пользователь"


@dataclass(frozen=True)
class User:
    id: uuid.UUID
    name: str
    metadata: dict
    # M41: язык — параметр пользователя/сессии, а не свойство системы.
    language: str = DEFAULT_LANGUAGE

    @property
    def node_name(self) -> str:
        # Не «пользователь пользователь», если имя по умолчанию.
        if self.name.strip().casefold() == DEFAULT_USER_NAME:
            return DEFAULT_USER_NAME
        return f"{DEFAULT_USER_NAME} {self.name.strip()}"


def _as_user(row: dict) -> User:
    metadata = dict(row.get("metadata") or {})
    return User(
        id=row["id"],
        name=row["name"],
        metadata=metadata,
        language=coerce_language(metadata.get("language")),
    )


class UserDirectory:
    """Реестр пользователей поверх PostgreSQL."""

    def __init__(self, storage: PostgresStorage) -> None:
        self.storage = storage

    def list_users(self) -> list[User]:
        return [_as_user(row) for row in self.storage.load_users()]

    def find(self, name: str) -> User | None:
        wanted = name.strip().casefold()
        if not wanted:
            return None
        for user in self.list_users():
            if user.name.casefold() == wanted:
                return user
        return None

    def get(self, user_id: uuid.UUID | str) -> User | None:
        target = (
            user_id
            if isinstance(user_id, uuid.UUID)
            else uuid.UUID(str(user_id))
        )
        for user in self.list_users():
            if user.id == target:
                return user
        return None

    def ensure(self, name: str, *, language: str | None = None) -> User:
        """Возвращает пользователя, создавая его при первом обращении.

        ``language`` задаёт язык только при создании профиля; у
        существующего пользователя язык меняется через ``set_language``.
        """
        clean = name.strip()
        if not clean:
            raise ValueError("User name must be non-empty")

        existing = self.find(clean)
        if existing is not None:
            self._repair_user_node(existing)
            return existing

        chosen_language = coerce_language(language)
        user = User(
            id=uuid.uuid4(),
            name=clean,
            metadata={"role": "owner", "language": chosen_language},
            language=chosen_language,
        )
        self.storage.save_user(user.id, user.name, user.metadata)
        self._ensure_user_node(user)
        return user

    def set_language(self, user_or_name: User | str, language: str) -> User:
        """M49: меняет язык профиля и сохраняет его в ``metadata``."""
        if not isinstance(language, str) or not language.strip():
            raise ValueError("Укажи язык: ru, en или zh")
        code = normalize_language(language)
        if isinstance(user_or_name, User):
            user = user_or_name
        else:
            user = self.find(str(user_or_name))
            if user is None:
                raise ValueError(f"Пользователь не найден: {user_or_name}")
        metadata = dict(user.metadata)
        metadata["language"] = code
        self.storage.save_user(user.id, user.name, metadata)
        return User(
            id=user.id,
            name=user.name,
            metadata=metadata,
            language=code,
        )

    def _repair_user_node(self, user: User) -> None:
        """Чинит старое имя и убирает дубли USER-узлов (M12 фаза 5, M13)."""
        self.cleanup_user_nodes(user)

    def cleanup_user_nodes(self, user: User | None = None) -> int:
        """Оставляет один USER-узел на владельца, лишние сливает (M13/M14).

        Сливаются не только дубли USER, но и старые личные концепты
        ``пользователь``: до M14 «я» создавало концепт рядом с узлом-
        владельцем, и факты висели на нём. Рёбра переносятся на
        канонический USER-узел, если не превращаются в петлю или дубль.

        Возвращает число удалённых узлов.
        """
        if user is not None:
            loaded = self.storage.load_all_nodes(
                user.id, include_global=True
            )
            names = {user.id: user.node_name, None: DEFAULT_USER_NAME}
        else:
            loaded = self.storage.load_all_nodes(None)
            names = {
                item.id: item.node_name for item in self.list_users()
            }
            names[None] = DEFAULT_USER_NAME

        user_nodes: dict[uuid.UUID | None, list[Node]] = {}
        clones: dict[uuid.UUID | None, list[Node]] = {}
        for node in loaded:
            if node.node_type is NodeType.USER:
                user_nodes.setdefault(node.owner_id, []).append(node)
            elif self._is_user_clone(node, names.get(node.owner_id)):
                clones.setdefault(node.owner_id, []).append(node)

        removed = 0
        owners = set(user_nodes) | set(clones)
        for owner_id in sorted(
            owners, key=lambda item: (item is not None, str(item))
        ):
            expected = names.get(owner_id, DEFAULT_USER_NAME)
            group = user_nodes.get(owner_id, [])
            canonical = next(
                (node for node in group if node.name == expected), None
            )
            if canonical is None and group:
                canonical = group[0]
                if canonical.name != expected:
                    canonical.name = expected
                    self.storage.save_node(canonical)
            if canonical is None:
                canonical = self._create_user_node(owner_id, expected)

            duplicates = [
                node for node in group if node.id != canonical.id
            ]
            duplicates.extend(clones.get(owner_id, []))
            for duplicate in duplicates:
                if duplicate.id == canonical.id:
                    continue
                self._merge_node(duplicate, canonical)
                removed += 1
        return removed

    @staticmethod
    def _is_user_clone(node: Node, expected: str | None) -> bool:
        """Старый личный концепт «пользователь» (M14)."""
        if node.node_type is not NodeType.CONCEPT:
            return False
        name = node.name.strip().casefold()
        if name == DEFAULT_USER_NAME:
            return True
        if name.startswith(f"{DEFAULT_USER_NAME} "):
            return True
        return bool(expected) and name == expected.strip().casefold()

    def _create_user_node(
        self,
        owner_id: uuid.UUID | None,
        name: str,
    ) -> Node:
        node = Node(
            name=name,
            node_type=NodeType.USER,
            owner_id=owner_id,
            metadata={"user_id": str(owner_id or ""), "user_name": name},
            scope=SCOPE_USER if owner_id is not None else SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
        node.id = self.storage.save_node(node)
        return node

    def _merge_node(self, duplicate: Node, canonical: Node) -> None:
        """Переносит рёбра дубля на канонический узел и удаляет дубль."""
        edges = self.storage.load_all_edges(None)
        triples = {
            (edge.source_id, edge.target_id, edge.relation_type)
            for edge in edges
        }
        for edge in edges:
            if (
                edge.source_id != duplicate.id
                and edge.target_id != duplicate.id
            ):
                continue
            source_id = (
                canonical.id
                if edge.source_id == duplicate.id
                else edge.source_id
            )
            target_id = (
                canonical.id
                if edge.target_id == duplicate.id
                else edge.target_id
            )
            triple = (source_id, target_id, edge.relation_type)
            if source_id != target_id and triple not in triples:
                copied = Edge(
                    source_id=source_id,
                    target_id=target_id,
                    relation_type=edge.relation_type,
                    weight=edge.weight,
                    owner_id=edge.owner_id,
                    metadata=dict(edge.metadata),
                    scope=edge.scope,
                    origin=edge.origin,
                )
                if copied.scope is None or copied.origin is None:
                    layer_scope, layer_origin = default_edge_layer(copied)
                    if copied.scope is None:
                        copied.scope = layer_scope
                    if copied.origin is None:
                        copied.origin = layer_origin
                self.storage.save_edge(copied)
                triples.add(triple)
            self.storage.delete_edge(edge.id)
        self.storage.delete_node(duplicate.id)

    def _ensure_user_node(self, user: User) -> Node:
        """Создаёт личный узел-центр подграфа, если его ещё нет."""
        node = Node(
            name=user.node_name,
            node_type=NodeType.USER,
            owner_id=user.id,
            metadata={"user_id": str(user.id), "user_name": user.name},
            scope=SCOPE_USER if user.id is not None else SCOPE_GLOBAL,
            origin=ORIGIN_SYSTEM,
        )
        saved = self.storage.save_node(node)
        node.id = saved
        return node

    def delete_user(
        self,
        user_or_name: User | str | uuid.UUID,
        *,
        dry_run: bool = False,
    ) -> "DeleteUserReport":
        """DEBT-015: полное удаление профиля и персональных данных."""
        from griga.memory.retention import delete_user_data

        if isinstance(user_or_name, User):
            user = user_or_name
        elif isinstance(user_or_name, uuid.UUID):
            user = self.get(user_or_name)
        else:
            text = str(user_or_name).strip()
            user = self.find(text)
            if user is None:
                try:
                    user = self.get(uuid.UUID(text))
                except ValueError:
                    user = None
        if user is None:
            raise ValueError(f"Пользователь не найден: {user_or_name}")
        return delete_user_data(self.storage, user.id, dry_run=dry_run)

    def graph_for(self, user: User) -> KnowledgeGraph:
        """Общий граф + личный подграф пользователя."""
        return KnowledgeGraph(self.storage, owner_id=user.id)
