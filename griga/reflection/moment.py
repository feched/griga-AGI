"""Блок 0.7: MomentReflection — короткая рефлексия в моменте (фаза A)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from griga.reflection.gestalt import apply_trace_to_gestalts
from griga.reflection.models import MomentReport
from griga.session.time_provider import SystemTimeProvider, TimeProvider


class MomentReflection:
    """Фаза A: короткая рефлексия по текущей AnswerTrace (без новой модели)."""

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

    def observe(
        self,
        trace: Any,
        *,
        owner_id: Any,
        session_id: str,
        turn_id: int,
        now: datetime | None = None,
    ) -> MomentReport:
        moment = now if now is not None else self.clock.now()
        return apply_trace_to_gestalts(
            self.graph,
            trace,
            owner_id=owner_id,
            session_id=session_id,
            turn_id=turn_id,
            now=moment,
            config=self.config,
        )
