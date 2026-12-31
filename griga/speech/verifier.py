"""Верификатор ответов realizer'а — «щит» перед показом пользователю (M29/M40).

Модуль проверяет три слоя:

- **Safety:** в тексте нет запрещённых тем из ``data/safety_rules.json``;
- **язык:** язык ответа совпадает с языком сессии (``Verifier.language``);
- **факты:** каждая тройка (субъект, отношение, объект) из ответа realizer'а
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

from griga.graph.azbuka import (
    azbuka_abbreviations,
    azbuka_service_classes,
    azbuka_service_words,
    is_azbuka_meta,
    is_azbuka_service_term,
)
from griga.graph.edge import ACTIVE_STATUSES, STATUS_ASSERTED, STATUS_RETRACTED
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import (
    USER_LEMMA,
    Mention,
    Polarity,
    Statement,
)
from griga.perception.morphology import normalize_word
from griga.perception.parser import PerceptionParser
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    coerce_language,
    detect_language,
)
from griga.speech.preprocessor import (
    rewrite_self_pronouns,
    strip_conj_flip,
    strip_discourse_markers,
    strip_empathy_clauses,
    strip_repeats,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAFETY_RULES_PATH = PROJECT_ROOT / "data" / "safety_rules.json"

# Коды причин: стабильные строки, по ним можно ветвиться в диалоге.
REASON_SAFETY = "safety"
REASON_HALLUCINATION = "hallucination"
REASON_NEGATION = "negation"
# M47.1 (ADR-047): ссылка на отменённый пользователем факт — не выдумка.
REASON_STALE_REFERENCE = "stale_reference"
# M30.3/M41: модель ушла в другой язык — это не ответ Гриши. Язык
# ожидания — параметр сессии, а не «русский по умолчанию» в коде.
REASON_LANGUAGE = "language"
# M47.4 (ADR-047 §6): часть предложений вырезана, остальное разрешено.
REASON_PARTIAL_DROP = "partial_drop"

# M47.4: вердикты claim'ов для `VerificationResult.claims`.
CLAIM_SUPPORTED = "supported"
CLAIM_CONTRADICTED = "contradicted"
CLAIM_UNSUPPORTED = "unsupported"
CLAIM_STALE = "stale"
CLAIM_SOFT = "soft"

# M43: интенты, в которых realizer рассказывает о себе. В них свойства и
# умения — самоописание, а не факт о мире, поэтому проверяются мягко.
SELF_INTENTS = frozenset(
    {
        "answer_self",
        "ответить_о_себе",
        "tell_about_self",
        "answer_abilities",
    }
)
# M44: мягкие режимы. В них Верификатор понимает, что ответ пересказывает
# известный факт своими словами, а не выдумывает новый мир.
MODE_DEFINITION = "definition"
MODE_TELL_STORY = "tell_story"
MODE_ANSWER_WHY = "answer_why"
MODE_SMALL_TALK = "small_talk"
# M45: ответ о самом разговоре — тоже речь, а не факт о мире.
MODE_DIALOGUE_META = "dialogue_meta"
SOFT_MODES = frozenset(
    {
        MODE_DEFINITION,
        MODE_TELL_STORY,
        MODE_ANSWER_WHY,
        MODE_SMALL_TALK,
        MODE_DIALOGUE_META,
    }
)
_SELF_LEMMA = "гриша"
# M45: речевые предикаты — это речевые акты, а не факты о мире.
# «Понял», «прочитал», «слушаю», «запомнил» не должны блокироваться как
# галлюцинация: пользователь только что сказал, а Гриша подтвердил.
_SPEECH_PREDICATE_LEMMAS = frozenset(
    {
        "понять",
        "понимать",
        "прочитать",
        "прочитывать",
        "читать",
        "слушать",
        "услышать",
        "слышать",
        "запомнить",
        "запоминать",
        "узнать",
        "узнавать",
        "сказать",
        "говорить",
        "ответить",
        "отвечать",
        "уточнить",
        "уточнять",
        "оперировать",
        "знать",
        "записать",
        "записывать",
        "верить",
        "спасибо",
    }
)
# Служебные существительные сводки ingest: «узнал N фактов», «главная
# тема — X». Это не факты о мире, а отчёт о собственной работе.
_SUMMARY_NOUNS = frozenset({"факт", "тема", "текст", "слово", "сообщение"})

# M47.2: предложения помощи и модально-оценочные состояния — не факты
# о мире. «Если есть вопросы или нужна помощь» не должно блокировать
# ответ realizer'а как галлюцинация.
_SERVICE_NOUNS = frozenset({"вопрос", "помощь", "просьба"})
_SOFT_EVALUATIVE_PREDICATES = frozenset(
    {
        "нужный",
        "нужно",
        "важный",
        "важно",
        "сложный",
        "сложно",
        "интересный",
        "интересно",
        "простой",
        "просто",
        "понятный",
        "понятно",
        "должный",
        "должен",
        "обязанный",
        "возможный",
        "невозможный",
    }
)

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
# M44: в self-ответе блокируем только прямое отождествление «я — X».
# Иначе косвенное «знаю о нарколепсии» парсер принимал за «Гриша — это
# нарколепсия» и резал правильный рассказ о себе.
_SELF_COPULA_RE = re.compile(
    r"\bя\s+(?:—|–|-|это|являюсь|есть)\s+([А-Яа-яЁёA-Za-z-]+)",
    re.IGNORECASE,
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

# M44: «не для того, чтобы прятаться», «не чтобы прятаться» — отрицание
# базовой причины. Парсер иногда не строит CAUSES для такой фразы.
_NEGATED_CAUSE_RE = re.compile(
    r"\bне\s+(?:для\s+того,?\s+)?чтобы\b"
    r"|\bне\s+(?:помога\w*|нужн\w*|предназначен\w*)\b",
    re.IGNORECASE,
)

# M47.4: границы предложений ответа realizer'а и токены для группировки claim'ов.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+|\n+")
_WORD_TOKEN_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9-]+")
# M44: развёрнутое определение — не подмена понятия. «Сон — это период
# времени, когда человек отдыхает» длиннее краткой категории и содержит
# придаточное, поэтому Верификатор не требует точного имени класса.
_EXPANDED_DEFINITION_RE = re.compile(
    r"\b(?:котор\w+|когда|при\s+котор\w+|то\s+есть|например)\b"
    r"|\bэто\s+\w+(?:\s+\w+){2,}",
    re.IGNORECASE,
)


def _is_expanded_description(text: str) -> bool:
    """Похоже ли предложение на развёрнутое описание, а не на «X — Y»."""
    words = _normalize_text(text).split()
    if len(words) < 8:
        return False
    return bool(_EXPANDED_DEFINITION_RE.search(text)) or len(words) >= 12

# «Да, это динозавр!» — ответ местоимением на вопрос о теме. Парсер не
# создаёт факта, поэтому Верификатор привязывает «это» к теме вопроса.
_DEMONSTRATIVE_RE = re.compile(
    r"(?:^|[.!?]\s*)(?:да\s*,?\s*)?это\s+([А-Яа-яЁё-]+)",
    re.IGNORECASE,
)

# M47.2: «Ты обзор» / «Ты — обзор» / «Ты всё ещё обзор» — парсер не
# строит именного сказуемого для «ты», но это пересказ отменённого факта.
_STALE_SECOND_PERSON_RE = re.compile(
    r"\bты\s+"
    r"(?:всё\s+ещё\s+|всё\s+еще\s+|по-прежнему\s+)?"
    r"(?:(?:—|–|-|это|являешься|есть)\s+)?"
    r"([А-Яа-яЁёA-Za-z-]+)",
    re.IGNORECASE,
)

# «Миллион» и «миллион лет» — одна и та же длительность в ответе realizer'а:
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


def _split_sentences(text: str) -> list[str]:
    """Предложения ответа realizer'а для claim-level вырезания (M47.4)."""
    stripped = (text or "").strip()
    if not stripped:
        return []
    return [
        part.strip()
        for part in _SENTENCE_SPLIT_RE.split(stripped)
        if part.strip()
    ]


