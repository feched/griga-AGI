# BUG-009 — «намерен поговорить» превращается в `has_property(намеренный)`

- **Приоритет:** P0 (корень BUG-008)
- **Статус:** исправлен
- **Агент:** Агент BUG-009 — модальные конструкции «намерен/собираюсь/хочу/готов + инфинитив»
- **Файлы изменения:** `griga/perception/models.py`, `griga/perception/parser.py`, `griga/speech/intents.py`
- **Тесты:** `tests/test_bug_009_modal_invitation.py`
- **Лог:** `logs/session_2026-12-25_00-10-38.txt`, ход 1

## 1. Воспроизведение и ожидание

Реплика:

```text
я намерен с тобой наконеу то поговорить
```

До исправления:

```text
PARSER_NODES: намеренный (ADJ, property), пользователь, гриша
PARSER_STATEMENTS: пользователь has_property намеренный
PARSER_MARKERS: speech_act=statement, narrative_start=false
INTENT: запомнить_факт
SYMBOLIC_RESPONSE: «Понял: ты — намеренный.»
```

Ожидалось: модальная конструкция «я намерен / собираюсь / хочу / готов + инфинитив» распознаётся как намерение/приглашение к разговору, инфинитив `поговорить` сохраняется, факт `has_property(намеренный)` не создаётся; ответ — приглашение («Давай поговорим. О чём хочешь поболтать?» / LLM «Окей, давай поговорим!…»), а не «Понял: ты — намеренный.».

## 2. Причина

- `_is_narrative_start` (`griga/perception/parser.py`) смотрел только на `_NARRATIVE_VERBS` (`рассказать`, `описать`, `поведать`, …), где не было `поговорить/поболтать/обсудить/спросить`.
- Краткие прилагательные `намерен`, `готов` не входят в `tree.verbs` и не имеют `person=1per`, поэтому проверка `_is_narrative_start` их не видела.
- `pymorphy2` разбирает `намерена/намерены` как причастие (`PRTS`) от «намерить» — нужна явная проверка формы/леммы.
- В итоге `намерен` становился обычным свойством `has_property(намеренный)`, инфинитив терялся, а `choose_intent` уходил в `запомнить_факт`.

## 3. Что изменено

### 3.1. Новый маркер `Markers.dialogue_invitation`

Файл `griga/perception/models.py`, около строк 166–171.

Было:

```python
    # «Хочу рассказать, как прошёл мой день» — модальный глагол + инфинитив.
    narrative_start: bool = False
    # «Что конкретно тебе не понятно?» — вопрос о непонимании.
    explain_failure: bool = False
```

Стало:

```python
    # «Хочу рассказать, как прошёл мой день» — модальный глагол + инфинитив.
    narrative_start: bool = False
    # BUG-009: «Я намерен / собираюсь / хочу / готов + поговорить» —
    # намерение поговорить, а не свойство «намеренный».
    dialogue_invitation: bool = False
    # «Что конкретно тебе не понятно?» — вопрос о непонимании.
    explain_failure: bool = False
```

### 3.2. Новые лексиконы в парсере

Файл `griga/perception/parser.py`, около строк 768–805 (после `_NARRATIVE_VERBS`):

```python
# BUG-009: краткие прилагательные «намерен» и «готов» с инфинитивом:
# «я намерен поговорить», «я готов обсудить». Без инфинитива это
# обычное свойство («Я намерен», «Готов к экзамену»), поэтому форма
# проверяется только вместе с инфинитивом.
_INVITATION_MODAL_ADJECTIVE_FORMS = frozenset(
    {
        "намерен",
        "намерена",
        "намерено",
        "намерены",
        "готов",
        "готова",
        "готово",
        "готовы",
    }
)
# pymorphy2 разбирает «намерена/намерены» как причастие от «намерить»,
# поэтому дополнительно проверяем лемму, если разбор дал прилагательное.
_INVITATION_MODAL_ADJECTIVE_LEMMAS = frozenset({"намеренный", "готовый"})
# Диалоговые глаголы: модальная связка + такой инфинитив — намерение
# поговорить (приглашение), а не факт-действие.
_DIALOGUE_VERBS = frozenset(
    {
        "поговорить",
        "поболтать",
        "побеседовать",
        "пообщаться",
        "потрещать",
        "обсудить",
        "обсуждать",
        "спросить",
        "рассказать",
        "рассказывать",
        "говорить",
        "разговаривать",
    }
)
```

Существующие `_MODAL_LEMMAS` и `_NARRATIVE_VERBS` сохранены.

