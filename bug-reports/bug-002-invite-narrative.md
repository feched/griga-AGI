# BUG-002 — Нет интента «приглашение рассказать»

- **Приоритет:** P0
- **Статус:** исправлен
- **Агент:** Агент BUG-002 — приоритет `narrative_start` в классификаторе интентов
- **Файлы изменений:** `griga/speech/intents.py`
- **Тесты:** `tests/test_bug_002_invite_narrative.py`

## 1. Воспроизведение и ожидание

Реплика:

```text
давай я расскажу тебе как прошел мой день. супер подробно
```

До исправления:

```text
PARSER_MARKERS.narrative_start: true
PARSER_MARKERS.emotion: радость
INTENT: выразить_эмпатию
FINAL_RESPONSE: «Здорово! Рад за тебя.»
```

Ожидалось: интент приглашения/начала рассказа и ответ вида «Давай, слушаю» / «Расскажи».

## 2. Причина

В `choose_intent` (`griga/speech/intents.py`) порядок веток был таким:

1. `COMMAND` / `SMALL_TALK` (слово «давай» без глагола действия);
2. `EMPATHIZE` (`markers.emotion is not None`);
3. только потом `markers.narrative_start`.

Для фразы бага парсер выставлял `narrative_start=True` и `emotion=радость` (из-за «супер», BUG-003), поэтому срабатывала ветка `EMPATHIZE`. После исправления BUG-003 («супер подробно» перестаёт быть эмоцией) реплика всё равно не доходила до `narrative_start`: её перехватывала ветка `COMMAND → SMALL_TALK` из-за «давай». То есть нужно было поднять `narrative_start` выше обеих веток.

В коде уже существовали `Intent.NARRATIVE_START = "начать_рассказ"` и шаблоны в `constructions.json`:
- `narrative_start`: «Расскажи, я слушаю.»;
- `narrative_start_alt`: «Давай, расскажи подробнее.».

## 3. Что изменено

Файл `griga/speech/intents.py`, функция `choose_intent`.

### 3.1. Ветка `narrative_start` перенесена выше `COMMAND` и `EMPATHIZE`

Было (порядок):

```python
    if markers.speech_act is SpeechAct.COMMAND:
        ...
        if has_action_verb(result):
            return IntentDecision(Intent.REFUSE, reason="command")
        return IntentDecision(
            Intent.SMALL_TALK, reason="imperative without action"
        )

    if (
        markers.emotion is not None
        and not result.facts()
        and not markers.is_question
    ):
        return IntentDecision(Intent.EMPATHIZE, reason="emotion")
    ...
    if markers.narrative_start:
        return IntentDecision(
            Intent.NARRATIVE_START, reason="modal verb + infinitive"
        )
```

Стало (новый блок добавлен до `COMMAND`, около строк 1856–1866):

```python
    # BUG-002: «Хочу рассказать, как прошёл мой день» / «давай я расскажу
    # тебе как прошел мой день» — начало рассказа (M12 фаза 5). Явное
    # намерение рассказать важнее и стилевой эмоции («супер подробно»),
    # и императива «давай» без глагола действия: раньше эмпатия отвечала
    # «Здорово! Рад за тебя.», а после удаления эмоции-усилителя (BUG-003)
    # реплику перехватывала ветка COMMAND → small_talk. Подлинная эмпатия
    # («Мне очень грустно.») narrative_start не выставляет и не затронута.
    if markers.narrative_start:
        return IntentDecision(
            Intent.NARRATIVE_START, reason="modal verb + infinitive"
        )
```

Старый блок `if markers.narrative_start:` ниже по коду удалён (около строки 1902).

### 3.2. Явная защита в ветке `EMPATHIZE`

Было:

```python
    if (
        markers.emotion is not None
        and not result.facts()
        and not markers.is_question
    ):
        return IntentDecision(Intent.EMPATHIZE, reason="emotion")
```

Стало (около строк 1878–1888):

```python
    # BUG-002: narrative_start уже обработан выше, поэтому реплика-приглашение
    # к рассказу не доходит до эмпатии даже при наличии стилевой эмоции.
    if (
        markers.emotion is not None
        and not result.facts()
        and not markers.is_question
        and not markers.narrative_start
    ):
        return IntentDecision(Intent.EMPATHIZE, reason="emotion")
```

## 4. Почему именно так

- `narrative_start` — явное речевое намерение («я расскажу / давай я расскажу»), поэтому оно должно иметь приоритет над стилевой эмоцией и императивом «давай» без действия.
- Проверка стоит после `is_cognitive_request`, `is_meta_discussion`, `is_small_talk` и других ранних веток — остальная маршрутизация минимально затронута.
- Подлинная эмпатия не сломана: у «Мне очень грустно.» `narrative_start=False`, ветка `EMPATHIZE` срабатывает как раньше.
- Использован существующий интент `NARRATIVE_START`, новых интентов и шаблонов не потребовалось.

## 5. Тесты

`tests/test_bug_002_invite_narrative.py` (4 теста):

1. `test_phrase_marks_narrative_start` — парсер выставляет `narrative_start=True`.
2. `test_choose_intent_is_narrative_start` — `choose_intent` возвращает `Intent.NARRATIVE_START`.
3. `test_dialogue_invites_to_tell_narrative` — `Dialogue.turn` даёт `intent == "начать_рассказ"`, ответ в `{"Расскажи, я слушаю.", "Давай, расскажи подробнее."}`, не «Здорово! Рад за тебя.».
4. `test_true_empathy_still_works` — «Мне очень грустно.» остаётся `EMPATHIZE`.

Прогон с смежными (`test_m12_phase5`, `test_m13_events`, `test_m22_functional`, `test_m44_intents`, `test_m45_routing`, `test_m46_routing`): **69 passed**.

Фактический ответ: `начать_рассказ | Расскажи, я слушаю.`

## 6. Примечания

- Правка не зависит от BUG-003: для фразы с эмоцией `narrative_start` всё равно выигрывает.
- Изменён только `griga/speech/intents.py`; коммит не делался.
