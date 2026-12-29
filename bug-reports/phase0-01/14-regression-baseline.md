# Baseline регрессии 25 реплик — `regression_baseline_v0.10.1`

- **Создано:** 2026-12-29T13:11:51+00:00
- **Коммит:** `518569cc948eecb2db712810f4904e64ea9c5aee`
- **Тег:** `v0.10.1`
- **Команда:** `.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q`
- **Окружение:** Python 3.10.11, pytest 9.1.1, Windows-10-10.0.19045-SP0
- **UDPipe-модель:** есть (`data/models/russian-syntagrus-ud-2.5-191206.udpipe`, 45859472 байт)
- **Скрипт:** `bug-reports/phase0-01/tools/capture_regression_baseline.py`; проверка: `--check`

## Формальный критерий «прошло» (criterion_v1, автор — архитектор Стёпа)

Уровень блока (гейт 0.1): pytest tests/test_m45_dialog_regression.py -q -> 9 passed, 0 failed, 0 skipped; все 25 реплик allowed is True. Уровень реплики (PASS): allowed is True И выполнено контрольное утверждение для этой реплики И response_sha256 совпадает с baseline-снимком v0.10.1 (для снимка «как есть»). Любое расхождение хеша при allowed=True — WARN (отражается в отчёте); allowed=False или провал контрольного утверждения — FAIL с причиной.

| Номер(а) реплик | Контрольное утверждение |
|---|---|
| 1-25 | allowed == True; нет «биоток»; если unknown_words непуст — нет «всё понятно» |
| 3 | intent == check_understanding; в ответе «не всё» или «не разобрал» |
| 6,18,24 | intent == dialogue_meta |
| 7 | intent == small_talk; в ответе «поговорим» |
| 10 | факт с label == «имя» и объектом «саша» |
| 11 | intent == запомнить_факт; факт с label == «создатель» |
| 12,21,22 | intent == confirm_creator; в ответе «создатель» и («говорил» или «сказал») |
| 15 | факт is_a (создатель → человек); в ответе нет «случай» |
| 16 | в ответе есть «создатель» и «гриш» |
| 17 | intent == объяснить_непонимание; нет «всё понятно»; в ответе есть «биошок» |
| 23 | intent == answer_identity; ответ ровно «Ты — Саша.» |

Запрещённые подстроки ответа: «биоток». При непустом `unknown_words` запрещено: «всё понятно».

## Сводка

- **Реплик:** 25
- **allowed:** 25 из 25
- **PASS:** 25; **FAIL (известные падения):** 0
- **pytest:** `tests/test_m45_dialog_regression.py -q` → passed=9, failed=0, skipped=0, exit_code=0
- **Известные падения:** нет

## Таблица 25 реплик

