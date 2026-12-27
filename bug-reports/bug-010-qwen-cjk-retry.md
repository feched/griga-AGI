# BUG-010 — Qwen для `answer_why` вставляет китайский, retry повышает латентность

- **Приоритет:** P1 (качество + скорость)
- **Статус:** исправлен (выбран вариант **(b)**: усиленный промпт + точечный pre-emptive CJK-retry)
- **Агент:** Агент BUG-010 — защита от китайского у Qwen: промпт + CJK-retry
- **Файлы изменения:** `griga/speech/language.py`, `griga/speech/stylist.py`
- **Тесты:** `tests/test_bug_010_qwen_cjk.py`
- **Лог:** `logs/session_2026-12-25_00-10-38.txt`, ход 2

## 1. Воспроизведение и ожидание

Ход 2, реплика:

```text
почему ты снова отключил ллм?
```

Факт до исправления:

```text
INTENT: answer_why
LLM_MODEL: qwen2.5:7b
LLM_RAW_OUTPUT: «Я не отключал ЛЛМ. Это странно, потому что я всегда здесь.
Может,你能帮我翻译一下这段对话吗？当然可以：»
VERIFIER_RESULT: allowed=false, reason=language,
message="Ответ LLM на другом языке (zh), ожидался ru.",
violations=["language:zh->ru"]
LLM_RETRY: второй вызов Qwen
LLM_RETRY_OUTPUT: «Извините, но у меня нет информации о том, что я отключал что-либо…»
VERIFIER_RESULT: allowed=true, attempt=2
```

Ожидалось: русский ответ с первого вызова, без CJK-символов и без лишнего тяжёлого вызова. Пользователь выбрал вариант **(b)**.

## 2. Причина

- В `LLMStylist.build_rich_prompt` (`griga/speech/stylist.py`) был общий запрет «не смешивай языки», но не было явного запрета иероглифов/CJK.
- `LLMStylist` не проверял полученный текст на CJK-символы, поэтому гибрид русского и китайского доходил до Верификатора.
- Верификатор отклонял ответ по `language`, после чего `Dialogue` делал общий retry — это удваивало вызов Qwen и увеличивало латентность.
- Для `zh`-сессии китайский — целевой язык: запрет и retry там вредны.

## 3. Что изменено

### 3.1. `has_cjk` и расширенный `_CJK_RE`

Файл `griga/speech/language.py`, около строк 41–54.

Было:

```python
_CJK_RE = re.compile(
    "[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_LATIN_RE = re.compile(r"[A-Za-z]")
```

Стало:

```python
# Письменности CJK: кана, хангыль, унифицированные идеограммы (включая
# расширение A) и CJK-пунктуация (U+3000–U+303F). Используется и
# детектором языка, и pre-emptive CJK-retry стилиста (BUG-010).
_CJK_RE = re.compile(
    "[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"
)
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def has_cjk(text: str | None) -> bool:
    """True, если в тексте есть иероглифы или символы CJK (BUG-010)."""
    return bool(text and _CJK_RE.search(text))
```

Почему: единый критерий CJK (кана, хангыль, идеограммы + расширение A, CJK-пунктуация) и для `detect_language`, и для стилиста; контракт `detect_language` не изменился.

### 3.2. Импорт и `cjk_retry_note`

Файл `griga/speech/stylist.py`, около строк 14–37.

Было:

```python
from griga.speech.language import DEFAULT_LANGUAGE, language_name
```

Стало:

```python
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    has_cjk,
    language_name,
)
```

Добавлен helper:

```python
def cjk_retry_note(language: str) -> str:
    """Заметка для pre-emptive повтора, если Qwen ушёл в иероглифы (BUG-010)."""
    lang = language_name(language)
    return (
        "Предыдущий ответ содержал китайские иероглифы. "
        f"Напиши ответ заново ТОЛЬКО на {lang} языке, "
        "без китайских иероглифов и любых символов CJK."
    )
```

### 3.3. Усиленный запрет CJK в промпте

Файл `griga/speech/stylist.py`, `LLMStylist.build_rich_prompt`, около строк 140–160.

Было:

