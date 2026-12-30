# Отчёт Антона — исполнение решений pre0.2 (10-stepa-decisions.md)

- **Дата:** 29.12.2026
- **Ветка:** `foundation`, HEAD `bc38729` (тег `v0.10.1` → `518569c`, `main` = `origin/main` = `985463a`).
- **Статус:** правки выполнены в рабочей копии; **коммиты и пуш не делались** (по указанию лида — после приёмки Даши).

## 1. Что изменено

### Код и тест
| Файл | Строка | Изменение |
|---|---|---|
| `griga/__init__.py` | 3 | `__version__ = "0.10.0"` → `"0.10.1"` (§1, без перевешивания тега) |
| `griga/speech/generator.py` | 29 | добавлен `Mention` в `from griga.perception.models import (...)` (D-03, §2) |
| `tests/test_d03_mention_import.py` | новый файл | строгий тест `test_generator_imports_mention_for_definition_term` (падает до фикса с `AttributeError`, после — проходит) |

### Артефакты и генераторы `bug-reports/phase0-01/`
| Файл | Что изменено |
|---|---|
| `11-freeze.md` | §1: пункт про `__version__` заменён на формулировку «закрыто решением архитектора… пост-заморозочный коммит `fix(version)`… тег `v0.10.1` на `518569c`» (строка 33); §6: политика `.env` дополнена абзацем «Известное ограничение… проверить вручную перед блоком 0.5» (строка 39). Дата/коммит/тег в шапке не менялись. |
| `tools/map_llm_traces.py` | строка 248: пункт 3 методологии заменён на текст §6 «Известное ограничение — `.env`…» |
| `12-llm-traces.md` | перегенерирован: изменилась только методология (строка 12); `12-llm-traces.csv` не изменился (sha256 прежний) |
| `tools/triage_debt.py` | §3/§4: 11 записей `DECISIONS` переведены в `выкинуть` (229, 205, 253, 254, 255, 256, 258, 272, 273, 311, 312); `build_rows` для `closed` → `выкинуть` + rationale «закрыто ранее…»; `validate`: `архив` запрещён, допустимые `decision` — `Phase 0.2`…`Phase 0.9`, `Phase 1`, `выкинуть`, для `closed` обязателен `выкинуть`; `md_bytes`: методология п.4 и разбивка `выкинуть` в сводке (`закрыто ранее` / `не делаем/объединено`) |
| `13-debt-triage.csv` / `.md` | перегенерированы: `by_decision`: `Phase 1=11, выкинуть=93, Phase 0.9=7, Phase 0.8=2, Phase 0.4=5, Phase 0.3=6, Phase 0.5=3, Phase 0.2=3`; `by_phase`: `1=11, —=93, 0.9=7, 0.8=2, 0.4=5, 0.3=6, 0.5=3, 0.2=3`; `by_status`: `open=51, partial=7, closed=72`; `выкинуть_share=71.5%`; разбивка `выкинуть`: `closed=72`, `open/partial=21` |
| `tools/collect_dead_code.py` | §5/§7: добавлен `OVERRIDES` (строки 42–117) на 15 записей; применение override в ветках vulture (строка 353) и pyflakes-импортов (строка 401); `validate` разрешает `candidate` с `static_refs>0` только при явном override (строки 599–600); в методологию добавлен п.7 про `static_refs` по всему дереву (строка 514) |
| `15-dead-code.json` / `.md` | перегенерированы: `items=90 candidates=27 excluded_dynamic=61 needs_manual=2`; `needs_manual` = `working_ttl_turns`, `xpos`; 7 `needs_manual` из §5 переведены в `excluded_dynamic` (CONSTRUCTION, exc_type, daemon_threads, allow_reuse_address, log_message, do_GET, do_POST); 4 переведены в `candidate` (GraphPattern, azbuka_case_sensitive_words, for_owner, neighbors); исправлены обоснования `tb` и `format` |

## 2. План коммитов (выполняет лид после приёмки Даши)

Пуш — только `origin foundation` (без `--tags`/`--force`); `main`/`origin/main` не трогать; `10-stepa-decisions.md` и `20-anton-report.md` коммитит лид.

1. **`fix(version): sync __version__ to 0.10.1`**
   - `griga/__init__.py` (только этот файл).
