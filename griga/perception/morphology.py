"""Морфологический слой Perception: pymorphy2, офлайн (ADR-002).

Используется для лемматизации, части речи и морфологических признаков.
Синтаксис берётся из UDPipe (``griga/perception/syntax.py``), но леммы
pymorphy2 точнее для русских глаголов (UDPipe иногда даёт «раствать»
вместо «расти»).
"""

from __future__ import annotations

import itertools
import re
from typing import Any

import pymorphy2


_NOUN_POS = frozenset({"NOUN"})
_PROPERTY_POS = frozenset({"ADJF", "ADJS", "COMP", "PRTF", "PRTS"})
_VERB_POS = frozenset({"VERB", "INFN", "GRND"})
_PRONOUN_POS = frozenset({"NPRO"})
# Граммемы имён собственных в pymorphy2 (DEBT-218). «Саша» → Name,
# «Москва» → Geox. Обычные существительные этих граммем не имеют.
_PROPER_GRAMMEMES = frozenset({"Name", "Surn", "Patr", "Orgn", "Geox", "Trad"})
_FUNCTION_POS = frozenset(
    {"PREP", "CONJ", "PRCL", "INTJ", "NPRO", "NUMR", "PRED", "NPRO"}
)

_CASE_GRAMMEMES = {
    "nominative": "nomn",
    "genitive": "gent",
    "dative": "datv",
    "accusative": "accs",
    "instrumental": "ablt",
    "prepositional": "loct",
}
_NUMBER_GRAMMEMES = {"singular": "sing", "plural": "plur"}
_GENDER_GRAMMEMES = {
    "masculine": "masc",
    "feminine": "femn",
    "neuter": "neut",
    # pymorphy-значения тоже принимаем: Morphology.gender() возвращает их.
    "masc": "masc",
    "femn": "femn",
    "neut": "neut",
}

# Предлог → падеж, которого он требует. Нужен для глагольных рёбер
# «расти_на» → «на газоне», «состоять_из» → «из кирпича».
_PREPOSITION_CASE = {
    "на": "prepositional",
    "в": "prepositional",
    "во": "prepositional",
    "о": "prepositional",
    "об": "prepositional",
    "при": "prepositional",
    "из": "genitive",
    "от": "genitive",
    "у": "genitive",
    "без": "genitive",
    "для": "genitive",
    "до": "genitive",
    "с": "instrumental",
    "со": "instrumental",
    "над": "instrumental",
    "под": "instrumental",
    "за": "accusative",
    "про": "accusative",
    "через": "accusative",
    "к": "dative",
    "ко": "dative",
    "по": "dative",
}


_ALPHABET = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
_CORRECTION_WORD_RE = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)?")


def case_for_preposition(preposition: str | None) -> str:
    if not preposition:
        return "accusative"
    return _PREPOSITION_CASE.get(normalize_word(preposition), "accusative")


def normalize_word(word: str) -> str:
    """Нижний регистр, ё → е, обрезка. Единая форма для ключей графа."""
    return word.strip().lower().replace("ё", "е")


