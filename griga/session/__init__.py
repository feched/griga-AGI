"""Контракт метаданных сессии (блок 0.3).

Пакет зависит только от стандартной библиотеки и ``griga.config`` —
обратный импорт из ``dialogue``/``graph``/``perception`` допустим.
"""

from griga.session.models import (
    CHANNEL_VALUES,
    Channel,
    SessionBudget,
    SessionMeta,
    legacy_session_meta,
)
from griga.session.registry import SessionRegistry
from griga.session.resources import QuotaExceededError, ResourceManager
from griga.session.time_provider import (
    FakeTimeProvider,
    SystemTimeProvider,
    TimeProvider,
)

__all__ = [
    "CHANNEL_VALUES",
    "Channel",
    "FakeTimeProvider",
    "QuotaExceededError",
    "ResourceManager",
    "SessionBudget",
    "SessionMeta",
    "SessionRegistry",
    "SystemTimeProvider",
    "TimeProvider",
    "legacy_session_meta",
]
