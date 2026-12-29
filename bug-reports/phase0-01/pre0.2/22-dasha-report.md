# Отчёт о приёмке предстартовых изменений (до 0.2) — Даша

**Дата:** 2026-12-29. **Ветка:** `foundation`, HEAD на момент проверки — `bc38729` (рабочая копия с правками Антона; коммит и пуш выполняются лидом после приёмки — см. §«Коммиты»).

## Фактические результаты сценариев

| ТС | PASS/FAIL | Факт | Доказательство |
|---|---|---|---|
| ТС-P1 Версия и тег | **PASS** | `griga/__init__.py` → `__version__ = "0.10.1"`; `CHANGELOG` `[0.10.1]`; тег `v0.10.1` не перевешен — указывает на `518569c`; `foundation` = `bc38729`; `main` = `origin/main` = `985463a`; `11-freeze.md` фиксирует решение о пост-заморозочном коммите. | `griga/__init__.py:3`; `git rev-list -n1 v0.10.1` = `518569c`; `11-freeze.md` |
| ТС-P2 D-03 `Mention` | **PASS** | `griga/speech/generator.py` импортирует `Mention` из `griga.perception.models`; `pyflakes` больше не выдаёт `undefined name 'Mention'` (остаётся только `GraphPattern imported but unused`); новый `tests/test_d03_mention_import.py` проходит. | `pyflakes` вывод; `pytest tests/test_d03_mention_import.py tests/test_m45_dialog_regression.py -o addopts= -q` → `10 passed` |
| ТС-P3 Триаж DEBT | **PASS** | `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2…`; `архив` упразднён → 72 закрытых переведены в `выкинуть`; `decision` ∈ `{Phase 0.2…0.9, Phase 1, выкинуть}`; «позже без фазы»/«висит» — 0; 130 уникальных ID покрыты. | Вывод `--check`; `13-debt-triage.csv/.md` |
| ТС-P4 Phase 1 | **PASS** | Phase 1 = 11 (001, 003, 005, 006, 007, 009, 011, 106, 113, 228, 328); 11 переведены в `выкинуть` с обоснованием (`10-stepa-decisions.md` §4); сводки CSV/MD сходятся. | `10-stepa-decisions.md` §4; `13-debt-triage.*` |
| ТС-P5 needs_manual | **PASS** | 7 прежних `needs_manual` разрешены как `excluded_dynamic`; после выборочной проверки Стёпы: `candidate=27`, `excluded_dynamic=61`, `needs_manual=2` (`working_ttl_turns`, `xpos`); `collect_dead_code.py --check` OK; ничего не удалено. | Вывод `--check`; `15-dead-code.*` |
| ТС-P6 `.env` | **PASS** | «Известное ограничение: `.env` не сканировался… проверить вручную перед 0.5» добавлено в `12-llm-traces.md` и `11-freeze.md`; `map_llm_traces.py --check` OK, sha256 CSV `713d7956…` не изменён; `.env` в карте нет. | Вывод `--check`; `12-llm-traces.md` |
| ТС-P7 excluded_dynamic | **PASS** | Таблица проверки 12 записей в `10-stepa-decisions.md` §7 (6 подтверждено, 6 спорных → 4 candidate, 2 needs_manual); `collect_dead_code.py --check` OK. | `10-stepa-decisions.md` §7; `15-dead-code.*` |
| ТС-P8 Регрессия и гигиена | **PASS** | `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed (вместе с D-03 тестом 10 passed); `capture_regression_baseline.py --check` → `CHECK OK`, нормализованный sha256 `09b0c2a9…`; `git diff 518569c -- griga tests scripts docs` — только утверждённые правки; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не в индексе; `main`/`origin/main` не тронуты. | Выводы pytest/`--check`; `git diff --name-status`; `git status` |

**Итог: принято** — все ТС-P = PASS, блокирующих дефектов нет.

## Коммиты (выполняет лид после приёмки)
1. `fix(version): sync __version__ to 0.10.1` — `griga/__init__.py`.
2. `fix(speech): import Mention in generator (D-03, pyflakes undefined name)` — `griga/speech/generator.py`, `tests/test_d03_mention_import.py`.
3. `docs(phase0.1): apply pre0.2 architect decisions to triage and dead-code` — `tools/triage_debt.py`, `13-debt-triage.*`, `tools/collect_dead_code.py`, `15-dead-code.*`.
4. `docs(phase0.1): record .env known limitation and version decision in freeze/LLM map` — `tools/map_llm_traces.py`, `12-llm-traces.md`, `11-freeze.md`.
5. `docs(phase0.1): pre0.2 architect decisions, reports and notes` — `pre0.2/*`, `99-final-report.md`.

## Примечания
- Baseline-снимок `14-regression-baseline.json` не перегенерировался (по решению Стёпы).
- `15-dead-code.json` сохраняет `Mention` в `extra_notes` — артефакт построен по замороженному коммиту `518569c`, багфикс D-03 — пост-заморозочная правка; пересчёт raw-артефактов не входил в задачу.
- Регрессия идёт в `MemoryStorage` (`learning=False`) — подграф «Даша» в PostgreSQL не затрагивается (14 узлов, 4 ребра — без изменений).
