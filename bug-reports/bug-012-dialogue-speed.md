# BUG-012 — долгий ход из-за LLM-таймаута 60 с и раздутого контекста

## Причина

Из лога `logs/session_2026-12-27_20-20-09.txt` (ходы 3–4):

1. `_llm_context` отдавал в промпт и белый список Верификатора **все** активные факты/рёбра без ограничения: в ходе 4 было **28 фактов**, из них **23 `related_to`**.
2. `LLMConfig.timeout` и `config.toml` держали **60.0 с**. На длинном ходе локальная модель не успевала, в trace фиксировался `Read timed out (read timeout=60.0)`, и ход фактически зависал на минуту.
3. Для `narrative_start` («начать_рассказ») ответ уже был точным символическим шаблоном «Расскажи, я слушаю.», но интент не был добавлен в symbolic-first / skip-LLM, поэтому стилист всё равно вызывался.

## Что изменено (было → стало)

| Файл | Было | Стало | Зачем |
|---|---|---|---|
| `config.toml` | `timeout = 60.0` | `timeout = 20.0` | P0-предел ожидания локальной Ollama, ход не висит минуту |
| `griga/config.py` | `LLMConfig.timeout = 60.0`, `_number(..., 60.0)` | `20.0` в обоих местах | единый дефолт для кода без `config.toml` |
| `tests/test_m42_model_choice.py` | `assert cfg.llm.timeout >= 30.0` | `assert cfg.llm.timeout >= 20.0` | согласовано с решением координатора: новый лимит 20 с |
| `griga/dialogue.py` — `SYMBOLIC_FIRST` | не содержал `начать_рассказ` | добавлен `Intent.NARRATIVE_START.value` | приглашение к рассказу — symbolic-first |
| `griga/dialogue.py` — skip-LLM | LLM вызывался для всех интентов | `_LLM_SKIP_INTENTS = frozenset({Intent.NARRATIVE_START.value})`; в `_style_with_llm` ранний `return generated` | для `narrative_start` LLM не зовётся вовсе |
| `griga/dialogue.py` — `_llm_context` | возвращал все активные statements/edges | `_LLM_CONTEXT_MAX_FACTS = 8`; кандидаты ранжируются (confirmed, `is_a`, пользователь/я/имя, свежие), дедуплицируются, фильтруются `excluded()` и обрезаются до 8; fallback по памяти тоже ≤ 8 | убрать переполнение промпта и таймаут |

### Фильтр `excluded()` в `_llm_context`

Исключаются всегда:

- `statement.metadata["weak"]` / `edge.metadata["weak"]` (включая строковые `"1"`, `"true"`, `"yes"`, `"weak"`);
- `retracted` у statement/edge и статусы `retracted`, `negated`, `stale`, `strange`;
- `statement.retraction`, `statement.weak`, `edge.weak`, `edge.is_retracted`.

## Тесты

- Новый файл `tests/test_bug_012_speed.py` — **8 тестов**: лимит 8 фактов и приоритет определений; исключение weak/retracted statement и weak/retracted edge; пустой граф и лимит памяти; timeout 20 с и валидация; `narrative_start` в symbolic-first и отсутствие вызова LLM.
- Точечный прогон BUG-012 + смежные (`test_bug_002`, `004`, `008`, `011`, `m47_5_arbiter`, `m30_llm_stylist`, `m42_model_choice`, `test_config`): **102 passed**.
- Общий прогон P0: `tests/test_bug_012_speed.py` и интеграционный сценарий — зелёные.

## GPU

`nvidia-smi` в среде: **NVIDIA GeForce RTX 3060 Ti, 8192 MiB**. На CPU-режиме 8B-модель в 15–20 с не гарантируется, но в этом P0-пакете для `narrative_start` LLM не вызывается вовсе; живой прогон Ollama не выполнялся, проверка времени — на детерминированном сценарии (ход 3 < 1 с).

## Ограничения

- Реальный таймаут сетевого запроса к Ollama не проверялся вживую (в тестах мок/без стилиста).
- Лимит 8 фактов — эмпирический P0-предел; его можно вынести в конфиг отдельным решением.
