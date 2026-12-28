# BUG-011 — Guard `why_no_facts` блокирует честный ответ LLM

- **Приоритет:** P0 (блокер `answer_why`)
- **Статус:** исправлен
- **Агент:** Агент BUG-011 — сужение guard `why_no_facts` (два этапа: тест → реализация)
- **Файлы изменения:** `griga/dialogue.py`; тест `tests/test_bug_011_honest_why_llm.py`
- **Лог:** `logs/session_2026-12-25_00-10-38.txt`, ход 2

## 1. Воспроизведение и ожидание

Ход 2, реплика:

```text
почему ты снова отключил ллм?
```

Факт до исправления:

```text
INTENT: answer_why
LLM_RETRY_OUTPUT: «Извините, но у меня нет информации о том, что я отключал
что-либо. Может быть, вы хотели спросить про что-то другое?»
VERIFIER_RESULT: allowed=true, attempt=2
ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0,
reason=why_no_facts
FINAL_RESPONSE: «Я не знаю, почему это произошло.»
```

Ожидалось: честный LLM-ответ «Извините, но у меня нет информации о том, что я отключал что-либо…», а не обобщённая отписка «Я не знаю, почему это произошло.».

## 2. Причина

Guard из BUG-004 в `Dialogue._choose_response` (`griga/dialogue.py`) срабатывал на **любой** `ANSWER_WHY` с покрытием `0–0`:

```python
        elif (
            intent_value == Intent.ANSWER_WHY.value
            and coverage_symbolic == 0
            and coverage_llm == 0
        ):
            winner, reason = "symbolic", "why_no_facts"
```

Он был задуман против выдуманной причины/эмоции («Я рад, что могу помогать людям в общении!»), но блокировал и честное «нет информации / не знаю / не отключал».
Важно: просто «не firing» этот guard недостаточно — после него цепочка дошла бы до финального `else → symbolic/tie`, и LLM всё равно проиграла бы. Поэтому нужна новая ветка с явным выбором `llm` для честных ответов.

## 3. Что изменено

### 3.1. Regex'ы и helper для классификации LLM-ответа

Файл `griga/dialogue.py`, около строк 248–289 (после `_emotion_markers`):

```python
# BUG-011: честное незнание/отрицание в ответе LLM на «почему/за что»
# без фактов — не повод заменять его шаблоном «Я не знаю, почему…».
_WHY_HONEST_RE = re.compile(
    r"\b(?:"
    r"не\s+зна(?:ю|ем|ет|ют)|"
    r"нет\s+информации|"
    r"не\s+помню|"
    r"не\s+отключал(?:а|и|о)?|"
    r"без\s+понятия|"
    r"не\s+могу\s+сказать|"
    r"не\s+говорил(?:а|и)?|"
    r"не\s+заявлял(?:а|и)?"
    r")\b",
    re.IGNORECASE,
)
_WHY_CAUSE_RE = re.compile(
    r"\b(?:потому\s+что|так\s+как|из-за|оттого|поэтому|ибо)\b",
    re.IGNORECASE,
)
_WHY_EMOTION_RE = re.compile(
    r"\b(?:"
    r"рад|рада|рады|"
    r"счастлив(?:а|ы)?|"
    r"огорч[её]н(?:а|ы)?|"
    r"доволен|довольна|довольны|"
    r"расстроен(?:а|ы)?"
    r")\b",
    re.IGNORECASE,
)
_WHY_NEGATION_BEFORE_RE = re.compile(r"(?:^|\W)не\s+$", re.IGNORECASE)


def _why_claims_cause_or_emotion(text: str) -> bool:
    """BUG-011: заявляет ли LLM причину или эмоцию в ответе на «почему»."""
    normalized = (text or "").casefold().replace("ё", "е")
    if _WHY_CAUSE_RE.search(normalized):
        return True
    for match in _WHY_EMOTION_RE.finditer(normalized):
        prefix = normalized[max(0, match.start() - 8):match.start()]
        if not _WHY_NEGATION_BEFORE_RE.search(prefix):
            return True
    return False
```

`_WHY_NEGATION_BEFORE_RE` не считает эмоцией «не рад» / «не счастлив» — эмоция с отрицанием перед ней не является заявленной.

### 3.2. Суженная ветка `ANSWER_WHY` в `Dialogue._choose_response`

Файл `griga/dialogue.py`, около строк 1558–1576.

Было:

```python
        elif (
            intent_value == Intent.ANSWER_WHY.value
            and coverage_symbolic == 0
            and coverage_llm == 0
        ):
            # BUG-004: в «почему/за что» без единого факта в графе LLM
            # не должна подменять честное «не знаю» выдуманной
            # причиной/эмоцией («Я рад, что могу помогать людям…»).
            winner, reason = "symbolic", "why_no_facts"
```

Стало:

```python
        elif (
            intent_value == Intent.ANSWER_WHY.value
            and coverage_symbolic == 0
            and coverage_llm == 0
        ):
            # BUG-011: сужаем guard BUG-004. Честное отрицание/незнание
            # («не знаю», «нет информации», «не отключал») и нейтральный
            # ответ без заявленной причины/эмоции не подменяем шаблоном.
            # Блокируем только выдуманную причину/эмоцию.
            why_text = (llm_text or "").casefold().replace("ё", "е")
            if _WHY_HONEST_RE.search(why_text):
                winner, reason = "llm", "why_honest_llm"
            elif _why_claims_cause_or_emotion(why_text):
                winner, reason = "symbolic", "why_no_facts"
            else:
                winner, reason = "llm", "why_no_claims"
```