class Morphology:
    """Тонкая обёртка над pymorphy2 с кэшем разборов."""

    def __init__(self) -> None:
        self._morph = pymorphy2.MorphAnalyzer()
        self._cache: dict[str, Any] = {}
        self._known_cache: dict[str, bool] = {}

    def parse(self, word: str):
        key = normalize_word(word)
        cached = self._cache.get(key)
        if cached is None:
            cached = self._morph.parse(key)[0]
            self._cache[key] = cached
        return cached

    def normal_form(self, word: str) -> str:
        return normalize_word(self.parse(word).normal_form)

    def pos(self, word: str) -> str | None:
        return self.parse(word).tag.POS

    def tag(self, word: str) -> Any:
        return self.parse(word).tag

    def feature(self, word: str, name: str) -> str | None:
        return getattr(self.tag(word), name, None)

    def is_noun(self, word: str) -> bool:
        return self.pos(word) in _NOUN_POS

    def is_property(self, word: str) -> bool:
        return self.pos(word) in _PROPERTY_POS

    def is_verb(self, word: str) -> bool:
        return self.pos(word) in _VERB_POS

    def is_pronoun(self, word: str) -> bool:
        return self.pos(word) in _PRONOUN_POS

    def is_preposition(self, word: str) -> bool:
        return self.pos(word) == "PREP"

    def is_proper_word(self, word: str) -> bool:
        """Имя собственное по pymorphy2, без опоры на UDPipe.

        Нужно для капитализации имён, которые UDPipe пометил как NOUN
        (DEBT-218). Составные термины («черная дыра») сюда не относятся.
        """
        if " " in word.strip():
            return False
        grammemes = set(self.tag(word).grammemes)
        return bool(grammemes & _PROPER_GRAMMEMES)

    def is_function(self, word: str) -> bool:
        return self.pos(word) in _FUNCTION_POS

    # --- опечатки (M12 фаза 5) ----------------------------------------

    def word_is_known(self, word: str) -> bool:
        """Есть ли слово в словаре pymorphy2 (без догадок по аналогии)."""
        norm = normalize_word(word)
        cached = self._known_cache.get(norm)
        if cached is None:
            cached = bool(self._morph.word_is_known(norm))
            self._known_cache[norm] = cached
        return cached

    @staticmethod
    def _edit_candidates(word: str) -> set[str]:
        """Все варианты на расстоянии одной правки (Левенштейн)."""
        splits = [(word[:index], word[index:]) for index in range(len(word) + 1)]
        candidates: set[str] = set()
        for left, right in splits:
            if right:
                # удаление
                candidates.add(left + right[1:])
            if len(right) > 1:
                # перестановка соседних букв
                candidates.add(left + right[1] + right[0] + right[2:])
            for letter in _ALPHABET:
                if right:
                    # замена
                    candidates.add(left + letter + right[1:])
                # вставка
                candidates.add(left + letter + right)
        candidates.discard(word)
        return candidates

    def correct_typo(self, word: str) -> str | None:
        """Возвращает исправленное слово для опечатки или ``None``.

        Правило не опирается на список слов: если pymorphy2 не знает
        слово, ищем ближайшее известное на расстоянии одной правки.
        Имена собственные не трогаем, если исходное слово написано со
        строчной буквы.
        """
        norm = normalize_word(word)
        if len(norm) < 5 or self.word_is_known(norm):
            return None
        if "-" in norm:
            return None

        def rank(candidate: str) -> tuple[bool, bool, int]:
            return (
                candidate[:1] == norm[:1],
                candidate[-1:] == norm[-1:],
                abs(len(candidate) - len(norm)),
            )

        # Повтор буквы: «пппрошло» → «прошло», «генееральную» →
        # «генеральную». Это структурная правка, а не список слов.
        collapsed = [
            candidate
            for candidate in self._run_collapse_candidates(norm)
            if self.word_is_known(candidate)
        ]
        if collapsed:
            best = max(collapsed, key=rank)
            return self._match_case(word, best)

        known = [
            candidate
            for candidate in self._edit_candidates(norm)
            if self.word_is_known(candidate)
        ]
        if not known:
            return None

        if not word[:1].isupper():
            not_names = [
                candidate
                for candidate in known
                if not self.is_proper_word(candidate)
            ]
            if not_names:
                known = not_names

        best = max(known, key=rank)
        return self._match_case(word, best)

    @staticmethod
    def _run_collapse_candidates(word: str) -> set[str]:
        """Варианты с схлопнутыми повторами: каждая серия — 1 или 2 буквы."""
        runs = list(re.finditer(r"(.)\1+", word))
        if not runs:
            return set()
        variants: set[str] = set()
        for lengths in itertools.product((1, 2), repeat=len(runs)):
            parts: list[str] = []
            position = 0
            for run, length in zip(runs, lengths):
                parts.append(word[position : run.start()])
                parts.append(run.group(1) * length)
                position = run.end()
            parts.append(word[position:])
            variants.add("".join(parts))
        variants.discard(word)
        return variants

    @staticmethod
    def _match_case(original: str, corrected: str) -> str:
        if original[:1].isupper() and corrected[:1].islower():
            return corrected[:1].upper() + corrected[1:]
        return corrected

    def correct_words(self, text: str) -> str:
        """Исправляет опечатки в тексте, сохраняя пунктуацию и регистр."""

        def replace(match: re.Match[str]) -> str:
            word = match.group(0)
            corrected = self.correct_typo(word)
            return corrected or word

        return _CORRECTION_WORD_RE.sub(replace, text)

    def is_imperative(self, word: str) -> bool:
        tag = self.tag(word)
        return getattr(tag, "mood", None) == "impr" and self.pos(word) in {
            "VERB",
            "INFN",
        }

    def case(self, word: str) -> str | None:
        return self.feature(word, "case")

    def number(self, word: str) -> str | None:
        return self.feature(word, "number")

    def gender(self, word: str) -> str | None:
        return self.feature(word, "gender")

    def inflect_noun(
        self,
        word: str,
        case: str = "nominative",
        number: str = "singular",
    ) -> str:
        """Склоняет существительное; при неудаче возвращает исходную лемму."""
        parse = self.parse(word)
        grammemes = {"NOUN"}
        if case in _CASE_GRAMMEMES:
            grammemes.add(_CASE_GRAMMEMES[case])
        if number in _NUMBER_GRAMMEMES:
            grammemes.add(_NUMBER_GRAMMEMES[number])
        result = parse.inflect(grammemes)
        return result.word if result else normalize_word(word)

    def inflect_adjective(
        self,
        word: str,
        case: str = "nominative",
        gender: str | None = None,
        number: str = "singular",
    ) -> str:
        """Склоняет прилагательное и согласует его по роду."""
        parse = self.parse(word)
        grammemes = {"ADJF"}
        if case in _CASE_GRAMMEMES:
            grammemes.add(_CASE_GRAMMEMES[case])
        if number in _NUMBER_GRAMMEMES:
            grammemes.add(_NUMBER_GRAMMEMES[number])
        if gender in _GENDER_GRAMMEMES:
            grammemes.add(_GENDER_GRAMMEMES[gender])
        result = parse.inflect(grammemes)
        return result.word if result else normalize_word(word)

    def conjugate_present(
        self,
        verb: str,
        person: str = "3per",
        number: str = "singular",
    ) -> str:
        """«расти» → «растёт», «любить» → «любит» (настоящее время)."""
        parse = self.parse(verb)
        grammemes = {"VERB", person}
        if number in _NUMBER_GRAMMEMES:
            grammemes.add(_NUMBER_GRAMMEMES[number])
        result = parse.inflect(grammemes)
        return result.word if result else normalize_word(verb)