```python
        lang = language_name(language)
        retry_text = f"\n{retry_note.strip()}\n" if retry_note else ""

        return (
            f"ВНИМАНИЕ: Отвечай ТОЛЬКО на {lang} языке. "
            f"Не смешивай языки. Если не знаешь слова на {lang} языке, "
            "используй слова из фактов.\n"
            "Ты — Гриша, дружелюбный ИИ-собеседник.\n"
            ...
```

Стало (добавлен `cjk_rule` и вставлен после первой строки):

```python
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
            ...
```

Для `zh` `cjk_rule` пустой — китайский допустим; существующие тесты промпта (`en` не содержит «русском») не затронуты.

### 3.4. Точечный pre-emptive CJK-retry в `LLMStylist.generate`

Файл `griga/speech/stylist.py`, около строк 248–280.

Было (после выбора модели и fallback на основную модель):

```python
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
        self.last_model_name = model
        return text
```

Стало (добавлен блок перед `self.last_model_name = model`):

```python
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
```

## 4. Почему именно так

- **Повтор той же моделью:** `answer_why` по-прежнему идёт в `qwen2.5:7b` (`REASONING_INTENTS`), обычный чат — в Saiga; fallback reasoning→основная модель сохранён, `last_model_name` выставляется как раньше.
- **Не более одного повтора стилиста:** при повторном CJK возвращается второй ответ; далее срабатывает существующий retry `Dialogue` (после отказа Верификатора).
- **Для `zh`-сессии** запрет и повтор отключены — китайский целевой язык.
- **Промпт:** запрет CJK добавлен только для `language != "zh"`, чтобы не ломать zh-режим и существующие проверки промпта.
- **Изоляция:** `griga/dialogue.py`, parser/intents/generator не менялись — `dialogue.py` был занят другими агентами.

## 5. Тесты

`tests/test_bug_010_qwen_cjk.py` (13 тестов, мок `requests.post`, реальная Ollama не используется):

1. `test_has_cjk_detects_ranges` — CJK-диапазоны и пунктуация.
2. `test_prompt_has_strict_cjk_ban_for_russian` — усиленный запрет для ru.
3. `test_prompt_has_strict_cjk_ban_for_english` — усиленный запрет для en.
4. `test_prompt_does_not_ban_cjk_for_chinese_session` — для zh запрета нет.
5. `test_cjk_first_reply_triggers_single_retry` — реальный CJK-сниппет из лога → чистый русский: 2 вызова, во втором messages заметка про иероглифы/русский, модель обеих попыток `qwen2.5:7b`.
6. `test_cjk_retry_preserves_existing_retry_note` — исходный `retry_note` сохраняется в повторе.
7. `test_clean_first_reply_makes_one_call` — чистый ответ с первого раза: 1 вызов.
8. `test_chinese_session_allows_cjk_without_retry` — `zh` + CJK: 1 вызов.
9. `test_english_session_retries_on_cjk` — `en` + CJK: retry.
10. `test_second_cjk_reply_is_returned_no_third_call` — второй ответ тоже с CJK: 2 вызова, возврат как есть.
11. `test_cjk_retry_uses_chat_model_for_regular_chat` — обычный чат идёт в Saiga.
12. `test_answer_why_uses_reasoning_model_and_fallback_still_works` — `answer_why` → qwen, fallback qwen→Saiga.
13. `test_model_choice_constants_and_defaults` — дефолты моделей.

Результаты:

```text
tests/test_bug_010_qwen_cjk.py — 13 passed
смежные (m30_llm_stylist, m41_language, m42_model_choice, m49_language_profile,
BUG-004, m47_preprocessor) — 98 passed
объединённый прогон BUG-008…011 + ключевых регрессий — 117 passed
полный pytest — 1118 passed, 6 skipped
```

## 6. Ограничения

- **Возможный третий вызов:** если pre-emptive повтор стилиста снова вернул CJK, он возвращается в `Dialogue`, Верификатор отклоняет его по `language`, и `Dialogue` делает собственный retry. Итого в худшем случае 3 вызова Ollama. Это осознанное ограничение: стилист делает ровно один повтор, чтобы не дублировать логику `Dialogue`.
- **Реальная латентность Ollama не замерялась** (сервис в тестах не поднимался); проверено число вызовов (1 при чистом ответе, 2 при CJK) на моках. Для замера реальных секунд нужен запущенный Ollama и отдельный benchmark.
- Изменены только `griga/speech/language.py` и `griga/speech/stylist.py`; коммит не делался.