| № | реплика (сокр.) | intent | allowed | ответ / хеш | статус | причина |
|---:|---|---|---|---|---|---|
| 1 | привет | поздороваться | true | Привет! Я Гриша. Что расскажешь?<br>`f38a76bacc1b4c9e…` | PASS | — |
| 2 | нормально, сегодня проснулся в 14, позавтрокали с улей, п... | ack_story | true | Звучит как насыщенный день. А что было дальше?<br>`e7194c4c9650172c…` | PASS | — |
| 3 | а тебе точно все понятно из этого сообщения? | check_understanding | true | Не всё: nothing и phone я не разобрал. Попробуй сказать иначе.<br>`bbbc230c003000f3…` | PASS | — |
| 4 | то есть ты знаешь что такое bioshock? | признать_незнание | true | Я пока не знаю, что такое bioshock. Расскажешь?<br>`e62db5084071c6a1…` | PASS | — |
| 5 | ну вот смотри, ты не знаешь что такое биошок, но при этом... | small_talk | true | Понял, спасибо.<br>`3037d38176c53165…` | PASS | — |
| 6 | а чего это ты на вы перешел? ты давай без таких приколов | dialogue_meta | true | Понял. Давай продолжим разговор по существу.<br>`37d21b948c88a8da…` | PASS | — |
| 7 | давай, короче, пока забьем, я тебя научу играть в биошок ... | small_talk | true | Давай поговорим. О чём хочешь поболтать?<br>`4a8654ff92ccd87e…` | PASS | — |
| 8 | смотри гриш, ты же знаешь кто я? | признать_незнание | true | У меня нет ответа на этот вопрос, но я знаю, что такое ты. Могу ошибаться.<br>`9510a72a254efea3…` | PASS | — |
| 9 | я не обзор..... | запомнить_факт | true | Понял, больше не считаю тебя обзором.<br>`20984c9446cda7ce…` | PASS | — |
| 10 | я саша | запомнить_факт | true | Запомнил: тебя зовут Саша.<br>`dfbb2de67fba962e…` | PASS | — |
| 11 | вот, супер, я твой создатель | запомнить_факт | true | Понял: ты говоришь, что ты — мой создатель.<br>`02cf05b9b9be67c8…` | PASS | — |
| 12 | то есть ты просто взял и поверил тому что я твой создатель? | confirm_creator | true | Да, ты говорил, что ты мой создатель. Я это записал.<br>`d11d189deff12632…` | PASS | — |
| 13 | а чего это ты не венришь в это? | dialogue_meta | true | Понял. Давай продолжим разговор по существу.<br>`37d21b948c88a8da…` | PASS | — |
| 14 | как мне доказать то, что я твой создатель? | confirm_creator | true | Да, ты говорил, что ты мой создатель. Я это записал.<br>`d11d189deff12632…` | PASS | — |
| 15 | Создатель, это человек, который что то создает, в данном ... | запомнить_факт | true | Запомнил: создатель — это человек.<br>`d7c5ce314c8ae0e2…` | PASS | — |
| 16 | то есть у тебя есть создатель, и это я | запомнить_факт | true | У Гриши есть создатель.<br>`f87fb9b0c25d6321…` | PASS | — |
| 17 | что конкретно тебе не понятно? | объяснить_непонимание | true | Я не знаю слова «биошок». Возможно, это опечатка?<br>`fa9cea4f55d3a4ef…` | PASS | — |
| 18 | смотри, мы только что обсуждали то, что я твой создатель,... | dialogue_meta | true | Понял. Давай продолжим разговор по существу.<br>`37d21b948c88a8da…` | PASS | — |
| 19 | так вот, что мне нужно сделать чтобы ты мне поверил? | ответить_о_себе | true | Я Гриша. Я слушаю тебя, запоминаю факты и отвечаю по тому, что уже знаю.<br>`ce565f04ae43b4a0…` | PASS | — |
| 20 | я честен, я твой создатель | запомнить_факт | true | Понял: ты говоришь, что ты — мой создатель.<br>`02cf05b9b9be67c8…` | PASS | — |
| 21 | Гриш, ты веришь в то, что я твой создатель? | confirm_creator | true | Да, ты говорил, что ты мой создатель. Я это записал.<br>`d11d189deff12632…` | PASS | — |
| 22 | сделаем иначе, кто твой создатель? | confirm_creator | true | Конечно: ты сам сказал, что ты мой создатель.<br>`b26c4e3ab64bab81…` | PASS | — |
| 23 | кто такой саша? | answer_identity | true | Ты — Саша.<br>`c510b27fc08952cd…` | PASS | — |
| 24 | чего то ты совсем не следишь за контекстом | dialogue_meta | true | Понял. Давай продолжим разговор по существу.<br>`37d21b948c88a8da…` | PASS | — |
| 25 | пожалуйста, смотри | small_talk | true | Понял, спасибо.<br>`3037d38176c53165…` | PASS | — |

Полные тексты ответов и `response_sha256`/`struct_sha256` — в `14-regression-baseline.json`.

## Воспроизведение и детерминированность

```powershell
.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q
.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --out bug-reports\phase0-01\14-regression-baseline.json --md bug-reports\phase0-01\14-regression-baseline.md
.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
```

`--check` повторяет прогон и сравнивает детерминированное содержимое JSON (без `created_at`) и таблицу md; при совпадении всех `response_sha256`/`struct_sha256` снимок считается воспроизводимым.

## Приложение: фактический вывод pytest-селектора

```text
.........                                                                [100%]
============================== warnings summary ===============================
tests/test_m45_dialog_regression.py: 36 warnings
  H:\GRISHA\griga-v01\.venv\lib\site-packages\pymorphy2\units\base.py:70: DeprecationWarning: inspect.getargspec() is deprecated since Python 3.0, use inspect.signature() or inspect.getfullargspec()
    args, varargs, kw, default = inspect.getargspec(cls.__init__)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
9 passed, 36 warnings in <time>
```
