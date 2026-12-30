"""Относительное время: разбор и форматирование (блок 0.4).

Модуль зависит только от стандартной библиотеки и ``TimeProvider``:
никаких прямых чтений системных часов. Все ``datetime`` — aware;
для naive-значений поднимается ``ValueError``.

Правила ``resolve_relative`` (порядок проверки — первое совпадение):
1. явная ISO-дата ``YYYY-MM-DD``;
2. относительные дни (сегодня/вчера/…);
3. длительности (через N минут/часов/…, «через час», «через полчаса»);
4. дни недели (в субботу — ближайшая будущая, включая сегодня;
   «в прошлую/следующую субботу»).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from griga.session.time_provider import TimeProvider


_RELATIVE_DAYS: dict[str, int] = {
    "сегодня": 0,
    "вчера": -1,
    "позавчера": -2,
    "завтра": 1,
    "послезавтра": 2,
}

_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_WORD_RE = re.compile(r"[А-Яа-яЁё]+")

_DURATION_RE = re.compile(
    r"через\s+(?:"
    r"полчаса\b"
    r"|(?:(-?\d+)\s*)?"
    r"(секунд[ауы]?|минут[ауы]?|час(?:а|ов)?|день|дня|дней"
    r"|недел[юи]|недель|месяц(?:а|ев)?|год(?:а|лет)?)\b"
    r")",
    re.IGNORECASE,
)

_WEEKDAYS_ACC: tuple[str, ...] = (
    "понедельник",
    "вторник",
    "среду",
    "четверг",
    "пятницу",
    "субботу",
    "воскресенье",
)
_WEEKDAYS_NOM: tuple[str, ...] = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)
_FEMININE_DAYS = {"среду", "пятницу", "субботу"}

_WEEKDAY_DAYS = "|".join(_WEEKDAYS_ACC)
_PAST_WEEKDAY_RE = re.compile(
    rf"\bв\s+(?:прошлую|прошлый|прошлое)\s+({_WEEKDAY_DAYS})\b",
    re.IGNORECASE,
)
_NEXT_WEEKDAY_RE = re.compile(
    rf"\bв\s+(?:следующую|следующий|следующее)\s+({_WEEKDAY_DAYS})\b",
    re.IGNORECASE,
)
_PLAIN_WEEKDAY_RE = re.compile(
    rf"\bв\s+({_WEEKDAY_DAYS})\b",
    re.IGNORECASE,
)

_MONTHS_GEN_RU: tuple[str, ...] = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)
_MONTHS_EN: tuple[str, ...] = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


@dataclass(frozen=True)
class RelativeTimeResult:
    """Результат разбора относительного выражения."""

    iso: str | None
    kind: str  # "none" | "date" | "datetime"
    label: str | None
    delta_seconds: int | None


def _require_aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime):
        raise ValueError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _normalize(text: str) -> str:
    return str(text).lower().replace("ё", "е")


def _unit_seconds(unit: str) -> int:
    stem = unit.casefold()
    if stem.startswith("секунд"):
        return 1
    if stem.startswith("минут"):
        return 60
    if stem.startswith("час"):
        return 3600
    if stem.startswith("недел"):
        return 7 * 86400
    if stem.startswith("месяц"):
        return 30 * 86400
    if stem.startswith("год") or stem.startswith("лет"):
        return 365 * 86400
    # день/дня/дней
    return 86400


def _plural_ru(n: int, one: str, few: str, many: str) -> str:
    number = abs(n)
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many


def resolve_relative(text: str, now: datetime) -> RelativeTimeResult:
    """Разбирает относительное выражение в тексте относительно ``now``."""
    _require_aware(now, "now")
    if not text:
        return RelativeTimeResult(None, "none", None, None)

    # 1. Явная ISO-дата.
    for match in _ISO_RE.finditer(text):
        try:
            value = date(
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
            )
        except ValueError:
            continue
        return RelativeTimeResult(
            iso=value.isoformat(),
            kind="date",
            label=None,
            delta_seconds=None,
        )

    normalized = _normalize(text)

    # 2. Относительные дни.
    words = set(_WORD_RE.findall(normalized))
    for word, delta in _RELATIVE_DAYS.items():
        if word in words:
            target = now.date() + timedelta(days=delta)
            return RelativeTimeResult(
                iso=target.isoformat(),
                kind="date",
                label=word,
                delta_seconds=delta * 86400,
            )

    # 3. Длительности.
    match = _DURATION_RE.search(normalized)
    if match is not None:
        token = match.group(0)
        label = " ".join(token.split())
        if token.strip() == "через полчаса":
            delta = 1800
        else:
            amount = int(match.group(1)) if match.group(1) else 1
            delta = amount * _unit_seconds(match.group(2))
        moment = now + timedelta(seconds=delta)
        return RelativeTimeResult(
            iso=moment.isoformat(),
            kind="datetime",
            label=label,
            delta_seconds=delta,
        )

    # 4. Дни недели.
    match = _PAST_WEEKDAY_RE.search(normalized)
    if match is not None:
        day = match.group(1)
        target = _WEEKDAYS_ACC.index(day)
        back = (now.weekday() - target) % 7 or 7
        value = now.date() - timedelta(days=back)
        return RelativeTimeResult(
            iso=value.isoformat(),
            kind="date",
            label=" ".join(match.group(0).split()),
            delta_seconds=(value - now.date()).days * 86400,
        )

    match = _NEXT_WEEKDAY_RE.search(normalized)
    if match is not None:
        day = match.group(1)
        target = _WEEKDAYS_ACC.index(day)
        forward = (target - now.weekday()) % 7 or 7
        value = now.date() + timedelta(days=forward)
        return RelativeTimeResult(
            iso=value.isoformat(),
            kind="date",
            label=" ".join(match.group(0).split()),
            delta_seconds=(value - now.date()).days * 86400,
        )

    match = _PLAIN_WEEKDAY_RE.search(normalized)
    if match is not None:
        day = match.group(1)
        target = _WEEKDAYS_ACC.index(day)
        forward = (target - now.weekday()) % 7
        value = now.date() + timedelta(days=forward)
        return RelativeTimeResult(
            iso=value.isoformat(),
            kind="date",
            label=" ".join(match.group(0).split()),
            delta_seconds=(value - now.date()).days * 86400,
        )

    return RelativeTimeResult(None, "none", None, None)


def _weekday_acc(weekday: int) -> str:
    return _WEEKDAYS_ACC[weekday]


def _past_weekday_phrase(weekday: int) -> str:
    day = _WEEKDAYS_ACC[weekday]
    if day in _FEMININE_DAYS:
        adjective = "прошлую"
    elif day == "воскресенье":
        adjective = "прошлое"
    else:
        adjective = "прошлый"
    return f"в {adjective} {day}"


def _future_weekday_phrase(weekday: int) -> str:
    day = _WEEKDAYS_ACC[weekday]
    if day in _FEMININE_DAYS:
        adjective = "следующую"
    elif day == "воскресенье":
        adjective = "следующее"
    else:
        adjective = "следующий"
    return f"в {adjective} {day}"


def describe_relative(
    moment: datetime, now: datetime, *, language: str = "ru"
) -> str:
    """Человеческое описание момента относительно ``now``.

    Календарный день важнее длительности: вечер вчера при утреннем «сейчас»
    — это «вчера», а не «13 часов назад». В пределах одного дня — длительность.
    """
    _require_aware(moment, "moment")
    _require_aware(now, "now")

    moment_local = moment.astimezone(now.tzinfo)
    day_diff = (moment_local.date() - now.date()).days

    if day_diff == 0:
        delta_seconds = (moment - now).total_seconds()
        abs_seconds = abs(delta_seconds)
        future = delta_seconds >= 0
        if abs_seconds < 60:
            return "сейчас"
        if abs_seconds < 3600:
            count = max(1, int(round(abs_seconds / 60.0)))
            if count == 1:
                return "через минуту" if future else "минуту назад"
            word = _plural_ru(count, "минуту", "минуты", "минут")
            return (
                f"через {count} {word}"
                if future
                else f"{count} {word} назад"
            )
        count = max(1, int(round(abs_seconds / 3600.0)))
        if count == 1:
            return "через час" if future else "час назад"
        word = _plural_ru(count, "час", "часа", "часов")
        return f"через {count} {word}" if future else f"{count} {word} назад"

    if day_diff == -1:
        return "вчера"
    if day_diff == 1:
        return "завтра"
    if day_diff == -2:
        return "позавчера"
    if day_diff == 2:
        return "послезавтра"
    if 3 <= abs(day_diff) <= 6:
        weekday = moment_local.weekday()
        if day_diff > 0:
            return f"в {_weekday_acc(weekday)}"
        return _past_weekday_phrase(weekday)
    return format_moment(moment, now, language=language)


def format_moment(
    moment: datetime, now: datetime, *, language: str = "ru"
) -> str:
    """Формат «26 декабря, суббота, 21:00» (год — при отличии от ``now``)."""
    _require_aware(moment, "moment")
    _require_aware(now, "now")

    lang = (language or "ru").lower().split("-")[0]
    if lang == "en":
        month = _MONTHS_EN[moment.month - 1]
        weekday = moment.strftime("%A")
        return _format_moment_parts(moment, now, month, weekday, lang)
    month = _MONTHS_GEN_RU[moment.month - 1]
    weekday = _WEEKDAYS_NOM[moment.weekday()]
    return _format_moment_parts(moment, now, month, weekday, "ru")


def _format_moment_parts(
    moment: datetime,
    now: datetime,
    month: str,
    weekday: str,
    lang: str,
) -> str:
    time_part = moment.strftime("%H:%M")
    if lang == "en":
        day_part = f"{moment.day} {month}"
        if moment.year != now.year:
            day_part += f" {moment.year}"
        return f"{day_part}, {weekday}, {time_part}"
    day_part = f"{moment.day} {month}"
    if moment.year != now.year:
        day_part += f" {moment.year}"
    return f"{day_part}, {weekday}, {time_part}"


class RelativeTimeResolver:
    """Обёртка над ``TimeProvider`` для разбора/форматирования времени."""

    def __init__(self, clock: TimeProvider) -> None:
        self.clock = clock

    def now(self) -> datetime:
        return self.clock.now()

    def resolve(self, text: str) -> RelativeTimeResult:
        return resolve_relative(text, self.now())

    def describe(
        self, moment: datetime, *, now: datetime | None = None
    ) -> str:
        return describe_relative(moment, now or self.now())

    def format_moment(
        self, moment: datetime, *, now: datetime | None = None
    ) -> str:
        return format_moment(moment, now or self.now())


# Для тестов/совместимости: экспортируем timezone, чтобы не тащить его
# в каждый потребитель.
__all__ = [
    "RelativeTimeResolver",
    "RelativeTimeResult",
    "describe_relative",
    "format_moment",
    "resolve_relative",
]