def _token_set(text: str) -> set[str]:
    return set(_WORD_TOKEN_RE.findall(_normalize_text(text)))


@dataclass(frozen=True)
class ClaimVerdict:
    """Вердикт по одному claim'у ответа realizer'а (M47.4, ADR-047 §6)."""

    claim: Statement
    verdict: str
    sentence_index: int
    reason: str | None = None


@dataclass(frozen=True)
class VerificationResult:
    """Итог проверки: можно ли показывать текст пользователю.

    ``allowed`` — решение, ``reason`` — машинный код причины отказа,
    ``message`` — короткое объяснение для логов/диалога, ``violations`` —
    конкретные сработавшие проверки. M47.4: ``claims`` — вердикты по
    claim'ам, ``text`` — текст после вырезания, ``dropped_sentences`` —
    вырезанные предложения, ``partial`` — часть ответа сохранена.
    """

    allowed: bool
    reason: str | None = None
    message: str = ""
    violations: tuple[str, ...] = field(default_factory=tuple)
    claims: tuple[ClaimVerdict, ...] = field(default_factory=tuple)
    text: str = ""
    dropped_sentences: tuple[str, ...] = field(default_factory=tuple)
    partial: bool = False

    @property
    def ok(self) -> bool:
        return self.allowed

    def __bool__(self) -> bool:
        return self.allowed


@dataclass(frozen=True)
class _ClaimJudgment:
    """Внутренний вердикт claim'а + нарушение для сборки результата."""

    verdict: str
    reason: str | None = None
    violation: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class _HardViolation:
    """Нарушение, привязанное к предложению ответа realizer'а."""

    sentence_index: int
    reason: str
    violation: str
    message: str


