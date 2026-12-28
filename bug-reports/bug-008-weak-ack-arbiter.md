# BUG-008 — Арбитр на ничьей 0–0 снова выбирает мусорный symbolic

- **Приоритет:** P0 (блокер диалога)
- **Статус:** исправлен
- **Агент:** Агент BUG-008 — quality-based правило арбитра для слабого `ack_*` property
- **Файлы изменения:** `griga/dialogue.py`; тест `tests/test_bug_008_weak_ack_arbiter.py`
- **Лог:** `logs/session_2026-12-25_00-10-38.txt`, ход 1

## 1. Воспроизведение и ожидание

Реплика:

```text
я намерен с тобой наконеу то поговорить
```

До исправления:

```text
PARSER_STATEMENTS: пользователь has_property намеренный
INTENT: запомнить_факт
SYMBOLIC_RESPONSE: «Понял: ты — намеренный.»
LLM_RAW_OUTPUT: «Окей, давай поговорим! Чем конкретно тебя интересует?»
VERIFIER_RESULT: allowed=true, violations=[]
ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0, reason=tie
FINAL_RESPONSE: «Понял: ты — намеренный.»
```

Ожидалось: LLM-ответ «Окей, давай поговорим! Чем конкретно тебя интересует?» или приглашение «Давай, слушаю».

## 2. Причина

В `Dialogue._choose_response` (`griga/dialogue.py`) после проверок покрытия и эмоций управление доходило до финального `else → symbolic/tie`. Интент `запомнить_факт` не входил в `ZERO_COVERAGE_LLM_INTENTS` (там только `EMPATHIZE`, `SMALL_TALK`, `DIALOGUE_META`), поэтому слабый символический ack, просто повторяющий свойство пользователя «Понял: ты — намеренный.», побеждал содержательный разрешённый ответ LLM.

Расширять whitelist интентов — хрупкое решение: следующий новый интент снова вернёт этот баг. Поэтому правило сделано по качеству символического ответа, а не по списку интентов.

## 3. Что изменено

### 3.1. Явный список слабых ack-конструкций

Файл `griga/dialogue.py`, после `ZERO_COVERAGE_LLM_INTENTS` (около строки 168).

Было (конец блока `ZERO_COVERAGE_LLM_INTENTS`):

```python
ZERO_COVERAGE_LLM_INTENTS = frozenset(
    {
        Intent.EMPATHIZE.value,
        Intent.SMALL_TALK.value,
        Intent.DIALOGUE_META.value,
    }
)
```

Стало (добавлен блок):

```python
ZERO_COVERAGE_LLM_INTENTS = frozenset(
    {
        Intent.EMPATHIZE.value,
        Intent.SMALL_TALK.value,
        Intent.DIALOGUE_META.value,
    }
)

# BUG-008: слабые ack-конструкции, которые всего лишь повторяют факт
# («Понял: ты — намеренный.»), не давая содержательного ответа. Только явный
# список: concept-ack вроде ack_name («Понял: тебя зовут Саша.») сюда не входит.
WEAK_ACK_PROPERTY_CONSTRUCTIONS = frozenset({"ack_property"})
```

### 3.2. Новая ветка в `Dialogue._choose_response`

Файл `griga/dialogue.py`, около строк 1577–1588 (после `emotion_tiebreak`, до `zero_coverage_social`).

Было:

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

Стало:

```python
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
        elif (
            not verification.partial
            and coverage_symbolic == 0
            and coverage_llm == 0
            and self._is_weak_property_ack(generated)
        ):
            # BUG-008: на ничьей 0–0 слабый ack по property-узлу
            # («Понял: ты — намеренный.») — не ответ; разрешённый
            # LLM-ответ содержательнее. Концептные ack (имя и т.п.)
            # остаются symbolic.
            winner, reason = "llm", "weak_ack_property"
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

### 3.3. Метод `Dialogue._is_weak_property_ack`

Файл `griga/dialogue.py`, около строк 1612–1631 (после `_choose_response`):

```python
    def _is_weak_property_ack(self, generated: GeneratedResponse) -> bool:
        """BUG-008: слабый ack, опирающийся на узел типа ``property``.

        Fail-closed: нужна явная слабая ack-конструкция AND хотя бы один
        использованный узел графа с типом ``PROPERTY``.
        """
        construction_id = getattr(generated, "construction_id", "")
        if construction_id not in WEAK_ACK_PROPERTY_CONSTRUCTIONS:
            return False
        used = getattr(generated, "used_node_ids", ()) or ()
        graph = getattr(self, "graph", None)
        if graph is None or not used:
            return False
        for node_id in used:
            node = graph.nodes.get(node_id)
            if node is not None and node.node_type is NodeType.PROPERTY:
                return True
        return False
```

## 4. Почему именно так

- **Точный список, а не `startswith("ack_")`:** `ack_name` и другие concept-ack не попадают под правило.
- **Fail-closed:** правило срабатывает только если `construction_id == "ack_property"` **и** среди `used_node_ids` есть узел с `NodeType.PROPERTY`. Если графа/узлов нет — возвращается `False`, остаётся старое поведение.
- **Только ничья 0–0, `not partial`, после уже существующих проверок:** `allowed`, непустой LLM, языковой guard, `SYMBOLIC_FIRST`, `partial`, BUG-004/BUG-011 ветка `ANSWER_WHY`, `emotion_tiebreak` остаются выше по цепочке и не переопределяются.
- **Whitelist не тронут:** `ZERO_COVERAGE_LLM_INTENTS` и `SYMBOLIC_FIRST` не расширялись; `generator.py` не менялся.
- **Concept-ack остаётся symbolic:** например, имя пользователя/`ack_name` по concept-узлу в ничьей 0–0 по-прежнему выбирает symbolic (`tie`).

## 5. Тесты

`tests/test_bug_008_weak_ack_arbiter.py` (8 тестов):

1. `test_weak_property_ack_0_0_tie_picks_llm` — property-ack на 0–0 → LLM, trace `winner=llm`, `reason=weak_ack_property`.
2. `test_concept_ack_0_0_tie_stays_symbolic` — concept-ack (`ack_name`) → symbolic, `reason=tie`.
3. `test_weak_property_ack_with_blocked_llm_stays_symbolic` — LLM заблокирован Верификатором → symbolic, `reason=not_allowed`.
4. `test_ack_property_without_property_node_stays_symbolic` — `ack_property` без property-узла → fail-closed, symbolic.
5. `test_regression_bug_001_empathize_zero_coverage_social` — BUG-001 не сломан.
6. `test_regression_bug_004_answer_why_no_facts` — BUG-004 не сломан. **Примечание:** после сужения guard в BUG-011 нейтральная LLM-реплика «Окей, давай поговорим…» теперь законно уходит в LLM, поэтому в этом regression-тесте реплика заменена на выдуманную эмоцию «Я рад, что могу помогать людям в общении!» — она по-прежнему блокируется `why_no_facts`.
7. `test_regression_emotion_tiebreak_still_wins` — `emotion_tiebreak` работает.
8. `test_regression_one_one_coverage_tie_stays_symbolic` — ничья 1–1 остаётся symbolic.

Результаты:

```text
tests/test_bug_008_weak_ack_arbiter.py — 8 passed
смежные (m47_5_arbiter, BUG-002/003/004/006/007, m49_language_profile) — 78 passed
объединённый прогон BUG-008…011 + ключевых регрессий — 117 passed
полный pytest после всего пакета — 1118 passed, 6 skipped
```

## 6. Примечания

- Изменён только `griga/dialogue.py`; коммит не делался.
