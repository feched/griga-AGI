"""Абсолютные даты событий и вопросов (M19).

Относительные слова («сегодня», «вчера», «позавчера») переводятся в
ISO-дату, чтобы события разных дней не перезаписывали друг друга и
можно было спросить «Что я ел вчера?».
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

# Насколько дней относительно сегодняшнего дня (оставлено для совместимости).
RELATIVE_DAYS: dict[str, int] = {
    "сегодня": 0,
    "вчера": -1,
    "позавчера": -2,
    "завтра": 1,
    "послезавтра": 2,
}

_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_WORD_RE = re.compile(r"[А-Яа-яЁё]+")


def _today(now: datetime | None = None) -> date:
    from griga.session.time_provider import SystemTimeProvider

    return (now or SystemTimeProvider().now()).date()


def _aware(now: datetime | None) -> datetime:
    """Легаси-вызовы передают naive ``now`` — трактуем его как UTC."""
    from griga.session.time_provider import SystemTimeProvider

    moment = now or SystemTimeProvider().now()
    if moment.tzinfo is None or moment.utcoffset() is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def find_date_expression(
    text: str | None,
    now: datetime | None = None,
) -> tuple[str | None, str | None]:
    """Возвращает ``(ISO-дата, подпись)`` для явного времени в тексте.

    Блок 0.4: относительные дни, длительности и дни недели разбирает
    ``griga.session.relative_time``; явная ISO-дата сохраняет приоритет.
    Если даты в тексте нет, возвращает ``(None, None)``.
    """
    if not text:
        return None, None

    from griga.session.relative_time import resolve_relative

    result = resolve_relative(text, _aware(now))
    if result.kind in {"date", "datetime"} and result.iso:
        return result.iso[:10], result.label
    return None, None


def event_date(
    text: str | None,
    now: datetime | None = None,
) -> tuple[str, str | None]:
    """Дата события: явная из текста или сегодняшняя (M19)."""
    iso, label = find_date_expression(text, now)
    if iso is None:
        return _today(now).isoformat(), None
    return iso, label
