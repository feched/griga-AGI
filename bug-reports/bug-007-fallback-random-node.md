# BUG-007 — Fallback `ответить_прямо` подставляет случайный узел

- **Приоритет:** P0
- **Статус:** исправлен
- **Агент:** Агент BUG-007 — защита fallback генератора от случайного узла
- **Файлы изменений:** `griga/speech/generator.py`
- **Тесты:** `tests/test_bug_007_fallback_node.py`

## 1. Воспроизведение и ожидание

Ход 3, реплика:

```text
а причем тут я?
```

Симптом до исправления:

```text
PARSER_ERROR: no_fact
SYMBOLIC_RESPONSE: «Это узел.»
```

Граф/память в воспроизведении: узлы «сущность», «узел», связь `узел is_a сущность`, активная память через `Spreader.activate([node])`.

Ожидалось: если осмысленного ответа нет — «Не понял, уточни», не случайное слово.

## 2. Причина

В `griga/speech/generator.py`, метод `_question_candidates()`:

```python
        topic = decision.topic or topic_node(
            result,
            self.graph,
            memory,
            owner_id,
            definition=result.markers.definition,
        )
```

При пустом `question_statements(result)` (парсер не разобрал вопрос) и отсутствии концептов в реплике `topic_node()` подставлял первый активный узел из рабочей памяти. Далее по связи `узел is_a сущность` строился кандидат `answer_instances` с шаблоном «Это {X}.» и `X = «узел»`. `_monitor()` пропускал ответ, так как `decision.topic` был в `used_node_ids`.

## 3. Что изменено

Файл `griga/speech/generator.py`. Изменений в `constructions.json` не потребовалось: подошёл существующий `clarify_generic` («Не совсем понял. Уточни, о чём речь?»).

### 3.1. Нормализация решения в `Generator.generate()` (около строк 198–221)

Было:

```python
        context = context or TurnContext()
        decision = choose_intent(result, self.graph, memory, owner_id)
        candidates = self._candidates(
            result, memory, decision, context, owner_id
        )
```

Стало:

```python
        context = context or TurnContext()
        decision = choose_intent(result, self.graph, memory, owner_id)
        # BUG-007: парсер не разобрал реплику (no_fact/unknown_word), в ней
        # нет ни концептов, ни свойств, ни разобранного вопроса. Тогда
        # ответ по графу опирался бы на случайный активный узел памяти
        # («причем тут я?» → «Это узел.»). Переводим решение в уточнение
        # без темы, чтобы и кандидаты, и монитор работали согласованно.
        if (
            decision.intent
            in {
                Intent.ANSWER_DIRECTLY,
                Intent.ANSWER_WITH_HEDGE,
                Intent.TELL_STORY,
            }
            and decision.reason != "belief question"
            and result.error is not None
            and not question_statements(result)
            and not result.concepts()
            and not result.properties()
        ):
            decision = replace(
                decision,
                intent=Intent.CLARIFY,
                topic=None,
                confidence=0.0,
                reason="parser error without question",
            )
        candidates = self._candidates(
            result, memory, decision, context, owner_id
        )
```

Почему: переводить нужно именно `IntentDecision`, а не только кандидатов. `_monitor()` проверяет `decision.intent in {ANSWER_DIRECTLY, ANSWER_WITH_HEDGE}` и требует `decision.topic.id` в `used_node_ids`; при простой подмене кандидатов на CLARIFY монитор отклонял их и генератор уходил в общий fallback «Я запутался…». `topic=None` исключает и случайную подстановку в `clarify_topic` («Ты про {X}?»), и попадание узла в `used_node_ids`.

### 3.2. Защитный guard в `_candidates()` (около строк 287–303)

Перед выбором кандидатов добавлено:

```python
        # BUG-007: реплика не разобрана парсером (no_fact/unknown_word), в
        # ней нет ни одного концепта или свойства и нет разобранного
        # вопроса. Ответ по графу здесь опирался бы на случайный активный
        # узел памяти («причем тут я?» → «Это узел.»), поэтому уточняем.
        if (
            decision.intent
            in {
                Intent.ANSWER_DIRECTLY,
                Intent.ANSWER_WITH_HEDGE,
                Intent.TELL_STORY,
            }
            and decision.reason != "belief question"
            and result.error is not None
            and not question_statements(result)
            and not result.concepts()
            and not result.properties()
        ):
            return self._simple_candidates(Intent.CLARIFY)
```

### 3.3. Guard в `_question_candidates()` (около строк 1850–1861)

Перед выбором темы:

```python
        # BUG-007: вопрос не разобран парсером (ошибка no_fact/unknown_word
        # и в реплике нет ни одного концепта или свойства). Нельзя брать
        # тему из случайно активного узла памяти: иначе «причем тут я?»
        # превращается в «Это узел.» по случайной связи графа. Вместо
        # подстановки чужих слов честно уточняем.
        if (
            result.error is not None
            and not result.concepts()
            and not result.properties()
        ):
            return self._simple_candidates(Intent.CLARIFY)
```

## 4. Почему именно так

- Guard срабатывает только при реальной ошибке парсера (`result.error` — `no_fact`/`unknown_word`), отсутствии разобранного вопроса и отсутствии в реплике концептов/свойств.
- Обычные вопросы по графу («Кто/что/какой/что такое X?») не затрагиваются: у них есть `question_statements` и/или концепты.
- Исключение `reason == "belief question"` сохраняет существующее поведение вопросов о вере/мнении.
- Правило сформулировано как «нет разобранного вопроса/концепта → не брать случайный узел», а не как чёрный список слов — новый случайный узел не сможет снова подставиться.

## 5. Тесты

`tests/test_bug_007_fallback_node.py` (3 теста):

1. `test_no_fact_with_active_memory_node_clarifies_instead_of_random_node` — граф с «сущность», «узел» и связью `узел is_a сущность`, `ParseError("no_fact")`, `Markers(is_question=True)`, активная память; `Generator.generate()` не возвращает «Это узел.» / случайный узел, возвращает `clarify_*`.
2. `test_unknown_word_with_active_memory_node_clarifies_too` — вариант с `unknown_word`.
3. `test_real_graph_question_still_answered` — обратный контроль: реальный вопрос «Что такое узел?» по-прежнему отвечает `answer_*` со словом «сущность».

Результат с смежными (`test_generator.py`, `test_m33_possession.py`, `test_m36_golden_parser.py`, `test_m47_5_arbiter.py`, `test_m48_v062_fixes.py`): **67 passed**.

До/после на сценарии:

```text
Было:  «Это узел.» (construction answer_instances, intent ответить_прямо)
Стало: «Не совсем понял. Уточни, о чём речь?»
       (construction clarify_generic, intent уточнить, used_node_ids пусто)
```

## 6. Примечания

- `constructions.json` не менялся.
- Изменён только `griga/speech/generator.py`; коммит не делался.
