"""Реестр сессий: PostgreSQL/storage + write-through кэш (блок 0.3)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime
from typing import Any

from griga.config import Config
from griga.session.models import SessionMeta
from griga.session.time_provider import TimeProvider


class SessionRegistry:
    """Владелец жизненного цикла сессий поверх storage."""

    def __init__(self, storage: Any, config: Config, clock: TimeProvider) -> None:
        self.storage = storage
        self.config = config
        self.clock = clock
        self._cache: dict[str, SessionMeta] = {}

    @property
    def idle_threshold_seconds(self) -> float:
        return self.config.sessions.idle_threshold_seconds

    def _normalize(self, meta: SessionMeta) -> SessionMeta:
        return replace(
            meta,
            idle_threshold_seconds=self.idle_threshold_seconds,
            timestamp=meta.last_activity_at or meta.timestamp,
            last_activity_at=meta.last_activity_at,
        )

    def register(self, meta: SessionMeta) -> SessionMeta:
        stored = self._normalize(self.storage.save_session(meta))
        self._cache[meta.session_id] = stored
        return stored

    def touch(
        self, session_id: str, at: datetime | None = None
    ) -> SessionMeta:
        moment = at if at is not None else self.clock.now()
        stored = self.storage.touch_session(session_id, moment)
        if stored is None:
            raise KeyError(session_id)
        meta = self._normalize(stored)
        self._cache[session_id] = meta
        return meta

    def get(
        self, session_id: str, *, refresh: bool = False
    ) -> SessionMeta | None:
        if not refresh:
            cached = self._cache.get(session_id)
            if cached is not None:
                return cached
        stored = self.storage.load_session(session_id)
        if stored is None:
            self._cache.pop(session_id, None)
            return None
        meta = self._normalize(stored)
        self._cache[session_id] = meta
        return meta

    def list(
        self,
        owner_id: uuid.UUID | None = None,
        *,
        status: str | None = None,
        limit: int = 100,
        refresh: bool = True,
    ) -> list[SessionMeta]:
        rows = self.storage.load_sessions(
            owner_id, status=status, limit=limit
        )
        result = [self._normalize(row) for row in rows]
        if refresh:
            for meta in result:
                self._cache[meta.session_id] = meta
        return result

    def idle(self, now: datetime | None = None) -> list[SessionMeta]:
        moment = now if now is not None else self.clock.now()
        rows = self.storage.load_sessions(
            None,
            status="open",
            limit=10000,
        )
        result = []
        for row in rows:
            meta = self._normalize(row)
            self._cache[meta.session_id] = meta
            if meta.is_idle_at(moment):
                result.append(meta)
        return result

    def close(
        self, session_id: str, at: datetime | None = None
    ) -> SessionMeta:
        moment = at if at is not None else self.clock.now()
        stored = self.storage.close_session(session_id, moment)
        if stored is None:
            raise KeyError(session_id)
        meta = self._normalize(stored)
        self._cache[session_id] = meta
        return meta

    def invalidate(self, session_id: str | None = None) -> None:
        if session_id is None:
            self._cache.clear()
        else:
            self._cache.pop(session_id, None)
