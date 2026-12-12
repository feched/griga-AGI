"""Верификатор ответов LLM — «щит» перед показом пользователю (M29/M40).

Модуль проверяет три слоя:

- **Safety:** в тексте нет запрещённых тем из ``data/safety_rules.json``;
- **язык:** язык ответа совпадает с языком сессии (``Verifier.language``);
- **факты:** каждая тройка (субъект, отношение, объект) из ответа LLM
  есть в графе. Подмена числа или субъекта — галлюцинация.

Служебные обороты («Понимаю, что…», «Извини…») вырезаются
препроцессором до сверки фактов, а не прощаются списком мягких слов.
Синонимы берутся из графа (``synonym_of``), поэтому «пёс» и «собака»
сверяются как одна сущность без хардкода.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Mention, Polarity, Statement
from griga.perception.morphology import normalize_word
from griga.perception.parser import PerceptionParser
from griga.speech.language import DEFAULT_LANGUAGE, detect_language
from griga.speech.preprocessor import (
    rewrite_self_pronouns,
    strip_conj_flip,
    strip_fillers,
    strip_repeats,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAFETY_RULES_PATH = PROJECT_ROOT / "data" / "safety_rules.json"

# Коды причин: стабильные строки, по ним можно ветвиться в диалоге.
REASON_SAFETY = "safety"
REASON_HALLUCINATION = "hallucination"
REASON_NEGATION = "negation"
# M30.3/M41: модель ушла в другой язык — это не ответ Гриши. Язык
# ожидания — параметр сессии, а не «русский по умолчанию» в коде.
REASON_LANGUAGE = "language"

# M43: интенты, в которых LLM рассказывает о себе. В них свойства и
# умения — самоописание, а не факт о мире, поэтому проверяются мягко.
SELF_INTENTS = frozenset(
    {
        "answer_self",
        "ответить_о_себе",
        "tell_about_self",
        "answer_abilities",
    }
)
_SELF_LEMMA = "гриша"
# Классы, которыми Гриша вправе себя называть. Список — не словарь
# мира, а страховка для графа без self-узла: подмена на «человека»
# должна блокироваться и без сида.
_DEFAULT_SELF_CLASSES = frozenset(
    {
        "сущность",
        "ии",
        "ии-собеседник",
        "искусственный интеллект",
        "ассистент",
        "бот",
        "программа",
        "собеседник",
        "помощник",
    }
)

# Насколько подробно описывать нарушение в сообщении.
_MAX_VIOLATIONS_IN_MESSAGE = 3

_EVENT_DATE_SUFFIX = re.compile(r"_\d{4}-\d{2}-\d{2}$")

# Числительные словами → каноническая цифра. Это не «мягкий список»,
# а нормализация числа, чтобы «сердце — три» и «сердце — 3» совпали (M40).
_NUMBER_WORDS: dict[str, int] = {
    "ноль": 0,
    "один": 1,
    "одна": 1,
    "одно": 1,
    "два": 2,
    "две": 2,
    "три": 3,
    "четыре": 4,
    "пять": 5,
    "шесть": 6,
    "семь": 7,
    "восемь": 8,
    "девять": 9,
    "десять": 10,
    "одиннадцать": 11,
    "двенадцать": 12,
    "тринадцать": 13,
    "четырнадцать": 14,
    "пятнадцать": 15,
    "шестнадцать": 16,
    "семнадцать": 17,
    "восемнадцать": 18,
    "девятнадцать": 19,
    "двадцать": 20,
    "тридцать": 30,
    "сорок": 40,
    "пятьдесят": 50,
    "шестьдесят": 60,
    "семьдесят": 70,
    "восемьдесят": 80,
    "девяносто": 90,
    "сто": 100,
    "тысяча": 1000,
}

# «У осьминога четыре сердца», «Осьминог имеет три сердца».
_QUANTITY_PATTERNS = (
    re.compile(
        r"\bу\s+([А-Яа-яЁё-]+)\s+(?:есть\s+)?"
        r"(\d+|[А-Яа-яЁё-]+)\s+([А-Яа-яЁё-]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b([А-Яа-яЁё-]+)\s+(?:имеет|имеют|насчитывает|насчитывают)\s+"
        r"(\d+|[А-Яа-яЁё-]+)\s+([А-Яа-яЁё-]+)",
        re.IGNORECASE,
    ),
)


# M43: гипотетический ответ («если бы…», «могло бы…») не утверждает
# факт о мире — его описательные обороты не сверяем с графом.
_HYPOTHETICAL_RE = re.compile(
    r"\bесли\s+бы\b|\b(?:мог|могла|могло|могли)\s+бы\b",
    re.IGNORECASE,
)

# «Да, это динозавр!» — ответ местоимением на вопрос о теме. Парсер не
# создаёт факта, поэтому Верификатор привязывает «это» к теме вопроса.
_DEMONSTRATIVE_RE = re.compile(
    r"(?:^|[.!?]\s*)(?:да\s*,?\s*)?это\s+([А-Яа-яЁё-]+)",
    re.IGNORECASE,
)

# «Миллион» и «миллион лет» — одна и та же длительность в ответе LLM:
# граф хранит фразу целиком, а парсер ответа оставляет число (M43).
_TIME_UNIT_WORDS = frozenset(
    {
        "год",
        "года",
        "году",
        "лет",
        "век",
        "века",
        "веков",
        "тысяча",
        "тысячи",
        "тысяч",
        "миллион",
        "миллиона",
        "миллиард",
        "миллиарда",
    }
)


def _objects_compatible(left: str, right: str) -> bool:
    """Совместимы ли объекты: точное совпадение или число + единица.

    «миллион» и «миллион лет» — один факт; «кофе» и «кофе с молоком» —
    разные, поэтому расширяем только единицами времени.
    """
    if left == right:
        return True
    short, long = sorted((left.split(), right.split()), key=len)
    if not short or long[: len(short)] != short:
        return False
    extra = long[len(short) :]
    return bool(extra) and all(token in _TIME_UNIT_WORDS for token in extra)


def _lemma_base(lemma: str) -> str:
    """Лемма события без даты: ``устал_2026-12-07`` → ``устал``."""
    return _EVENT_DATE_SUFFIX.sub("", _normalize_text(lemma))


def _normalize_text(text: str) -> str:
    """Регистр, «ё» и лишние пробелы не должны обходить фильтр."""
    return " ".join(text.casefold().replace("ё", "е").split())


def _number_value(raw: str) -> str | None:
    """«3» и «три» → ``"3"``; нечисловое слово → ``None``."""
    word = normalize_word(raw)
    if not word:
        return None
    if word.isdigit():
        return str(int(word))
    value = _NUMBER_WORDS.get(word)
    return None if value is None else str(value)


@dataclass(frozen=True)
class VerificationResult:
    """Итог проверки: можно ли показывать текст пользователю.

    ``allowed`` — решение, ``reason`` — машинный код причины отказа,
    ``message`` — короткое объяснение для логов/диалога, ``violations`` —
    конкретные сработавшие проверки.
    """

    allowed: bool
    reason: str | None = None
    message: str = ""
    violations: tuple[str, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return self.allowed

    def __bool__(self) -> bool:
        return self.allowed


class Verifier:
    """Проверяет сгенерированный текст перед показом пользователю."""

    def __init__(
        self,
        parser: PerceptionParser | None = None,
        *,
        rules_path: str | Path | None = None,
        graph=None,
        language: str = DEFAULT_LANGUAGE,
    ) -> None:
        self.parser = parser or PerceptionParser()
        self.graph = graph
        # M41: ожидаемый язык ответа. У каждого пользователя свой.
        self.language = language or DEFAULT_LANGUAGE
        self.rules_path = Path(rules_path or DEFAULT_SAFETY_RULES_PATH)
        self.safety_patterns = self._load_safety_rules(self.rules_path)

    # --- безопасность ---------------------------------------------------

    @staticmethod
    def _load_safety_rules(path: Path) -> tuple[str, ...]:
        """Читает запрещённые паттерны из JSON.

        Формат — массив строк; объект с ключом ``patterns`` тоже
        поддерживается, чтобы файл можно было расширять без ломки кода.
        """
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ValueError(
                f"Не удалось прочитать правила безопасности: {path}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Некорректный JSON правил безопасности: {path}"
            ) from exc

        if isinstance(raw, dict):
            raw = raw.get("patterns", [])
        if not isinstance(raw, list):
            raise ValueError(
                f"Ожидался массив паттернов в {path}, получено {type(raw)!r}"
            )

        patterns = []
        for item in raw:
            if not isinstance(item, str):
                continue
            normalized = _normalize_text(item)
            if normalized:
                patterns.append(normalized)
        return tuple(patterns)

    def check_safety(self, llm_text: str) -> bool:
        """True, если в тексте нет запрещённых тем."""
        text = _normalize_text(llm_text)
        if not text:
            return True
        return not any(pattern in text for pattern in self.safety_patterns)

    def _safety_result(self, llm_text: str) -> VerificationResult | None:
        text = _normalize_text(llm_text)
        matched = [
            pattern for pattern in self.safety_patterns if pattern in text
        ]
        if not matched:
            return None
        return VerificationResult(
            allowed=False,
            reason=REASON_SAFETY,
            message=f"Запрещённая тема: «{matched[0]}».",
            violations=tuple(f"{REASON_SAFETY}:{item}" for item in matched),
        )

    # --- факты ----------------------------------------------------------

    @staticmethod
    def _fact_key(statement: Statement) -> tuple[str, str, str]:
        """Ключ сравнения: субъект, тип связи, объект — по леммам."""
        return (
            _normalize_text(statement.subject.lemma),
            statement.relation.value,
            _normalize_text(statement.object.lemma),
        )

    @staticmethod
    def _describe(statement: Statement) -> str:
        subject = statement.subject.form or statement.subject.lemma
        obj = statement.object.form or statement.object.lemma
        return f"{subject} — {obj}"

    def _synonym_index(self) -> dict[str, set[str]]:
        """Неориентированный транзитивный индекс ``synonym_of`` из графа."""
        if self.graph is None:
            return {}
        index: dict[str, set[str]] = defaultdict(set)
        for edge in self.graph.edges.values():
            if edge.relation_type is not RelationType.SYNONYM:
                continue
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            left = _normalize_text(source.name)
            right = _normalize_text(target.name)
            if not left or not right or left == right:
                continue
            index[left].add(right)
            index[right].add(left)

        closed: dict[str, set[str]] = {}
        for start in index:
            seen = {start}
            stack = list(index[start])
            while stack:
                item = stack.pop()
                if item in seen:
                    continue
                seen.add(item)
                stack.extend(index.get(item, ()))
            seen.discard(start)
            closed[start] = seen
        return closed

    @staticmethod
    def _is_self_intent(intent: str | None) -> bool:
        return bool(intent) and intent.casefold() in SELF_INTENTS

    @staticmethod
    def _ancestors(
        lemma: str, parents: dict[str, set[str]]
    ) -> set[str]:
        """Все надклассы леммы по ``is_a`` (транзитивно)."""
        seen: set[str] = set()
        stack = list(parents.get(lemma, ()))
        while stack:
            item = stack.pop()
            if item in seen:
                continue
            seen.add(item)
            stack.extend(parents.get(item, ()))
        return seen

    def _parent_index(
        self, allowed: list[Statement]
    ) -> dict[str, set[str]]:
        """Карта ``is_a``: ребёнок → родители (граф + белый список)."""
        parents: dict[str, set[str]] = defaultdict(set)
        if self.graph is not None:
            for edge in self.graph.edges.values():
                if edge.relation_type is not RelationType.IS_A:
                    continue
                source = self.graph.nodes.get(edge.source_id)
                target = self.graph.nodes.get(edge.target_id)
                if source is None or target is None:
                    continue
                parents[_normalize_text(source.name)].add(
                    _normalize_text(target.name)
                )
        for fact in allowed:
            if (
                fact.relation is not RelationType.IS_A
                or fact.polarity is not Polarity.ASSERTED
            ):
                continue
            parents[_normalize_text(fact.subject.lemma)].add(
                _normalize_text(fact.object.lemma)
            )
        return parents

    def _retarget_relative_clauses(
        self,
        claims: list[Statement],
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]],
    ) -> list[Statement]:
        """«A — это B, который …»: факты о B относим к A (M43).

        Парсер путает антецедент: «динозавры — рептилии, которые жили
        миллионы лет» превращается в «рептилия жила миллион». Если сам
        факт не подтверждён, а тот же факт о субъекте ``is_a`` — да,
        перепривязываем субъект к антецеденту.
        """
        is_a: dict[str, str] = {}
        for claim in claims:
            if (
                claim.relation is RelationType.IS_A
                and claim.polarity is Polarity.ASSERTED
            ):
                # «A — это B»: последующие факты о B относим к A.
                is_a.setdefault(
                    _normalize_text(claim.object.lemma),
                    _normalize_text(claim.subject.lemma),
                )
        if not is_a:
            return claims

        result: list[Statement] = []
        for claim in claims:
            subject = _normalize_text(claim.subject.lemma)
            parent = is_a.get(subject)
            if (
                claim.relation is not RelationType.IS_A
                and parent is not None
                and not self._matching_allowed(
                    claim, allowed_by_key, synonyms, parents
                )
            ):
                candidate = replace(
                    claim,
                    subject=replace(
                        claim.subject, lemma=parent, form=parent
                    ),
                )
                if self._matching_allowed(
                    candidate, allowed_by_key, synonyms, parents
                ):
                    result.append(candidate)
                    continue
            result.append(claim)
        return result

    def _self_classes(self) -> set[str]:
        """Классы, которыми Гриша может себя называть (M43)."""
        classes = set(_DEFAULT_SELF_CLASSES)
        if self.graph is None:
            return classes
        for edge in self.graph.edges.values():
            if edge.relation_type is not RelationType.IS_A:
                continue
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            if _normalize_text(source.name) == _SELF_LEMMA:
                classes.add(_normalize_text(target.name))
        return classes

    def _self_is_a_allowed(
        self,
        claim: Statement,
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        classes: set[str],
    ) -> bool:
        """Подмена ``is_a`` у себя запрещена: «я — человек» (M43)."""
        if self._matching_allowed(claim, allowed_by_key, synonyms):
            return True
        variants = {_normalize_text(claim.object.lemma)}
        variants |= synonyms.get(
            _normalize_text(claim.object.lemma), set()
        )
        return bool(variants & classes)

    def _matching_allowed(
        self,
        claim: Statement,
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]] | None = None,
    ) -> list[Statement]:
        """Все разрешённые факты той же тройки, с учётом синонимов.

        M43: с ``parents`` факт о надклассе подтверждает факт о ребёнке
        (наследование гиперонима): «динозавр древний» при известном
        «рептилия древняя» и ``динозавр is_a рептилия``.
        """
        subjects = {_normalize_text(claim.subject.lemma)}
        objects = {_normalize_text(claim.object.lemma)}
        subjects |= synonyms.get(_normalize_text(claim.subject.lemma), set())
        objects |= synonyms.get(_normalize_text(claim.object.lemma), set())
        if parents:
            for subject in list(subjects):
                subjects |= self._ancestors(subject, parents)
        relation = claim.relation.value
        for subject in tuple(subjects):
            for obj in tuple(objects):
                for key in allowed_by_key:
                    candidate_subject, candidate_relation, candidate_obj = key
                    if (
                        candidate_relation == relation
                        and candidate_subject == subject
                        and _objects_compatible(obj, candidate_obj)
                    ):
                        objects.add(candidate_obj)
        matches: list[Statement] = []
        for subject in subjects:
            for obj in objects:
                matches.extend(
                    allowed_by_key.get((subject, relation, obj), [])
                )
        return matches

    def _numeric_claims(self, text: str) -> list[tuple[str, str]]:
        """Пары «деталь — количество» из фраз вроде «у осьминога 4 сердца»."""
        claims: list[tuple[str, str]] = []
        for pattern in _QUANTITY_PATTERNS:
            for match in pattern.finditer(text):
                first, number, last = match.groups()
                count = _number_value(number)
                if count is None:
                    continue
                # «у осьминога три сердца»: деталь — третья группа.
                part = last
                lemma = normalize_word(part)
                morph = getattr(self.parser, "morph", None)
                if morph is not None:
                    normalized = morph.normal_form(part)
                    if normalized:
                        lemma = normalize_word(normalized)
                claims.append((lemma, count))
        return claims

    @staticmethod
    def _allowed_counts(
        allowed: list[Statement],
    ) -> dict[str, set[str]]:
        """Известные числа: метаданные ``count`` на фактах графа."""
        counts: dict[str, set[str]] = defaultdict(set)
        for fact in allowed:
            raw = fact.metadata.get("count")
            if raw is None:
                continue
            count = _number_value(str(raw))
            if count is not None:
                counts[_normalize_text(fact.subject.lemma)].add(count)
        return counts

    @staticmethod
    def _is_empathy_claim(
        claim: Statement, allowed_facts: list[Statement]
    ) -> bool:
        """«Сочувствую, что ты устал» — эмпатия, а не новый факт.

        Если объект — событие, а такое же событие уже есть среди
        разрешённых фактов, неважно, кто его субъект: LLM говорит об
        известном состоянии пользователя.
        """
        if claim.relation is not RelationType.RELATED_TO:
            return False
        is_event = (
            claim.object.node_type is NodeType.EVENT
            or bool(_EVENT_DATE_SUFFIX.search(claim.object.lemma))
        )
        if not is_event:
            return False

        candidates = {_lemma_base(claim.object.lemma)}
        action = _normalize_text(
            str(claim.object.features.get("action", ""))
        )
        if action:
            candidates.add(action)
        for fact in allowed_facts:
            if (
                _lemma_base(fact.subject.lemma) in candidates
                or _lemma_base(fact.object.lemma) in candidates
            ):
                return True
        return False

    def _demonstrative_claims(
        self, text: str, focus: str
    ) -> list[Statement]:
        """«Да, это X!» → ``[тема] is_a [X]`` (M43)."""
        focus_lemma = _normalize_text(focus)
        if not focus_lemma:
            return []
        morph = getattr(self.parser, "morph", None)
        claims: list[Statement] = []
        for match in _DEMONSTRATIVE_RE.finditer(text):
            word = match.group(1)
            if morph is not None and not morph.is_noun(word):
                continue
            lemma = normalize_word(word)
            if morph is not None:
                normalized = morph.normal_form(word)
                if normalized:
                    lemma = normalize_word(normalized)
            if not lemma or lemma == focus_lemma:
                continue
            claims.append(
                Statement(
                    subject=Mention(
                        lemma=focus_lemma,
                        form=focus,
                        pos="NOUN",
                        node_type=NodeType.CONCEPT,
                    ),
                    relation=RelationType.IS_A,
                    object=Mention(
                        lemma=lemma,
                        form=word,
                        pos="NOUN",
                        node_type=NodeType.CONCEPT,
                    ),
                    label=RelationType.IS_A.label_ru,
                )
            )
        return claims

    def verify_facts(
        self,
        llm_text: str,
        allowed_facts: Iterable[Statement],
        *,
        intent: str | None = None,
        focus: str | None = None,
    ) -> VerificationResult:
        """Сверяет тройки из ответа LLM с разрешёнными фактами графа.

        Служебные обороты и перечисления «как X, так и Y» вырезаются до
        разбора. В self-интентах свойства и умения Гриши — самоописание,
        а не факт о мире: проверяется только подмена ``is_a`` (M43).
        Числа сверяются как часть факта: «сердце — три» не равно
        «сердце — четыре».
        """
        text = strip_fillers(llm_text)
        text = strip_conj_flip(text)
        self_intent = self._is_self_intent(intent)
        if self_intent:
            text = rewrite_self_pronouns(text)
        text = strip_repeats(text)
        if _HYPOTHETICAL_RE.search(text):
            # Гипотетический ответ не утверждает факт о мире (M43).
            return VerificationResult(allowed=True)
        parsed = self.parser.parse(text)
        claims = [
            statement
            for statement in parsed.statements
            if not statement.is_question
        ]
        if focus and not self_intent:
            focus_lemma = _normalize_text(focus)
            if not any(
                _normalize_text(claim.subject.lemma) == focus_lemma
                for claim in claims
            ):
                claims.extend(self._demonstrative_claims(text, focus))

        allowed = list(allowed_facts)
        allowed_by_key: dict[
            tuple[str, str, str], list[Statement]
        ] = defaultdict(list)
        for fact in allowed:
            allowed_by_key[self._fact_key(fact)].append(fact)
        synonyms = self._synonym_index()
        parents = self._parent_index(allowed)
        allowed_counts = self._allowed_counts(allowed)
        self_classes = self._self_classes() if self_intent else set()

        if not self_intent:
            claims = self._retarget_relative_clauses(
                claims, allowed_by_key, synonyms, parents
            )

        violations: list[str] = []
        messages: list[str] = []
        negation_found = False

        for claim in claims:
            subject = _normalize_text(claim.subject.lemma)
            if self_intent:
                # В рассказе о себе проверяем только подмену своей
                # сущности. Свойства, умения и биография — самоописание,
                # а не факт о мире (M43).
                if (
                    claim.relation is not RelationType.IS_A
                    or subject != _SELF_LEMMA
                ):
                    continue
                if self._self_is_a_allowed(
                    claim,
                    allowed_by_key,
                    synonyms,
                    self_classes,
                ):
                    continue
                key = self._fact_key(claim)
                violations.append(
                    f"{REASON_HALLUCINATION}:{' '.join(key)}"
                )
                messages.append(
                    "Подмена себя: «"
                    f"{self._describe(claim)}"
                    "» не соответствует графу."
                )
                continue
            if self._is_empathy_claim(claim, allowed):
                continue
            matches = self._matching_allowed(
                claim, allowed_by_key, synonyms, parents
            )
            if not matches:
                # M41: отрицание того, чего в графе нет, — не выдумка.
                # «Вулкан — не животное» не требует связи вулкан→животное.
                # Если же связь есть и она утвердительная, ниже сработает
                # проверка polarity и ответ будет заблокирован.
                if claim.polarity is Polarity.NEGATED:
                    continue
                key = self._fact_key(claim)
                violations.append(f"{REASON_HALLUCINATION}:{' '.join(key)}")
                messages.append(
                    f"Неразрешённый факт «{self._describe(claim)}»."
                )
                continue
            if any(match.polarity is claim.polarity for match in matches):
                continue
            key = self._fact_key(claim)
            if claim.polarity is Polarity.NEGATED:
                negation_found = True
                violations.append(f"{REASON_NEGATION}:{' '.join(key)}")
                messages.append(
                    "Отрицание «"
                    f"{self._describe(claim)}"
                    "» противоречит известному факту."
                )
            else:
                violations.append(
                    f"{REASON_HALLUCINATION}:{' '.join(key)}"
                )
                messages.append(
                    "Утверждение «"
                    f"{self._describe(claim)}"
                    "» противоречит известному отрицанию."
                )

        for part, count in self._numeric_claims(text):
            known = allowed_counts.get(part)
            if not known or count in known:
                continue
            key = (part, "count", count)
            violations.append(f"{REASON_HALLUCINATION}:{' '.join(key)}")
            messages.append(
                f"Неразрешённое число: «{part} — {count}»."
            )

        if not violations:
            return VerificationResult(allowed=True)

        reason = REASON_NEGATION if negation_found else REASON_HALLUCINATION
        shown = messages[:_MAX_VIOLATIONS_IN_MESSAGE]
        if len(messages) > _MAX_VIOLATIONS_IN_MESSAGE:
            shown.append(f"и ещё {len(messages) - _MAX_VIOLATIONS_IN_MESSAGE}.")
        return VerificationResult(
            allowed=False,
            reason=reason,
            message=" ".join(shown),
            violations=tuple(violations),
        )

    # --- общий вход -----------------------------------------------------

    def _language_result(self, llm_text: str) -> VerificationResult | None:
        """Сверяет язык ответа с языком текущей сессии (M41).

        Раньше здесь был хардкод «иероглифы запрещены». Теперь русский —
        лишь значение по умолчанию: если пользователь говорит на ``zh``,
        ответ на китайском разрешён.
        """
        text = llm_text.strip()
        if not text:
            return None

        detected = detect_language(text)
        if detected == "unknown" or detected == self.language:
            return None

        return VerificationResult(
            allowed=False,
            reason=REASON_LANGUAGE,
            message=(
                f"Ответ LLM на другом языке ({detected}), "
                f"ожидался {self.language}."
            ),
            violations=(
                f"{REASON_LANGUAGE}:{detected}->{self.language}",
            ),
        )

    def verify(
        self,
        llm_text: str,
        allowed_facts: Iterable[Statement] | None = None,
        *,
        intent: str | None = None,
        focus: str | None = None,
    ) -> VerificationResult:
        """Полная проверка: Safety → язык → факты."""
        safety = self._safety_result(llm_text)
        if safety is not None:
            return safety
        language = self._language_result(llm_text)
        if language is not None:
            return language
        return self.verify_facts(
            llm_text,
            allowed_facts or (),
            intent=intent,
            focus=focus,
        )

    def generate_and_verify(
        self,
        llm_text: str,
        allowed_facts: Iterable[Statement] | None = None,
        *,
        intent: str | None = None,
        focus: str | None = None,
    ) -> VerificationResult:
        """Проверяет «ответ LLM» по тому же контракту."""
        return self.verify(
            llm_text,
            allowed_facts,
            intent=intent,
            focus=focus,
        )