### 3.3. Реплика не создаёт факт (`intent_only`)

Файл `griga/perception/parser.py`, около строк 1149–1155.

Было:

```python
            intent_only = index == 0 and (
                markers.narrative_start
                or markers.explain_failure
                or markers.connection_question
            )
```

Стало:

```python
            intent_only = index == 0 and (
                markers.narrative_start
                or markers.dialogue_invitation
                or markers.explain_failure
                or markers.connection_question
            )
```

### 3.4. Инфинитив сохраняется как узел

Файл `griga/perception/parser.py`, около строк 1255–1272.

Добавлено после сбора `mentions`:

```python
            # BUG-009: «я намерен с тобой поговорить» — глагол разговора
            # не теряется, хотя реплика не создаёт факт-свойство.
            if index == 0 and markers.dialogue_invitation:
                invitation = self._dialogue_infinitive(sentence, tree)
                if invitation is not None:
                    lemma, form = invitation
                    mentions.append(
                        Mention(
                            lemma=lemma,
                            form=form,
                            pos="INFN",
                            node_type=NodeType.CONCEPT,
                            features={"dialogue_invitation": "true"},
                        )
                    )
```

### 3.5. Служебное свойство `намеренный/готовый` удаляется

Файл `griga/perception/parser.py`, около строк 1287–1300.

```python
        if markers.dialogue_invitation:
            # BUG-009: «намерен/готов» здесь — модальная связка, а не
            # свойство пользователя; узел-свойство не нужен.
            mentions = [
                mention
                for mention in mentions
                if not (
                    mention.node_type is NodeType.PROPERTY
                    and mention.lemma
                    in _INVITATION_MODAL_ADJECTIVE_LEMMAS
                )
            ]
```

### 3.6. Вычисление маркера в `_build_markers`

Файл `griga/perception/parser.py`, около строк 1583–1593 и 1679–1682.

```python
        narrative_start = self._is_narrative_start(
            sentences[0] if sentences else text, tree
        )
        # BUG-002/M13: «хочу рассказать, как прошёл день» уже размечен как
        # начало рассказа; приглашение к беседе его не перебивает.
        dialogue_invitation = (
            not narrative_start
            and self._is_dialogue_invitation(
                sentences[0] if sentences else text, tree
            )
        )
```

И передача в `Markers(...)`:

```python
            narrative_start=narrative_start,
            dialogue_invitation=dialogue_invitation,
            explain_failure=explain_failure,
```

### 3.7. Методы распознавания модальной конструкции

Файл `griga/perception/parser.py`, около строк 1786–1880. Добавлены:

- `_is_dialogue_invitation(sentence, tree) -> bool` — обёртка: `_dialogue_infinitive(...) is not None`.
- `_dialogue_infinitive(sentence, tree) -> tuple[str, str] | None` — находит модальную связку + диалоговый инфинитив:
  - для дерева UDPipe перебирает `tree.tokens`, проверяет `_is_invitation_modal(token, explicit_first)` и ищет зависимый инфинитив/токен с `VerbForm=Inf` или `pos=INFN`, чья лемма в `_DIALOGUE_VERBS`;
  - для эвристики без дерева ищет модальное слово (форма из `_INVITATION_MODAL_ADJECTIVE_FORMS` или глагол из `_MODAL_LEMMAS` в 1-м лице/при явном «я/мы») и затем инфинитив из `_DIALOGUE_VERBS`;
  - возвращает `(лемма, форма)`, например `("поговорить", "поговорить")`.
- `_is_invitation_modal(token, explicit_first) -> bool`:
  - краткое прилагательное (форма в `_INVITATION_MODAL_ADJECTIVE_FORMS` или лемма в `_INVITATION_MODAL_ADJECTIVE_LEMMAS`), либо
  - глагол с леммой в `_MODAL_LEMMAS` и `Person == "1"` или при явном «я/мы».

Ключевой фрагмент эвристической ветки:

```python
        modal_index: int | None = None
        for index, word in enumerate(words):
            norm = normalize_word(word)
            lemma = self.morph.normal_form(word)
            if norm in _INVITATION_MODAL_ADJECTIVE_FORMS:
                modal_index = index
                continue
            if (
                self.morph.pos(word) == "VERB"
                and lemma in _MODAL_LEMMAS
                and (
                    self.morph.feature(word, "person") == "1per"
                    or explicit_first
                )
            ):
                modal_index = index
        if modal_index is None:
            return None
        for word in words[modal_index + 1 :]:
            if self.morph.pos(word) != "INFN":
                continue
            lemma = self.morph.normal_form(word)
            if lemma in _DIALOGUE_VERBS:
                return (lemma, word.lower())
        return None
```

