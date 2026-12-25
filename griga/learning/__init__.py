"""Обучение: Хебб, обучение с учителем, забывание, эпизоды и рефлексия."""

from griga.learning.episode import (
    EpisodeJournal,
    SessionEpisode,
    TurnRecord,
    load_episode,
    save_episode,
)
from griga.learning.forgetting import Forgetting, ForgettingResult
from griga.learning.hebb import EdgeChange, HebbLearner
from griga.learning.reflection import (
    EdgeChange as ReflectionEdgeChange,
    Reflection,
    ReflectionReport,
)
from griga.learning.supervised import SupervisedLearner

__all__ = [
    "EdgeChange",
    "EpisodeJournal",
    "Forgetting",
    "ForgettingResult",
    "HebbLearner",
    "Reflection",
    "ReflectionEdgeChange",
    "ReflectionReport",
    "SessionEpisode",
    "SupervisedLearner",
    "TurnRecord",
    "load_episode",
    "save_episode",
]
