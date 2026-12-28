# BUG-004 — «За что ты рад?» → ответ о себе, не о причине

- **Приоритет:** P1
- **Статус:** исправлен
- **Агент:** Агент BUG-004 — разбор «за что ты рад?» и реализация правки
- **Файлы изменений:** `griga/perception/parser.py`, `griga/dialogue.py`
- **Тесты:** `tests/test_bug_004_za_chto_rad.py`

## 1. Воспроизведение и ожидание

Ход 2, реплика:

```text
за что ты рад?
```

До исправления:

```text
PARSER_MARKERS: speech_act=question, is_question=true,
                 question_word="что", emotion="радость"
INTENT: ответить_о_себе (ANSWER_SELF)
LLM_RAW_OUTPUT: «Я рад, что могу помогать людям в общении!»
VERIFIER_RESULT: allowed: true
ARBITER: winner=llm, reason=emotion_tiebreak
FINAL_RESPONSE: «Я рад, что могу помогать людям в общении!»
```

Ожидалось: ответ о причине радости в контексте прошлого хода **или** честное «я не говорил, что рад» / «не знаю, почему» (после закрытия BUG-001/002/003 Гриша «рад» в прошлом ходу не говорил). Ключевое: не `ANSWER_SELF` и не выдуманная LLM причина.

## 2. Причина

1. В `griga/perception/parser.py` условие `why_question` проверяло только слова `почему/отчего/зачем` и обороты `из-за чего / из за чего`. Оборот «за что» не распознавался, поэтому `why_question=False`, `question_word="что"`.
2. В `griga/speech/intents.py` вопрос с темой `SELF` и без topical-концептов уходил в ветку `ANSWER_SELF` (около строк 2224–2236), так как why-ветка не срабатывала.
3. Одной правки парсера недостаточно: даже при интенте `ANSWER_WHY` LLM-ответ «Я рад, что могу помогать людям в общении!» проходил мягкий Верификатор (`_soft_mode` → `answer_why`) и выигрывал `emotion_tiebreak` при покрытии 0–0, потому что содержал метку эмоции «радость», которой не было в символическом «Я не знаю, почему это произошло.».

## 3. Что изменено

### 3.1. «за что» распознаётся как why-вопрос

Файл `griga/perception/parser.py`, `_build_markers` (около строк 1553–1559).

Было:

```python
        why_question = is_question and (
            any(word in {"почему", "отчего", "зачем"} for word in words)
            or "из-за чего" in lowered
            or "из за чего" in lowered
        )
```

Стало:

```python
        why_question = is_question and (
            any(word in {"почему", "отчего", "зачем"} for word in words)
            or "из-за чего" in lowered
            or "из за чего" in lowered
            # BUG-004: «за что ты рад?» — вопрос о причине состояния,
            # а не «что ты…?» (иначе уходит в ANSWER_SELF).
            or re.search(r"\bза\s+что\b", lowered) is not None
        )
```

`why_kind` остаётся `"why"` (существующая ветка `else`). После этого срабатывает существующая why-ветка `intents.py:2143–2184`: интент становится `ANSWER_WHY`, `cause=None`, генератор через `_why_candidates` отдаёт существующий честный фолбэк `answer_why_unknown` — «Я не знаю, почему это произошло.».

### 3.2. Guard в арбитре: `answer_why` без фактов остаётся symbolic

Файл `griga/dialogue.py`, метод `Dialogue._choose_response` (около строк 1511–1519).

Было:

```python
        elif coverage_llm < coverage_symbolic:
            winner, reason = "symbolic", "lower_coverage"
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
```

Стало (новая ветка перед `emotion_tiebreak`):

```python
        elif coverage_llm < coverage_symbolic:
            winner, reason = "symbolic", "lower_coverage"
        elif (
            intent_value == Intent.ANSWER_WHY.value
            and coverage_symbolic == 0
            and coverage_llm == 0
        ):
            # BUG-004: в «почему/за что» без единого факта в графе LLM
            # не должна подменять честное «не знаю» выдуманной
            # причиной/эмоцией («Я рад, что могу помогать людям…»).
            winner, reason = "symbolic", "why_no_facts"
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
```

## 4. Почему именно так

- **Отдельный интент/шаблон не понадобился.** Использованы существующий `Intent.ANSWER_WHY`, существующая why-ветка интентов и существующий шаблон `answer_why_unknown`.
- **`ANSWER_SELF` не сломан.** Ветка `ANSWER_SELF` не менялась: вопросы о себе без «за что» («что ты чувствуешь?» и т.п.) по-прежнему идут туда.
- **Обычные «почему» не сломаны.** «Почему ты рад?» по-прежнему `answer_why` (регрессия в новом тесте).
- **Арбитр не отключает LLM для всех «почему».** Guard срабатывает только при `ANSWER_WHY` и покрытии `0–0` — когда в графе нет ни одного факта. При известной причине LLM по-прежнему может выигрывать по покрытию; маршрутизация M42 на reasoning-модель не меняется.
- **Тест «Трава — это растение, ура!»** (обычный `emotion_tiebreak` на 1–1) не затронут: intent не `ANSWER_WHY`.

## 5. Тесты

`tests/test_bug_004_za_chto_rad.py` (6 тестов):

1. `test_parse_marks_why_question` — парсер: `why_question=True`, `why_kind` задан.
2. `test_choose_intent_is_not_answer_self` — интент не `ANSWER_SELF`, допустимы `ANSWER_WHY` / `ADMIT_IGNORANCE` / `CLARIFY`.
3. `test_dialogue_does_not_answer_self` — `Dialogue.turn` даёт честный ответ, не `ANSWER_SELF`.
4. `test_llm_invented_reason_is_not_final` — при LLM-заглушке «Я рад, что могу помогать людям в общении!» итоговый ответ не эта фраза, без «я рад» / «помогать людям», есть честный маркер.
5. `test_two_turn_dialogue_second_turn_is_honest` — ход 2 после «Привет» с той же LLM-подменой остаётся честным.
6. `test_plain_why_question_still_answer_why` — регрессия: «Почему ты рад?» остаётся `answer_why`.

Прогон с смежными (`test_bug_006`, `test_bug_002`, `test_bug_003`, `test_m47_5_arbiter`, `test_m45_routing`, `test_m46_routing`, `test_m13_events`, `test_m48_v062_fixes`, `test_m20_causality`): **91 passed**.

Фактическое поведение на сценарии бага с LLM-подменой:

```text
INTENT: answer_why
ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0, reason=why_no_facts
FINAL: Я не знаю, почему это произошло.
```

## 6. Примечания

- Ответ «Я не знаю, почему это произошло.» — существующий честный фолбэк `answer_why_unknown`; он удовлетворяет критерию «честное «не знаю, почему»» из теста. Если нужен дословный шаблон «Я не говорил, что рад.» — это можно сделать отдельной задачей/шаблоном, в рамках BUG-004 он не добавлялся.
- «Чему ты рад?» тоже сейчас уходит в `ANSWER_SELF`; в рамках BUG-004 не исправлялось, так как «чему» не всегда означает «почему» («чему ты научился?»).
- Изменены только `griga/perception/parser.py` и `griga/dialogue.py`; коммит не делался.