### 3.8. Маршрутизация в интентах

Файл `griga/speech/intents.py`, около строк 1865–1878.

После проверки `narrative_start` (BUG-002) добавлено:

```python
    # BUG-009: «я намерен / собираюсь / хочу / готов + поговорить» —
    # намерение поговорить (приглашение к беседе), а не факт-свойство
    # «пользователь намеренный». narrative_start (BUG-002) проверяется
    # выше: «хочу рассказать, как прошёл день» остаётся началом рассказа.
    if markers.dialogue_invitation:
        return IntentDecision(
            Intent.SMALL_TALK, reason="invitation to chat"
        )
```

## 4. Почему именно так

- **Различающий признак — семантика инфинитива, а не просто «модальный + инфинитив»:** «Собираюсь устроить уборку» остаётся фактом-действием, не `narrative_start` и не приглашением (существующий инвариант M13 сохранён). «Поговорить/поболтать/обсудить/спросить/рассказать/…» → приглашение/начало рассказа.
- **Три морфокласса:** краткие прилагательные `намерен/готов` (только с инфинитивом; «Я намерен» и «Готов к экзамену» остаются свойствами), глагол `хотеть`, возвратный `собираться`. Для «намерена/намерены» явные формы/леммы обходят разбор pymorphy2 как причастия от «намерить».
- **Приоритет `narrative_start`:** «хочу рассказать, как прошёл день» уже даёт `narrative_start=True` (BUG-002), и `dialogue_invitation` подавляется (`not narrative_start`), чтобы не перебить существующее поведение.
- **Подходящий существующий шаблон:** `Intent.SMALL_TALK` + `constructions.json` (`small_talk_invite`: «Давай поговорим. О чём хочешь поболтать?»). `constructions.json`, `generator.py`, `dialogue.py` не менялись.
- **Инфинитив сохраняется** в `nodes` как `Mention(lemma="поговорить", pos="INFN", node_type=CONCEPT, features={"dialogue_invitation": "true"})`.

## 5. Тесты

`tests/test_bug_009_modal_invitation.py` — 40 тестов (параметризация по 5 фразам в режимах `use_syntax=True/False` + регрессии):

- `test_phrase_is_dialogue_invitation(parser, phrase)` — фразы «я намерен с тобой наконеу то поговорить», «я намерен с тобой наконец-то поговорить», «я собираюсь с тобой поговорить», «я хочу с тобой поговорить», «я готов с тобой поговорить»: маркер `dialogue_invitation=True`, нет `has_property(намеренный)`, инфинитив `поговорить` сохранён.
- `test_choose_intent_is_invitation_not_fact(parser, phrase)` — интент `SMALL_TALK`, не `запомнить_факт`.
- `test_dialogue_responds_with_invitation(parser, phrase)` — ответ-приглашение, не «Понял: ты — намеренный.».
- `test_cleanup_intent_remains_action_not_invitation` — «Собираюсь устроить уборку» не приглашение/narrative_start.
- `test_gotov_k_ekzamenu_not_suppressed` — «Готов к экзамену» остаётся свойством.
- `test_namerен_without_infinitive_keeps_property` — «Я намерен» без инфинитива остаётся свойством.
- `test_true_empathy_still_works` — «Мне очень грустно.» → `EMPATHIZE`.
- `test_narrative_start_still_wins` — «я хочу рассказать, как прошёл день» → `narrative_start=True`, `dialogue_invitation=False`.

Результаты:

```text
tests/test_bug_009_modal_invitation.py — 40 passed
смежные (m12_phase5, m13_events, m22_functional, m44_intents, m45_routing,
m46_routing, m48_parser_fixes, BUG-002/003/004/006/007) — 100 passed
объединённый прогон BUG-008…011 + ключевых регрессий — 117 passed
полный pytest — 1118 passed, 6 skipped
```

Фактические ответы:

```text
без LLM:  intent=small_talk | «Давай поговорим. О чём хочешь поболтать?»
с LLM:    intent=small_talk | «Окей, давай поговорим! Чем конкретно тебя интересует?»
```

## 6. Примечания

- `constructions.json`, `generator.py`, `dialogue.py` не менялись.
- Изменены `griga/perception/models.py`, `griga/perception/parser.py`, `griga/speech/intents.py`; коммит не делался.
