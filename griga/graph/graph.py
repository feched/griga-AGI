"""Граф знаний в памяти с записью в PostgreSQL (ADR-006, шаг 4)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Iterable

from griga.graph.edge import (
    INACTIVE_STATUSES,
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_RETRACTED,
    VALID_STATUSES,
    Edge,
)
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.postgres import PostgresStorage

_AZBUKA_SERVICE_SECTIONS = frozenset({"service_word", "meta_lexicon"})


def _is_azbuka_service(node: Node) -> bool:
    """Служебное слово или мета-лексема азбуки (M48).

    Сокращения («ПО», «МГУ») лежат в той же секции, но регистрозависимы:
    это полноценные термины, которые пользователь может определять.
    """
    if node.metadata.get("case_sensitive"):
        return False
    return node.metadata.get("azbuka_section") in _AZBUKA_SERVICE_SECTIONS


class KnowledgeGraph:
    """Двухуровневый граф: PostgreSQL — истина, память — быстрый доступ.

    Инвариант: новый узел/ребро сначала сохраняется в БД, и только после
    успешной записи попадает в память. Если save упал — память не меняется.
    """

    def __init__(
        self,
        storage: PostgresStorage,
        *,
        owner_id: uuid.UUID | None = None,
        include_global: bool = True,
    ) -> None:
        self.storage = storage
        self.owner_id = owner_id
        self.include_global = include_global
        self.nodes: dict[uuid.UUID, Node] = {}
        self.edges: dict[uuid.UUID, Edge] = {}
        self._by_key: dict[tuple[str, NodeType, uuid.UUID | None], Node] = {}
        self._by_name: dict[tuple[str, uuid.UUID | None], list[Node]] = defaultdict(
            list
        )
        self._out_edges: dict[uuid.UUID, list[Edge]] = defaultdict(list)
        self._in_edges: dict[uuid.UUID, list[Edge]] = defaultdict(list)
        self.reload()

    # --- loading / indexes --------------------------------------------

    def reload(self) -> "KnowledgeGraph":
        nodes = self.storage.load_all_nodes(
            self.owner_id, include_global=self.include_global
        )
        edges = self.storage.load_all_edges(
            self.owner_id, include_global=self.include_global
        )
        self.clear()
        for node in nodes:
            self._index_node(node)
        for edge in edges:
            self._index_edge(edge)
        return self

    def for_owner(self, owner_id: uuid.UUID) -> "KnowledgeGraph":
        """Новое представление графа: общий слой + подграф пользователя."""
        return KnowledgeGraph(self.storage, owner_id=owner_id)

    def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self._by_key.clear()
        self._by_name.clear()
        self._out_edges.clear()
        self._in_edges.clear()

    @staticmethod
    def _key(
        name: str, node_type: NodeType, owner_id: uuid.UUID | None
    ) -> tuple[str, NodeType, uuid.UUID | None]:
        return (name.strip().casefold(), node_type, owner_id)

    def _index_node(self, node: Node) -> None:
        self.nodes[node.id] = node
        self._by_key[self._key(node.name, node.node_type, node.owner_id)] = node
        self._by_name[(node.name.strip().casefold(), node.owner_id)].append(node)

    def _index_edge(self, edge: Edge) -> None:
        self.edges[edge.id] = edge
        self._out_edges[edge.source_id].append(edge)
        self._in_edges[edge.target_id].append(edge)

    # --- lookup --------------------------------------------------------

    def get_node(self, node_id: uuid.UUID | str) -> Node | None:
        node_uuid = (
            node_id if isinstance(node_id, uuid.UUID) else uuid.UUID(str(node_id))
        )
        return self.nodes.get(node_uuid)

    def find_node(
        self,
        name: str,
        node_type: NodeType | None = None,
        owner_id: uuid.UUID | None = None,
    ) -> Node | None:
        if node_type is not None and not isinstance(node_type, NodeType):
            node_type = NodeType(node_type)

        # В графе пользователя личный узел важнее глобального.
        if owner_id is None and self.owner_id is not None:
            node = self._find_exact(name, node_type, self.owner_id)
            if node is not None:
                return node
        return self._find_exact(name, node_type, owner_id)

    def _find_exact(
        self,
        name: str,
        node_type: NodeType | None,
        owner_id: uuid.UUID | None,
    ) -> Node | None:
        if node_type is not None:
            return self._by_key.get(self._key(name, node_type, owner_id))
        candidates = self._by_name.get((name.strip().casefold(), owner_id), [])
        return candidates[0] if candidates else None

    def find_visible_node(
        self,
        name: str,
        node_type: NodeType | None = None,
        owner_id: uuid.UUID | None = None,
    ) -> Node | None:
        """Личный узел, иначе глобальный (ADR-014).

        Служебные слова и мета-лексика из азбуки (M48) — не видимые
        сущности для ответа: «что» в вопросе не должно находиться как
        объект, а «известно» — как тема.
        """
        node = self.find_node(name, node_type, owner_id)
        if node is not None and _is_azbuka_service(node):
            node = None
        if node is None and owner_id is not None:
            node = self.find_node(name, node_type, None)
            if node is not None and _is_azbuka_service(node):
                node = None
        return node

    def find_user_node(self, owner_id: uuid.UUID | None = None) -> Node | None:
        """Центр личного подграфа: узел типа ``user`` (M14).

        Имя такого узла может быть «пользователь» или
        «пользователь <имя>», поэтому ищем по типу и владельцу, а не по
        точному имени. Канонический «пользователь» приоритетнее.
        """
        target = owner_id if owner_id is not None else self.owner_id
        candidates = [
            node
            for node in self.nodes.values()
            if node.node_type is NodeType.USER and node.owner_id == target
        ]
        if not candidates and target is not None:
            candidates = [
                node
                for node in self.nodes.values()
                if node.node_type is NodeType.USER and node.owner_id is None
            ]
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda node: (
                node.name.strip().casefold() != "пользователь",
                len(node.name),
                node.name,
            ),
        )

    def find_edge(
        self,
        source_id: uuid.UUID,
        target_id: uuid.UUID,
        relation_type: RelationType | str,
    ) -> Edge | None:
        if not isinstance(relation_type, RelationType):
            relation_type = RelationType(relation_type)

        for edge in self._out_edges.get(source_id, []):
            if edge.target_id == target_id and edge.relation_type == relation_type:
                return edge
        return None

    def get_out_edges(self, node_id: uuid.UUID) -> list[Edge]:
        return list(self._out_edges.get(node_id, []))

    def get_in_edges(self, node_id: uuid.UUID) -> list[Edge]:
        return list(self._in_edges.get(node_id, []))

    def neighbors(self, node_id: uuid.UUID) -> set[uuid.UUID]:
        result = {edge.target_id for edge in self._out_edges.get(node_id, [])}
        result.update(edge.source_id for edge in self._in_edges.get(node_id, []))
        return result

    # --- writes --------------------------------------------------------

    def add_node(self, node: Node) -> Node:
        """Сохраняет узел в БД и добавляет в память.

        Если такой же (имя+тип+владелец) уже есть — возвращает существующий:
        дедупликация важнее, чем создание второго «Растения».
        """
        existing = self.find_node(node.name, node.node_type, node.owner_id)
        if existing is not None:
            return existing

        node.id = self.storage.save_node(node)
        self._index_node(node)
        self._audit(
            "node",
            node.id,
            "create",
            after=node.to_row(),
            source=node.metadata.get("source"),
        )
        return node

    def add_edge(self, edge: Edge) -> Edge:
        source = self.nodes.get(edge.source_id)
        target = self.nodes.get(edge.target_id)
        if source is None or target is None:
            raise ValueError("Both edge endpoints must exist in the graph")

        if (
            source.owner_id is not None
            and target.owner_id is not None
            and source.owner_id != target.owner_id
        ):
            raise ValueError("Edge cannot connect nodes of different owners")

        if edge.owner_id is None:
            edge.owner_id = source.owner_id or target.owner_id

        existing = self.find_edge(
            edge.source_id, edge.target_id, edge.relation_type
        )
        if existing is not None:
            if existing.is_active:
                self._maybe_auto_confirm(existing, edge)
            elif edge.is_active:
                # M47.2 (ADR-047, DEBT-316): положительное утверждение того
                # же триплета после negated/retracted явно возвращает ребро
                # в активное состояние. Мир так лечится от «синяя → нет,
                # зелёная → синяя», пользователь — от «я обзор → я не обзор
                # → я обзор».
                self.restore_edge(
                    existing,
                    source=edge.metadata.get("source"),
                    turn=edge.metadata.get("asserted_turn"),
                    weight=edge.weight,
                    by=edge.metadata.get("asserted_by"),
                )
            return existing

        edge.id = self.storage.save_edge(edge)
        self._index_edge(edge)
        self._audit(
            "edge",
            edge.id,
            "create",
            after=edge.to_row(),
            source=edge.metadata.get("source"),
        )
        return edge

    def update_edge_weight(
        self,
        edge: Edge | uuid.UUID | str,
        weight: float,
    ) -> Edge:
        """Меняет вес ребра с записью в БД (ADR-005, §5.1).

        Сначала сохраняем новое значение, и только после успешной записи
        обновляем память. Вес зажимается в допустимый схемой диапазон.
        """
        target = self._resolve_edge(edge)
        new_weight = round(
            min(Edge.MAX_WEIGHT, max(Edge.MIN_WEIGHT, float(weight))), 6
        )
        if new_weight == target.weight:
            return target

        previous = target.weight
        target.weight = new_weight
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous
            raise
        self._audit(
            "edge",
            target.id,
            "update_weight",
            before={"weight": previous},
            after={"weight": target.weight},
            source=target.metadata.get("source"),
        )
        return target

    def negate_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        source: str | None = None,
    ) -> Edge:
        """Гасит ребро, не удаляя его (DEBT-209).

        Вес уходит в минимум схемы (0.05), в метаданные пишется
        ``status = "negated"``. Ребро остаётся в графе как история, но
        поиск/генерация его не используют.
        """
        target = self._resolve_edge(edge)
        previous_weight = target.weight
        previous_metadata = dict(target.metadata)

        target.weight = Edge.MIN_WEIGHT
        target.metadata = {**previous_metadata, "status": "negated"}
        if source:
            target.metadata["negated_by"] = source

        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._audit(
            "edge",
            target.id,
            "negate",
            before={
                "weight": previous_weight,
                "status": previous_metadata.get("status"),
            },
            after={"weight": target.weight, "status": "negated"},
            source=source,
        )
        return target

    def retract_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        source: str | None = None,
        turn: int | None = None,
    ) -> Edge:
        """Отменяет собственное утверждение пользователя (M47.2, ADR-047 §4).

        В отличие от ``negate_edge`` («мир устроен иначе»), здесь ставится
        ``status = "retracted"``: пользователь сказал и берёт назад.
        Ребро не удаляется, вес уходит в минимум схемы; ``asserted_*``
        сохраняются для истории, ``retracted_by``/``retracted_turn``
        фиксируют отмену.
        """
        target = self._resolve_edge(edge)
        if target.status == STATUS_RETRACTED:
            return target
        previous_weight = target.weight
        previous_metadata = dict(target.metadata)
        metadata = {**previous_metadata, "status": STATUS_RETRACTED}
        if source:
            metadata["retracted_by"] = source
        if turn is not None:
            metadata["retracted_turn"] = turn
        target.weight = Edge.MIN_WEIGHT
        target.metadata = metadata
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._audit(
            "edge",
            target.id,
            "retract",
            before={
                "weight": previous_weight,
                "status": previous_metadata.get("status"),
            },
            after={
                "weight": target.weight,
                "status": STATUS_RETRACTED,
                "retracted_turn": metadata.get("retracted_turn"),
            },
            source=source,
        )
        return target

    def restore_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        source: str | None = None,
        turn: int | None = None,
        weight: float | None = None,
        by: str | None = None,
    ) -> Edge:
        """Возвращает погашенное/отменённое ребро в ``asserted`` (M47.2).

        Чинит оба неактивных статуса — ``negated`` (DEBT-316) и
        ``retracted``. Активные рёбра не трогает: подтверждение —
        отдельная операция ``confirm_edge``. Поля ``retracted_*`` и
        ``negated_by`` очищаются, ``asserted_turn`` обновляется.
        """
        target = self._resolve_edge(edge)
        if target.is_active:
            return target
        previous_weight = target.weight
        previous_metadata = dict(target.metadata)
        metadata = {
            key: value
            for key, value in previous_metadata.items()
            if key
            not in {
                "retracted_by",
                "retracted_turn",
                "negated_by",
                "confirmed_by",
                "confirmed_turn",
                "confirmed_session_id",
            }
        }
        metadata["status"] = STATUS_ASSERTED
        if source:
            metadata["source"] = source
        if turn is not None:
            metadata["asserted_turn"] = turn
        if by:
            metadata["asserted_by"] = by
        new_weight = 0.5 if weight is None else float(weight)
        if new_weight <= Edge.MIN_WEIGHT:
            new_weight = 0.5
        new_weight = round(
            min(Edge.MAX_WEIGHT, max(Edge.MIN_WEIGHT, new_weight)), 6
        )
        target.weight = new_weight
        target.metadata = metadata
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._audit(
            "edge",
            target.id,
            "restore",
            before={
                "weight": previous_weight,
                "status": previous_metadata.get("status"),
            },
            after={
                "weight": target.weight,
                "status": STATUS_ASSERTED,
                "asserted_turn": metadata.get("asserted_turn"),
            },
            source=source,
        )
        return target

    # --- belief-state (M47.1, ADR-047) ---------------------------------

    def _maybe_auto_confirm(self, existing: Edge, incoming: Edge) -> None:
        """Повторное утверждение того же триплета в другом ходу → confirmed.

        Повышаем только существующее ``asserted``-ребро: ``confirmed``
        уже подтверждено, ``negated``/``retracted`` требуют restore_edge
        (M47.2), а не тихого воскрешения.
        """
        incoming_turn = incoming.metadata.get("asserted_turn")
        existing_turn = existing.metadata.get("asserted_turn")
        if (
            existing.status != STATUS_ASSERTED
            or incoming_turn is None
            or existing_turn is None
            or incoming_turn == existing_turn
        ):
            return
        self.confirm_edge(
            existing,
            turn=incoming_turn,
            by=str(incoming.metadata.get("asserted_by") or "user"),
            session_id=incoming.metadata.get("session_id"),
        )

    def confirm_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        turn: int | None = None,
        by: str = "user",
        session_id: str | None = None,
    ) -> Edge:
        """``asserted → confirmed`` с записью в БД (ADR-047 §2).

        Не трогает рёбра в других статусах: подтверждать ``confirmed``
        или ``negated`` нечего.
        """
        target = self._resolve_edge(edge)
        if target.status != STATUS_ASSERTED:
            return target

        previous_weight = target.weight
        previous_metadata = dict(target.metadata)
        metadata = {
            **previous_metadata,
            "status": STATUS_CONFIRMED,
            "confirmed_by": by,
            "confirmed_session_id": session_id,
        }
        if turn is not None:
            metadata["confirmed_turn"] = turn
        target.metadata = metadata
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._audit(
            "edge",
            target.id,
            "confirm",
            before={
                "status": previous_metadata.get("status"),
                "weight": previous_weight,
            },
            after={
                "status": STATUS_CONFIRMED,
                "confirmed_turn": metadata.get("confirmed_turn"),
            },
            source=metadata.get("source"),
        )
        return target

    def set_status(
        self,
        edge_id: Edge | uuid.UUID | str,
        status: str,
        *,
        source: str | None = None,
    ) -> Edge:
        """Прямая смена belief-статуса ребра (M47.1)."""
        if status not in VALID_STATUSES:
            raise ValueError(f"Unknown edge status: {status!r}")
        target = self._resolve_edge(edge_id)
        if target.status == status:
            return target

        previous_weight = target.weight
        previous_metadata = dict(target.metadata)
        metadata = {**previous_metadata, "status": status}
        if status in INACTIVE_STATUSES:
            target.weight = Edge.MIN_WEIGHT
        elif target.weight <= Edge.MIN_WEIGHT:
            # Возврат из погашенного состояния: вес не должен остаться
            # на минимуме схемы, иначе ребро не всплывёт в поиске.
            target.weight = 0.5
        target.metadata = metadata
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._audit(
            "edge",
            target.id,
            "set_status",
            before={
                "status": previous_metadata.get("status"),
                "weight": previous_weight,
            },
            after={"status": status, "weight": target.weight},
            source=source,
        )
        return target

    def get_status(self, edge_id: Edge | uuid.UUID | str) -> str:
        """Belief-статус ребра; ребро без ``status`` читается как asserted."""
        return self._resolve_edge(edge_id).status

    def is_active(self, edge_id: Edge | uuid.UUID | str) -> bool:
        """Активно ли ребро (``asserted``/``confirmed``)."""
        return self._resolve_edge(edge_id).is_active

    def _resolve_edge(self, edge: Edge | uuid.UUID | str) -> Edge:
        if isinstance(edge, Edge):
            found = self.edges.get(edge.id)
            if found is None:
                raise KeyError(f"Edge {edge.id} is not in the graph")
            return found
        edge_uuid = (
            edge if isinstance(edge, uuid.UUID) else uuid.UUID(str(edge))
        )
        found = self.edges.get(edge_uuid)
        if found is None:
            raise KeyError(f"Edge {edge_uuid} is not in the graph")
        return found

    # --- audit ---------------------------------------------------------

    def _audit(
        self,
        entity_type: str,
        entity_id: uuid.UUID,
        action: str,
        *,
        before: dict | None = None,
        after: dict | None = None,
        source: str | None = None,
    ) -> None:
        """Пишет событие в audit-log, если хранилище это умеет."""
        logger = getattr(self.storage, "log_event", None)
        if logger is None:
            return
        logger(
            entity_type,
            entity_id,
            action,
            before=self._jsonable(before),
            after=self._jsonable(after),
            source=source,
        )

    @classmethod
    def _jsonable(cls, value):
        if isinstance(value, dict):
            return {key: cls._jsonable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._jsonable(item) for item in value]
        if isinstance(value, uuid.UUID):
            return str(value)
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value

    # --- introspection -------------------------------------------------

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def iter_nodes(self) -> Iterable[Node]:
        return self.nodes.values()

    def __len__(self) -> int:
        return len(self.nodes)
