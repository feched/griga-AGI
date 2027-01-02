"""Интерактивная команда ``/reflect`` (блок 0.7, pre-Phase 1 P5).

Общий обработчик для ``cli.py`` и ``agent.py``. Выводит только счётчики,
коды и короткие id: без сырых реплик, имён узлов/лемм, ``owner_id`` и
полных UUID. Сон-реплей и запись агрегата защищены от повтора в рамках
одной сессии через ``state``.
"""

from __future__ import annotations

import logging
from typing import Any

from griga.reflection.aggregates import (
    record_reflection_aggregate,
    run_general_reflection,
)

REFLECT_SUBCOMMANDS = ("sleep", "background", "aggregate", "general")
REFLECT_USAGE = "Использование: /reflect [sleep|background|aggregate|general]"
REFLECT_HELP = (
    REFLECT_USAGE
    + "\nПодкоманды: sleep — сон-реплей, background — проверка простоя, "
    "aggregate — записать анонимный агрегат, general — общая рефлексия; "
    "без аргумента — сводка сессии."
)

_LOGGER = logging.getLogger(__name__)

_DISABLED_MESSAGE = "Рефлексия выключена ([reflection] enabled = false)."
_LEGACY_MESSAGE = (
    "Рефлексия 0.7 недоступна: легаси-сессия без SessionMeta/SessionRegistry."
)


def _is_legacy_session(dialogue: Any) -> bool:
    if getattr(dialogue, "owner_id", None) is None:
        return True
    meta = getattr(dialogue, "session_meta", None)
    if meta is None:
        return True
    channel = getattr(meta, "channel", None)
    channel_value = getattr(channel, "value", channel)
    if getattr(dialogue, "registry", None) is None and (
        channel_value == "test"
        or getattr(meta, "last_activity_at", None) is None
    ):
        return True
    return False


def _guard(dialogue: Any, config: Any) -> str | None:
    reflection = getattr(config, "reflection", None)
    if not bool(getattr(reflection, "enabled", False)):
        return _DISABLED_MESSAGE
    if _is_legacy_session(dialogue):
        return _LEGACY_MESSAGE
    return None


def _counts_text(pairs: Any) -> str:
    items = [f"{name}={value}" for name, value in (pairs or ())]
    return ", ".join(items) if items else "—"


def _failure(sub: str, exc: Exception) -> str:
    _LOGGER.debug(
        "reflect %s failed: %s", sub, type(exc).__name__, exc_info=True
    )
    return f"Не удалось выполнить /reflect {sub}: {type(exc).__name__}."


def _summary(dialogue: Any, now: Any) -> str:
    delta = dialogue.reflection_aggregate_delta(now=now)
    if delta is None:
        return "Сводка недоступна: нет данных сессии или рефлексия выключена."
    return (
        f"Рефлексия 0.7 (сессия): ходов={delta.turns}; "
        f"claims total={delta.claims_total} "
        f"supported={delta.claims_supported} "
        f"soft={delta.claims_soft} "
        f"unsupported={delta.claims_unsupported} "
        f"contradicted={delta.claims_contradicted} "
        f"dropped={delta.claims_dropped} "
        f"unverified={delta.claims_unverified}; "
        f"гештальты открыто={delta.gestalts_opened} "
        f"закрыто={delta.gestalts_closed} "
        f"(resolved={delta.gestalts_resolved}, "
        f"confirmed={delta.gestalts_confirmed}); "
        f"сон-реплеев={delta.dream_runs}; "
        f"рёбра усилено={delta.edges_reinforced} "
        f"ослаблено={delta.edges_softened}; "
        f"вердикты: {_counts_text(delta.verdict_counts)}; "
        f"отношения: {_counts_text(delta.relation_counts)}; "
        "подкоманды: sleep, background, aggregate, general."
    )


def _sleep(dialogue: Any, state: dict[str, Any], now: Any) -> str:
    if state.get("sleep_done"):
        return "Сон-реплей уже выполнен в этой сессии."
    report = dialogue.sleep_replay(now=now)
    if report is None:
        return (
            "Сон-реплей не выполнен: нет трасс/открытых гештальтов, "
            "выключен или легаси."
        )
    state["sleep_done"] = True
    return (
        f"Сон-реплей (reason={report.reason}): трасс={report.traces} "
        f"claims={report.claims_reviewed}; "
        f"гештальты открыто={report.gestalts_opened} "
        f"закрыто={report.gestalts_closed}; "
        f"рёбра усилено={report.edges_reinforced} "
        f"ослаблено={report.edges_softened}; "
        f"пропущено={report.skipped_excluded}."
    )