class Verifier:
    """Проверяет сгенерированный текст перед показом пользователю."""

    def __init__(
        self,
        parser: PerceptionParser | None = None,
        *,
        rules_path: str | Path | None = None,
        graph=None,
        language: str = DEFAULT_LANGUAGE,
        self_provider=None,
    ) -> None:
        self.parser = parser or PerceptionParser()
        self.graph = graph
        # Блок 0.2: self-путь через провайдер (не вызывается в обычном ходе).
        self.self_provider = self_provider
        # M41/M49: ожидаемый язык ответа. У каждого пользователя свой.
        self.language = coerce_language(language)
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

    def check_safety(self, candidate_text: str) -> bool:
        """True, если в тексте нет запрещённых тем."""
        text = _normalize_text(candidate_text)
        if not text:
            return True
        return not any(pattern in text for pattern in self.safety_patterns)

    def _safety_result(self, candidate_text: str) -> VerificationResult | None:
        text = _normalize_text(candidate_text)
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

    def _canonical_lemma(self, lemma: str) -> str:
        """Каноническая лемма для сравнения (M44).

        pymorphy2 иногда выбирает для «мелатонин» разбор «мелатонина».
        Обе стороны сравнения прогоняются через один и тот же
        нормализатор, поэтому «мелатонин» и «мелатонина» совпадают.
        Даты событий и составные глагольные леммы не трогаем.
        """
        base = _normalize_text(lemma)
        if not base:
            return base
        if "_" in base or any(char.isdigit() for char in base):
            return base
        morph = getattr(self.parser, "morph", None)
        if morph is None:
            return base
        parts: list[str] = []
        for token in base.split():
            normalized = morph.normal_form(token)
            parts.append(_normalize_text(normalized) or token)
        return " ".join(parts)

    def _canonical_statement(self, statement: Statement) -> Statement:
        """Копия факта с каноническими леммами субъекта и объекта."""
        subject = self._canonical_lemma(statement.subject.lemma)
        obj = self._canonical_lemma(statement.object.lemma)
        if (
            subject == statement.subject.lemma
            and obj == statement.object.lemma
        ):
            return statement
        return replace(
            statement,
            subject=replace(statement.subject, lemma=subject),
            object=replace(statement.object, lemma=obj),
        )

    @staticmethod
    def _resolve_mode(intent: str | None, mode: str | None) -> str | None:
        """Мягкий режим: явный ``mode`` важнее имени интента (M44)."""
        if mode:
            return mode.casefold()
        if intent:
            key = intent.casefold()
            if key in SOFT_MODES:
                return key
        return None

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
            left = self._canonical_lemma(source.name)
            right = self._canonical_lemma(target.name)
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
                parents[self._canonical_lemma(source.name)].add(
                    self._canonical_lemma(target.name)
                )
        for fact in allowed:
            if (
                fact.relation is not RelationType.IS_A
                or fact.polarity is not Polarity.ASSERTED
            ):
                continue
            parents[self._canonical_lemma(fact.subject.lemma)].add(
                self._canonical_lemma(fact.object.lemma)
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
        classes = {
            self._canonical_lemma(item) for item in _DEFAULT_SELF_CLASSES
        }
        if self.graph is None:
            return classes
        for edge in self.graph.edges.values():
            if edge.relation_type is not RelationType.IS_A:
                continue
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            if self._canonical_lemma(source.name) == self._canonical_lemma(
                _SELF_LEMMA
            ):
                classes.add(self._canonical_lemma(target.name))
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

    def _numeric_claims_with_spans(
        self, text: str
    ) -> list[tuple[str, str, int]]:
        """Пары «деталь — количество» с позицией в тексте (M47.4)."""
        claims: list[tuple[str, str, int]] = []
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
                claims.append((lemma, count, match.start()))
        return claims

    def _numeric_claims(self, text: str) -> list[tuple[str, str]]:
        """Пары «деталь — количество» из фраз вроде «у осьминога 4 сердца»."""
        return [
            (lemma, count)
            for lemma, count, _start in self._numeric_claims_with_spans(text)
        ]

    @staticmethod
    def _snippet_at_offset(text: str, offset: int) -> str:
        """Предложение преобразованного текста, содержащее позицию."""
        start = 0
        for match in _SENTENCE_SPLIT_RE.finditer(text):
            if start <= offset < match.start():
                return text[start : match.start()].strip()
            start = match.end()
        if start <= offset < len(text):
            return text[start:].strip()
        return text.strip()

    @staticmethod
    def _snippet_sentence_index(
        snippet: str, sentences: list[str]
    ) -> int:
        """Индекс исходного предложения для фрагмента (M47.4)."""
        if len(sentences) <= 1:
            return 0
        normalized = _normalize_text(snippet.strip())
        if normalized:
            for index, sentence in enumerate(sentences):
                if normalized in _normalize_text(sentence):
                    return index
        tokens = _token_set(snippet)
        if not tokens:
            return 0
        best_index, best_score = 0, 0
        for index, sentence in enumerate(sentences):
            score = len(tokens & _token_set(sentence))
            if score > best_score:
                best_index, best_score = index, score
        return best_index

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
    def _is_meta_speech_claim(claim: Statement) -> bool:
        """M45: речевой акт или сводка ingest — не факт о мире.

        Проверяем действие события (``понял``/``прочитал``), метку ребра
        (``прочитать``) и служебные существительные сводки
        («главная тема», «новых фактов»).
        """
        actions = {
            _lemma_base(str(claim.subject.features.get("action", ""))),
            _lemma_base(str(claim.object.features.get("action", ""))),
        }
        if any(action in _SPEECH_PREDICATE_LEMMAS for action in actions if action):
            return True
        if _lemma_base(claim.label) in _SPEECH_PREDICATE_LEMMAS:
            return True
        subject = _lemma_base(claim.subject.lemma)
        obj = _lemma_base(claim.object.lemma)
        if claim.relation is RelationType.HAS_PROPERTY and subject in _SUMMARY_NOUNS:
            return True
        if (
            claim.relation is RelationType.RELATED_TO
            and claim.subject.node_type is NodeType.SELF
            and obj in _SUMMARY_NOUNS
        ):
            return True
        if (
            claim.relation is RelationType.RELATED_TO
            and obj in _SUMMARY_NOUNS
            and _lemma_base(claim.label) in _SPEECH_PREDICATE_LEMMAS
        ):
            return True
        return False

    @staticmethod
    def _is_service_or_modal_claim(claim: Statement) -> bool:
        """M47.2: служебная лексика и модальные ``has_property`` — не факт.

        «Если у тебя есть вопросы или нужна помощь» — предложение
        помощи, а не утверждение о мире. Оценочные и модальные свойства
        («нужный», «важный», «должный») — состояние/оценка, а не
        устойчивый факт графа.
        """
        subject = _lemma_base(claim.subject.lemma)
        obj = _lemma_base(claim.object.lemma)
        if claim.relation is RelationType.HAS_PROPERTY and (
            claim.metadata.get("modality")
            or subject in _SERVICE_NOUNS
            or obj in _SOFT_EVALUATIVE_PREDICATES
        ):
            return True
        return (
            claim.relation
            in {RelationType.RELATED_TO, RelationType.HAS_PROPERTY}
            and (subject in _SERVICE_NOUNS or obj in _SERVICE_NOUNS)
        )

    @staticmethod
    def _is_meta_or_service_claim(claim: Statement) -> bool:
        """M48 P0.5: мета-лексика и служебные слова — не факты о мире.

        «Мне известно, что ты Саша», «ПО — сокращение», «по — предлог»
        описывают язык или источник знания, а не явление мира. Такие
        тройки не должны блокировать ответ realizer'а как галлюцинация.
        """
        lemmas: set[str] = {
            normalize_word(claim.subject.lemma),
            normalize_word(claim.object.lemma),
        }
        for token in lemmas:
            if not token:
                continue
            if token == "сообщение":
                return True
            if (
                is_azbuka_meta(token)
                or is_azbuka_service_term(token)
                or token in azbuka_abbreviations()
                or token in azbuka_service_words()
                or token in azbuka_service_classes()
            ):
                return True
        label = _lemma_base(claim.label)
        if label and (
            is_azbuka_meta(label)
            or label in azbuka_service_classes()
            or label in azbuka_abbreviations()
        ):
            return True
        for mention in (claim.subject, claim.object):
            action = str(mention.features.get("action", "")).strip()
            if action:
                action_lemma = normalize_word(_lemma_base(action))
                if is_azbuka_meta(action_lemma) or is_azbuka_service_term(
                    action_lemma
                ):
                    return True
        return False

    def _user_name_aliases(self) -> set[str]:
        """M47.2: имена пользователя из графа для кореференции в Верификаторе.

        «Ты — Саша, который работает в колледже» парсер превращает в
        факты о «саша», хотя в графе это тот же ``пользователь``.
        """
        if self.graph is None:
            return set()
        aliases: set[str] = set()
        for edge in self.graph.edges.values():
            if (
                not edge.is_active
                or edge.relation_type is not RelationType.RELATED_TO
            ):
                continue
            if _normalize_text(str(edge.metadata.get("label") or "")) != "имя":
                continue
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            if (
                _normalize_text(source.name) == USER_LEMMA
                or source.node_type is NodeType.USER
            ):
                aliases.add(_normalize_text(target.name))
        return aliases

    @staticmethod
    def _apply_coreference(claim: Statement, aliases: set[str]) -> Statement:
        """Резолвит имя пользователя в ``пользователь`` и чинит метку работы.

        «работает в колледже» парсер отдаёт как ``related_to`` с меткой
        ``работать_в``, хотя в графе это ``WORKS_IN``; «работает
        преподавателем» — ``related_to`` + ``работать`` вместо
        ``WORKS_AS``.
        """
        if aliases and _normalize_text(claim.subject.lemma) in aliases:
            claim = replace(
                claim,
                subject=replace(
                    claim.subject,
                    lemma=USER_LEMMA,
                    form=USER_LEMMA,
                    node_type=NodeType.USER,
                ),
            )
        if claim.relation is RelationType.RELATED_TO:
            label = _normalize_text(claim.label or "")
            if label == "работать_в":
                claim = replace(claim, relation=RelationType.WORKS_IN)
            elif label == "работать":
                claim = replace(claim, relation=RelationType.WORKS_AS)
        return claim

    @staticmethod
    def _is_empathy_claim(
        claim: Statement, allowed_facts: list[Statement]
    ) -> bool:
        """«Сочувствую, что ты устал» — эмпатия, а не новый факт.

        Если объект — событие, а такое же событие уже есть среди
        разрешённых фактов, неважно, кто его субъект: ответ говорит об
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
        focus_lemma = self._canonical_lemma(focus)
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
            lemma = self._canonical_lemma(lemma)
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

    def _stale_restatement_claims(
        self,
        text: str,
        stale_by_key: dict[tuple[str, str, str], list[Statement]],
    ) -> list[Statement]:
        """M47.2: «Ты обзор» как пересказ отменённого факта."""
        stale_objects: dict[str, Statement] = {}
        for facts in stale_by_key.values():
            for fact in facts:
                if _normalize_text(fact.subject.lemma) != USER_LEMMA:
                    continue
                stale_objects.setdefault(
                    _normalize_text(fact.object.lemma), fact
                )
        if not stale_objects:
            return []
        morph = getattr(self.parser, "morph", None)
        claims: list[Statement] = []
        for match in _STALE_SECOND_PERSON_RE.finditer(text):
            word = match.group(1)
            lemma = normalize_word(word)
            if morph is not None:
                normalized = morph.normal_form(word)
                if normalized:
                    lemma = normalize_word(normalized)
            lemma = self._canonical_lemma(lemma)
            fact = stale_objects.get(_normalize_text(lemma))
            if fact is None:
                continue
            claims.append(
                Statement(
                    subject=Mention(
                        lemma=USER_LEMMA,
                        form=USER_LEMMA,
                        pos="NOUN",
                        node_type=NodeType.USER,
                    ),
                    relation=fact.relation,
                    object=Mention(
                        lemma=lemma,
                        form=word,
                        pos="NOUN",
                        node_type=fact.object.node_type,
                    ),
                    label=fact.label,
                )
            )
        return claims

    def _is_a_conflict(
        self,
        obj: str,
        known: set[str],
        parents: dict[str, set[str]],
        synonyms: dict[str, set[str]],
    ) -> bool:
        """Противоречит ли ``is_a`` уже известному классу (M44)."""
        variants = {obj} | synonyms.get(obj, set())
        obj_tokens = set(obj.split())
        for parent in known:
            parent_variants = {parent} | synonyms.get(parent, set())
            if variants & parent_variants:
                return False
            # «состояние отдыха» не противоречит «состояние».
            parent_tokens = set(parent.split())
            if obj_tokens and parent_tokens and (
                parent_tokens <= obj_tokens or obj_tokens <= parent_tokens
            ):
                return False
            if parent in self._ancestors(obj, parents):
                return False
            if obj in self._ancestors(parent, parents):
                return False
        return True

    @staticmethod
    def _violation_result(
        violations: list[str],
        messages: list[str],
        negation_found: bool,
        stale_found: bool = False,
    ) -> VerificationResult:
        if negation_found:
            reason = REASON_NEGATION
        elif stale_found:
            reason = REASON_STALE_REFERENCE
        else:
            reason = REASON_HALLUCINATION
        shown = messages[:_MAX_VIOLATIONS_IN_MESSAGE]
        if len(messages) > _MAX_VIOLATIONS_IN_MESSAGE:
            shown.append(f"и ещё {len(messages) - _MAX_VIOLATIONS_IN_MESSAGE}.")
        return VerificationResult(
            allowed=False,
            reason=reason,
            message=" ".join(shown),
            violations=tuple(violations),
        )

    def _stale_judgment(
        self,
        claim: Statement,
        stale_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]],
    ) -> _ClaimJudgment | None:
        """Вердикт `stale`, если claim пересказывает отменённый факт (M47.2/M47.4)."""
        if not stale_by_key:
            return None
        stale_claim = claim
        stale_matches = self._matching_allowed(
            stale_claim, stale_by_key, synonyms, parents
        )
        if (
            not stale_matches
            and claim.subject.node_type is NodeType.SELF
        ):
            # «Ты — обзор» парсер читает как «Гриша — обзор»,
            # а отменённый факт — о пользователе.
            stale_claim = replace(
                claim,
                subject=replace(
                    claim.subject,
                    lemma=USER_LEMMA,
                    node_type=NodeType.USER,
                ),
            )
            stale_matches = self._matching_allowed(
                stale_claim, stale_by_key, synonyms, parents
            )
        if any(
            match.polarity is claim.polarity for match in stale_matches
        ):
            key = self._fact_key(stale_claim)
            return _ClaimJudgment(
                CLAIM_STALE,
                REASON_STALE_REFERENCE,
                f"{REASON_STALE_REFERENCE}:{' '.join(key)}",
                "Отменённый факт «"
                f"{self._describe(stale_claim)}"
                "» больше не в силе.",
            )
        return None

    def _soft_claim_judgments(
        self,
        claims: list[Statement],
        allowed: list[Statement],
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        stale_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]],
        mode: str,
        focus_lemma: str | None,
        expanded: bool = False,
    ) -> list[_ClaimJudgment]:
        """Мягкая сверка определения и рассказа (M44).

        M47.4: возвращает вердикт по каждому claim'у. Развёрнутое
        определение («Мелатонин — это гормон, который регулирует сон»)
        содержит описательные обороты, которых нет в графе. Блокируем
        только противоречащее понятие и отрицание известного факта;
        развёрнутые свойства — часть рассказа и остаются `unsupported`
        без нарушения (в SOFT_MODES unsupported не вырезается).
        """
        known_is_a: dict[str, set[str]] = defaultdict(set)
        for subject, parent_set in parents.items():
            known_is_a[subject] |= parent_set
        for fact in allowed:
            if (
                fact.relation is RelationType.IS_A
                and fact.polarity is Polarity.ASSERTED
            ):
                known_is_a[self._canonical_lemma(fact.subject.lemma)].add(
                    self._canonical_lemma(fact.object.lemma)
                )

        judgments: list[_ClaimJudgment] = []
        for claim in claims:
            if mode == MODE_TELL_STORY and self._is_empathy_claim(
                claim, allowed
            ):
                judgments.append(_ClaimJudgment(CLAIM_SOFT))
                continue
            stale_judgment = self._stale_judgment(
                claim, stale_by_key, synonyms, parents
            )
            if stale_judgment is not None:
                judgments.append(stale_judgment)
                continue
            matches = self._matching_allowed(
                claim, allowed_by_key, synonyms, parents
            )
            if matches:
                if any(match.polarity is claim.polarity for match in matches):
                    judgments.append(_ClaimJudgment(CLAIM_SUPPORTED))
                    continue
                key = self._fact_key(claim)
                if claim.polarity is Polarity.NEGATED:
                    judgments.append(
                        _ClaimJudgment(
                            CLAIM_CONTRADICTED,
                            REASON_NEGATION,
                            f"{REASON_NEGATION}:{' '.join(key)}",
                            "Отрицание «"
                            f"{self._describe(claim)}"
                            "» противоречит известному факту.",
                        )
                    )
                else:
                    judgments.append(
                        _ClaimJudgment(
                            CLAIM_CONTRADICTED,
                            REASON_HALLUCINATION,
                            f"{REASON_HALLUCINATION}:{' '.join(key)}",
                            "Утверждение «"
                            f"{self._describe(claim)}"
                            "» противоречит известному отрицанию.",
                        )
                    )
                continue

            subject = self._canonical_lemma(claim.subject.lemma)
            if (
                claim.relation is RelationType.IS_A
                and claim.polarity is Polarity.ASSERTED
            ):
                known = known_is_a.get(subject)
                if (
                    known
                    and (focus_lemma is None or subject == focus_lemma)
                    and not expanded
                    and self._is_a_conflict(
                        self._canonical_lemma(claim.object.lemma),
                        known,
                        parents,
                        synonyms,
                    )
                ):
                    key = self._fact_key(claim)
                    judgments.append(
                        _ClaimJudgment(
                            CLAIM_CONTRADICTED,
                            REASON_HALLUCINATION,
                            f"{REASON_HALLUCINATION}:{' '.join(key)}",
                            f"Неразрешённый факт «{self._describe(claim)}».",
                        )
                    )
                    continue
            # Развёрнутые описательные обороты определения/рассказа не
            # сверяем построчно: граф не обязан знать каждое слово.
            judgments.append(_ClaimJudgment(CLAIM_UNSUPPORTED))

        return judgments

    def _answer_why_evaluation(
        self,
        text: str,
        claims: list[Statement],
        allowed: list[Statement],
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]],
        sentences: list[str],
    ) -> tuple[list[_ClaimJudgment], list[_HardViolation]]:
        """Мягкая сверка объяснения «почему» (M44 + M47.4).

        Если в графе есть базовая связь ``CAUSES``, объяснение realizer'а
        считается пересказом и не блокируется за синонимы. Но отрицание
        базовой причины по-прежнему запрещено.
        """
        causes = [
            fact for fact in allowed if fact.relation is RelationType.CAUSES
        ]
        if not causes:
            # M44: без базовой CAUSES объяснение — это общие слова, а не
            # проверяемый факт. Не блокируем его; Fallback уже выбран
            # генератором, но ответ может быть содержательнее.
            return [_ClaimJudgment(CLAIM_SOFT) for _ in claims], []

        cause_terms: set[str] = set()
        for fact in causes:
            for lemma in (fact.subject.lemma, fact.object.lemma):
                canonical = self._canonical_lemma(lemma)
                cause_terms.add(canonical)
                cause_terms.update(canonical.split("_"))

        normalized = _normalize_text(text)
        negated_cause = bool(_NEGATED_CAUSE_RE.search(normalized))
        judgments: list[_ClaimJudgment] = []
        for claim in claims:
            if claim.polarity is not Polarity.NEGATED:
                judgments.append(_ClaimJudgment(CLAIM_SOFT))
                continue
            subject = self._canonical_lemma(claim.subject.lemma)
            obj = self._canonical_lemma(claim.object.lemma)
            matches = self._matching_allowed(
                claim, allowed_by_key, synonyms, parents
            )
            causes_match = (
                claim.relation is RelationType.CAUSES and bool(matches)
            )
            if causes_match or obj in cause_terms or subject in cause_terms:
                key = self._fact_key(claim)
                judgments.append(
                    _ClaimJudgment(
                        CLAIM_CONTRADICTED,
                        REASON_NEGATION,
                        f"{REASON_NEGATION}:{' '.join(key)}",
                        "Отрицание «"
                        f"{self._describe(claim)}"
                        "» противоречит известной причине.",
                    )
                )
                continue
            judgments.append(_ClaimJudgment(CLAIM_SOFT))

        # «Не для того, чтобы прятаться» парсер иногда теряет CAUSES
        # целиком. Проверяем отрицательную конструкцию по тексту, но
        # только когда рядом действительно звучит известная причина.
        extra: list[_HardViolation] = []
        if (
            not any(item.violation for item in judgments)
            and negated_cause
            and any(term and term in normalized for term in cause_terms)
        ):
            index = 0
            for position, sentence in enumerate(sentences):
                sentence_norm = _normalize_text(sentence)
                if _NEGATED_CAUSE_RE.search(sentence_norm):
                    index = position
                    break
            extra.append(
                _HardViolation(
                    sentence_index=index,
                    reason=REASON_NEGATION,
                    violation=f"{REASON_NEGATION}:causes",
                    message="Отрицание известной причины.",
                )
            )
        return judgments, extra

    @staticmethod
    def _claim_sentence_index(
        claim: Statement, sentences: list[str]
    ) -> int:
        """Индекс предложения исходного текста для claim'а (M47.4)."""
        if len(sentences) <= 1:
            return 0
        source = (claim.source_text or "").strip()
        if source:
            normalized = _normalize_text(source)
            if normalized:
                for index, sentence in enumerate(sentences):
                    if normalized in _normalize_text(sentence):
                        return index
                source_tokens = _token_set(source)
                best_index = 0
                best_score = 0
                for index, sentence in enumerate(sentences):
                    score = len(source_tokens & _token_set(sentence))
                    if score > best_score:
                        best_index, best_score = index, score
                if best_score:
                    return best_index
        # Синтетические claim'ы (демонстратив, stale-пересказ) или
        # предложение после препроцессора: ищем объект/субъект в тексте.
        probes = (
            _normalize_text(claim.object.form or ""),
            _normalize_text(claim.object.lemma or ""),
            _normalize_text(claim.subject.form or ""),
            _normalize_text(claim.subject.lemma or ""),
        )
        for index, sentence in enumerate(sentences):
            norm = _normalize_text(sentence)
            tokens = _token_set(sentence)
            for probe in probes:
                if probe and (probe in tokens or probe in norm):
                    return index
        return 0

    def _sentence_for_part(self, part: str, sentences: list[str]) -> int:
        if len(sentences) <= 1:
            return 0
        part_norm = _normalize_text(part)
        if not part_norm:
            return 0
        morph = getattr(self.parser, "morph", None)
        for index, sentence in enumerate(sentences):
            for token in _WORD_TOKEN_RE.findall(_normalize_text(sentence)):
                if token == part_norm:
                    return index
                if morph is not None:
                    lemma = normalize_word(morph.normal_form(token))
                    if lemma == part_norm:
                        return index
                elif len(part_norm) >= 4 and token.startswith(part_norm[:4]):
                    return index
        return 0

    @staticmethod
    def _record_judgment(
        claim: Statement,
        judgment: _ClaimJudgment,
        sentences: list[str],
        verdicts: list[ClaimVerdict],
        hard: list[_HardViolation],
    ) -> None:
        index = Verifier._claim_sentence_index(claim, sentences)
        verdicts.append(
            ClaimVerdict(
                claim=claim,
                verdict=judgment.verdict,
                sentence_index=index,
                reason=judgment.reason if judgment.violation else None,
            )
        )
        if judgment.violation is not None:
            hard.append(
                _HardViolation(
                    sentence_index=index,
                    reason=judgment.reason or REASON_HALLUCINATION,
                    violation=judgment.violation,
                    message=judgment.message or "",
                )
            )

    @staticmethod
    def _finalize_verification(
        candidate_text: str,
        sentences: list[str],
        verdicts: list[ClaimVerdict],
        hard: list[_HardViolation],
    ) -> VerificationResult:
        """Собирает итог M47.4: вырезает предложения с hard-claim'ами."""
        if not hard:
            return VerificationResult(
                allowed=True,
                claims=tuple(verdicts),
                text=candidate_text.strip(),
            )

        dropped_indices = {item.sentence_index for item in hard}
        dropped = tuple(
            sentences[index]
            for index in sorted(dropped_indices)
            if 0 <= index < len(sentences)
        )
        remaining = [
            sentence
            for index, sentence in enumerate(sentences)
            if index not in dropped_indices
        ]
        remaining_text = " ".join(remaining).strip()
        violations = [item.violation for item in hard]
        messages = [item.message for item in hard]
        if remaining_text:
            shown = messages[:_MAX_VIOLATIONS_IN_MESSAGE]
            if len(messages) > _MAX_VIOLATIONS_IN_MESSAGE:
                shown.append(
                    f"и ещё {len(messages) - _MAX_VIOLATIONS_IN_MESSAGE}."
                )
            return VerificationResult(
                allowed=True,
                reason=REASON_PARTIAL_DROP,
                message=" ".join(shown),
                violations=tuple(violations),
                claims=tuple(verdicts),
                text=remaining_text,
                dropped_sentences=dropped,
                partial=True,
            )

        # ADR-047 §6 п.5: причина отказа — первое hard-нарушение.
        reason = hard[0].reason or REASON_HALLUCINATION
        shown = messages[:_MAX_VIOLATIONS_IN_MESSAGE]
        if len(messages) > _MAX_VIOLATIONS_IN_MESSAGE:
            shown.append(
                f"и ещё {len(messages) - _MAX_VIOLATIONS_IN_MESSAGE}."
            )
        return VerificationResult(
            allowed=False,
            reason=reason,
            message=" ".join(shown),
            violations=tuple(violations),
            claims=tuple(verdicts),
            text="",
            dropped_sentences=dropped,
            partial=False,
        )

    def _judge_claim(
        self,
        claim: Statement,
        *,
        allowed: list[Statement],
        stale_by_key: dict[tuple[str, str, str], list[Statement]],
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
        parents: dict[str, set[str]],
        self_intent: bool,
        direct_self_classes: set[str],
        self_classes: set[str],
    ) -> _ClaimJudgment:
        """Классифицирует claim в strict/self-режиме (M47.4)."""
        subject = _normalize_text(claim.subject.lemma)
        if self_intent:
            # В рассказе о себе проверяем только подмену своей сущности.
            # Свойства, умения и биография — самоописание (M43).
            if (
                claim.relation is not RelationType.IS_A
                or subject != _SELF_LEMMA
            ):
                return _ClaimJudgment(CLAIM_SOFT)
            obj_lemma = self._canonical_lemma(claim.object.lemma)
            if (
                direct_self_classes
                and obj_lemma not in direct_self_classes
            ):
                # Косвенное упоминание («знаю о нарколепсии») — не
                # отождествление себя с классом (M44).
                return _ClaimJudgment(CLAIM_SOFT)
            if self._self_is_a_allowed(
                claim, allowed_by_key, synonyms, self_classes
            ):
                return _ClaimJudgment(CLAIM_SUPPORTED)
            key = self._fact_key(claim)
            return _ClaimJudgment(
                CLAIM_UNSUPPORTED,
                REASON_HALLUCINATION,
                f"{REASON_HALLUCINATION}:{' '.join(key)}",
                "Подмена себя: «"
                f"{self._describe(claim)}"
                "» не соответствует графу.",
            )

        stale_judgment = self._stale_judgment(
            claim, stale_by_key, synonyms, parents
        )
        if stale_judgment is not None:
            return stale_judgment

        if self._is_empathy_claim(claim, allowed):
            return _ClaimJudgment(CLAIM_SOFT)
        # M45: «понял / прочитал / слушаю» — речевой акт, а не факт.
        if self._is_meta_speech_claim(claim):
            return _ClaimJudgment(CLAIM_SOFT)
        # M47.2: служебная лексика и модальные has_property — не факт.
        if self._is_service_or_modal_claim(claim):
            return _ClaimJudgment(CLAIM_SOFT)

        matches = self._matching_allowed(
            claim, allowed_by_key, synonyms, parents
        )
        if not matches and claim.subject.node_type is NodeType.SELF:
            # В ответе Гриши «ты» — это пользователь, а парсер по
            # умолчанию читает второе лицо как самого Гришу (M45).
            swapped = replace(
                claim,
                subject=replace(
                    claim.subject,
                    lemma=USER_LEMMA,
                    node_type=NodeType.USER,
                ),
            )
            matches = self._matching_allowed(
                swapped, allowed_by_key, synonyms, parents
            )
        if not matches:
            # M41: отрицание того, чего в графе нет, — не выдумка.
            if claim.polarity is Polarity.NEGATED:
                return _ClaimJudgment(CLAIM_SOFT)
            key = self._fact_key(claim)
            return _ClaimJudgment(
                CLAIM_UNSUPPORTED,
                REASON_HALLUCINATION,
                f"{REASON_HALLUCINATION}:{' '.join(key)}",
                f"Неразрешённый факт «{self._describe(claim)}».",
            )
        if any(match.polarity is claim.polarity for match in matches):
            return _ClaimJudgment(CLAIM_SUPPORTED)
        key = self._fact_key(claim)
        if claim.polarity is Polarity.NEGATED:
            return _ClaimJudgment(
                CLAIM_CONTRADICTED,
                REASON_NEGATION,
                f"{REASON_NEGATION}:{' '.join(key)}",
                "Отрицание «"
                f"{self._describe(claim)}"
                "» противоречит известному факту.",
            )
        return _ClaimJudgment(
            CLAIM_CONTRADICTED,
            REASON_HALLUCINATION,
            f"{REASON_HALLUCINATION}:{' '.join(key)}",
            "Утверждение «"
            f"{self._describe(claim)}"
            "» противоречит известному отрицанию.",
        )

    def verify_facts(
        self,
        candidate_text: str,
        allowed_facts: Iterable[Statement],
        *,
        intent: str | None = None,
        focus: str | None = None,
        mode: str | None = None,
        stale_facts: Iterable[Statement] = (),
    ) -> VerificationResult:
        """Сверяет тройки из ответа realizer'а с разрешёнными фактами графа.

        Служебные обороты и перечисления «как X, так и Y» вырезаются до
        разбора. В self-интентах свойства и умения Гриши — самоописание,
        а не факт о мире: проверяется только подмена ``is_a`` (M43).
        Числа сверяются как часть факта: «сердце — три» не равно
        «сердце — четыре».

        M44: ``small_talk`` не проверяет факты вовсе, ``definition`` и
        ``tell_story`` разрешают развёрнутые описания, ``answer_why``
        опирается на базовую связь ``CAUSES``.

        M47.4 (ADR-047 §6): каждому claim'у — вердикт; предложения с
        ``contradicted``/``stale`` (и ``unsupported`` в строгом режиме)
        вырезаются; если текст остался — ``partial=True`` и
        ``reason="partial_drop"``.
        """
        sentences = _split_sentences(candidate_text)
        verdicts: list[ClaimVerdict] = []
        hard: list[_HardViolation] = []

        # M47.6 (ADR-047): эмпатия и служебные слова снимаются раздельно.
        # Финальный текст пользователя это не трогает (M46.2).
        text = strip_empathy_clauses(candidate_text)
        text = strip_discourse_markers(text)
        text = strip_conj_flip(text)
        self_intent = self._is_self_intent(intent)
        direct_self_classes = (
            {
                self._canonical_lemma(normalize_word(match.group(1)))
                for match in _SELF_COPULA_RE.finditer(text)
            }
            if self_intent
            else set()
        )
        direct_self_classes.add("человек")
        soft_mode = self._resolve_mode(intent, mode)
        if soft_mode in {MODE_SMALL_TALK, MODE_DIALOGUE_META}:
            # Болтовня и метаразговор о диалоге не утверждают факт о
            # мире (M44/M45).
            return VerificationResult(
                allowed=True, text=(candidate_text or "").strip()
            )
        if self_intent:
            text = rewrite_self_pronouns(text)
        text = strip_repeats(text)
        if _HYPOTHETICAL_RE.search(text):
            # Гипотетический ответ не утверждает факт о мире (M43).
            return VerificationResult(
                allowed=True, text=(candidate_text or "").strip()
            )
        parsed = self.parser.parse(text, source="llm")
        aliases = self._user_name_aliases()
        claims = [
            self._apply_coreference(
                self._canonical_statement(statement), aliases
            )
            for statement in parsed.statements
            if not statement.is_question
        ]
        focus_lemma = self._canonical_lemma(focus) if focus else None
        if focus_lemma and not self_intent:
            if not any(
                self._canonical_lemma(claim.subject.lemma) == focus_lemma
                for claim in claims
            ):
                claims.extend(
                    self._canonical_statement(statement)
                    for statement in self._demonstrative_claims(text, focus)
                )

        # M48 P0.5: мета-речь и служебная лексика — не факты о мире.
        claims = [
            claim
            for claim in claims
            if not self._is_meta_or_service_claim(claim)
        ]
        # M47.1 (ADR-047): белый список — только активные статусы
        # (asserted/confirmed); retracted/negated в него не попадают.
        allowed_source = list(allowed_facts)
        if self_intent and self.self_provider is not None:
            # 0.2/ТС-07: self-факты подмешиваются только в self-ветке.
            try:
                allowed_source.extend(
                    self.self_provider.facts_for(
                        getattr(self.graph, "owner_id", None)
                    )
                )
            except Exception:  # noqa: BLE001
                pass
        allowed = [
            self._apply_coreference(
                self._canonical_statement(fact), aliases
            )
            for fact in allowed_source
            if str(fact.metadata.get("status") or STATUS_ASSERTED)
            in ACTIVE_STATUSES
        ]
        stale_by_key: dict[tuple[str, str, str], list[Statement]] = defaultdict(list)
        for fact in stale_facts:
            if str(fact.metadata.get("status") or "") != STATUS_RETRACTED:
                continue
            canonical = self._apply_coreference(
                self._canonical_statement(fact), aliases
            )
            stale_by_key[self._fact_key(canonical)].append(canonical)
        allowed_by_key: dict[
            tuple[str, str, str], list[Statement]
        ] = defaultdict(list)
        for fact in allowed:
            allowed_by_key[self._fact_key(fact)].append(fact)
        if stale_by_key:
            claims.extend(
                self._stale_restatement_claims(text, stale_by_key)
            )
        synonyms = self._synonym_index()
        parents = self._parent_index(allowed)
        allowed_counts = self._allowed_counts(allowed)
        self_classes = self._self_classes() if self_intent else set()

        if not self_intent:
            claims = self._retarget_relative_clauses(
                claims, allowed_by_key, synonyms, parents
            )

        if not self_intent and soft_mode in {
            MODE_DEFINITION,
            MODE_TELL_STORY,
        }:
            judgments = self._soft_claim_judgments(
                claims,
                allowed,
                allowed_by_key,
                stale_by_key,
                synonyms,
                parents,
                soft_mode,
                focus_lemma,
                expanded=_is_expanded_description(text),
            )
            for claim, judgment in zip(claims, judgments):
                self._record_judgment(
                    claim, judgment, sentences, verdicts, hard
                )
            return self._finalize_verification(
                candidate_text, sentences, verdicts, hard
            )

        if not self_intent and soft_mode == MODE_ANSWER_WHY:
            judgments, extra = self._answer_why_evaluation(
                text,
                claims,
                allowed,
                allowed_by_key,
                synonyms,
                parents,
                sentences,
            )
            for claim, judgment in zip(claims, judgments):
                self._record_judgment(
                    claim, judgment, sentences, verdicts, hard
                )
            hard.extend(extra)
            return self._finalize_verification(
                candidate_text, sentences, verdicts, hard
            )

        for claim in claims:
            judgment = self._judge_claim(
                claim,
                allowed=allowed,
                stale_by_key=stale_by_key,
                allowed_by_key=allowed_by_key,
                synonyms=synonyms,
                parents=parents,
                self_intent=self_intent,
                direct_self_classes=direct_self_classes,
                self_classes=self_classes,
            )
            self._record_judgment(
                claim, judgment, sentences, verdicts, hard
            )

        for part, count, start in self._numeric_claims_with_spans(text):
            part = self._canonical_lemma(part)
            known = allowed_counts.get(part)
            if not known or count in known:
                continue
            key = (part, "count", count)
            snippet = self._snippet_at_offset(text, start)
            index = self._snippet_sentence_index(snippet, sentences)
            if index == 0 and len(sentences) > 1:
                # Fallback: позиция в преобразованном тексте совпадает с
                # исходным предложением; ищем по лемме детали.
                index = self._sentence_for_part(part, sentences)
            verdicts.append(
                ClaimVerdict(
                    claim=Statement(
                        subject=Mention(
                            lemma=part, form=part, pos="NOUN"
                        ),
                        relation=RelationType.HAS_PROPERTY,
                        object=Mention(
                            lemma=count, form=count, pos="NUM"
                        ),
                        label="количество",
                        metadata={"count": count},
                    ),
                    verdict=CLAIM_UNSUPPORTED,
                    sentence_index=index,
                    reason=REASON_HALLUCINATION,
                )
            )
            hard.append(
                _HardViolation(
                    sentence_index=index,
                    reason=REASON_HALLUCINATION,
                    violation=f"{REASON_HALLUCINATION}:{' '.join(key)}",
                    message=(
                        f"Неразрешённое число: «{part} — {count}»."
                    ),
                )
            )

        return self._finalize_verification(
            candidate_text, sentences, verdicts, hard
        )

    # --- общий вход -----------------------------------------------------

    def _language_result(self, candidate_text: str) -> VerificationResult | None:
        """Сверяет язык ответа с языком текущей сессии (M41).

        Раньше здесь был хардкод «иероглифы запрещены». Теперь русский —
        лишь значение по умолчанию: если пользователь говорит на ``zh``,
        ответ на китайском разрешён.
        """
        text = candidate_text.strip()
        if not text:
            return None

        detected = detect_language(text)
        if detected == "unknown" or detected == self.language:
            return None

        return VerificationResult(
            allowed=False,
            reason=REASON_LANGUAGE,
            message=(
                f"Ответ на другом языке ({detected}), "
                f"ожидался {self.language}."
            ),
            violations=(
                f"{REASON_LANGUAGE}:{detected}->{self.language}",
            ),
        )

    def verify(
        self,
        candidate_text: str,
        allowed_facts: Iterable[Statement] | None = None,
        *,
        intent: str | None = None,
        focus: str | None = None,
        mode: str | None = None,
        stale_facts: Iterable[Statement] = (),
    ) -> VerificationResult:
        """Полная проверка: Safety → язык → факты."""
        safety = self._safety_result(candidate_text)
        if safety is not None:
            return safety
        language = self._language_result(candidate_text)
        if language is not None:
            return language
        return self.verify_facts(
            candidate_text,
            allowed_facts or (),
            intent=intent,
            focus=focus,
            mode=mode,
            stale_facts=stale_facts,
        )

    def generate_and_verify(
        self,
        candidate_text: str,
        allowed_facts: Iterable[Statement] | None = None,
        *,
        intent: str | None = None,
        focus: str | None = None,
        mode: str | None = None,
        stale_facts: Iterable[Statement] = (),
    ) -> VerificationResult:
        """Проверяет «ответ realizer'а» по тому же контракту."""
        return self.verify(
            candidate_text,
            allowed_facts,
            intent=intent,
            focus=focus,
            mode=mode,
            stale_facts=stale_facts,
        )
