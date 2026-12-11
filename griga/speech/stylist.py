"""LLM-стилист поверх Ollama (M30).

Стилист не является источником знаний: он только переформулирует факты,
которые символическое ядро уже достало из графа. Любой его ответ обязан
пройти через :class:`griga.speech.verifier.Verifier`, иначе диалог
откатывается к шаблонному ответу.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable

import requests

from griga.speech.language import DEFAULT_LANGUAGE, language_name


DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_URL = "http://localhost:11434"
DEFAULT_TIMEOUT = 30.0

logger = logging.getLogger(__name__)


class LLMStylist:
    """Клиент Ollama, который превращает факты в живой ответ."""

    def __init__(
        self,
        model_name: str | None = None,
        url: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.model_name = (
            model_name
            or os.environ.get("GRIGA_OLLAMA_MODEL")
            or DEFAULT_MODEL
        )
        base_url = (
            url or os.environ.get("GRIGA_OLLAMA_URL") or DEFAULT_URL
        )
        self.url = base_url.rstrip("/")
        self.timeout = timeout

    @property
    def endpoint(self) -> str:
        return f"{self.url}/api/chat"

    def build_rich_prompt(
        self,
        user_input: str,
        facts: list[str],
        unknown_words: list[str],
        intent_hint: str,
        *,
        language: str = DEFAULT_LANGUAGE,
        retry_note: str | None = None,
    ) -> str:
        """Собирает полный контекст: ситуация, факты, пробелы, задача.

        В отличие от простого списка фактов, промпт явно разделяет «что
        известно» и «чего я не знаю», а также напоминает про эмоции и
        приветствие. Базовая интенция — только подсказка, не жёсткий
        переключатель стиля.

        M41: язык ответа — параметр сессии. Промпт требует именно его,
        а не «русский» иероглифическим запретом.
        """
        facts_text = (
            "\n".join(f"- {fact}" for fact in facts)
            if facts
            else "Нет известных фактов."
        )
        unknown_text = (
            ", ".join(unknown_words)
            if unknown_words
            else "Все слова знакомы."
        )
        lang = language_name(language)
        retry_text = f"\n{retry_note.strip()}\n" if retry_note else ""

        return (
            f"ВНИМАНИЕ: Отвечай ТОЛЬКО на {lang} языке. "
            f"Не смешивай языки. Если не знаешь слова на {lang} языке, "
            "используй слова из фактов.\n"
            "Ты — Гриша, дружелюбный ИИ-собеседник.\n"
            "СИТУАЦИЯ:\n"
            f'Пользователь написал: "{user_input}"\n\n'
            f"БАЗОВОЕ НАМЕРЕНИЕ: {intent_hint}\n\n"
            "ЧТО ТЫ ЗНАЕШЬ (Факты из твоего графа знаний):\n"
            f"{facts_text}\n\n"
            "ЧЕГО ТЫ НЕ ЗНАЕШЬ:\n"
            f"{unknown_text}\n\n"
            "ТВОЯ ЗАДАЧА:\n"
            "1. Сформулируй живой, естественный ответ.\n"
            "2. Если пользователь поздоровался, поздоровайся в ответ. "
            "Если он выразил эмоцию (усталость, радость), отреагируй на "
            "неё. Учти оба сигнала одновременно.\n"
            "3. НЕ ДОБАВЛЯЙ никаких фактов, которых нет в списке "
            "«ЧТО ТЫ ЗНАЕШЬ». Опирайся только на него.\n"
            "4. Если фактов нет, но есть эмоция — просто прояви эмпатию "
            "без выдумывания фактов.\n"
            "5. Если есть непонятные слова, можешь спросить, что они "
            "значат.\n"
            "6. Не придумывай истории, анекдоты и новые факты. Если просят "
            "рассказ, честно скажи, что у тебя нет истории в памяти.\n"
            f"7. Отвечай только на {lang} языке, без переводов и пояснений "
            "на других языках.\n"
            "8. Имена и названия из фактов пиши без изменений — не "
            "смешивай алфавиты.\n"
            "9. Ответ должен быть коротким (1-3 предложения)."
            f"{retry_text}"
        )

    def build_messages(
        self,
        user_text: str,
        facts: Iterable[str],
        intent: str,
        unknown_words: Iterable[str] | None = None,
        *,
        language: str = DEFAULT_LANGUAGE,
        retry_note: str | None = None,
    ) -> list[dict[str, str]]:
        """Собирает messages для Ollama — их же можно записать в лог."""
        system_prompt = self.build_rich_prompt(
            user_input=user_text,
            facts=[str(fact) for fact in facts],
            unknown_words=[str(word) for word in (unknown_words or ())],
            intent_hint=intent,
            language=language,
            retry_note=retry_note,
        )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ]

    def generate(
        self,
        user_text: str,
        facts: Iterable[str],
        intent: str,
        unknown_words: Iterable[str] | None = None,
        *,
        language: str = DEFAULT_LANGUAGE,
        retry_note: str | None = None,
    ) -> str | None:
        """Возвращает текст ответа или ``None``, если Ollama недоступна."""
        payload = {
            "model": self.model_name,
            "messages": self.build_messages(
                user_text=user_text,
                facts=facts,
                intent=intent,
                unknown_words=unknown_words,
                language=language,
                retry_note=retry_note,
            ),
            "stream": False,
            "options": {
                # Ниже температура — меньше фантазий.
                "temperature": 0.3,
                "top_p": 0.9,
                # M39: Qwen иногда уходит в китайский и печатает свои
                # служебные маркеры ролей. Обрываем генерацию на них.
                "stop": ["用户", "助手"],
            },
        }

        try:
            response = requests.post(
                self.endpoint, json=payload, timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            content = data["message"]["content"]
        except (
            requests.RequestException,
            KeyError,
            TypeError,
            ValueError,
        ) as exc:
            logger.warning("LLM-стилист недоступен: %s", exc)
            return None

        if not isinstance(content, str):
            logger.warning("LLM-стилист вернул не текст: %r", type(content))
            return None
        text = content.strip()
        return text or None
