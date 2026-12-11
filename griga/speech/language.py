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

# Названия для промпта стилиста: «Отвечай на русском языке».
_LANGUAGE_NAMES = {
    "ru": "русском",
    "en": "английском",
    "zh": "китайском",
}

_CJK_RE = re.compile(
    "[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_LATIN_RE = re.compile(r"[A-Za-z]")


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


def language_name(code: str) -> str:
    """Название языка для промпта; неизвестный код возвращается как есть."""
    return _LANGUAGE_NAMES.get(code, code)
