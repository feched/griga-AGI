"""Распространение активации по графу (ADR-003, ADR-050).

Базовый цикл ADR-003 сохранён для совместимости:
1. initialize — узлы реплики получают A = clamp (1.0).
2. spread     — волна по исходящим и входящим рёбрам.
3. clamp      — после каждого шага A <= clamp (по умолчанию 1.0).
4. working_memory — сортировка, отсечение A < T, топ-K.

M50 (ADR-050) добавляет ``step``: остаточную активацию между ходами.
Перед каждым ходом сохранённое состояние затухает на ``lingering_decay``,
свежие узлы реплики добавляются с clamp, взвешенная волна идёт до порога
(с ``lingering_max_depth`` как предохранителем), а узлы ниже
``lingering_threshold`` вытесняются из состояния.

Формула передачи (ADR-003):
    transfer = A(current) * W(edge) * D / max(2, log(1 + degree))
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator, Mapping

from griga.config import ActivationConfig, Config, load_config
from griga.graph.edge import (
    SCOPE_SESSION,
    SCOPE_SHARED,
    SCOPE_USER,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.tracing.marks import is_service_node


@dataclass(frozen=True)
class ActivatedNode:
    """Пара «узел + его активация» для рабочей памяти."""

    node: Node
    activation: float

    @property
    def id(self) -> uuid.UUID:
        return self.node.id

    @property
    def name(self) -> str:
        return self.node.name


@dataclass(frozen=True)
class WorkingMemory:
    """Топ-K активных узлов текущего хода."""

    items: tuple[ActivatedNode, ...]
    threshold: float
    top_k: int

    def __iter__(self) -> Iterator[ActivatedNode]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> ActivatedNode:
        return self.items[index]

    def node_ids(self) -> list[uuid.UUID]:
        return [item.id for item in self.items]

    def names(self) -> list[str]:
        return [item.name for item in self.items]

    def as_dict(self) -> dict[uuid.UUID, float]:
        return {item.id: item.activation for item in self.items}

    @property
    def is_empty(self) -> bool:
        return not self.items


class Spreader:
    """Волна активации по KnowledgeGraph."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | ActivationConfig | None = None,
        *,
        top_k: int | None = None,
        on_activate: Callable[[Node, Mapping[str, Any]], None] | None = None,
        session_meta: Any = None,
    ) -> None:
        self.session_meta = session_meta
        if config is None:
            config = load_config()

        if isinstance(config, Config):
            self.config = config.activation
            default_top_k = config.memory.top_k
        else:
            self.config = config
            default_top_k = 5

        self.graph = graph
        self.top_k = top_k if top_k is not None else default_top_k
        if self.top_k < 1:
            raise ValueError("top_k must be >= 1")
        self._on_activate = on_activate
        # M50: результат последнего ``step`` для диагностики и Dialogue.
        self.last_activation: dict[uuid.UUID, float] = {}
        self.last_memory: WorkingMemory | None = None

    # --- шаг 1: инициализация -----------------------------------------

    def initialize(
        self, nodes: Iterable[Node | uuid.UUID | str]
    ) -> dict[uuid.UUID, float]:
        """Выдаёт стартовым узлам A = clamp (1.0). Неизвестные узлы игнорирует."""
        activation: dict[uuid.UUID, float] = {}
        for item in nodes:
            node = self._resolve_node(item)
            if node is None or is_service_node(node):
                continue
            activation[node.id] = self.config.clamp
        return activation

    # --- шаг 2: волна ADR-003 -----------------------------------------

    def spread(
        self,
        nodes: Iterable[Node | uuid.UUID | str],
        *,
        max_depth: int | None = None,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
    ) -> dict[uuid.UUID, float]:
        """Запускает волну и возвращает активацию всех затронутых узлов."""
        activation = self.initialize(nodes)
        if not activation:
            return activation

        depth_limit = self.config.max_depth if max_depth is None else max_depth
        if depth_limit < 0:
            raise ValueError("max_depth must be >= 0")

        for _ in range(depth_limit):
            activation = self._step(
                activation,
                user_id=user_id,
                session_id=session_id,
            )
            if not self._has_active(activation):
                break

        return activation

    def _step(
        self,
        activation: dict[uuid.UUID, float],
        *,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
    ) -> dict[uuid.UUID, float]:
        next_activation = dict(activation)

        for node_id, level in activation.items():
            if level < self.config.threshold:
                continue

            node = self.graph.nodes.get(node_id)
            if node is None or is_service_node(node):
                continue

            outgoing, incoming = self._spreading_edges(
                node_id, user_id=user_id, session_id=session_id
            )
            fan = self._fan_factor(len(outgoing) + len(incoming))

            for edge in outgoing:
                self._deliver(
                    next_activation,
                    target_id=edge.target_id,
                    level=level,
                    weight=edge.weight,
                    fan=fan,
                )
            for edge in incoming:
                self._deliver(
                    next_activation,
                    target_id=edge.source_id,
                    level=level,
                    weight=edge.weight,
                    fan=fan,
                )

        # Шаг 3: жёсткий clamp после каждого шага.
        for node_id, level in next_activation.items():
            next_activation[node_id] = min(
                self.config.clamp, max(0.0, level)
            )

        return next_activation

    def _deliver(
        self,
        activation: dict[uuid.UUID, float],
        *,
        target_id: uuid.UUID,
        level: float,
        weight: float,
        fan: float,
    ) -> None:
        node = self.graph.nodes.get(target_id)
        if node is None or is_service_node(node):
            return

        transfer = level * weight * self.config.decay / fan
        if transfer <= 0.0:
            return

        current = activation.get(target_id, 0.0)
        activation[target_id] = min(self.config.clamp, current + transfer)

    def _fan_factor(self, degree: int) -> float:
        if not self.config.fan_effect:
            return 1.0
        return max(2.0, math.log1p(degree))

    def _has_active(self, activation: dict[uuid.UUID, float]) -> bool:
        return any(
            level >= self.config.threshold for level in activation.values()
        )

    # --- M50 (ADR-050): остаточная активация между ходами -------------

    def step(
        self,
        nodes: Iterable[Node | uuid.UUID | str],
        *,
        prior_state: Mapping[uuid.UUID, float] | None = None,
        max_depth: int | None = None,
        top_k: int | None = None,
        turn_index: int | None = None,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> dict[uuid.UUID, float]:
        """Один ход с остаточной активацией M50.

        ``prior_state`` — состояние после прошлого хода. Оно затухает на
        ``lingering_decay``; свежие узлы реплики добавляются с clamp.
        Волна взвешена ``edge.weight`` и останавливается по порогу
        (``lingering_max_depth`` — только предохранитель). В конце узлы
        ниже ``lingering_threshold`` вытесняются, а для активных узлов
        вызывается хук ``on_activate``.

        Возвращает новое состояние активации (dict node_id -> level);
        рабочая память доступна как ``last_memory`` и через
        ``working_memory(activation)``.
        """
        seed_nodes = [
            node
            for item in nodes
            if (node := self._resolve_node(item)) is not None
            and not is_service_node(node)
        ]
        seed_ids = {node.id for node in seed_nodes}

        activation: dict[uuid.UUID, float] = {}
        prior_ids: set[uuid.UUID] = set()
        if prior_state:
            for node_id, raw_level in prior_state.items():
                node = self.graph.nodes.get(node_id)
                if node is None or is_service_node(node):
                    continue
                try:
                    level = float(raw_level)
                except (TypeError, ValueError):
                    continue
                if level <= 0.0:
                    continue
                decayed = min(
                    self.config.clamp,
                    level * self.config.lingering_decay,
                )
                if decayed < self.config.lingering_threshold:
                    continue
                activation[node_id] = decayed
                prior_ids.add(node_id)

        # Свежие узлы текущей реплики важнее затухания прошлого хода.
        # Волну распространяют только они (и её прирост): остаточная
        # активация прошлых ходов просто затухает, иначе циклы рёбер
        # поддерживали бы старые темы бесконечно (M50.1).
        fresh_frontier: dict[uuid.UUID, float] = {}
        for node in seed_nodes:
            current = activation.get(node.id, 0.0)
            updated = min(
                self.config.clamp, current + self.config.clamp
            )
            activation[node.id] = updated
            fresh_frontier[node.id] = updated

        depth_limit = (
            self.config.lingering_max_depth
            if max_depth is None
            else max_depth
        )
        if depth_limit < 0:
            raise ValueError("max_depth must be >= 0")

        # Взвешенная волна: каждый следующий фронт — только прирост,
        # дошедший до узлов на предыдущей глубине. Порог отсекает
        # слабые/далёкие ветви раньше фиксированной глубины.
        frontier = fresh_frontier
        for _ in range(depth_limit):
            additions: dict[uuid.UUID, float] = {}
            for node_id, level in frontier.items():
                if level < self.config.lingering_threshold:
                    continue
                if node_id not in self.graph.nodes:
                    continue
                outgoing, incoming = self._spreading_edges(
                    node_id, user_id=user_id, session_id=session_id
                )
                fan = self._fan_factor(len(outgoing) + len(incoming))
                for edge, target_id in (
                    *((edge, edge.target_id) for edge in outgoing),
                    *((edge, edge.source_id) for edge in incoming),
                ):
                    target_node = self.graph.nodes.get(target_id)
                    if target_node is None or is_service_node(target_node):
                        continue
                    transfer = (
                        level * edge.weight * self.config.decay / fan
                    )
                    if transfer < self.config.lingering_threshold:
                        continue
                    additions[target_id] = (
                        additions.get(target_id, 0.0) + transfer
                    )

            if not additions:
                break

            next_frontier: dict[uuid.UUID, float] = {}
            for target_id, delta in additions.items():
                current = activation.get(target_id, 0.0)
                updated = min(self.config.clamp, current + delta)
                added = updated - current
                if added <= 0.0:
                    continue
                activation[target_id] = updated
                next_frontier[target_id] = added

            # Слабый фронт (ниже порога остаточной активации) не
            # распространяется дальше и не тратит глубину.
            frontier = {
                node_id: level
                for node_id, level in next_frontier.items()
                if level >= self.config.lingering_threshold
            }
            if not frontier:
                break

        activation = {
            node_id: level
            for node_id, level in activation.items()
            if level >= self.config.lingering_threshold
            and node_id in self.graph.nodes
            and not is_service_node(self.graph.nodes[node_id])
        }

        self.last_activation = dict(activation)
        memory = self.working_memory(activation, top_k=top_k)
        self.last_memory = memory
        self._notify_active(
            activation,
            memory,
            seed_ids=seed_ids,
            prior_ids=prior_ids,
            turn_index=turn_index,
            user_id=user_id,
            session_id=session_id,
            extra=context,
        )
        return activation

    def _notify_active(
        self,
        activation: Mapping[uuid.UUID, float],
        memory: WorkingMemory,
        *,
        seed_ids: set[uuid.UUID],
        prior_ids: set[uuid.UUID],
        turn_index: int | None,
        user_id: uuid.UUID | None,
        session_id: str | None,
        extra: Mapping[str, Any] | None,
    ) -> None:
        base = dict(extra or {})
        for node_id, level in sorted(
            activation.items(), key=lambda item: (-item[1], str(item[0]))
        ):
            if level < self.config.threshold:
                continue
            node = self.graph.nodes.get(node_id)
            if node is None or is_service_node(node):
                continue
            if node_id in seed_ids:
                source = "fresh"
            elif node_id in prior_ids:
                source = "lingering"
            else:
                source = "spread"
            context = {
                **base,
                "node_id": node_id,
                "turn_index": turn_index,
                "activation": round(level, 4),
                "source": source,
                "user_id": user_id,
                "session_id": session_id,
            }
            self.on_activate(node, context)

    def on_activate(
        self, node: Node, context: Mapping[str, Any]
    ) -> None:
        """M50.5: хук активации. В M50 по умолчанию no-op."""
        if self._on_activate is not None:
            self._on_activate(node, context)

    # --- M50.2: фильтры рёбер -----------------------------------------

    def _spreading_edges(
        self,
        node_id: uuid.UUID,
        *,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
    ) -> tuple[list[Any], list[Any]]:
        outgoing = [
            edge
            for edge in self.graph.get_out_edges(node_id)
            if self._edge_allowed(
                edge, user_id=user_id, session_id=session_id
            )
        ]
        incoming = [
            edge
            for edge in self.graph.get_in_edges(node_id)
            if self._edge_allowed(
                edge, user_id=user_id, session_id=session_id
            )
        ]
        return outgoing, incoming

    def _edge_allowed(
        self,
        edge: Any,
        *,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
    ) -> bool:
        """M50: что видно волне активации.

        * self-model сид не разогревает посторонние темы (M21);
        * из азбуки пропускаются только типизированные контекстные
          ``INCLUDES``; ``EXCLUDES`` не проводится никогда;
        * ``scope=user`` виден только своему пользователю;
        * ``scope=shared`` (M50, заготовка) виден всем;
        * ``scope=session`` — только своей сессии (если она задана).
        """
        metadata = getattr(edge, "metadata", {}) or {}
        source = self.graph.nodes.get(getattr(edge, "source_id", None))
        target = self.graph.nodes.get(getattr(edge, "target_id", None))
        if (source is not None and is_service_node(source)) or (
            target is not None and is_service_node(target)
        ):
            return False
        if metadata.get("seed") == "self_model":
            return False

        relation = edge.relation_type
        if relation is RelationType.EXCLUDES:
            return False
        if metadata.get("azbuka") and relation is not RelationType.INCLUDES:
            return False

        scope = getattr(edge, "effective_scope", None) or metadata.get("scope")
        if scope == "quarantine":
            return False
        if scope == "self" and not getattr(self.graph, "include_self", False):
            return False
        if scope == SCOPE_SHARED:
            return True
        if scope == SCOPE_SESSION and session_id is not None:
            return metadata.get("session_id") == session_id
        if scope == SCOPE_USER:
            effective_user = (
                user_id if user_id is not None else self.graph.owner_id
            )
            if effective_user is None:
                # Старые тесты/eval без владельца сохраняют прежнее поведение.
                return True
            meta_user = metadata.get("user_id") or metadata.get("owner_id")
            if edge.owner_id == effective_user:
                return True
            return meta_user is not None and str(meta_user) == str(
                effective_user
            )
        return True

    # --- шаг 4: рабочая память ---------------------------------------

    def working_memory(
        self,
        activation: dict[uuid.UUID, float],
        *,
        top_k: int | None = None,
    ) -> WorkingMemory:
        """Сортирует активные узлы, отсекает A < T и берёт топ-K."""
        limit = top_k if top_k is not None else self.top_k
        if limit < 1:
            raise ValueError("top_k must be >= 1")

        active: list[tuple[uuid.UUID, float]] = [
            (node_id, level)
            for node_id, level in activation.items()
            if level >= self.config.threshold
            and node_id in self.graph.nodes
            and not is_service_node(self.graph.nodes[node_id])
        ]
        active.sort(
            key=lambda item: (
                -item[1],
                self.graph.nodes[item[0]].name.casefold(),
                str(item[0]),
            )
        )

        items = tuple(
            ActivatedNode(
                node=self.graph.nodes[node_id],
                activation=round(level, 4),
            )
            for node_id, level in active[:limit]
        )
        return WorkingMemory(
            items=items,
            threshold=self.config.threshold,
            top_k=limit,
        )

    def activate(
        self,
        nodes: Iterable[Node | uuid.UUID | str],
        *,
        max_depth: int | None = None,
        top_k: int | None = None,
    ) -> WorkingMemory:
        """Удобный полный цикл: initialize -> spread -> working_memory."""
        activation = self.spread(nodes, max_depth=max_depth)
        return self.working_memory(activation, top_k=top_k)

    # --- helpers -------------------------------------------------------

    def _resolve_node(
        self, item: Node | uuid.UUID | str
    ) -> Node | None:
        if isinstance(item, Node):
            return self.graph.nodes.get(item.id)
        if isinstance(item, uuid.UUID):
            return self.graph.nodes.get(item)
        return self.graph.get_node(uuid.UUID(str(item)))
