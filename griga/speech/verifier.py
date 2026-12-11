"""Верификатор ответов LLM — «щит» перед показом пользователю (M29/M40).

Модуль проверяет три слоя:

- **Safety:** в тексте нет запрещённых тем из ``data/safety_rules.json``;
- **язык:** ответ написан по-русски, без иероглифов;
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
from dataclasses import dataclass, field
from pathlib import Path

from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Polarity, Statement
from griga.perception.morphology import normalize_word
from griga.perception.parser import PerceptionParser
from griga.speech.preprocessor import strip_fillers


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAFETY_RULES_PATH = PROJECT_ROOT / "data" / "safety_rules.json"

# Коды причин: стабильные строки, по ним можно ветвиться в диалоге.
REASON_SAFETY = "safety"
REASON_HALLUCINATION = "hallucination"
REASON_NEGATION = "negation"
# M30.3: модель ушла в другой язык/иероглифы — это не ответ Гриши.
REASON_LANGUAGE = "language"

# Насколько подробно описывать нарушение в сообщении.
_MAX_VIOLATIONS_IN_MESSAGE = 3

_EVENT_DATE_SUFFIX = re.compile(r"_\d{4}-\d{2}-\d{2}$")

# Иероглифы и другие письменности, которых в ответе Гриши быть не должно.
_FOREIGN_SCRIPT_RE = re.compile(
    "[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
# Если кириллицы меньше половины букв — модель явно ушла в другой язык.
_MIN_CYRILLIC_SHARE = 0.5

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
    ) -> None:
        self.parser = parser or PerceptionParser()
        self.graph = graph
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

    def _matching_allowed(
        self,
        claim: Statement,
        allowed_by_key: dict[tuple[str, str, str], list[Statement]],
        synonyms: dict[str, set[str]],
    ) -> list[Statement]:
        """Все разрешённые факты той же тройки, с учётом синонимов."""
        subjects = {_normalize_text(claim.subject.lemma)}
        objects = {_normalize_text(claim.object.lemma)}
        subjects |= synonyms.get(_normalize_text(claim.subject.lemma), set())
        objects |= synonyms.get(_normalize_text(claim.object.lemma), set())
        relation = claim.relation.value
        matches: list[Statement] = []
        for subject in subjects:
            for obj in objects:
                matches.extend(
                    allowed_by_key.get((subject, relation, obj), [])
                )
        return matches

    def _matches_allowed(
        self,
        claim: Statement,
        allowed_keys: set[tuple[str, str, str]],
        synonyms: dict[str, set[str]],
    ) -> bool:
        """Тройка совпала напрямую или после замены на синоним из графа."""
        subjects = {_normalize_text(claim.subject.lemma)}
        objects = {_normalize_text(claim.object.lemma)}
        subjects |= synonyms.get(_normalize_text(claim.subject.lemma), set())
        objects |= synonyms.get(_normalize_text(claim.object.lemma), set())
        relation = claim.relation.value
        return any(
            (subject, relation, obj) in allowed_keys
            for subject in subjects
            for obj in objects
        )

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

    def verify_facts(
        self, llm_text: str, allowed_facts: Iterable[Statement]
    ) -> VerificationResult:
        """Сверяет тройки из ответа LLM с разрешёнными фактами графа.

        Служебные обороты сначала вырезаются. Затем каждая тройка
        (субъект, отношение, объект) ищется в разрешённых фактах — либо
        напрямую, либо через синонимы из графа. Числа сверяются как часть
        факта: «сердце — три» не равно «сердце — четыре».
        """
        text = strip_fillers(llm_text)
        parsed = self.parser.parse(text)
        claims = [
            statement
            for statement in parsed.statements
            if not statement.is_question
        ]

        allowed = list(allowed_facts)
        allowed_by_key: dict[
            tuple[str, str, str], list[Statement]
        ] = defaultdict(list)
        for fact in allowed:
            allowed_by_key[self._fact_key(fact)].append(fact)
        synonyms = self._synonym_index()
        allowed_counts = self._allowed_counts(allowed)

        violations: list[str] = []
        messages: list[str] = []
        negation_found = False

        for claim in claims:
            if self._is_empathy_claim(claim, allowed):
                continue
            matches = self._matching_allowed(
                claim, allowed_by_key, synonyms
            )
            if not matches:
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
        """Ловит ответы не на русском: иероглифы, переводы, чужой язык.

        Модель иногда «съезжает» и дописывает перевод или анекдот на
        китайском. Такой текст нельзя показывать пользователю, даже если
        фактов в нём нет.
        """
        text = llm_text.strip()
        if not text:
            return None

        foreign = _FOREIGN_SCRIPT_RE.search(text)
        if foreign is not None:
            return VerificationResult(
                allowed=False,
                reason=REASON_LANGUAGE,
                message="Ответ LLM содержит иероглифы вместо русского текста.",
                violations=(f"{REASON_LANGUAGE}:{foreign.group(0)}",),
            )

        letters = [char for char in text if char.isalpha()]
        if not letters:
            return None
        cyrillic = sum(1 for char in letters if _CYRILLIC_RE.match(char))
        if cyrillic / len(letters) < _MIN_CYRILLIC_SHARE:
            return VerificationResult(
                allowed=False,
                reason=REASON_LANGUAGE,
                message="Ответ LLM не на русском языке.",
                violations=(f"{REASON_LANGUAGE}:share={cyrillic / len(letters):.2f}",),
            )
        return None

    def verify(
        self, llm_text: str, allowed_facts: Iterable[Statement] | None = None
    ) -> VerificationResult:
        """Полная проверка: Safety → язык → факты."""
        safety = self._safety_result(llm_text)
        if safety is not None:
            return safety
        language = self._language_result(llm_text)
        if language is not None:
            return language
        return self.verify_facts(llm_text, allowed_facts or ())

    def generate_and_verify(
        self, llm_text: str, allowed_facts: Iterable[Statement] | None = None
    ) -> VerificationResult:
        """Проверяет «ответ LLM» по тому же контракту."""
        return self.verify(llm_text, allowed_facts)