## 4. Почему именно так

- **Каскад из трёх исходов:**
  1. **Short-circuit «честное незнание/отрицание»** (`не знаю`, `нет информации`, `не помню`, `не отключал`, `без понятия`, `не могу сказать`, `не говорил`, `не заявлял`) → `llm / why_honest_llm`. Это детерминированнее, чем зависеть от полноты маркеров причины.
  2. **Заявленная причина или эмоция** (`потому что/так как/из-за/оттого/поэтому/ибо` или `рад/счастлив/огорчён/доволен/расстроен` с границами слов, не после «не») → `symbolic / why_no_facts`. BUG-004-тест «Я рад, что могу помогать людям в общении!» по-прежнему блокируется.
  3. **Нейтральный ответ без причины/эмоции** → `llm / why_no_claims`. Это важно: иначе управление ушло бы в финальный `else → symbolic/tie`, и честный LLM всё равно бы проиграл.
- **Только покрытие 0–0:** при `coverage > 0` ветка не срабатывает; покрытие/`higher_coverage`/`lower_coverage` работают как раньше.
- **Порядок:** ветка `ANSWER_WHY` стоит до `emotion_tiebreak`, `weak_ack_property` (BUG-008) и `zero_coverage_social` (BUG-001); интенты disjoint, поэтому BUG-001/008 не затронуты.
- **Совместная правка с BUG-008:** правки BUG-008 (`WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_is_weak_property_ack`, ветка `weak_ack_property`) сохранены.
- **Интеграционная правка теста BUG-008:** в `tests/test_bug_008_weak_ack_arbiter.py::test_regression_bug_004_answer_why_no_facts` нейтральная LLM-реплика «Окей, давай поговорим…» заменена на выдуманную эмоцию «Я рад, что могу помогать людям в общении!», потому что после BUG-011 нейтральный ответ должен проходить в LLM.

## 5. Тесты

`tests/test_bug_011_honest_why_llm.py` (30 тестов; до правки падали 12, после — все проходят):

- `test_honest_llm_from_log_wins_answer_why_zero_coverage` — точный сценарий из лога: `ANSWER_WHY`, coverage 0/0, честный LLM побеждает, trace winner=llm, reason != why_no_facts.
- `test_honest_negation_or_ignorance_skips_symbolic(llm)` (параметризован) — 8 честных фраз: не знаю / нет информации / не помню / не отключал / без понятия / не могу сказать / не говорил / не заявлял → LLM.
- `test_invented_reason_or_emotion_is_blocked(llm)` (параметризован) — выдуманные причины/эмоции (в т.ч. «Я рад, что могу помогать людям в общении!», «Потому что я устал.», «Из-за тебя…») → symbolic, reason=why_no_facts.
- `test_bug_004_invention_still_blocked` — регрессия BUG-004.
- `test_negated_emotion_is_not_a_claimed_emotion` — «не рад» не считается заявленной эмоцией.
- `test_neutral_answer_without_cause_is_not_blocked` — нейтральный ответ «Может быть, вы хотели спросить…» → LLM (`why_no_claims`).
- `test_integration_honest_llm_answer_why_wins(parser)` — `Dialogue` + FakeStylist: для «почему ты снова отключил ллм?» FINAL = честный LLM-ответ.
- `test_integration_invented_emotion_still_symbolic(parser)` — с выдуманной эмоцией FINAL = symbolic «Я не знаю, почему это произошло.».
- `test_guard_only_applies_at_zero_coverage(parser)` — при coverage>0 ветка не вмешивается.
- `test_higher_llm_coverage_still_wins_for_answer_why` — higher coverage работает как раньше.
- `test_higher_symbolic_coverage_still_wins_for_answer_why` — lower coverage работает как раньше.
- `test_ordinary_emotion_tiebreak_unchanged` — обычный `emotion_tiebreak` не затронут.
- `test_bug_001_social_zero_coverage_still_picks_llm` — BUG-001 (`zero_coverage_social`) работает.
- `test_bug_001_unknown_intent_zero_coverage_keeps_symbolic` — неизвестный интент на 0–0 остаётся symbolic.

Результаты:

```text
tests/test_bug_011_honest_why_llm.py — 30 passed (до правки 12 failed / 19 passed)
смежные: BUG-004, m47_5_arbiter, BUG-008 (после обновления 1 regression-теста),
m47_preprocessor, BUG-002/003/006/010 — зелёные
объединённый прогон BUG-008…011 + ключевых регрессий — 117 passed
полный pytest — 1118 passed, 6 skipped
```

Гейты:

```text
«почему ты снова отключил ллм?» + честный LLM
  → FINAL: «Извините, но у меня нет информации о том, что я отключал что-либо…»
«за что ты рад?» + выдуманная эмоция «Я рад, что могу помогать людям…»
  → FINAL: «Я не знаю, почему это произошло.»
```

## 6. Примечания

- Ветка `ANSWER_WHY` остаётся узкой: только `coverage_symbolic == 0 and coverage_llm == 0`.
- Изменён только `griga/dialogue.py` (+ обновлён один regression-тест BUG-008); коммит не делался.
