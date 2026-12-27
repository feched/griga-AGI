# Dialogue P0 — отчёт о реализации

**Ветка:** `feature/dialogue-p0`
**Тег:** `v0.10.1-dialogue-p0`
**Дата:** 27.12.2026
**Сценарий:** `logs/session_2026-12-27_20-20-09.txt`, ходы 1–4

## 1. Цель

После хода в графе не остаётся `related_to`-мусора, негация идентичности применяется,
«Создатель» не подставляется по умолчанию, а ход не висит 60 секунд на таймауте LLM.

## 2. Что сделано по каждому багу

| Баг | Суть | Основные файлы | Отчёт |
|---|---|---|---|
| **BUG-014** | `related_to` больше не catch-all: онтология видов связи + `weak=True` для нераспознанных | `griga/perception/models.py`, `griga/perception/parser.py`, `griga/dialogue.py` | [bug-014-related-to-ontology.md](../../bug-reports/bug-014-related-to-ontology.md) |
| **BUG-015** | Негация роли пользователя ретрактит активное role/identity-ребро (`retracted`, вес не трогается) | `griga/perception/materialize.py` | [bug-015-identity-negation.md](../../bug-reports/bug-015-identity-negation.md) |
| **BUG-020** | «Создатель» не подставляется в приветствие без подтверждённого ребра; роль из графа, не из шаблона | `griga/speech/generator.py` | [bug-020-default-creator.md](../../bug-reports/bug-020-default-creator.md) |
| **BUG-012** | Лимит фактов ≤ 8, weak/retracted исключены, timeout 20 с, `narrative_start` не зовёт LLM | `griga/dialogue.py`, `griga/config.py`, `config.toml`, `tests/test_m42_model_choice.py` | [bug-012-dialogue-speed.md](../../bug-reports/bug-012-dialogue-speed.md) |
| **BUG-013** | Проверка: «ты ведь магазин продуктов» не проходит после BUG-014/012; интеграционный сценарий | `tests/integration/test_p0_session.py` | [bug-013-shop-hallucination.md](../../bug-reports/bug-013-shop-hallucination.md) |

Подробности «было → стало», почему и какой код заменён — в каждом отчёте `bug-reports/bug-*.md`.

## 3. До / после (ходы 1–4 из лога)

```text
ХОД 1 «привет»
  было:  greet_named | «Привет, Создатель! Я Гриша. Что расскажешь?»
  стало: greet_hello | «Привет! Я Гриша. Что расскажешь?»

ХОД 2 «обращайся ко мне просто саша, и я пока что не доказал тебе что я создатель...»
  было:  ребро пользователь — создатель остаётся asserted, попадает в промпт хода 3
  стало: status=retracted (вес 0.8 не тронут), в LLM-факты хода 3 не попадает

ХОД 3 длинный рассказ
  было:  60 с таймаут LLM, 28 фактов в промпте, ~23 related_to
  стало: narrative_start | «Расскажи, я слушаю.», LLM не вызывается, < 20 с;
         weak-рёбра (related_to без онтологического вида) исключены из LLM-фактов

ХОД 4 «о чем тебе рассказать?»
  было:  FINAL могла содержать «ты ведь магазин продуктов» из факта пользователь — магазин
  стало: факта «пользователь — магазин» в контексте нет, галлюцинация не проходит
```

## 4. Метрики

| Метрика | До | После |
|---|---|---|
| `related_to` у нераспознанных связей | сильное активное ребро | `RELATED_TO` с `metadata["weak"] = True`, `kind="общая_связь"`; исключено из `_llm_context` |
| Фактов в промпте (`_llm_context`) | 28 (из них 23 `related_to`) | ≤ 8 (`_LLM_CONTEXT_MAX_FACTS = 8`) |
| `LLMConfig.timeout` | 60.0 с | 20.0 с |
| Вызов LLM для `narrative_start` | да | нет (`_LLM_SKIP_INTENTS`) |
| Время хода 3 (детерминированный сценарий) | ~60 с (таймаут) | < 1 с |
| GPU (`nvidia-smi`) | — | NVIDIA GeForce RTX 3060 Ti, 8192 MiB |

## 5. Тесты

Команда:

```powershell
.venv\Scripts\python.exe -m pytest -o addopts="" -q -p no:warnings
```

- Полный прогон: **1166 passed, 6 skipped** (77.57 s).
- Новые тесты P0 (5 файлов): `test_bug_012_speed.py` (8), `test_bug_014_related_to.py` (7),
  `test_bug_015_identity_negation.py` (11), `test_bug_020_default_creator.py` (9),
  `tests/integration/test_p0_session.py` (5) — **35 passed**.
- `run_eval`: **20/20 (100%)**.
- `run_multi_turn`: **64/64 ходов (100%)**, инварианты графа 2/2.

Скрипты оценки требуют `PYTHONPATH=.`:

```powershell
$env:PYTHONPATH='.'; .venv\Scripts\python.exe scripts\run_eval.py
$env:PYTHONPATH='.'; .venv\Scripts\python.exe scripts\run_multi_turn.py
```

## 6. Открытые вопросы (P1, вынесены)

- **BUG-016** — имена («с улей» → «с Улей») — не входил в P0.
- **BUG-017** — даты (`доказал_2026-12-27` как узел-событие) — не входил в P0.
- **BUG-018** — интент рассказа (`narrative_start` / распознавание просьбы рассказать) — P1.
- Миграция старого персистентного графа: если в нём остались сильные `RELATED_TO` без
  `metadata["kind"]`, их можно пометить `weak=True` или удалить разовым скриптом отдельным PR.

## 7. Следующий шаг

Свой генератор: план + отчёт + эпистемический статус (следующий пакет после P0).
