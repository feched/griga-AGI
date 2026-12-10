"""Верификатор ответов LLM — «щит» перед показом пользователю (M29).

Модуль проверяет два слоя:

- **Safety:** в тексте нет запрещённых тем из ``data/safety_rules.json``;
- **факты:** каждый факт, который утверждает LLM, есть среди разрешённых
  (``allowed_facts``) — иначе это галлюцинация.

Верификатор работает офлайн и не зависит от самой LLM: на вход приходит
готовый текст, на выходе — :class:`VerificationResult` с причиной отказа.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import Polarity, Statement
from griga.perception.parser import PerceptionParser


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

# M30.3: речевые обороты и субъективные оценки. Это не факты о мире,
# поэтому их не требуем от графа: «понимаю», «извини», «тяжело»,
# «нормально», «сочувствую» и т.п.
SOFT_LEMMAS = frozenset(
    {
        "понял",
        "понять",
        "понимаю",
        "понимать",
        "понимание",
        "извини",
        "извините",
        "извинить",
        "извиняюсь",
        "извиняться",
        "сочувствую",
        "сочувствовать",
        "сопереживать",
        "сожалеть",
        "жаль",
        "тяжело",
        "тяжелый",
        "трудный",
        "утомительный",
        "нормально",
        "нормальный",
        "надеюсь",
        "надеяться",
        "рад",
        "радостно",
        "ладно",
        "давай",
        "может",
        "стоит",
        # M36: вежливые ответы и оценки, которых может не быть в графе.
        "возможный",
        "возможно",
        "неудобство",
        "добрый",
        "добро",
        "шутка",
        "пошутить",
        "дружелюбный",
        "ИИ",
        "ии",
        "помочь",
        "быстрее",
        "быстрый",
        "быстро",
        "медленно",
        "медленный",
        # M39: описательные слова из ответов про пингвинов, Солнце и
        # реакторы. Их может не быть в графе, но это не галлюцинация.
        "вид",
        "оперение",
        "полушарие",
        "большой",
        "черно-белый",
        "черно-белое",
        "ядерный",
        "реактор",
        "свет",
    }
)

_EVENT_DATE_SUFFIX = re.compile(r"_\d{4}-\d{2}-\d{2}$")

# Иероглифы и другие письменности, которых в ответе Гриши быть не должно.
_FOREIGN_SCRIPT_RE = re.compile(
    "[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
# Если кириллицы меньше половины букв — модель явно ушла в другой язык.
_MIN_CYRILLIC_SHARE = 0.5


def _lemma_base(lemma: str) -> str:
    """Лемма события без даты: ``устал_2026-12-07`` → ``устал``."""
    return _EVENT_DATE_SUFFIX.sub("", _normalize_text(lemma))


def _normalize_text(text: str) -> str:
    """Регистр, «ё» и лишние пробелы не должны обходить фильтр."""
    return " ".join(text.casefold().replace("ё", "е").split())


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
    ) -> None:
        self.parser = parser or PerceptionParser()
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

    @staticmethod
    def _soft_words(lemma: str) -> set[str]:
        """Все слова леммы: «вид птиц» → «вид», «птиц» (M39)."""
        base = _lemma_base(lemma)
        return {base, *re.findall(r"[a-zа-я0-9-]+", base)}

    @classmethod
    def _is_soft_claim(cls, claim: Statement) -> bool:
        """Речевой оборот или субъективная оценка, а не факт о мире."""
        subject = cls._soft_words(claim.subject.lemma)
        obj = cls._soft_words(claim.object.lemma)
        action = _normalize_text(
            str(claim.object.features.get("action", ""))
        )
        return bool(
            (subject | obj) & SOFT_LEMMAS
            or action in SOFT_LEMMAS
        )

    @staticmethod
    def _is_unknown_property_claim(
        claim: Statement, allowed_facts: list[Statement]
    ) -> bool:
        """Прощаем одно прилагательное, если субъект уже есть в графе (M39).

        «Пингвины — чёрно-белые»: свойства «чёрно-белый» может не быть в
        графе, но пингвин известен. Лучше пропустить такую реплику, чем
        откатиться к роботизированному Fallback.
        """
        if claim.relation is not RelationType.HAS_PROPERTY:
            return False
        if claim.object.node_type is not NodeType.PROPERTY:
            return False
        # Отрицание не прощаем: «Трава не зелёная» — это проверяемый факт.
        if claim.polarity is not Polarity.ASSERTED:
            return False
        subject = _normalize_text(claim.subject.lemma)
        known: set[str] = set()
        for fact in allowed_facts:
            known.add(_normalize_text(fact.subject.lemma))
            known.add(_normalize_text(fact.object.lemma))
        return subject in known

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
        """Сверяет факты из ответа LLM с разрешёнными фактами графа.

        Сравнение идёт по леммам субъекта и объекта и по типу связи.
        Отдельно проверяется полярность: отрицание положительного факта —
        такая же галлюцинация, как и подмена.
        """
        parsed = self.parser.parse(llm_text)
        claims = [
            statement
            for statement in parsed.statements
            if not statement.is_question
        ]
        if not claims:
            return VerificationResult(allowed=True)

        allowed = list(allowed_facts)
        allowed_by_key: dict[tuple[str, str, str], list[Statement]] = {}
        for fact in allowed:
            allowed_by_key.setdefault(self._fact_key(fact), []).append(fact)

        violations: list[str] = []
        messages: list[str] = []
        negation_found = False

        for claim in claims:
            if self._is_soft_claim(claim):
                continue
            if self._is_empathy_claim(claim, allowed):
                continue
            if self._is_unknown_property_claim(claim, allowed):
                continue

            key = self._fact_key(claim)
            matches = allowed_by_key.get(key)
            if not matches:
                violations.append(
                    f"{REASON_HALLUCINATION}:{' '.join(key)}"
                )
                messages.append(
                    f"Неразрешённый факт «{self._describe(claim)}»."
                )
                continue

            same_polarity = any(
                match.polarity is claim.polarity for match in matches
            )
            if same_polarity:
                continue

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
        """Заглушка для M30: принимает «ответ LLM» и проверяет его.

        Когда появится настоящая LLM, её вывод будет передаваться сюда же;
        менять контракт верификатора не придётся.
        """
        return self.verify(llm_text, allowed_facts)