def _background(dialogue: Any, now: Any) -> str:
    report = dialogue.maybe_background_reflection(now=now)
    reasons = ", ".join(report.reasons) if report.reasons else "—"
    skipped = "да" if report.skipped else "нет"
    return (
        f"Фон: проверено={report.checked_sessions}; "
        f"простаивает={len(report.idle_sessions)}; "
        f"переиграно={len(report.replayed_sessions)}; "
        f"пропущено={skipped}; причины={reasons}."
    )


def _aggregate(
    dialogue: Any, config: Any, state: dict[str, Any], now: Any
) -> str:
    if state.get("aggregate_recorded"):
        return "Агрегат этой сессии уже записан."
    delta = dialogue.reflection_aggregate_delta(now=now)
    if delta is None:
        return (
            "Агрегат не записан: нет данных сессии или рефлексия выключена."
        )
    node = record_reflection_aggregate(
        dialogue.graph, delta, config=config, now=now
    )
    state["aggregate_recorded"] = True
    short_id = str(node.id)[:8]
    return (
        f"Агрегат записан: узел {short_id}; claims={delta.claims_total}; "
        f"гештальты открыто/закрыто="
        f"{delta.gestalts_opened}/{delta.gestalts_closed}; "
        f"сон-реплеев={delta.dream_runs}; "
        f"рёбра усилено/ослаблено="
        f"{delta.edges_reinforced}/{delta.edges_softened}."
    )


def _general(dialogue: Any, config: Any, now: Any) -> str:
    report = run_general_reflection(
        dialogue.graph.storage, config, now=now
    )
    totals = report.totals or {}
    ratios = report.ratios or {}
    share = ratios.get("claims_supported")
    if isinstance(share, (int, float)) and not isinstance(share, bool):
        share_text = f"{float(share):.4f}"
    else:
        share_text = "—"
    event_id = report.event_id
    node_text = str(event_id)[:8] if event_id else "не записан"
    return (
        f"Общая рефлексия: бакетов={report.buckets}; "
        f"claims total={totals.get('claims_total', 0)} "
        f"supported={totals.get('claims_supported', 0)}; "
        f"гештальты открыто/закрыто="
        f"{totals.get('gestalts_opened', 0)}/"
        f"{totals.get('gestalts_closed', 0)}; "
        f"сон-реплеев={totals.get('dream_runs', 0)}; "
        f"доля supported={share_text}; "
        f"топ-отношение={report.top_relation_code or '—'}; "
        f"узел={node_text}."
    )


def handle_reflect_command(
    dialogue: Any,
    config: Any,
    argument: str = "",
    *,
    state: dict[str, Any] | None = None,
    now: Any = None,
) -> str:
    """Выполняет ``/reflect [sleep|background|aggregate|general|help]``."""
    if state is None:
        state = {}
    guard = _guard(dialogue, config)
    if guard is not None:
        return guard
    sub = (argument or "").strip().casefold()
    if sub in {"help", "?", "-h", "--help"}:
        return REFLECT_HELP
    if not sub:
        try:
            return _summary(dialogue, now)
        except Exception as exc:  # noqa: BLE001 - вывод не должен ронять чат
            return _failure("summary", exc)
    if sub not in REFLECT_SUBCOMMANDS:
        return REFLECT_HELP
    try:
        if sub == "sleep":
            return _sleep(dialogue, state, now)
        if sub == "background":
            return _background(dialogue, now)
        if sub == "aggregate":
            return _aggregate(dialogue, config, state, now)
        return _general(dialogue, config, now)
    except Exception as exc:  # noqa: BLE001 - вывод не должен ронять чат
        return _failure(sub, exc)


__all__ = [
    "REFLECT_HELP",
    "REFLECT_SUBCOMMANDS",
    "REFLECT_USAGE",
    "handle_reflect_command",
]