2. **`fix(speech): import Mention in generator (D-03, pyflakes undefined name)`**
   - `griga/speech/generator.py`, `tests/test_d03_mention_import.py`.
3. **`docs(phase0.1): apply pre0.2 architect decisions to triage and dead-code`**
   - `bug-reports/phase0-01/tools/triage_debt.py`, `bug-reports/phase0-01/13-debt-triage.csv`, `bug-reports/phase0-01/13-debt-triage.md`,
     `bug-reports/phase0-01/tools/collect_dead_code.py`, `bug-reports/phase0-01/15-dead-code.json`, `bug-reports/phase0-01/15-dead-code.md`.
4. **`docs(phase0.1): record .env known limitation and version decision in freeze/LLM map`**
   - `bug-reports/phase0-01/tools/map_llm_traces.py`, `bug-reports/phase0-01/12-llm-traces.md`, `bug-reports/phase0-01/11-freeze.md`.

Явные пути при `git add`; `git add -A/.`, `git restore/stash/clean` не использовать. 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не стейджить.

## 3. Фактические результаты проверок

| Проверка | Результат |
|---|---|
| `pytest -q -o addopts=` до правок | `1171 passed, 6 skipped` |
| `pytest -q -o addopts=` после правок | **`1172 passed, 6 skipped`** (добавлен 1 тест D-03) |
| `pytest tests/test_m45_dialog_regression.py -o addopts= -q` | **`9 passed`** |
| `pyflakes griga` | `Mention` исчез; остались только 3 unused import: `griga/learning/forgetting.py:14 Edge`, `griga/speech/constructions.py:13 lru_cache`, `griga/speech/generator.py:39 GraphPattern` |
| `map_llm_traces.py --check` | `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba` (sha CSV не изменился) |
| `triage_debt.py --check` | `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1`; `unique_ids=130 total_debt_rows=149 duplicates=19` |
| `collect_dead_code.py --check` | `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03`; сводка `candidates=27 excluded_dynamic=61 needs_manual=2` |
| `capture_regression_baseline.py --check` | `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; `14-regression-baseline.json/.md` не менялись |
| `git diff 518569c -- griga tests scripts docs` | только `griga/__init__.py` (1 строка) и `griga/speech/generator.py` (1 строка); `tests/test_d03_mention_import.py` — новый untracked-файл; `scripts/` и `docs/` без изменений |
| Проверка тега/`main` | `v0.10.1^{}` = `518569cc948eecb2db712810f4904e64ea9c5aee`, `cat-file -t` = `tag`; `main` = `origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85` |
| Проверка `.env` в карте | строк с файлом `.env` в `12-llm-traces.csv`/`.md` нет (совпадения только по `GRIGA_OLLAMA_*` в коде и `.env.example`) |
| Регрессия на рабочей копии | 9 passed, 25/25 allowed, failed=0 |

## 4. Ограничения и примечания

- **`.env` не открывался** и не цитировался; в артефакты не попало ничего из его содержимого.
- **17 удалённых `bug-reports/*.md`** и **личный untracked txt в `docs/`** не трогались и не стейджились.
- `15-dead-code.json` по-прежнему содержит `Mention` в `extra_notes.pyflakes_undefined_names`: артефакт построен по замороженному коммиту `518569c` (сырые прогоны `tools/raw/`), а багфикс D-03 — пост-заморозочный коммит `foundation`; пересчёт raw-артефактов в задачу не входил и не делался.
- В `13-debt-triage.md` разбивка `выкинуть` — `закрыто ранее (closed) = 72`, `не делаем/объединено (open/partial) = 21` (проверено после правки скрипта; ранее промежуточно выводилось 58 из-за подсчёта всех open/partial, исправлено).
- Строка `griga/__init__.py` в решении §1 указана как 4-я, фактически в файле 3 строки (`__version__` на строке 3) — изменена строка 3.
- `17-anton-report.md` не изменялся (необязательный пункт §8; отчёт передан в `pre0.2/20-anton-report.md`).
- Открытых вопросов, блокирующих приёмку, нет. На усмотрение Даши/Стёпы: при желании отразить закрытие D-03 в `15-dead-code.*` потребуется обновить сырой `tools/raw/pyflakes.txt` и перегенерировать JSON/MD (сейчас артефакт честно соответствует дереву `518569c`).
