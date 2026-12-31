"""Журнал эпизода сессии для пост-сессионной рефлексии (M51, ADR-051).

Эпизод — это упорядоченная последовательность ходов одной сессии:
какие рёбра созданы, какие существующие рёбра затронуты (и как менялся
вес), что сказал пользователь, что ответил Гриша и с каким интентом.
Данных достаточно, чтобы пересмотреть веса/статусы графа без внешних сервисов и без
повторного разбора реплик.

Эпизод хранится как обычный узел ``NodeType.EVENT`` с
``metadata["kind"] == "session_episode"`` (отдельной таблицы эпизодов
нет — ADR-001/ARCHITECTURE). Узел пишется в граф при закрытии сессии
(или явном вызове :func:`save_episode`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable

from griga.graph.edge import ORIGIN_INFERRED, SCOPE_GLOBAL, SCOPE_USER
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType


def _system_now() -> datetime:
    from griga.session.time_provider import SystemTimeProvider

    return SystemTimeProvider().now()

# Метка kind для узла-эпизода; рефлексия использует kind="reflection".
EPISODE_KIND = "session_episode"

# Явные маркеры конца сессии (реплика целиком, без учёта пунктуации/регистра).
SESSION_END_MARKERS = frozenset(
    {
        "пока",
        "спать",
        "до встречи",
        "до свидания",
        "выход",
        "exit",
        "quit",
        "/end",
        "/close",
        "/exit",
        "/quit",
    }
)


def is_session_end_text(text: str) -> bool:
    """Явное «пока»/«спать» или команда закрытия сессии."""
    normalized = " ".join(str(text or "").strip().casefold().split())
    if not normalized:
        return False
    if normalized in SESSION_END_MARKERS:
        return True
    return normalized.rstrip(".!?…") in SESSION_END_MARKERS


@dataclass
class TurnRecord:
    """Один ход сессии глазами журнала эпизода."""

    turn_id: int
    created_edge_ids: list[uuid.UUID] = field(default_factory=list)
    # (edge_id, вес до, вес после) для существующих рёбер, затронутых ходом.
    updated_edges: list[tuple[uuid.UUID, float, float]] = field(
        default_factory=list
    )
    user_text: str = ""
    assistant_text: str = ""
    intent: str = ""


@dataclass
class SessionEpisode:
    """Журнал одной сессии: ходы и границы её жизни."""

    session_id: str
    owner_id: uuid.UUID | None = None
    started_at: datetime = field(default_factory=_system_now)
    ended_at: datetime | None = None
    turns: list[TurnRecord] = field(default_factory=list)
    episode_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def is_closed(self) -> bool:
        return self.ended_at is not None

    def close(self, now: datetime | None = None) -> "SessionEpisode":
        """Закрывает эпизод: фиксирует ``ended_at`` (идемпотентно)."""
        if self.ended_at is None:
            self.ended_at = now or _system_now()
        return self

    @property
    def created_edge_ids(self) -> list[uuid.UUID]:
        """Все рёбра, созданные за сессию, в порядке появления."""
        result: list[uuid.UUID] = []
        for turn in self.turns:
            for edge_id in turn.created_edge_ids:
                if edge_id not in result:
                    result.append(edge_id)
        return result

    def to_metadata(self) -> dict[str, Any]:
        """JSON-совместимое представление для ``Node.metadata``."""
        return {
            "kind": EPISODE_KIND,
            "episode_id": self.episode_id,
            "session_id": self.session_id,
            "owner_id": str(self.owner_id) if self.owner_id else None,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "closed": self.ended_at is not None,
            "turns": [
                {
                    "turn_id": turn.turn_id,
                    "created_edge_ids": [
                        str(edge_id) for edge_id in turn.created_edge_ids
                    ],
                    "updated_edges": [
                        [str(edge_id), float(before), float(after)]
                        for edge_id, before, after in turn.updated_edges
                    ],
                    "user_text": turn.user_text,
                    "assistant_text": turn.assistant_text,
                    "intent": turn.intent,
                }
                for turn in self.turns
            ],
        }

    @classmethod
    def from_metadata(cls, metadata: dict[str, Any]) -> "SessionEpisode":
        """Восстанавливает эпизод из ``Node.metadata``."""
        owner_raw = metadata.get("owner_id")
        started_raw = metadata.get("started_at")
        ended_raw = metadata.get("ended_at")
        turns: list[TurnRecord] = []
        for item in metadata.get("turns") or []:
            turns.append(
                TurnRecord(
                    turn_id=int(item.get("turn_id", len(turns) + 1)),
                    created_edge_ids=[
                        uuid.UUID(str(edge_id))
                        for edge_id in item.get("created_edge_ids") or []
                    ],
                    updated_edges=[
                        (
                            uuid.UUID(str(item_edge[0])),
                            float(item_edge[1]),
                            float(item_edge[2]),
                        )
                        for item_edge in item.get("updated_edges") or []
                    ],
                    user_text=str(item.get("user_text") or ""),
                    assistant_text=str(item.get("assistant_text") or ""),
                    intent=str(item.get("intent") or ""),
                )
            )
        return cls(
            session_id=str(metadata.get("session_id") or ""),
            owner_id=uuid.UUID(str(owner_raw)) if owner_raw else None,
            started_at=(
                datetime.fromisoformat(str(started_raw))
                if started_raw
                else _system_now()
            ),
            ended_at=(
                datetime.fromisoformat(str(ended_raw)) if ended_raw else None
            ),
            turns=turns,
            episode_id=str(metadata.get("episode_id") or uuid.uuid4().hex),
        )


class EpisodeJournal:
    """Ведёт ``SessionEpisode`` во время сессии и сохраняет его в граф."""

    def __init__(
        self,
        session_id: str,
        owner_id: uuid.UUID | None = None,
        *,
        started_at: datetime | None = None,
        episode_id: str | None = None,
        episode: SessionEpisode | None = None,
    ) -> None:
        if episode is not None:
            if episode.session_id != session_id:
                raise ValueError("episode session_id mismatch")
            self.episode = episode
            self.episode.ended_at = None
            return
        self.episode = SessionEpisode(
            session_id=session_id,
            owner_id=owner_id,
            started_at=started_at or _system_now(),
            ended_at=None,
            turns=[],
            episode_id=episode_id or uuid.uuid4().hex,
        )

    def record_turn(
        self,
        *,
        created_edge_ids: Iterable[uuid.UUID] = (),
        updated_edges: Iterable[tuple[uuid.UUID, float, float]] = (),
        user_text: str = "",
        assistant_text: str = "",
        intent: str = "",
    ) -> TurnRecord:
        """Добавляет ход в журнал и возвращает его запись."""
        record = TurnRecord(
            turn_id=len(self.episode.turns) + 1,
            created_edge_ids=list(created_edge_ids),
            updated_edges=[
                (edge_id, float(before), float(after))
                for edge_id, before, after in updated_edges
            ],
            user_text=user_text,
            assistant_text=assistant_text,
            intent=intent,
        )
        self.episode.turns.append(record)
        return record

    def close(self, now: datetime | None = None) -> SessionEpisode:
        """Фиксирует конец эпизода (повторный вызов не меняет время)."""
        return self.episode.close(now)

    def persist(self, graph: KnowledgeGraph) -> Node:
        """Сохраняет эпизод в граф как узел-событие."""
        return save_episode(graph, self.episode)


def episode_node_name(episode_id: str) -> str:
    """Каноническое имя узла-эпизода (уникально в рамках владельца)."""
    return f"эпизод_{episode_id}"


def save_episode(graph: KnowledgeGraph, episode: SessionEpisode) -> Node:
    """Пишет/обновляет узел эпизода в графе и возвращает его."""
    name = episode_node_name(episode.episode_id)
    metadata = episode.to_metadata()
    existing = graph.find_node(name, NodeType.EVENT, episode.owner_id)
    if existing is None:
        node = Node(
            name,
            NodeType.EVENT,
            metadata=metadata,
            owner_id=episode.owner_id,
            scope=SCOPE_USER if episode.owner_id else SCOPE_GLOBAL,
            origin=ORIGIN_INFERRED,
        )
        return graph.add_node(node)
    existing.metadata.clear()
    existing.metadata.update(metadata)
    graph.storage.save_node(existing)
    return existing


def load_episode(
    graph: KnowledgeGraph, session_id: str
) -> SessionEpisode | None:
    """Находит последний сохранённый эпизод сессии ``session_id``."""
    candidates: list[Node] = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and node.metadata.get("kind") == EPISODE_KIND
        and node.metadata.get("session_id") == session_id
    ]
    if not candidates:
        return None
    # Последний по started_at; при равенстве — по порядку в графе.
    best = max(
        enumerate(candidates),
        key=lambda item: (
            str(item[1].metadata.get("started_at") or ""),
            item[0],
        ),
    )[1]
    return SessionEpisode.from_metadata(dict(best.metadata))


def load_latest_episode(
    graph: KnowledgeGraph,
) -> SessionEpisode | None:
    """Последний сохранённый эпизод в графе (любая сессия)."""
    candidates = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and node.metadata.get("kind") == EPISODE_KIND
    ]
    if not candidates:
        return None
    best = max(
        enumerate(candidates),
        key=lambda item: (
            str(item[1].metadata.get("started_at") or ""),
            item[0],
        ),
    )[1]
    return SessionEpisode.from_metadata(dict(best.metadata))
