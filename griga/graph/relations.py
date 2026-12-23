"""Базовые типы связей (ADR-001).

В коде и БД используем стабильные английские имена, а ``label_ru`` даёт
каноническую русскую метку для документации и UI.
"""

from __future__ import annotations

from enum import Enum


class RelationType(str, Enum):
    IS_A = "is_a"
    PART_OF = "part_of"
    HAS_PROPERTY = "has_property"
    RELATED_TO = "related_to"
    # «Снова — это заново»: два слова одной части речи (M14).
    SYNONYM = "synonym_of"
    # Причина: [дождь] --(CAUSES)--> [мокрая трава] (M20).
    CAUSES = "causes"
    # Самосознание: [Гриша] --(CAN)--> [запоминать факты] (M21).
    CAN = "can"
    # Граница возможностей: [Гриша] --(CANNOT)--> [писать код] (M21).
    CANNOT = "cannot"
    # Профессия: [пользователь] --(WORKS_AS)--> [преподаватель] (M24).
    WORKS_AS = "works_as"
    # Место работы: [пользователь] --(WORKS_IN)--> [колледж] (M24).
    WORKS_IN = "works_in"
    # M50 (ADR-050): контекстные отношения «включает» / «исключает».
    INCLUDES = "includes"
    EXCLUDES = "excludes"

    @property
    def label_ru(self) -> str:
        return _LABELS_RU[self]


_LABELS_RU: dict[RelationType, str] = {
    RelationType.IS_A: "это",
    RelationType.PART_OF: "часть",
    RelationType.HAS_PROPERTY: "свойство",
    RelationType.RELATED_TO: "связано_с",
    RelationType.SYNONYM: "синоним",
    RelationType.CAUSES: "вызывает",
    RelationType.CAN: "умеет",
    RelationType.CANNOT: "не_умеет",
    RelationType.WORKS_AS: "работает",
    RelationType.WORKS_IN: "работает_в",
    RelationType.INCLUDES: "включает",
    RelationType.EXCLUDES: "исключает",
}

BASE_RELATION_TYPES = frozenset(RelationType)


def label_matches(asked: str | None, stored: str | None) -> bool:
    """Совпадает ли метка вопроса/коррекции с меткой ребра.

    «Где я живу?» даёт метку ``жить`` без предлога, а в графе лежит
    ``жить_в``: сравниваем по основе до первого подчёркивания.
    """
    if not asked:
        return True
    if not stored:
        return False
    asked = asked.casefold()
    stored = stored.casefold()
    return stored == asked or stored.startswith(f"{asked}_")
