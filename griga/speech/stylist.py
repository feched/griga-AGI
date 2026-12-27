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

from griga.speech.language import (
    DEFAULT_LANGUAGE,
    has_cjk,
    language_name,
)


DEFAULT_MODEL = "ilyagusev/saiga_llama3:latest"
DEFAULT_REASONING_MODEL = "qwen2.5:7b"
DEFAULT_URL = "http://localhost:11434"
DEFAULT_TIMEOUT = 60.0


def cjk_retry_note(language: str) -> str:
    """Заметка для pre-emptive повтора, если Qwen ушёл в иероглифы (BUG-010)."""
    lang = language_name(language)
    return (
        "Предыдущий ответ содержал китайские иероглифы. "
        f"Напиши ответ заново ТОЛЬКО на {lang} языке, "
        "без китайских иероглифов и любых символов CJK."
    )

# M42: интенты, где важнее скорость рассуждения, чем живой стиль.
# «Почему происходит извержение?» Qwen 2.5 отвечает за ~0.8 s и не хуже
# Saiga по фактам; остальные реплики выигрывает Saiga (эмпатия, факты).
REASONING_INTENTS = frozenset({"answer_why"})

logger = logging.getLogger(__name__)


def normalize_intent(intent: str | None) -> str:
    """Чистое имя интента без подсказок-маркеров из промпта.

    ``Dialogue`` передаёт стилисту строку вида ``"answer_why (вопрос)"``;
    роутеру нужна только первая часть.
    """
    if not intent:
        return ""
    text = str(intent).strip()
    for separator in (" (", "(", " —", ","):
        index = text.find(separator)
        if index > 0:
            text = text[:index]
    return text.strip()


class LLMStylist:
    """Клиент Ollama, который превращает факты в живой ответ.

    M42: стилист умеет держать две модели и выбирать одну по интенту.
    Роутер включается аргументом ``router`` и не ломает старый контракт:
    без ``reasoning_model`` модель всегда одна.
    """

    def __init__(
        self,
        model_name: str | None = None,
        url: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        reasoning_model: str | None = None,
        router: bool = True,
    ) -> None:
        self.model_name = (
            model_name
            or os.environ.get("GRIGA_OLLAMA_MODEL")
            or DEFAULT_MODEL
        )
        self.reasoning_model_name = (
            reasoning_model
            or os.environ.get("GRIGA_OLLAMA_REASONING_MODEL")
            or DEFAULT_REASONING_MODEL
        )
        self.router = router
        base_url = (
            url or os.environ.get("GRIGA_OLLAMA_URL") or DEFAULT_URL
        )
        self.url = base_url.rstrip("/")
        self.timeout = timeout
        # Диагностика: какая модель реально ответила в последний раз.
        self.last_model_name = self.model_name

    def choose_model(self, intent: str | None = None) -> str:
        """Возвращает модель под тип реплики (M42)."""
        if not self.router:
            return self.model_name
        if normalize_intent(intent) in REASONING_INTENTS:
            return self.reasoning_model_name
        return self.model_name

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
        # BUG-010: Qwen 2.5 периодически вставляет китайский текст в
        # русский ответ. Для не-zh сессии запрещаем иероглифы явно; в
        # zh-сессии китайский — целевой язык, запрет не добавляем.
        cjk_rule = (
            ""
            if language == "zh"
            else "ЗАПРЕЩЕНО использовать китайские иероглифы и любые "
            "символы CJK (汉字, かな, 한글, CJK-пунктуация) — даже в "
            "примерах, цитатах и переводах. Весь ответ — только на "
            f"{lang} языке, без единого символа CJK.\n"
        )

        return (
            f"ВНИМАНИЕ: Отвечай ТОЛЬКО на {lang} языке. "
            f"Не смешивай языки. Если не знаешь слова на {lang} языке, "
            "используй слова из фактов.\n"
            f"{cjk_rule}"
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
            "2. Не начинай каждый ответ с приветствия: поздоровайся, "
            "только если пользователь сам поздоровался в этой реплике. "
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
        intent_name: str | None = None,
    ) -> str | None:
        """Возвращает текст ответа или ``None``, если Ollama недоступна.

        M42: модель выбирается по чистому имени интента (``intent_name``),
        а не по строке подсказки с маркерами. Если выбранная
        reasoning-модель недоступна, стилист мягко откатывается на
        основную — диалог не должен падать из-за отсутствия одной модели.
        """
        messages = self.build_messages(
            user_text=user_text,
            facts=facts,
            intent=intent,
            unknown_words=unknown_words,
            language=language,
            retry_note=retry_note,
        )
        model = self.choose_model(intent_name or intent)
        text = self._request(model, messages)
        if text is None and model != self.model_name:
            logger.warning(
                "Модель %s недоступна, откатываюсь на %s",
                model,
                self.model_name,
            )
            model = self.model_name
            text = self._request(model, messages)
        # BUG-010: точечный pre-emptive повтор, если не-zh сессия получила
        # ответ с CJK-символами. Не более одного повтора; для zh-сессии
        # китайский допустим и повтора нет. Если повтор снова с CJK,
        # возвращаем его — дальше отклонит Верификатор в Dialogue.
        if (
            text is not None
            and language != "zh"
            and has_cjk(text)
        ):
            logger.info(
                "LLM-стилист вернул CJK для языка %s, pre-emptive повтор",
                language,
            )
            combined_note = cjk_retry_note(language)
            if retry_note:
                combined_note = f"{retry_note.strip()}\n{combined_note}"
            retry_messages = self.build_messages(
                user_text=user_text,
                facts=facts,
                intent=intent,
                unknown_words=unknown_words,
                language=language,
                retry_note=combined_note,
            )
            retry_text = self._request(model, retry_messages)
            if retry_text is not None:
                text = retry_text
        self.last_model_name = model
        return text

    def _request(
        self, model: str, messages: list[dict[str, str]]
    ) -> str | None:
        """Один HTTP-вызов Ollama с выбранной моделью."""
        payload = {
            "model": model,
            "messages": messages,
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
            logger.warning("LLM-стилист недоступен (%s): %s", model, exc)
            return None

        if not isinstance(content, str):
            logger.warning("LLM-стилист вернул не текст: %r", type(content))
            return None
        text = content.strip()
        return text or None
