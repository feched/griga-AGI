"""Морфологический слой Perception: pymorphy2, офлайн (ADR-002).

Используется для лемматизации, части речи и морфологических признаков.
Синтаксис берётся из UDPipe (``griga/perception/syntax.py``), но леммы
pymorphy2 точнее для русских глаголов (UDPipe иногда даёт «раствать»
вместо «расти»).
"""

from __future__ import annotations

import itertools
import re
import warnings
from typing import Any

# В свежих setuptools импорт pymorphy2 тянет pkg_resources и его
# DeprecationWarning; фильтр узкий по тексту предупреждения и только на импорт.
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"pkg_resources is deprecated as an API.*",
        category=DeprecationWarning,
    )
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
_VOWELS = frozenset("аеёиоуыэюя")
_CORRECTION_WORD_RE = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)?")
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
# UDPipe использует UPOS, pymorphy2 — свои имена граммем.
_POS_ALIASES = {
    "ADJ": "ADJF",
    "ADV": "ADVB",
    "PROPN": "NOUN",
    "DET": "NPRO",
    "AUX": "VERB",
    "SCONJ": "CONJ",
    "CCONJ": "CONJ",
    "PART": "PRCL",
    "ADP": "PREP",
}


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
        # DEBT-111: pymorphy2 0.9.1 использует inspect.getargspec() (Python
        # 3.10 его ещё поддерживает, но выдаёт DeprecationWarning), а свежий
        # setuptools может предупредить про pkg_resources при инициализации.
        # Фильтры узкие: только эти предупреждения на время init.
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"inspect\.getargspec\(\) is deprecated.*",
                category=DeprecationWarning,
                module=r"pymorphy2(\..*)?",
            )
            warnings.filterwarnings(
                "ignore",
                message=r"pkg_resources is deprecated as an API.*",
                category=DeprecationWarning,
            )
            self._morph = pymorphy2.MorphAnalyzer()
        self._cache: dict[str, Any] = {}
        self._known_cache: dict[str, bool] = {}
        self._ordinal_cache: dict[str, bool] = {}
        self._typo_cache: dict[str, str | None] = {}
        self._normal_cache: dict[tuple[str, str | None], str] = {}

    def parse(self, word: str):
        key = normalize_word(word)
        cached = self._cache.get(key)
        if cached is None:
            cached = self._morph.parse(key)[0]
            self._cache[key] = cached
        return cached

    def normal_form(self, word: str, pos: str | None = None) -> str:
        """Начальная форма слова с учётом ожидаемой части речи (M45).

        pymorphy2 для «приколов» даёт два равновероятных разбора:
        ``приколоть`` (деепричастие) и ``прикол`` (существительное).
        Синтаксис уже знает, что это существительное, поэтому передаём
        ожидаемый POS и выбираем согласованный разбор. Если разборов с
        таким POS нет — ведём себя как раньше.
        """
        key = normalize_word(word)
        cache_key = (key, pos)
        cached = self._normal_cache.get(cache_key)
        if cached is not None:
            return cached
        parses = self._morph.parse(key)
        chosen = parses[0]
        if pos is not None:
            wanted = _POS_ALIASES.get(pos, pos)
            matching = [
                item for item in parses if str(item.tag.POS) == wanted
            ]
            if matching:
                exact = [
                    item
                    for item in matching
                    if normalize_word(item.normal_form) == key
                ]
                chosen = max(
                    exact or matching, key=lambda item: item.score
                )
        else:
            # «улей» — это улей, а не форма имени «Уля»: точное совпадение
            # начальной формы важно для существительных. Для «может»
            # точный разбор — союз, а глагол «мочь» нужнее модальной
            # цепочке, поэтому предпочитаем exact только среди NOUN (M45).
            exact = [
                item
                for item in parses
                if normalize_word(item.normal_form) == key
                and str(item.tag.POS) in {"NOUN", "PROPN"}
            ]
            if exact:
                chosen = max(exact, key=lambda item: item.score)
        result = normalize_word(chosen.normal_form)
        self._normal_cache[cache_key] = result
        return result

    def proper_name_lemma(self, word: str) -> str:
        """Начальная форма имени, устойчивая к омонимии падежей (M26).
        pymorphy2 для «Ульяну» даёт два равновероятных разбора: мужское
        дательное «ульян» и женское винительное «ульяна». Для узла графа
        нужна именительная форма, поэтому при равном счёте предпочитаем
        вариант, оканчивающийся на «-а/-я».
        """
        key = normalize_word(word)
        parses = self._morph.parse(key)
        if parses:
            best = max(item.score for item in parses)
            candidates = [
                item for item in parses if item.score == best
            ]
            if key.endswith(("у", "ю")):
                feminine = [
                    item
                    for item in candidates
                    if normalize_word(item.normal_form).endswith(("а", "я"))
                ]
                if feminine:
                    return normalize_word(feminine[0].normal_form)
        return self.normal_form(word)

    def is_name_word(self, word: str) -> bool:
        """Слово — имя собственное без омонимичного нарицательного (M45).

        «Саша» и «Уля» — имена, а «улей» имеет ещё и обычный разбор,
        поэтому именем не считается.
        """
        key = normalize_word(word)
        parses = self._morph.parse(key)
        if not parses:
            return False
        has_name = any("Name" in item.tag for item in parses)
        has_common = any("Name" not in item.tag for item in parses)
        return has_name and not has_common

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

    def is_ordinal(self, word: str) -> bool:
        """Порядковое числительное: «первый», «второе», «третий» (M22).

        pymorphy2 иногда выбирает для формы «второе» разбор NOUN, поэтому
        проверяем все варианты разбора, а не только первый. Признак
        порядкового числительного — граммема ``Anum``.
        """
        key = normalize_word(word)
        cached = self._ordinal_cache.get(key)
        if cached is None:
            cached = any(
                "Anum" in parse.tag.grammemes
                and parse.tag.POS in {"ADJF", "NUMR"}
                for parse in self._morph.parse(key)
            )
            self._ordinal_cache[key] = cached
        return cached

    # --- опечатки (M12 фаза 5) ----------------------------------------

    def word_is_known(self, word: str) -> bool:
        """Есть ли слово в словаре pymorphy2 (без догадок по аналогии)."""
        norm = normalize_word(word)
        cached = self._known_cache.get(norm)
        if cached is None:
            cached = bool(self._morph.word_is_known(norm))
            self._known_cache[norm] = cached
        return cached

    def _plausible_parse(self, word: str) -> bool:
        """Похоже ли неизвестное слово на самостоятельную лексему (M45).

        Слово вне словаря, но с уверенным разбором (NOUN/VERB и т. п.) и
        неизменной начальной формой — скорее неологизм или имя, чем
        опечатка. Так «биошок» не становится «биотоком».
        """
        for item in self._morph.parse(word):
            if item.tag.POS is None:
                continue
            if item.score < 0.5:
                continue
            if normalize_word(item.normal_form) != normalize_word(word):
                continue
            return True
        return False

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

        Результат кэшируется по нормальной форме: одно и то же слово в
        разных ходах не пересчитывается (M22).
        """
        norm = normalize_word(word)
        if norm in self._typo_cache:
            return self._typo_cache[norm]
        corrected = self._correct_typo(word)
        self._typo_cache[norm] = corrected
        return corrected

    def _correct_typo(self, word: str) -> str | None:
        """Внутренняя реализация :meth:`correct_typo` (M22).

        Правило не опирается на список слов: если pymorphy2 не знает
        слово, ищем ближайшее известное на расстоянии одной правки.
        Для имён собственных дистанция расширена (M22): известные имена
        допускают схлопывание повторных гласных («Алеександр» →
        «Александр»), неизвестные — поиск на расстоянии до двух правок.
        Обычные слова не трогаем, если исходное слово написано со
        строчной буквы.
        """
        norm = normalize_word(word)
        if len(norm) < 5 or "-" in norm:
            return None

        def rank(candidate: str) -> tuple[bool, bool, int]:
            # Отрицательная разница длин: из двух кандидатов ближе тот,
            # чья длина совпадает с исходным словом (M22).
            return (
                candidate[:1] == norm[:1],
                candidate[-1:] == norm[-1:],
                -abs(len(candidate) - len(norm)),
            )

        proper = word[:1].isupper() and self.is_proper_word(word)

        # M45: неизвестное слово с уверенным словарным разбором — это
        # не опечатка, а редкое/новое слово. «Биошок» pymorphy2 уверенно
        # читает как NOUN, а корректор раньше превращал его в «биоток».
        if not proper and not _CYRILLIC_RE.search(norm):
            return None
        if not proper and self._plausible_parse(norm):
            return None

        if self.word_is_known(norm):
            # Известное имя может быть опечаткой-дублем: pymorphy2 знает
            # «Алеександр» как отдельное имя. Схлопываем только повторы
            # гласных, чтобы не портить «Анна» или «Филипп».
            if not proper:
                return None
            collapsed = [
                candidate
                for candidate in self._vowel_run_collapse_candidates(norm)
                if self.word_is_known(candidate)
                and self.is_proper_word(candidate)
            ]
            if not collapsed:
                return None
            return self._match_case(word, max(collapsed, key=rank))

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

        if proper:
            known = [
                candidate
                for candidate in self._edit_candidates(norm)
                if self.word_is_known(candidate)
                and self.is_proper_word(candidate)
            ]
            # Две правки — только если одной не хватило: перебор второго
            # уровня дорогой, поэтому он остаётся запасным вариантом.
            if not known:
                known = list(self._distance_two_candidates(norm))
        else:
            known = [
                candidate
                for candidate in self._edit_candidates(norm)
                if self.word_is_known(candidate)
            ]
            if not word[:1].isupper():
                not_names = [
                    candidate
                    for candidate in known
                    if not self.is_proper_word(candidate)
                ]
                if not_names:
                    known = not_names

        if not known:
            return None
        best = max(known, key=rank)
        return self._match_case(word, best)

    @staticmethod
    def _run_collapse_candidates(word: str) -> set[str]:
        """Варианты с схлопнутыми повторами: каждая серия — 1 или 2 буквы."""
        return Morphology._collapse_runs(word, re.finditer(r"(.)\1+", word))

    @staticmethod
    def _vowel_run_collapse_candidates(word: str) -> set[str]:
        """Схлопывание только повторных гласных (M22)."""
        runs = [
            match
            for match in re.finditer(r"(.)\1+", word)
            if match.group(1) in _VOWELS
        ]
        return Morphology._collapse_runs(word, runs)

    @staticmethod
    def _collapse_runs(word: str, runs) -> set[str]:
        runs = list(runs)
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

    def _distance_two_candidates(self, word: str) -> set[str]:
        """Известные имена собственные на расстоянии до двух правок (M22).

        Перебор второго уровня дорогой, поэтому промежуточные варианты
        отсекаются: имя должно начинаться с той же буквы и отличаться по
        длине не больше чем на две буквы.
        """
        if len(word) > 12:
            return set()
        found: set[str] = set()
        for first in self._edit_candidates(word):
            if (
                first[:1] != word[:1]
                or abs(len(first) - len(word)) > 2
            ):
                continue
            if self.word_is_known(first) and self.is_proper_word(first):
                found.add(first)
            for second in self._edit_candidates(first):
                if second[:1] != word[:1]:
                    continue
                if self.word_is_known(second) and self.is_proper_word(second):
                    found.add(second)
        return found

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
        """Склоняет существительное; при неудаче возвращает исходную лемму.

        Винительный падеж неодушевлённых существительных мужского рода
        совпадает с именительным: «собрать граф», а не «графа» (M27).
        pymorphy2 для «граф» может первым вернуть одушевлённый разбор
        (титул), поэтому явно ищем неодушевлённое прочтение.
        """
        key = normalize_word(word)
        parses = self._morph.parse(key)
        if case == "accusative" and number == "singular":
            inanimate_masculine = [
                item
                for item in parses
                if item.tag.POS == "NOUN"
                and getattr(item.tag, "animacy", None) == "inan"
                and getattr(item.tag, "gender", None) == "masc"
                and getattr(item.tag, "number", None) == "sing"
            ]
            if inanimate_masculine:
                result = inanimate_masculine[0].inflect(
                    {"NOUN", "accs", "sing"}
                )
                if result is not None:
                    return result.word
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

