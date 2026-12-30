"""Абсолютные даты событий и вопросов (M19).

Относительные слова («сегодня», «вчера», «позавчера») переводятся в
ISO-дату, чтобы события разных дней не перезаписывали друг друга и
можно было спросить «Что я ел вчера?».
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

# Насколько дней относительно сегодняшнего дня.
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


def find_date_expression(
    text: str | None,
    now: datetime | None = None,
) -> tuple[str | None, str | None]:
    """Возвращает ``(ISO-дата, подпись)`` для явного времени в тексте.

    Если даты в тексте нет, возвращает ``(None, None)`` — вызывающий код
    сам решает, подставлять ли сегодняшний день.
    """
    if not text:
        return None, None

    match = _DATE_RE.search(text)
    if match is not None:
        try:
            value = date(
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
            )
        except ValueError:
            pass
        else:
            return value.isoformat(), None

    words = {
        word.lower().replace("ё", "е")
        for word in _WORD_RE.findall(text)
    }
    for word, delta in RELATIVE_DAYS.items():
        if word in words:
            value = _today(now) + timedelta(days=delta)
            return value.isoformat(), word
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
