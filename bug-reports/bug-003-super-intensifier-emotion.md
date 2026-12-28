# BUG-003 — «супер» перед наречием даёт эмоцию «радость»

- **Приоритет:** P0
- **Статус:** исправлен
- **Агент:** Агент BUG-003 — контекстная эмоция «супер» в парсере
- **Файлы изменений:** `griga/perception/parser.py`
- **Тесты:** `tests/test_bug_003_super_emotion.py`

## 1. Воспроизведение и ожидание

Реплика:

```text
давай я расскажу тебе как прошел мой день. супер подробно
```

До исправления:

```text
PARSER_MARKERS.emotion: "радость"
→ INTENT: выразить_эмпатию
→ ответ «Здорово! Рад за тебя.»
```

Ожидалось: `emotion` отсутствует, так как «супер подробно» — усилитель степени при наречии, а не эмоция. При этом самостоятельное «Супер!» должно остаться эмоцией «радость».

## 2. Причина

В `griga/perception/parser.py` в `_EMOTION_LEXICON` есть:

```python
    "супер": "радость",
```

А в `_build_markers` цикл брал первое слово, найденное в лексиконе (в том числе по нормальной форме), и сразу выставлял эмоцию:

```python
        emotion = None
        for word in words:
            label = _EMOTION_LEXICON.get(word)
            if label is None:
                label = _EMOTION_LEXICON.get(self.morph.normal_form(word))
            if label is not None:
                emotion = label
                break
```

Контекст не проверялся. В «супер подробно» слово «супер» попадало в лексикон и давало `радость`, хотя pymorphy2 определяет «подробно» как наречие (`ADVB`).

## 3. Что изменено

Файл `griga/perception/parser.py`.

### 3.1. Добавлены константы усилителя

После `_EMOTION_LEMMAS` (около строк 181–186):

```python
# BUG-003: «супер» перед наречием или прилагательным — усилитель
# («супер подробно», «супер быстрый»), а не самостоятельная эмоция.
_INTENSIFIER_EMOTIONS = frozenset({"супер"})
_INTENSIFIER_TARGET_POS = frozenset(
    {"ADVB", "ADV", "ADJF", "ADJS", "COMP"}
)
```

### 3.2. Цикл определения эмоции стал контекстным

Было (около строк 1445–1452):

```python
        emotion = None
        for word in words:
            label = _EMOTION_LEXICON.get(word)
            if label is None:
                label = _EMOTION_LEXICON.get(self.morph.normal_form(word))
            if label is not None:
                emotion = label
                break
```

Стало (около строк 1463–1480):

```python
        emotion = None
        for index, word in enumerate(words):
            label = _EMOTION_LEXICON.get(word)
            if label is None:
                label = _EMOTION_LEXICON.get(self.morph.normal_form(word))
            if label is not None:
                # BUG-003: «супер подробно» — усилитель при наречии или
                # прилагательном, а не эмоция. Самостоятельное «Супер!»
                # остаётся «радостью».
                if (
                    word in _INTENSIFIER_EMOTIONS
                    and index + 1 < len(words)
                    and self.morph.pos(words[index + 1])
                    in _INTENSIFIER_TARGET_POS
                ):
                    continue
                emotion = label
                break
```

## 4. Почему именно так

- «супер» из `_EMOTION_LEXICON` не удалялось (ограничение задачи): «Супер!» без следующего слова по-прежнему даёт `радость`.
- Правило узкое: только для слова «супер» и только когда следующее слово по POS из pymorphy2 — наречие или прилагательное (`ADVB`, `ADV`, `ADJF`, `ADJS`, `COMP`).
- Остальные эмоциональные слова и их поведение не менялись.
- Правка влияет только на стадию `PARSER_MARKERS.emotion`, не на лексикон и не на роутер.

## 5. Тесты

`tests/test_bug_003_super_emotion.py` (5 тестов):

1. `test_super_before_adverb_is_not_emotion` — «супер подробно» → `emotion is None`.
2. `test_super_before_adjective_is_not_emotion` — «супер быстрый» → `emotion is None`.
3. `test_bug_phrase_full_narrative` — полная фраза «давай я расскажу тебе как прошел мой день. супер подробно» → `emotion is None`, `narrative_start is True`.
4. `test_standalone_super_keeps_joy` — «Супер!» → `emotion == "радость"`.
5. `test_other_emotions_unaffected` — «Отлично!» → `радость`, «Мне грустно.» → `грусть`, «Я устал.» → `усталость`.

Прогон с смежными (`test_parser.py`, `test_m44_intents.py`, `test_m12_phase5.py`, `test_m13_events.py`): **50 passed**.

## 6. Примечания

- Изменён только `griga/perception/parser.py`; коммит не делался.
