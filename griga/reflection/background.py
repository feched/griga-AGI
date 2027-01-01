"""Блок 0.7: фон ``is_idle`` без фонового цикла/потоков/таймеров.

Проверка выполняется только явным вызовом ``BackgroundTrigger.check`` /
``Dialogue.maybe_background_reflection``. Источник истины о простое —
``SessionMeta.is_idle_at`` и ``SessionRegistry.idle`` (порог из
``[sessions] idle_threshold_seconds``).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from griga.reflection.dream import DreamReplay, has_dream_replay
from griga.reflection.gestalt import find_open_gestalts, load_gestalt
from griga.reflection.models import (
    BackgroundReport,
    decide_priority,
    require_aware,
)
from griga.session.models import SessionMeta
from griga.session.time_provider import SystemTimeProvider, TimeProvider


def is_session_idle(meta: SessionMeta, *, now: datetime) -> bool:
    """Делегирует SessionMeta.is_idle_at(now) (порог — meta.idle_threshold_seconds)."""
    moment = require_aware(now)
    if meta is None:
        raise ValueError("session meta is required")
    return meta.is_idle_at(moment)


class BackgroundTrigger:
    """Триггер фона: только проверка is_idle по явному вызову."""

    def __init__(
        self,
        graph: Any,
        config: Any,
        *,
        clock: TimeProvider | None = None,
    ) -> None:
        self.graph = graph
        self.config = config
        self.clock = clock or SystemTimeProvider()

    def check(
        self,
        *,
        session_meta: SessionMeta | None = None,
        registry: Any | None = None,
        owner_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> BackgroundReport:
        moment = now if now is not None else self.clock.now()
        moment = require_aware(moment)
        if (
            not self.config.reflection.enabled
            or not self.config.reflection.background_enabled
        ):
            return BackgroundReport(skipped=True, reasons=("disabled",))

        candidates: list[SessionMeta] = []
        if session_meta is not None and is_session_idle(
            session_meta, now=moment
        ):
            candidates.append(session_meta)
        elif registry is not None:
            try:
                idle_metas = list(registry.idle(moment))
            except Exception:  # noqa: BLE001 - сбой реестра не должен падать
                idle_metas = []
            for meta in idle_metas:
                if meta is None:
                    continue
                if owner_id is not None and meta.user_id != owner_id:
                    continue
                candidates.append(meta)
        else:
            return BackgroundReport(skipped=True, reasons=("no_source",))

        reflection = self.config.reflection
        threshold = max(
            float(reflection.priority_threshold),
            float(reflection.background_min_itch),
        )
        checked = 0
        idle_ids = tuple(meta.session_id for meta in candidates)
        replayed: list[str] = []
        reasons: list[str] = []
        replay_engine = DreamReplay(
            self.graph, self.config, clock=self.clock
        )
        for meta in candidates:
            checked += 1
            owner = owner_id if owner_id is not None else meta.user_id
            if owner is None:
                reasons.append("no_owner")
                continue
            open_gestalts = [
                load_gestalt(node)
                for node in find_open_gestalts(self.graph, owner_id=owner)
            ]
            if not open_gestalts:
                reasons.append("no_gestalts")
                continue
            top = decide_priority(open_gestalts, now=moment, config=self.config)
            top_item = top[0] if top else None
            if top_item is None or top_item[0] < threshold:
                reasons.append("below_threshold")
                continue
            if (
                has_dream_replay(
                    self.graph,
                    owner_id=owner,
                    session_id=meta.session_id,
                )
                is not None
            ):
                reasons.append("already_replayed")
                continue
            report = replay_engine.run(
                owner_id=owner,
                session_id=meta.session_id,
                reason="idle",
                now=moment,
            )
            if report is None:
                reasons.append("not_run")
                continue
            replayed.append(meta.session_id)

        return BackgroundReport(
            checked_sessions=checked,
            idle_sessions=idle_ids,
            replayed_sessions=tuple(replayed),
            skipped=not replayed,
            reasons=tuple(reasons),
        )
