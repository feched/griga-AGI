"""Reflection v0: пост-сессионный пересмотр графа без внешних сервисов (M51, ADR-051).

Рефлексия читает журнал эпизода (:mod:`griga.learning.episode`) и меняет
только вес/статус уже существующих рёбер (плюс создаёт ``inferred``-рёбра
``is_a`` для транзитивного замыкания). Никаких новых типов узлов, никаких
обращений к языковой модели и никаких списков тем/слов: все решения
опираются на структуру графа, метаданные рёбер и маркеры парсера.

Пять операций (в порядке применения):

1. ``repeat`` — ребро, затронутое в сессии два и более раз, усиливается
   (``* repeat_boost``), ``asserted`` становится ``confirmed``.
2. ``conflict_triple`` — новое ребро в слоте, где уже есть активное ребро
   с другим объектом (или ребро противоположной полярности), помечается
   ``validation="conflict"`` и оба ребра штрафуются (``* conflict_penalty``).
3. ``conflict_slot`` — для функционального слота профиля пользователя
   (идентичность: имя/профессия/место работы и т.п.) новое значение
   вытесняет старое: старый статус ``stale``, новый — ``asserted``.
4. ``reaction`` — если следующая реплика пользователя несёт негативный
   маркер, рёбра хода Гриши с источником ``SELF`` штрафуются
   (``* reaction_penalty``).
5. ``is_a_closure`` — транзитивное замыкание активных ``is_a``-рёбер,
   в пути которых есть новое ребро сессии (глубина ``max_is_a_depth``):
   создаётся ``inferred``-ребро с весом ``min`` весов пути.

Слот — это ``relation_type`` (для ``related_to`` уточнённый меткой
предиката парсера, например ``metadata["label"]``): слова тем в коде
рефлексии не перечисляются.

Результат каждой операции — :class:`EdgeChange`; итог — :class:`ReflectionReport`
и узел-событие ``NodeType.EVENT`` с ``metadata["kind"] == "reflection"``
(аудит-след и источник для следующего хода).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from griga.graph.edge import (
    ORIGIN_INFERRED,
    SCOPE_GLOBAL,
    SCOPE_USER,
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_STALE,
    Edge,
)
from griga.graph.edge_service import EdgeService
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType, label_matches
from griga.learning.episode import SessionEpisode
from griga.perception.parser import _EMOTION_LEXICON, _has_negation

REFLECTION_KIND = "reflection"

# Полный набор операций: всегда присутствует в отчёте (нули для
# неприменившихся), чтобы потребителям не приходилось гадать о ключах.
OPERATIONS = (
    "repeat",
    "conflict_triple",
    "conflict_slot",
    "reaction",
    "is_a_closure",
)

# Метки эмоций парсера (``_EMOTION_LEXICON``), которые считаются негативным
# реакции. Новых слов-маркеров здесь нет: только классификация уже
# существующих меток лексикона.
_NEGATIVE_EMOTION_LABELS = frozenset(
    {"грусть", "усталость", "агрессия", "тревога", "обида"}
)
_WORD_RE = re.compile(r"[а-яёa-z]+", re.IGNORECASE)


@dataclass(frozen=True)
class EdgeChange:
    """Одно изменение ребра, выполненное рефлексией."""

    edge_id: uuid.UUID
    before_weight: float
    after_weight: float
    before_status: str | None
    after_status: str | None
    operation: str


@dataclass(frozen=True)
class ReflectionReport:
    """Итог одного прогона рефлексии по эпизоду."""

    episode_id: str
    modified: tuple[EdgeChange, ...] = ()
    created: tuple[EdgeChange, ...] = ()
    operations: dict[str, int] = field(default_factory=dict)
    event_id: uuid.UUID | None = None


class Reflection:
    """Пересматривает рёбра графа по журналу завершённой сессии."""

    def __init__(
        self,
        kg: KnowledgeGraph,
        *,
        repeat_boost: float = 1.10,
        conflict_penalty: float = 0.95,
        reaction_penalty: float = 0.90,
        max_is_a_depth: int = 2,
    ) -> None:
        if repeat_boost <= 0.0:
            raise ValueError("repeat_boost must be > 0")
        if conflict_penalty <= 0.0:
            raise ValueError("conflict_penalty must be > 0")
        if reaction_penalty <= 0.0:
            raise ValueError("reaction_penalty must be > 0")
        if max_is_a_depth < 0:
            raise ValueError("max_is_a_depth must be >= 0")
        self.kg = kg
        # Блок 0.2 (D-02): единая точка мутаций рёбер — канон+зеркало,
        # слои/origin и аудит идут через EdgeService (как Hebb/Forgetting).
        self.edge_service = EdgeService(self.kg)
        self.repeat_boost = float(repeat_boost)
        self.conflict_penalty = float(conflict_penalty)
        self.reaction_penalty = float(reaction_penalty)
        self.max_is_a_depth = int(max_is_a_depth)
        self.last_report: ReflectionReport | None = None

    # --- публичный вход ------------------------------------------------

    def run(self, episode: SessionEpisode) -> ReflectionReport:
        """Выполняет рефлексию по эпизоду и пишет узел-событие."""
        existing = self._existing_report(episode.episode_id)
        if existing is not None:
            self.last_report = existing
            return existing

        operations: dict[str, int] = {name: 0 for name in OPERATIONS}
        changes: list[EdgeChange] = []

        def record(change: EdgeChange) -> None:
            changes.append(change)
            operations[change.operation] = (
                operations.get(change.operation, 0) + 1
            )

        self._run_repeat(episode, record)
        self._run_conflicts(episode, record)
        self._run_reaction(episode, record)
        self._run_is_a_closure(episode, record)

        created = tuple(
            change
            for change in changes
            if change.operation == "is_a_closure"
        )
        modified = tuple(
            change
            for change in changes
            if change.operation != "is_a_closure"
        )
        event_node = self._write_event(
            episode, modified, created, operations
        )
        report = ReflectionReport(
            episode_id=episode.episode_id,
            modified=modified,
            created=created,
            operations=operations,
            event_id=event_node.id,
        )
        self.last_report = report
        return report

    # --- вспомогательное ----------------------------------------------

    def _edge(self, edge_id: uuid.UUID | str) -> Edge | None:
        key = (
            edge_id
            if isinstance(edge_id, uuid.UUID)
            else uuid.UUID(str(edge_id))
        )
        edge = self.kg.edges.get(key)
        if edge is not None:
            return edge
        all_edges = getattr(self.kg, "_all_edges", {})
        return all_edges.get(key)

    @staticmethod
    def _clamp_weight(weight: float) -> float:
        return round(
            min(Edge.MAX_WEIGHT, max(Edge.MIN_WEIGHT, float(weight))), 6
        )

    @staticmethod
    def _slot_label(edge: Edge) -> str:
        if edge.relation_type is not RelationType.RELATED_TO:
            return ""
        return str(edge.metadata.get("label") or "").strip().casefold()

    @classmethod
    def _same_slot(cls, first: Edge, second: Edge) -> bool:
        if first.source_id != second.source_id:
            return False
        if first.relation_type is not second.relation_type:
            return False
        if first.relation_type is not RelationType.RELATED_TO:
            return True
        left = cls._slot_label(first)
        right = cls._slot_label(second)
        if not left or not right:
            return left == right
        return (
            left == right
            or label_matches(left, right)
            or label_matches(right, left)
        )

    def _is_identity_slot(self, edge: Edge) -> bool:
        checker = getattr(self.kg, "is_user_identity_edge", None)
        if callable(checker):
            return bool(checker(edge))
        return False

    @staticmethod
    def _episode_edge_ids(episode: SessionEpisode) -> list[uuid.UUID]:
        result: list[uuid.UUID] = []
        for turn in episode.turns:
            for edge_id in turn.created_edge_ids:
                edge_uuid = (
                    edge_id
                    if isinstance(edge_id, uuid.UUID)
                    else uuid.UUID(str(edge_id))
                )
                if edge_uuid not in result:
                    result.append(edge_uuid)
        return result

    @staticmethod
    def _episode_edge_rank(
        episode: SessionEpisode,
    ) -> dict[uuid.UUID, tuple[int, int]]:
        """Хронологический ранг ребра внутри эпизода: (ход, позиция)."""
        ranks: dict[uuid.UUID, tuple[int, int]] = {}
        for turn_index, turn in enumerate(episode.turns):
            for position, raw in enumerate(turn.created_edge_ids):
                edge_uuid = (
                    raw if isinstance(raw, uuid.UUID) else uuid.UUID(str(raw))
                )
                ranks.setdefault(edge_uuid, (turn_index, position))
        return ranks

    @staticmethod
    def _is_bootstrapped_edge(edge: Edge) -> bool:
        """Аксиома онтологии/самомодели, а не убеждение пользователя.

        ``azbuka`` и ``self_model`` — стартовые знания; ревизия конфликтов
        их не штрафует (иначе любое «ты глупый» метило бы конфликтом все
        черты самомодели Гриши).
        """
        metadata = edge.metadata or {}
        return (
            bool(metadata.get("azbuka"))
            or metadata.get("seed") == "self_model"
            or metadata.get("source") == "azbuka"
        )

    # --- 1. repeat -----------------------------------------------------

    def _run_repeat(
        self,
        episode: SessionEpisode,
        record: Any,
    ) -> None:
        # Ключ слота-триплета: (источник, тип связи, цель, владелец).
        # Внутри одного хода ребро считается один раз, даже если оно
        # попало и в created, и в updated.
        occurrences: dict[
            tuple[str, str, str, str | None], list[tuple[int, uuid.UUID]]
        ] = {}
        for index, turn in enumerate(episode.turns):
            edge_ids: list[uuid.UUID] = []
            for edge_id in turn.created_edge_ids:
                edge_ids.append(uuid.UUID(str(edge_id)))
            for item in turn.updated_edges:
                edge_ids.append(uuid.UUID(str(item[0])))
            seen_in_turn: set[uuid.UUID] = set()
            for edge_id in edge_ids:
                if edge_id in seen_in_turn:
                    continue
                seen_in_turn.add(edge_id)
                edge = self._edge(edge_id)
                if edge is None or not edge.is_active:
                    continue
                key = (
                    str(edge.source_id),
                    edge.relation_type.value,
                    str(edge.target_id),
                    str(edge.owner_id) if edge.owner_id else None,
                )
                occurrences.setdefault(key, []).append((index, edge.id))

        handled: set[uuid.UUID] = set()
        for items in occurrences.values():
            turns_touched = {index for index, _ in items}
            if len(turns_touched) < 2:
                continue
            edge = self._edge(items[-1][1])
            if edge is None or not edge.is_active or edge.id in handled:
                continue
            handled.add(edge.id)
            before_weight = edge.weight
            before_status = edge.status
            after_weight = self._clamp_weight(
                before_weight * self.repeat_boost
            )
            if after_weight != before_weight:
                self.edge_service.update_weight(edge, after_weight)
            if before_status == STATUS_ASSERTED:
                self.kg.set_status(
                    edge, STATUS_CONFIRMED, source="reflection:repeat"
                )
            if (
                edge.weight != before_weight
                or edge.status != before_status
            ):
                record(
                    EdgeChange(
                        edge_id=edge.id,
                        before_weight=before_weight,
                        after_weight=edge.weight,
                        before_status=before_status,
                        after_status=edge.status,
                        operation="repeat",
                    )
                )

    # --- 2/3. conflict_triple и conflict_slot --------------------------

    def _run_conflicts(
        self,
        episode: SessionEpisode,
        record: Any,
    ) -> None:
        conflict_done: set[uuid.UUID] = set()
        ranks = self._episode_edge_rank(episode)
        for edge_id in self._episode_edge_ids(episode):
            new_edge = self._edge(edge_id)
            if (
                new_edge is None
                or not new_edge.is_active
                or new_edge.metadata.get("inferred")
            ):
                continue

            candidates: list[Edge] = []
            for other in self.kg.get_out_edges(new_edge.source_id):
                if other.id == new_edge.id:
                    continue
                if other.relation_type is not new_edge.relation_type:
                    continue
                if not self._same_slot(new_edge, other):
                    continue
                if other.target_id == new_edge.target_id:
                    # Противоположная полярность: тот же триплет погашен.
                    if other.is_negated:
                        candidates.append(other)
                    continue
                if other.is_active and not self._is_bootstrapped_edge(other):
                    candidates.append(other)
            if not candidates:
                continue

            if self._is_identity_slot(new_edge):
                # Значение функционального слота вытесняет только более
                # СТАРЫЕ значения: новое (более поздний ход) всегда побеждает.
                new_rank = ranks.get(new_edge.id, (-1, 0))
                if any(
                    ranks.get(candidate.id, (-1, 0)) > new_rank
                    for candidate in candidates
                ):
                    # Это ребро уже вытеснено более поздним значением слота
                    # из этого же эпизода — его разберут на том ребре.
                    continue
                for old in candidates:
                    if not old.is_active:
                        continue
                    if ranks.get(old.id, (-1, 0)) >= new_rank:
                        continue
                    before_weight = old.weight
                    before_status = old.status
                    self.kg.set_status(
                        old,
                        STATUS_STALE,
                        source="reflection:conflict_slot",
                    )
                    record(
                        EdgeChange(
                            edge_id=old.id,
                            before_weight=before_weight,
                            after_weight=old.weight,
                            before_status=before_status,
                            after_status=old.status,
                            operation="conflict_slot",
                        )
                    )
                if new_edge.is_active:
                    before_weight = new_edge.weight
                    before_status = new_edge.status
                    if new_edge.status != STATUS_ASSERTED:
                        self.kg.set_status(
                            new_edge,
                            STATUS_ASSERTED,
                            source="reflection:conflict_slot",
                        )
                    # Новое значение слота всегда фиксируется в отчёте, даже
                    # если парсер уже поставил asserted: оно всплывёт в
                    # следующем ходе как подтверждённое рефлексией.
                    record(
                        EdgeChange(
                            edge_id=new_edge.id,
                            before_weight=before_weight,
                            after_weight=new_edge.weight,
                            before_status=before_status,
                            after_status=new_edge.status,
                            operation="conflict_slot",
                        )
                    )
                continue

            for affected in (new_edge, *candidates):
                self._mark_conflict(affected, conflict_done, record)

    def _mark_conflict(
        self,
        edge: Edge,
        done: set[uuid.UUID],
        record: Any,
    ) -> None:
        if edge.id in done:
            return
        done.add(edge.id)
        before_weight = edge.weight
        before_status = edge.status
        changed = False
        if edge.metadata.get("validation") != "conflict":
            edge.metadata["validation"] = "conflict"
            changed = True
        after_weight = before_weight
        if edge.is_active:
            candidate = self._clamp_weight(
                before_weight * self.conflict_penalty
            )
            if candidate != before_weight:
                self.edge_service.update_weight(edge, candidate)
                after_weight = edge.weight
                changed = True
        if changed and edge.weight == before_weight:
            # Менялись только метаданные — сохраняем ребро целиком через
            # сервис (не пишем в storage в обход, D-02).
            self.edge_service.save_edge(edge)
        # Блок 0.8: Reflection только сообщает о конфликте; trust понижает
        # единый TrustManager в EdgeService (идемпотентно по активному
        # конфликту). conflict_slot trust не штрафует.
        if changed:
            self.edge_service.trust_manager.report_conflict(
                edge,
                reason="conflict_triple",
                source="reflection:conflict_triple",
            )
        if changed:
            record(
                EdgeChange(
                    edge_id=edge.id,
                    before_weight=before_weight,
                    after_weight=after_weight,
                    before_status=before_status,
                    after_status=edge.status,
                    operation="conflict_triple",
                )
            )

    # --- 4. reaction ---------------------------------------------------

    def _has_negative_marker(self, text: str) -> bool:
        if not text:
            return False
        if _has_negation(text):
            return True
        normalized = text.casefold().replace("ё", "е")
        for word in _WORD_RE.findall(normalized):
            if _EMOTION_LEXICON.get(word) in _NEGATIVE_EMOTION_LABELS:
                return True
        return False

    def _run_reaction(
        self,
        episode: SessionEpisode,
        record: Any,
    ) -> None:
        turns = episode.turns
        for index in range(len(turns) - 1):
            current = turns[index]
            following = turns[index + 1]
            if not self._has_negative_marker(following.user_text):
                continue
            edge_ids: list[uuid.UUID] = []
            for edge_id in current.created_edge_ids:
                edge_ids.append(uuid.UUID(str(edge_id)))
            for item in current.updated_edges:
                edge_ids.append(uuid.UUID(str(item[0])))
            seen: set[uuid.UUID] = set()
            for edge_id in edge_ids:
                if edge_id in seen:
                    continue
                seen.add(edge_id)
                edge = self._edge(edge_id)
                if edge is None or not edge.is_active:
                    continue
                source = self.kg.nodes.get(edge.source_id)
                if source is None or source.node_type is not NodeType.SELF:
                    continue
                before_weight = edge.weight
                before_status = edge.status
                after_weight = self._clamp_weight(
                    before_weight * self.reaction_penalty
                )
                if after_weight == before_weight:
                    continue
                self.edge_service.update_weight(edge, after_weight)
                record(
                    EdgeChange(
                        edge_id=edge.id,
                        before_weight=before_weight,
                        after_weight=edge.weight,
                        before_status=before_status,
                        after_status=edge.status,
                        operation="reaction",
                    )
                )

    # --- 5. is_a_closure -----------------------------------------------

    def _run_is_a_closure(
        self,
        episode: SessionEpisode,
        record: Any,
    ) -> None:
        if self.max_is_a_depth < 2:
            return
        new_is_a: list[Edge] = []
        for edge_id in self._episode_edge_ids(episode):
            edge = self._edge(edge_id)
            if (
                edge is not None
                and edge.relation_type is RelationType.IS_A
                and edge.is_active
            ):
                new_is_a.append(edge)
        if not new_is_a:
            return

        adjacency: dict[uuid.UUID, list[Edge]] = {}
        incoming: dict[uuid.UUID, list[Edge]] = {}
        existing_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
        for edge in self.kg.edges.values():
            if edge.relation_type is not RelationType.IS_A:
                continue
            existing_pairs.add((edge.source_id, edge.target_id))
            if edge.is_active:
                adjacency.setdefault(edge.source_id, []).append(edge)
                incoming.setdefault(edge.target_id, []).append(edge)

        def backward_paths(
            node_id: uuid.UUID,
        ) -> list[tuple[uuid.UUID, float, int]]:
            results: list[tuple[uuid.UUID, float, int]] = []
            stack: list[tuple[uuid.UUID, float, int, frozenset[uuid.UUID]]] = [
                (node_id, float("inf"), 0, frozenset({node_id}))
            ]
            while stack:
                current, min_weight, depth, visited = stack.pop()
                if depth >= self.max_is_a_depth - 1:
                    continue
                for edge in incoming.get(current, ()):
                    source_id = edge.source_id
                    if source_id in visited:
                        continue
                    next_depth = depth + 1
                    next_min = min(min_weight, edge.weight)
                    results.append((source_id, next_min, next_depth))
                    stack.append(
                        (
                            source_id,
                            next_min,
                            next_depth,
                            visited | {source_id},
                        )
                    )
            return results

        def forward_paths(
            node_id: uuid.UUID,
        ) -> list[tuple[uuid.UUID, float, int]]:
            results: list[tuple[uuid.UUID, float, int]] = []
            stack: list[tuple[uuid.UUID, float, int, frozenset[uuid.UUID]]] = [
                (node_id, float("inf"), 0, frozenset({node_id}))
            ]
            while stack:
                current, min_weight, depth, visited = stack.pop()
                if depth >= self.max_is_a_depth - 1:
                    continue
                for edge in adjacency.get(current, ()):
                    target_id = edge.target_id
                    if target_id in visited:
                        continue
                    next_depth = depth + 1
                    next_min = min(min_weight, edge.weight)
                    results.append((target_id, next_min, next_depth))
                    stack.append(
                        (
                            target_id,
                            next_min,
                            next_depth,
                            visited | {target_id},
                        )
                    )
            return results

        seeds = list(new_is_a)
        for new_edge in seeds:
            left = [(new_edge.source_id, float("inf"), 0)]
            left.extend(backward_paths(new_edge.source_id))
            right = [(new_edge.target_id, float("inf"), 0)]
            right.extend(forward_paths(new_edge.target_id))
            for start_id, left_min, left_depth in left:
                for end_id, right_min, right_depth in right:
                    total_depth = left_depth + 1 + right_depth
                    if total_depth < 2 or total_depth > self.max_is_a_depth:
                        continue
                    if start_id == end_id:
                        continue
                    if (start_id, end_id) in existing_pairs:
                        continue
                    weight = self._clamp_weight(
                        min(new_edge.weight, left_min, right_min)
                    )
                    created = self._create_inferred_edge(
                        start_id,
                        end_id,
                        weight,
                        base=new_edge,
                        derived_from=[
                            edge_id
                            for edge_id in (new_edge.id,)
                        ],
                    )
                    if created is None:
                        continue
                    existing_pairs.add((start_id, end_id))
                    adjacency.setdefault(start_id, []).append(created)
                    incoming.setdefault(end_id, []).append(created)
                    record(
                        EdgeChange(
                            edge_id=created.id,
                            before_weight=0.0,
                            after_weight=created.weight,
                            before_status=None,
                            after_status=created.status,
                            operation="is_a_closure",
                        )
                    )

    def _create_inferred_edge(
        self,
        source_id: uuid.UUID,
        target_id: uuid.UUID,
        weight: float,
        *,
        base: Edge,
        derived_from: list[uuid.UUID],
    ) -> Edge | None:
        if self.kg.find_edge(
            source_id, target_id, RelationType.IS_A
        ) is not None:
            return None
        metadata: dict[str, Any] = {
            "inferred": True,
            "status": STATUS_ASSERTED,
            "label": RelationType.IS_A.label_ru,
            "source": "reflection:is_a_closure",
            "derived_from": [str(item) for item in derived_from],
        }
        for key in ("scope", "session_id", "user_id"):
            if base.metadata.get(key) is not None:
                metadata[key] = base.metadata[key]
        edge = Edge(
            source_id=source_id,
            target_id=target_id,
            relation_type=RelationType.IS_A,
            weight=weight,
            owner_id=base.owner_id,
            metadata=metadata,
        )
        added = self.edge_service.add_edge(edge)
        if added.id != edge.id:
            return None
        return added

    # --- аудит-событие и идемпотентность -------------------------------

    def _write_event(
        self,
        episode: SessionEpisode,
        modified: tuple[EdgeChange, ...],
        created: tuple[EdgeChange, ...],
        operations: dict[str, int],
    ) -> Node:
        payload_changes: list[dict[str, Any]] = []
        for kind, items in (("modified", modified), ("created", created)):
            for change in items:
                payload_changes.append(
                    {
                        "kind": kind,
                        "edge_id": str(change.edge_id),
                        "before_weight": change.before_weight,
                        "after_weight": change.after_weight,
                        "before_status": change.before_status,
                        "after_status": change.after_status,
                        "operation": change.operation,
                    }
                )
        metadata = {
            "kind": REFLECTION_KIND,
            "episode_id": episode.episode_id,
            "session_id": episode.session_id,
            "operations": dict(operations),
            "modified_edge_ids": [
                str(change.edge_id) for change in modified
            ],
            "created_edge_ids": [str(change.edge_id) for change in created],
            "timestamp": datetime.now().isoformat(),
            "changes": payload_changes,
        }
        node = Node(
            f"рефлексия_{episode.episode_id}",
            NodeType.EVENT,
            metadata=metadata,
            owner_id=episode.owner_id,
            scope=SCOPE_USER if episode.owner_id else SCOPE_GLOBAL,
            origin=ORIGIN_INFERRED,
        )
        return self.kg.add_node(node, session_id=episode.session_id)

    def _existing_report(
        self, episode_id: str
    ) -> ReflectionReport | None:
        for node in self.kg.nodes.values():
            if node.node_type is not NodeType.EVENT:
                continue
            metadata = node.metadata or {}
            if (
                metadata.get("kind") != REFLECTION_KIND
                or metadata.get("episode_id") != episode_id
            ):
                continue
            modified: list[EdgeChange] = []
            created: list[EdgeChange] = []
            stored_ops = metadata.get("operations") or {}
            operations = {
                name: int(stored_ops.get(name, 0)) for name in OPERATIONS
            }
            for key, value in stored_ops.items():
                if key not in operations:
                    operations[str(key)] = int(value)
            for item in metadata.get("changes") or []:
                try:
                    change = EdgeChange(
                        edge_id=uuid.UUID(str(item["edge_id"])),
                        before_weight=float(item.get("before_weight", 0.0)),
                        after_weight=float(item.get("after_weight", 0.0)),
                        before_status=item.get("before_status"),
                        after_status=item.get("after_status"),
                        operation=str(item.get("operation") or ""),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                if item.get("kind") == "created":
                    created.append(change)
                else:
                    modified.append(change)
            return ReflectionReport(
                episode_id=str(metadata.get("episode_id") or episode_id),
                modified=tuple(modified),
                created=tuple(created),
                operations=operations,
                event_id=node.id,
            )
        return None


# --- видимость рефлексии в следующем ходе ------------------------------


def latest_reflection_event(graph: KnowledgeGraph) -> Node | None:
    """Последний узел-событие рефлексии в видимой части графа."""
    candidates = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and (node.metadata or {}).get("kind") == REFLECTION_KIND
    ]
    if not candidates:
        return None
    return max(
        enumerate(candidates),
        key=lambda item: (
            str(item[1].metadata.get("timestamp") or ""),
            item[0],
        ),
    )[1]


def reflection_edge_ids(
    graph: KnowledgeGraph, event_id: uuid.UUID | str | None
) -> list[uuid.UUID]:
    """ID рёбер (изменённых и созданных), записанных в событии рефлексии."""
    if event_id is None:
        return []
    key = (
        event_id
        if isinstance(event_id, uuid.UUID)
        else uuid.UUID(str(event_id))
    )
    node = graph.nodes.get(key)
    if node is None:
        return []
    metadata = node.metadata or {}
    result: list[uuid.UUID] = []
    for raw in (
        list(metadata.get("modified_edge_ids") or [])
        + list(metadata.get("created_edge_ids") or [])
    ):
        try:
            edge_id = uuid.UUID(str(raw))
        except (TypeError, ValueError):
            continue
        if edge_id not in result:
            result.append(edge_id)
    return result


def reflection_seed_nodes(
    graph: KnowledgeGraph, event_id: uuid.UUID | str | None
) -> list[Node]:
    """Узлы-концы изменённых/созданных рёбер — свежие сиды следующего хода."""
    nodes: list[Node] = []
    seen: set[uuid.UUID] = set()
    for edge_id in reflection_edge_ids(graph, event_id):
        edge = graph.edges.get(edge_id)
        if edge is None or not edge.is_active:
            # Вытесненное (stale) значение не должно всплывать в рабочей
            # памяти следующего хода: поднимаем только актуальные рёбра.
            continue
        for node_id in (edge.source_id, edge.target_id):
            node = graph.nodes.get(node_id)
            if node is not None and node.id not in seen:
                seen.add(node.id)
                nodes.append(node)
    return nodes
