"""Язык как параметр сессии, а не свойство системы (M41, ADR-0041).

Русский — только значение по умолчанию. Верификатор не ищет «иероглифы
вообще», а сравнивает язык ответа с языком текущего пользователя. Это
позволяет позже включить ``en`` и ``zh`` без переписывания проверок.

Детектор намеренно простой: для v0.5 достаточно письменности, позже его
можно заменить локальной моделью (fasttext) без изменения контракта.
"""

from __future__ import annotations

import re

DEFAULT_LANGUAGE = "ru"
SUPPORTED_LANGUAGES = ("ru", "en", "zh")

# Названия для промпта стилиста: «Отвечай на русском языке».
_LANGUAGE_NAMES = {
    "ru": "русском",
    "en": "английском",
    "zh": "китайском",
}

_LANGUAGE_ALIASES = {
    "russian": "ru",
    "русский": "ru",
    "рус": "ru",
    "ru-ru": "ru",
    "english": "en",
    "английский": "en",
    "en-us": "en",
    "en-gb": "en",
    "chinese": "zh",
    "китайский": "zh",
    "zh-cn": "zh",
    "zh-hans": "zh",
    "zh-hant": "zh",
}

# Письменности CJK: кана, хангыль, унифицированные идеограммы (включая
# расширение A) и CJK-пунктуация (U+3000–U+303F). Используется и
# детектором языка, и pre-emptive CJK-retry стилиста (BUG-010).
_CJK_RE = re.compile(
    "[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def has_cjk(text: str | None) -> bool:
    """True, если в тексте есть иероглифы или символы CJK (BUG-010)."""
    return bool(text and _CJK_RE.search(text))


def detect_language(text: str) -> str:
    """Возвращает ``ru``, ``en``, ``zh`` или ``unknown``.

    Правила простые и предсказуемые:

    - иероглифы → ``zh``;
    - есть кириллица → ``ru`` (латинское имя вроде «Ollama» не делает
      русский ответ английским);
    - только латиница → ``en``;
    - букв нет → ``unknown``.
    """
    if not text or not text.strip():
        return "unknown"
    if _CJK_RE.search(text):
        return "zh"
    if _CYRILLIC_RE.search(text):
        return "ru"
    if _LATIN_RE.search(text):
        return "en"
    return "unknown"


def normalize_language(value: str | None) -> str:
    """Приводит код языка профиля к ``ru`` / ``en`` / ``zh``.

    Понимает регистр, BCP-47-подобные формы (``en-US``, ``zh_CN``) и
    человеческие названия (``English``, ``китайский``). Пустое значение
    означает язык по умолчанию; неподдерживаемый код — ``ValueError``.
    """
    raw = (value or "").strip().casefold().replace("_", "-")
    if not raw:
        return DEFAULT_LANGUAGE
    if raw in SUPPORTED_LANGUAGES:
        return raw
    if raw in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[raw]
    base = raw.split("-", 1)[0]
    if base in SUPPORTED_LANGUAGES:
        return base
    supported = ", ".join(SUPPORTED_LANGUAGES)
    raise ValueError(
        f"Язык {value!r} не поддерживается; доступны: {supported}"
    )


def coerce_language(
    value: str | None, *, default: str = DEFAULT_LANGUAGE
) -> str:
    """Мягкий вариант ``normalize_language`` для чтения старых профилей.

    Нужен, чтобы подпорченное или устаревшее значение в метаданных не
    роняло диалог: оно откатывается к языку по умолчанию.
    """
    try:
        return normalize_language(value)
    except ValueError:
        return default


def language_name(code: str) -> str:
    """Название языка для промпта; неизвестный код возвращается как есть."""
    return _LANGUAGE_NAMES.get(code, code)
