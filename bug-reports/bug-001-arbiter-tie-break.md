# BUG-001 — Арбитр на ничьей выбирает symbolic вместо LLM

- **Приоритет:** P0 (блокер диалога)
- **Статус:** исправлен
- **Участник:** ведущий (ULTRA) + Советник (консультация по tie-break)
- **Файлы изменений:** `griga/dialogue.py`
- **Тесты:** `tests/test_m47_5_arbiter.py`

## 1. Воспроизведение и ожидание

Реплика:

```text
давай я расскажу тебе как прошел мой день. супер подробно
```

До исправления:

```text
INTENT: выразить_эмпатию
LLM_RAW_OUTPUT: «О, это здорово! Я с нетерпением жду твоего рассказа о том,
как прошёл твой день. Пожалуйста, продолжай!»
VERIFIER_RESULT: allowed: true, violations: []
ARBITER: winner: symbolic, coverage_symbolic: 0, coverage_llm: 0, reason: tie
FINAL_RESPONSE: «Здорово! Рад за тебя.»
```

Ожидалось: «Давай, расскажи!» или LLM-ответ «жду рассказа, продолжай».

## 2. Причина

В `Dialogue._choose_response` (`griga/dialogue.py`) последняя ветка цепочки была общей:

```python
else:
    winner, reason = "symbolic", "tie"
```

Для `Intent.EMPATHIZE` у обоих ответов `fact_coverage` был равен 0 (`coverage_symbolic == 0`, `coverage_llm == 0`), новых эмоциональных меток в LLM-ответе относительно symbolic не было — управление попадало в `else`, и побеждал символический шаблон «Здорово! Рад за тебя.». LLM-ответ был разрешён Верификатором, но проигрывал шаблону.

## 3. Что изменено

### 3.1. Новое множество интентов `ZERO_COVERAGE_LLM_INTENTS`

Файл `griga/dialogue.py`, рядом с `SYMBOLIC_FIRST` (около строк 153–165).

Было:

```python
# M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM.
SYMBOLIC_FIRST = frozenset(
    {
        "confirm_relation",
        "confirm_creator",
        "answer_identity",
        "answer_belief",
        "answer_personal_subgraph",
        "restore_context",
    }
)
```

Стало (добавлен блок):

```python
# M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM.
SYMBOLIC_FIRST = frozenset(
    {
        "confirm_relation",
        "confirm_creator",
        "answer_identity",
        "answer_belief",
        "answer_personal_subgraph",
        "restore_context",
    }
)

# BUG-001: интенты без проверяемых фактов (социальный и мета-диалог), где
# на ничьей coverage 0–0 символический шаблон случаен, а сверять нечего.
# Список намеренно fail-closed: CLARIFY/ADMIT_IGNORANCE сюда не входят —
# «Я не знаю, что такое X» остаётся страховкой от ответа из своих знаний.
ZERO_COVERAGE_LLM_INTENTS = frozenset(
    {
        Intent.EMPATHIZE.value,
        Intent.SMALL_TALK.value,
        Intent.DIALOGUE_META.value,
    }
)
```

### 3.2. Новая ветка в `_choose_response`

Файл `griga/dialogue.py`, метод `Dialogue._choose_response` (около строк 1510–1531; после последующих правок BUG-004 ветка осталась после `emotion_tiebreak`).

Было:

```python
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
        else:
            winner, reason = "symbolic", "tie"
```

Стало:

```python
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
        elif (
            not verification.partial
            and coverage_symbolic == 0
            and coverage_llm == 0
            and intent_value in ZERO_COVERAGE_LLM_INTENTS
        ):
            # BUG-001: в интенте без фактов на ничьей 0–0 проверять
            # нечего — контекстный ответ LLM лучше шаблона.
            winner, reason = "llm", "zero_coverage_social"
        else:
            winner, reason = "symbolic", "tie"
```

Дополнительно обновлён docstring `_choose_response`: правило 0–0 для `ZERO_COVERAGE_LLM_INTENTS` теперь описано в docstring.

## 4. Почему именно так

- **Только ничья 0–0, а не любая ничья.** Ничьи 1–1 (без новой эмоции → `symbolic/tie`, с новой эмоцией → `llm/emotion_tiebreak`, с одинаковой эмоцией → `symbolic`) не затронуты: условие `coverage == 0` ложно.
- **Whitelist, а не общее правило «0–0 → LLM».** `CLARIFY` и `ADMIT_IGNORANCE` намеренно не включены: на неизвестном определении по-прежнему побеждает символическое «Я не знаю, что такое X», что сохраняет защиту от ответа LLM из собственных знаний (Zero Hallucinations).
- **`not verification.partial`** — консервативный guard: при частично вырезанных предложениях арбитр остаётся fail-closed.
- **Порядок веток.** Ветка стоит после `emotion_tiebreak`: для ответов с новой эмоцией сохраняется прежний reason `emotion_tiebreak`. Позже BUG-004 добавил свой guard для `ANSWER_WHY` выше `emotion_tiebreak`, не меняя логику BUG-001.
- **Reason.** В trace пишется `winner="llm"`, `reason="zero_coverage_social"` в уже существующем payload `ARBITER`.

## 5. Тесты

Файл `tests/test_m47_5_arbiter.py` (добавлено 5 тестов; строки ~275–373):

1. `test_arbiter_zero_coverage_tie_empathize_picks_llm` — точное воспроизведение BUG-001: `EMPATHIZE`, 0–0, LLM побеждает, trace `winner=llm`, `reason=zero_coverage_social`.
2. `test_arbiter_zero_coverage_tie_picks_llm_for_social_intents` — 0–0 для `EMPATHIZE`, `SMALL_TALK`, `DIALOGUE_META`.
3. `test_arbiter_zero_coverage_tie_keeps_symbolic_for_unknown_intents` — `CLARIFY`/`ADMIT_IGNORANCE` на 0–0 остаются `symbolic`.
4. `test_arbiter_zero_coverage_partial_keeps_symbolic` — `partial` на `EMPATHIZE` остаётся `symbolic`.
5. `test_arbiter_empathize_one_fact_tie_still_picks_symbolic` — ничья 1–1 у `EMPATHIZE` остаётся `symbolic`.

Результаты:

```text
tests/test_m47_5_arbiter.py — 20 passed
полный прогон — 1027 passed, 6 skipped
```

До правки на сценарии бага было `CHOSEN: Здорово! Рад за тебя.`, trace `winner=symbolic, reason=tie`; после — выбран LLM-ответ, trace `winner=llm, coverage 0/0, reason=zero_coverage_social`.

## 6. Примечания

- Символический шаблон «Здорово! Рад за тебя.» для BUG-001 менялся не здесь — причина была именно в арбитре. Корректный интент/ответ для этой реплики исправлен в BUG-002/BUG-003.
- Коммит не делался.
