"""Граф знаний в памяти с записью в PostgreSQL (ADR-006, шаг 4)."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import defaultdict
from typing import Iterable

from griga.graph.edge import (
    INACTIVE_STATUSES,
    ORIGIN_PROMOTED,
    ORIGIN_SYSTEM,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SELF,
    SCOPE_SESSION,
    SCOPE_USER,
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_RETRACTED,
    VALID_STATUSES,
    Edge,
    ScopeViolationError,
)
from griga.graph.layers import default_edge_layer, default_node_layer
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.session.models import SessionMeta
from griga.storage.postgres import PostgresStorage
from griga.tracing.marks import is_service_node

_AZBUKA_SERVICE_SECTIONS = frozenset({"service_word", "meta_lexicon"})


def _as_uuid(value: uuid.UUID | str) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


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
        session_id: str | None = None,
        include_self: bool = False,
        include_quarantine: bool = False,
        enforce_acl: bool = True,
        session_meta: SessionMeta | None = None,
        system_context: bool = False,
    ) -> None:
        if owner_id is not None and system_context:
            raise ValueError("system_context requires owner_id=None")
        self.storage = storage
        self.session_meta = session_meta
        self.owner_id = owner_id
        self.system_context = bool(system_context)
        self.include_global = include_global
        # M47.3 (ADR-047 §5): при заданной сессии session-рёбра чужих
        # сессий не индексируются. None — старое поведение (тесты/eval).
        self.session_id = session_id
        # Блок 0.2: self/quarantine выключены по умолчанию (ACL-04/ACL-06).
        self.include_self = include_self
        self.include_quarantine = include_quarantine
        # ACL-03: запрет прямой записи в general в пользовательском
        # контексте; легаси-фикстуры могут отключить явно.
        self.enforce_acl = enforce_acl
        self.nodes: dict[uuid.UUID, Node] = {}
        self.edges: dict[uuid.UUID, Edge] = {}
        self._all_edges: dict[uuid.UUID, Edge] = {}
        self._by_key: dict[tuple[str, NodeType, uuid.UUID | None], Node] = {}
        self._by_name: dict[tuple[str, uuid.UUID | None], list[Node]] = defaultdict(
            list
        )
        self._out_edges: dict[uuid.UUID, list[Edge]] = defaultdict(list)
        self._in_edges: dict[uuid.UUID, list[Edge]] = defaultdict(list)
        self.reload()

    # --- loading / indexes --------------------------------------------

    def reload(self) -> "KnowledgeGraph":
        try:
            nodes = self.storage.load_all_nodes(
                self.owner_id,
                include_global=self.include_global,
                include_self=self.include_self,
                include_quarantine=self.include_quarantine,
            )
            edges = self.storage.load_all_edges(
                self.owner_id,
                include_global=self.include_global,
                include_self=self.include_self,
                include_quarantine=self.include_quarantine,
            )
        except TypeError:
            # Легаси-дублёры хранилищ в тестах без параметров 0.2.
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

    def for_session(self, session_id: str | None) -> "KnowledgeGraph":
        """Новое представление того же графа в контексте другой сессии."""
        return KnowledgeGraph(
            self.storage,
            owner_id=self.owner_id,
            include_global=self.include_global,
            session_id=session_id,
            include_self=self.include_self,
            include_quarantine=self.include_quarantine,
            enforce_acl=self.enforce_acl,
            session_meta=self.session_meta,
            system_context=self.system_context,
        )

    def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self._all_edges.clear()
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

    def _is_edge_visible(self, edge: Edge) -> bool:
        """M47.3 + 0.2: quarantine/self скрыты по умолчанию, session — своя."""
        scope = edge.effective_scope
        if scope == SCOPE_QUARANTINE and not self.include_quarantine:
            return False
        if scope == SCOPE_SELF and not self.include_self:
            return False
        if self.session_id is None:
            return True
        if scope != SCOPE_SESSION:
            return True
        return edge.metadata.get("session_id") == self.session_id

    def _index_edge(self, edge: Edge) -> None:
        self._all_edges[edge.id] = edge
        if not self._is_edge_visible(edge):
            return
        self._index_visible_edge(edge)

    def _index_visible_edge(self, edge: Edge) -> None:
        self.edges[edge.id] = edge
        self._out_edges[edge.source_id].append(edge)
        self._in_edges[edge.target_id].append(edge)

    def _unindex_visible_edge(self, edge_id: uuid.UUID) -> None:
        edge = self.edges.pop(edge_id, None)
        if edge is None:
            return
        out_bucket = self._out_edges.get(edge.source_id)
        if out_bucket is not None:
            out_bucket[:] = [item for item in out_bucket if item.id != edge_id]
        in_bucket = self._in_edges.get(edge.target_id)
        if in_bucket is not None:
            in_bucket[:] = [item for item in in_bucket if item.id != edge_id]

    def _refresh_edge_visibility(self, edge: Edge) -> None:
        """Пересчитывает видимость ребра после смены scope/статуса."""
        self._all_edges[edge.id] = edge
        visible = self._is_edge_visible(edge)
        indexed = edge.id in self.edges
        if visible and not indexed:
            self._index_visible_edge(edge)
        elif not visible and indexed:
            self._unindex_visible_edge(edge.id)

    def _find_any_edge(
        self,
        source_id: uuid.UUID,
        target_id: uuid.UUID,
        relation_type: RelationType,
    ) -> Edge | None:
        """Ищет ребро и среди скрытых session-рёбер (для подтверждения)."""
        for edge in self._all_edges.values():
            if (
                edge.source_id == source_id
                and edge.target_id == target_id
                and edge.relation_type == relation_type
            ):
                return edge
        return None

    def is_user_identity_edge(self, edge: Edge) -> bool:
        """M51: является ли ребро identity-слотом пользователя (ADR-047 §5).

        Публичная обёртка для рефлексии: ей нужно отличать функциональные
        слоты профиля от обычных отношений без списков слов в learning.
        """
        return self._is_user_identity_edge(
            edge, self.nodes.get(edge.source_id)
        )

    @staticmethod
    def _is_user_identity_edge(edge: Edge, source: Node | None) -> bool:
        if source is None or source.node_type is not NodeType.USER:
            return False
        if edge.relation_type in {
            RelationType.IS_A,
            RelationType.WORKS_AS,
            RelationType.WORKS_IN,
        }:
            return True
        return (
            edge.relation_type is RelationType.RELATED_TO
            and str(edge.metadata.get("label") or "").strip().casefold()
            in {"имя", "работать", "работать_в"}
        )

    @staticmethod
    def _is_user_state_edge(edge: Edge, source: Node | None) -> bool:
        return (
            source is not None
            and source.node_type is NodeType.USER
            and edge.relation_type is RelationType.HAS_PROPERTY
        )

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
        if node is not None and (
            _is_azbuka_service(node) or is_service_node(node)
        ):
            node = None
        # Профильный USER-узел может называться «пользователь <имя>»
        # (UserDirectory.node_name); каноническое обращение «пользователь»
        # должно находить его по типу и владельцу.
        if (
            node is None
            and (node_type is None or node_type is NodeType.USER)
            and name.strip().casefold() == "пользователь"
        ):
            node = self.find_user_node(owner_id)
            if node is not None and (
                _is_azbuka_service(node) or is_service_node(node)
            ):
                node = None
        if node is None and owner_id is not None:
            node = self.find_node(name, node_type, None)
            if node is not None and (
                _is_azbuka_service(node) or is_service_node(node)
            ):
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

    # --- writes --------------------------------------------------------

    def _is_user_context(self, session_id: str | None = None) -> bool:
        # D-05: ACL активен всегда, независимо от owner_id; явный
        # system_context=True — единственный способ писать global без
        # системного/промоутнутого origin.
        return not self.system_context

    def _check_acl_write(
        self,
        *,
        scope: str,
        origin: str | None,
        session_id: str | None = None,
    ) -> None:
        """ACL-03: general — только system/promoted или system_context."""
        if not self.enforce_acl:
            return
        if scope != SCOPE_GLOBAL:
            return
        if origin in {ORIGIN_SYSTEM, ORIGIN_PROMOTED}:
            return
        if self.system_context:
            return
        raise ScopeViolationError(
            "direct write to general is forbidden; use quarantine/promotion"
        )

    def add_node(self, node: Node, *, session_id: str | None = None) -> Node:
        """Сохраняет узел в БД и добавляет в память.

        Если такой же (имя+тип+владелец) уже есть — возвращает существующий:
        дедупликация важнее, чем создание второго «Растения».
        """
        # Блок 0.4: новые узлы не должны получать NULL scope/origin.
        if node.scope is None or node.origin is None:
            default_scope, default_origin = default_node_layer(node)
            if node.scope is None:
                node.scope = default_scope
            if node.origin is None:
                node.origin = default_origin
        scope = node.scope or str(node.metadata.get("scope") or "")
        origin = node.origin or (
            str(node.metadata.get("origin")) if node.metadata.get("origin") else None
        )
        if scope:
            self._check_acl_write(
                scope=scope, origin=origin, session_id=session_id
            )
        existing = self.find_node(node.name, node.node_type, node.owner_id)
        if existing is not None:
            return existing

        node.id = self.storage.save_node(node)
        self._index_node(node)
        self._audit(
            "node",
            node.id,
            "create",
            after=self._audit_entity_payload("node", node),
            source=self._audit_source_code(node.metadata),
            session_id=session_id or self.session_id,
            scope=node.effective_scope,
        )
        return node

    def add_edge(self, edge: Edge, *, session_id: str | None = None) -> Edge:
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
        # Блок 0.4: новые рёбра не должны получать NULL scope/origin.
        if edge.scope is None or edge.origin is None:
            default_scope, default_origin = default_edge_layer(edge)
            if edge.scope is None:
                edge.scope = default_scope
            if edge.origin is None:
                edge.origin = default_origin
        scope = edge.scope or str(edge.metadata.get("scope") or "")
        origin = edge.origin or (
            str(edge.metadata.get("origin")) if edge.metadata.get("origin") else None
        )
        if scope:
            self._check_acl_write(
                scope=scope, origin=origin, session_id=session_id
            )

        existing = self.find_edge(
            edge.source_id, edge.target_id, edge.relation_type
        )
        if existing is None and self.session_id is not None:
            # M47.3: ребро могло быть создано в другой сессии и скрыто
            # фильтром. Повтор того же триплета — это подтверждение:
            # identity превращается в user-scope, has_property остаётся
            # сессионным и переезжает в текущую сессию.
            candidate = self._find_any_edge(
                edge.source_id, edge.target_id, edge.relation_type
            )
            if candidate is not None and candidate.id not in self.edges:
                existing = candidate

        if existing is not None:
            if existing.is_active:
                if edge.is_active:
                    self._maybe_auto_confirm(existing, edge)
                    self._maybe_rehome_session_edge(existing, edge)
            elif edge.is_active:
                # M47.2 (ADR-047, DEBT-316): положительное утверждение того
                # же триплета после negated/retracted явно возвращает ребро
                # в активное состояние. Мир так лечится от «синяя → нет,
                # зелёная → синяя», пользователь — от «я обзор → я не обзор
                # → я обзор».
                restored = self.restore_edge(
                    existing,
                    source=edge.metadata.get("source"),
                    turn=edge.metadata.get("asserted_turn"),
                    weight=edge.weight,
                    by=edge.metadata.get("asserted_by"),
                    session_id=session_id
                    or edge.metadata.get("session_id")
                    or self.session_id,
                )
                # M47.3: восстановление в другой сессии подчиняется scope
                # нового утверждения (иначе identity осталась бы скрытой
                # session-scope прошлой сессии).
                if "scope" in edge.metadata:
                    previous = dict(restored.metadata)
                    restored.metadata["scope"] = edge.metadata.get("scope")
                    restored.metadata["session_id"] = edge.metadata.get(
                        "session_id"
                    )
                    restored.scope = edge.metadata.get("scope")
                    try:
                        self.storage.save_edge(restored)
                    except Exception:
                        restored.metadata = previous
                        raise
                self._refresh_edge_visibility(restored)
                existing = restored
            return existing

        edge.id = self.storage.save_edge(edge)
        self._index_edge(edge)
        self._audit(
            "edge",
            edge.id,
            "create",
            after=self._audit_entity_payload("edge", edge),
            source=self._audit_source_code(edge.metadata),
            session_id=session_id
            or edge.metadata.get("session_id")
            or self.session_id,
            scope=edge.effective_scope,
        )
        return edge

    def _maybe_rehome_session_edge(self, existing: Edge, incoming: Edge) -> None:
        """M47.3: session-факт из чужой сессии переезжает в текущую.

        ``has_property`` («я устал») остаётся ``scope="session"`` даже
        после подтверждения, поэтому при повторе в новой сессии ребро
        должно принадлежать новой сессии, а не старой.
        """
        if existing.metadata.get("scope") != SCOPE_SESSION:
            return
        if incoming.metadata.get("scope") != SCOPE_SESSION:
            return
        target_session = incoming.metadata.get("session_id")
        if (
            not target_session
            or existing.metadata.get("session_id") == target_session
        ):
            return
        previous = dict(existing.metadata)
        existing.metadata["session_id"] = target_session
        try:
            self.storage.save_edge(existing)
        except Exception:
            existing.metadata = previous
            raise
        self._refresh_edge_visibility(existing)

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
        session_id: str | None = None,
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
            session_id=session_id or self.session_id,
        )
        return target

    def retract_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        source: str | None = None,
        turn: int | None = None,
        session_id: str | None = None,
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
            session_id=session_id or self.session_id,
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
        session_id: str | None = None,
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
            session_id=session_id or self.session_id,
        )
        return target

    # --- belief-state (M47.1, ADR-047) ---------------------------------

    def _maybe_auto_confirm(self, existing: Edge, incoming: Edge) -> None:
        """Повторное утверждение того же триплета в другом ходу → confirmed.

        Повышаем только существующее ``asserted``-ребро: ``confirmed``
        уже подтверждено, ``negated``/``retracted`` требуют restore_edge
        (M47.2), а не тихого воскрешения. M47.3: тот же ход в *другой*
        сессии тоже считается подтверждением (номера ходов сессий не
        связаны).
        """
        incoming_turn = incoming.metadata.get("asserted_turn")
        existing_turn = existing.metadata.get("asserted_turn")
        if (
            existing.status != STATUS_ASSERTED
            or incoming_turn is None
            or existing_turn is None
        ):
            return
        same_session = (
            existing.metadata.get("session_id")
            == incoming.metadata.get("session_id")
        )
        if incoming_turn == existing_turn and same_session:
            return
        self.confirm_edge(
            existing,
            turn=incoming_turn,
            by=str(incoming.metadata.get("asserted_by") or "user"),
            session_id=incoming.metadata.get("session_id") or self.session_id,
        )

    def confirm_edge(
        self,
        edge: Edge | uuid.UUID | str,
        *,
        turn: int | None = None,
        by: str = "user",
        session_id: str | None = None,
    ) -> Edge:
        """``asserted → confirmed`` с записью в БД (ADR-047 §2, §5).

        Не трогает рёбра в других статусах: подтверждать ``confirmed``
        или ``negated`` нечего. При подтверждении identity пользователя
        session-scope повышается до пользовательского; ``has_property``
        («я устал») остаётся сессионным.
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

        source = self.nodes.get(target.source_id)
        scope = metadata.get("scope")
        if self._is_user_state_edge(target, source):
            # Состояние («я устал») — не профиль; сессионность сохраняется.
            if scope is None and self.session_id is not None:
                metadata["scope"] = SCOPE_SESSION
                metadata["session_id"] = self.session_id
        elif scope == SCOPE_SESSION and self._is_user_identity_edge(
            target, source
        ):
            # Подтверждённая личность видна всем сессиям владельца.
            metadata["scope"] = SCOPE_USER
            metadata["session_id"] = None
        elif scope in {SCOPE_GLOBAL, SCOPE_USER}:
            metadata["session_id"] = None
        elif scope is None and self._is_user_identity_edge(target, source):
            metadata["scope"] = SCOPE_USER
            metadata["session_id"] = None

        target.metadata = metadata
        if "scope" in metadata:
            target.scope = metadata.get("scope")
        try:
            self.storage.save_edge(target)
        except Exception:
            target.weight = previous_weight
            target.metadata = previous_metadata
            raise
        self._refresh_edge_visibility(target)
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
                "confirmed_session_id": metadata.get("confirmed_session_id"),
                "scope": metadata.get("scope"),
                "session_id": metadata.get("session_id"),
            },
            source=metadata.get("source"),
            session_id=session_id or self.session_id,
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
            found = self.edges.get(edge.id) or self._all_edges.get(edge.id)
            if found is None:
                raise KeyError(f"Edge {edge.id} is not in the graph")
            return found
        edge_uuid = (
            edge if isinstance(edge, uuid.UUID) else uuid.UUID(str(edge))
        )
        found = self.edges.get(edge_uuid) or self._all_edges.get(edge_uuid)
        if found is None:
            raise KeyError(f"Edge {edge_uuid} is not in the graph")
        return found

    def delete_node(self, node_id: uuid.UUID | str) -> None:
        """Удаляет узел из памяти и хранилища (без нового audit-события)."""
        node_uuid = _as_uuid(node_id)
        node = self.nodes.get(node_uuid)
        if node is None:
            return
        storage = getattr(self, "storage", None)
        deleter = getattr(storage, "delete_node", None)
        if callable(deleter):
            deleter(node_uuid)
        incident = [
            edge
            for edge in list(self._all_edges.values())
            if edge.source_id == node_uuid or edge.target_id == node_uuid
        ]
        for edge in incident:
            self._unindex_visible_edge(edge.id)
            self._all_edges.pop(edge.id, None)
        self.nodes.pop(node_uuid, None)
        self._by_key.pop(
            self._key(node.name, node.node_type, node.owner_id), None
        )
        bucket_key = (node.name.strip().casefold(), node.owner_id)
        bucket = self._by_name.get(bucket_key)
        if bucket is not None:
            bucket[:] = [item for item in bucket if item.id != node_uuid]
            if not bucket:
                self._by_name.pop(bucket_key, None)

    # --- audit ---------------------------------------------------------

    _AUDIT_SOURCE_RE = re.compile(r"^[a-z0-9_:-]{1,32}$")

    @staticmethod
    def _metadata_sha256(metadata: dict | None) -> str:
        canonical = json.dumps(
            metadata or {},
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _audit_source_code(cls, metadata: dict | None) -> str:
        """Короткий код source для audit-события; сырой текст — redacted."""
        meta = metadata or {}
        if isinstance(meta.get("source_code"), str):
            code = str(meta["source_code"])
            if cls._AUDIT_SOURCE_RE.match(code):
                return code
        value = meta.get("source")
        if isinstance(value, str) and cls._AUDIT_SOURCE_RE.match(value):
            return value
        return "redacted"

    @classmethod
    def _audit_entity_payload(cls, entity_type: str, entity) -> dict:
        """Белый список полей create-аудита: без metadata-значений и имён."""
        metadata = getattr(entity, "metadata", None) or {}
        keys = sorted(str(key) for key in metadata)
        payload = {
            "id": getattr(entity, "id", None),
            "scope": getattr(entity, "effective_scope", None),
            "origin": getattr(entity, "origin", None),
            "owner_id": getattr(entity, "owner_id", None),
            "metadata_keys": keys,
            "metadata_sha256": cls._metadata_sha256(metadata),
        }
        if entity_type == "node":
            payload.update(
                {
                    "type": getattr(getattr(entity, "node_type", None), "value", None)
                    or str(getattr(entity, "node_type", "")),
                    "confidence": getattr(entity, "confidence", None),
                    "name_sha256": hashlib.sha256(
                        str(getattr(entity, "name", "")).encode("utf-8")
                    ).hexdigest(),
                }
            )
        else:
            payload.update(
                {
                    "source_id": getattr(entity, "source_id", None),
                    "target_id": getattr(entity, "target_id", None),
                    "relation_type": getattr(
                        getattr(entity, "relation_type", None), "value", None
                    )
                    or str(getattr(entity, "relation_type", "")),
                    "weight": getattr(entity, "weight", None),
                    "status": getattr(entity, "status", None),
                }
            )
        return payload

    def _audit(
        self,
        entity_type: str,
        entity_id: uuid.UUID,
        action: str,
        *,
        before: dict | None = None,
        after: dict | None = None,
        source: str | None = None,
        session_id: str | None = None,
        owner_id: uuid.UUID | None = None,
        scope: str | None = None,
    ) -> None:
        """Пишет событие в audit-log, если хранилище это умеет."""
        logger = getattr(self.storage, "log_event", None)
        if logger is None:
            return
        effective_session = (
            session_id if session_id is not None else self.session_id
        )
        kwargs = {
            "before": self._jsonable(before),
            "after": self._jsonable(after),
            "source": source,
            "session_id": effective_session,
            "owner_id": owner_id if owner_id is not None else self.owner_id,
            "scope": scope,
        }
        try:
            logger(entity_type, entity_id, action, **kwargs)
        except TypeError:
            # Совместимость с тестовыми хранилищами без новых полей.
            kwargs.pop("owner_id", None)
            kwargs.pop("scope", None)
            try:
                logger(entity_type, entity_id, action, **kwargs)
            except TypeError:
                kwargs.pop("session_id", None)
                logger(entity_type, entity_id, action, **kwargs)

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
