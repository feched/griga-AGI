# BUG-006 — «причем тут я?» не парсится

- **Приоритет:** P1
- **Статус:** исправлен
- **Агент:** Агент BUG-006 — разбор и реализация парсинга «причем тут я» (два этапа)
- **Файлы изменений:** `griga/perception/models.py`, `griga/perception/parser.py`, `griga/speech/intents.py`
- **Тесты:** `tests/test_bug_006_prichyom_parsing.py`

## 1. Воспроизведение и ожидание

Реплика:

```text
а причем тут я?
```

До исправления:

```text
PARSER_ERROR: no_fact, raw_text="причем тут я?"
PARSER_STATEMENTS: []
→ INTENT: ответить_прямо → «Это узел.» (см. BUG-005/BUG-007)
```

Ожидалось: распознать как вопрос «как это связано со мной?» / «почему я здесь?» и уйти в уточнение, а не в ответ по случайному узлу.

## 2. Причина

- В `griga/perception/parser.py` `_parse_error` возвращал `no_fact`, потому что реплика не давала `Statement` и не попадала в существующие исключения (greeting/emotion/command/unknown/narrative_start/explain_failure).
- В `griga/speech/intents.py` не было распознавания вопроса о связи с пользователем, поэтому вопрос уходил в общий путь `ANSWER_DIRECTLY`/память.

## 3. Что изменено

### 3.1. Новый маркер в `Markers`

Файл `griga/perception/models.py`, класс `Markers` (около строк 196–198).

Было:

```python
    # «Почему …?», «Из-за чего …?» — вопрос о причине (M20).
    why_question: bool = False
    # ``why`` или ``iz_za`` — чтобы выбрать уместный шаблон ответа.
    why_kind: str | None = None
```

Стало (добавлено поле):

```python
    # «Почему …?», «Из-за чего …?» — вопрос о причине (M20).
    why_question: bool = False
    # ``why`` или ``iz_za`` — чтобы выбрать уместный шаблон ответа.
    why_kind: str | None = None
    # BUG-006: «А причем тут я?», «Как это связано со мной?» — вопрос о
    # связи темы с пользователем, а не факт о мире.
    connection_question: bool = False
```

Почему: единый публичный признак в контракте Perception → Speech, чтобы и `_parse_error`, и `choose_intent` опирались на один результат распознавания, а не дублировали regex по слоям.

### 3.2. Regex `_CONNECTION_QUESTION_RE`

Файл `griga/perception/parser.py`, после `_SUMMARY_CONTEXT_RE` (около строк 284–296):

```python
# BUG-006: «а причем тут я?», «при чём здесь я?», «как это связано со мной?» —
# вопрос о связи темы с говорящим, а не факт.
_CONNECTION_QUESTION_RE = re.compile(
    r"(?:"
    r"\bпри\s*ч[её]м\b[^?!.]{0,40}\b(?:я|меня|мне|мной|мы|нас|нам)\b"
    r"|\b(?:я|меня|мне|мной|мы|нас|нам)\b[^?!.]{0,40}\bпри\s*ч[её]м\b"
    r"|\bкак\b[^?!.]{0,30}\bсвязан\w*\b[^?!.]{0,20}\bсо\s+мной\b"
    r"|\bкакое\b[^?!.]{0,20}\bотношени\w*\b[^?!.]{0,20}\bко\s+мне\b"
    r")",
    re.IGNORECASE,
)
```

Покрывает: «причем/при чём + я», обратный порядок «я тут причем», смысловые эквиваленты «как это связано со мной», «какое отношение ко мне». `lowered = normalize_word(text)` уже приводит регистр и `ё → е`.

### 3.3. Детект в `_build_markers`

Файл `griga/perception/parser.py`, около строк 1535–1539:

```python
        summarize_context = bool(_SUMMARY_CONTEXT_RE.search(lowered))
        connection_question = bool(is_question) and bool(
            _CONNECTION_QUESTION_RE.search(lowered)
        )
```

И передача поля в `Markers(...)` (около строк 1617–1620):

```python
            why_question=why_question,
            why_kind=why_kind,
            connection_question=connection_question,
        )
```

### 3.4. `intent_only` в `parse()`

Файл `griga/perception/parser.py`, около строк 1110–1115.

Было:

```python
            intent_only = index == 0 and (
                markers.narrative_start or markers.explain_failure
            )
```

Стало:

```python
            intent_only = index == 0 and (
                markers.narrative_start
                or markers.explain_failure
                or markers.connection_question
            )
```

Почему: вопрос о связи — намерение, а не факт. Это не даёт писать в граф мусорные statement/события (например, «как это связано со мной?» раньше порождал `пользователь RELATED_TO как`).

### 3.5. Исключение в `_parse_error`

Файл `griga/perception/parser.py`, около строк 1798–1802.

Было:

```python
        if (
            markers.is_greeting
            or markers.emotion is not None
            or markers.speech_act is SpeechAct.COMMAND
            or markers.speech_act is SpeechAct.UNKNOWN
            or markers.narrative_start
            or markers.explain_failure
        ):
            return None
```

Стало:

```python
        if (
            markers.is_greeting
            or markers.emotion is not None
            or markers.speech_act is SpeechAct.COMMAND
            or markers.speech_act is SpeechAct.UNKNOWN
            or markers.narrative_start
            or markers.explain_failure
            or markers.connection_question
        ):
            return None
```

### 3.6. Ветка в `choose_intent`

Файл `griga/speech/intents.py`, в начале блока `if markers.is_question:` (около строк 1927–1938):

```python
    if markers.is_question:
        # BUG-006: «А причем тут я?», «Как это связано со мной?» — вопрос
        # о связи темы с пользователем, а не запрос факта из графа.
        if markers.connection_question:
            return IntentDecision(
                Intent.CLARIFY,
                confidence=0.8,
                reason="connection question",
            )
```

`topic` намеренно не передаётся: собственной концепт-темы у реплики нет, а подстановка активного узла из памяти приводила к `ANSWER_DIRECTLY`/случайному ответу.

## 4. Тесты

`tests/test_bug_006_prichyom_parsing.py`:

- `test_connection_question_parsed_without_no_fact` (параметризован по 5 фразам: «а причем тут я?», «причем тут я?», «при чём тут я?», «а я тут причем?», «как это связано со мной?»):
  - `result.error is None`;
  - `result.markers.is_question is True`;
  - `result.markers.connection_question is True`;
  - `result.statements == ()`, `result.facts() == ()`.
- `test_choose_intent_clarifies_connection_question`: `choose_intent` возвращает `Intent.CLARIFY`, `decision.reason == "connection question"`.
- `test_symbolic_answer_is_not_random_node`: граф с активным узлом «узел» → «сущность»; ответ не «Это узел.», не содержит «узел», `construction_id.startswith("clarify_")`, `intent is Intent.CLARIFY`, `used_node_ids == ()`.

Результаты:

```text
новый файл + смежные (test_bug_002, test_bug_003, test_m44_intents,
test_m48_parser_fixes, test_m12_phase5, test_m45_routing, test_m46_routing) — 57 passed
с интеграционным test_bug_005 — 59 passed
```

## 5. Примечания

- Regex намеренно не расширялся до «почему я здесь?»: это может быть реальным why-вопросом и затрагивает существующую ветку `why_question`/`ANSWER_WHY`.
- Ранее внесённые правки BUG-002 (`intents.py`) и BUG-003 (`parser.py`) сохранены.
- Коммит не делался.
