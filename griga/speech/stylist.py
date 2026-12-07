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

    def build_messages(
        self,
        user_text: str,
        facts: Iterable[str],
        intent: str,
    ) -> list[dict[str, str]]:
        """Собирает messages для Ollama — их же можно записать в лог."""
        fact_lines = [
            f"- {str(fact).strip()}"
            for fact in facts
            if str(fact).strip()
        ]
        facts_str = (
            "\n".join(fact_lines)
            if fact_lines
            else "Нет дополнительных фактов."
        )

        system_prompt = (
            "Ты — Гриша, дружелюбный ИИ-собеседник. "
            f"Твоя цель: {intent}.\n"
            "Вот факты, которые ты точно знаешь из своей базы данных:\n"
            f"{facts_str}\n"
            "ИНСТРУКЦИЯ:\n"
            "1. Сформулируй живой, естественный ответ пользователю.\n"
            "2. НЕ ДОБАВЛЯЙ никаких фактов, которых нет в списке выше.\n"
            "3. Если фактов нет, честно скажи, что не знаешь.\n"
            "4. Ответ должен быть коротким (1-3 предложения)."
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
    ) -> str | None:
        """Возвращает текст ответа или ``None``, если Ollama недоступна."""
        payload = {
            "model": self.model_name,
            "messages": self.build_messages(
                user_text=user_text,
                facts=facts,
                intent=intent,
            ),
            "stream": False,
            "options": {
                # Ниже температура — меньше фантазий.
                "temperature": 0.3,
                "top_p": 0.9,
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
