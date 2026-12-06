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
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from griga.perception.models import Polarity, Statement
from griga.perception.parser import PerceptionParser


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAFETY_RULES_PATH = PROJECT_ROOT / "data" / "safety_rules.json"

# Коды причин: стабильные строки, по ним можно ветвиться в диалоге.
REASON_SAFETY = "safety"
REASON_HALLUCINATION = "hallucination"
REASON_NEGATION = "negation"

# Насколько подробно описывать нарушение в сообщении.
_MAX_VIOLATIONS_IN_MESSAGE = 3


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

        allowed_by_key: dict[tuple[str, str, str], list[Statement]] = {}
        for fact in allowed_facts:
            allowed_by_key.setdefault(self._fact_key(fact), []).append(fact)

        violations: list[str] = []
        messages: list[str] = []
        negation_found = False

        for claim in claims:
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

    def verify(
        self, llm_text: str, allowed_facts: Iterable[Statement] | None = None
    ) -> VerificationResult:
        """Полная проверка: сначала Safety, затем факты."""
        safety = self._safety_result(llm_text)
        if safety is not None:
            return safety
        return self.verify_facts(llm_text, allowed_facts or ())

    def generate_and_verify(
        self, llm_text: str, allowed_facts: Iterable[Statement] | None = None
    ) -> VerificationResult:
        """Заглушка для M30: принимает «ответ LLM» и проверяет его.

        Когда появится настоящая LLM, её вывод будет передаваться сюда же;
        менять контракт верификатора не придётся.
        """
        return self.verify(llm_text, allowed_facts)
