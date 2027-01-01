"""Рефлексия v1 (блок 0.7): гештальты, фон, сон-реплей, агрегаты.

Пакет не тянет тяжёлых импортов при ``import griga.reflection``: подмодули
загружаются явно (``models``, ``gestalt``, ``moment``, ``dream``,
``background``, ``aggregates``).
"""

from __future__ import annotations

__all__ = [
    "GESTALT_SCHEMA",
    "GESTALT_KIND",
    "GESTALT_SOURCE",
    "DREAM_SCHEMA",
    "DREAM_KIND",
    "DREAM_SOURCE",
    "AGGREGATE_SCHEMA",
    "AGGREGATE_KIND",
    "GENERAL_SCHEMA",
    "GENERAL_KIND",
    "MOMENT_SOURCE",
    "Gestalt",
    "MomentReport",
    "BackgroundReport",
    "DreamReport",
    "AggregateDelta",
    "AggregateSnapshot",
    "GeneralReport",
    "gestalt_dedup_key",
    "gestalt_opaque_id",
    "itch_score",
    "decide_priority",
    "should_act",
    "should_run_dream",
    "build_aggregate_delta",
    "merge_aggregate_deltas",
]
