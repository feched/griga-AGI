# Pre-Phase 1 cleanups — итоговый статус (пункты 1–6)

Дата фиксации: 2026-01-01/02 (по факту прогонов в сессии). Ветка `foundation`.

## Итог по шести пунктам

| # | Пункт | Статус | Кто |
|---|---|---|---|
| 1 | Коммит/пуш 0.9 | **ВЫПОЛНЕНО:** `a9ff409` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; 17 удалённых и личный txt в индекс не попали | лид |
| 2 | P5 CLI `/reflect` | **ПРИНЯТО Дашей:** ТС-01…ТС-11 — 11/11 PASS, FAIL 0; `reflect_cli.py`, `/reflect` в `cli.py`/`agent.py`, 11 новых тестов; M51 не изменён | Антон → Даша |
| 4 | TZ-фикс 3 pre-existing тестов | **ПРИНЯТО Дашей:** только `tests/test_m13_events.py`, `tests/test_m16_context.py` (`FIXED_NOW` aware-UTC); 3 теста зелёные без TZ, UTC, Europe/Moscow, Pacific/Kiritimati, America/Adak (включая 02:39 MSK); прод и `check_all.py` не менялись | Антон → Даша |
| 5 | `[pg]`-тест `delete_graph_events` | **ПРИНЯТО Дашей:** `tests/test_pre1_pg_delete_events.py`, только `GRIGA_TEST_DATABASE_URL`, без fallback и `truncate_all`; `-m pg` — 8 passed / 0 skipped (с тестовой БД), 7 старых + 1 новый | Антон → Даша |
| 3 | Живые доки (`README.md`, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`) | **ОТКРЫТО — зона пользователя** (или по его команде); в pre-Phase 1 не входило в работу кода | пользователь |
| 6 | ADR 0.2–0.9 (вход/индекс `bug-reports/phase0-09/12-adr-input.md`, 0052–0059, ADR-007 пропуск, ADR-051 не изменён) | **ОТКРЫТО — зона пользователя** | пользователь |

## Проверки (фактические, Антон + независимо Даша + `check_all.py`)

- `pytest -q -o addopts=` (TZ=UTC): **1530 passed, 0 failed, 0 skipped** (база 1518 + 12 новых: 11 `test_pre1_reflect_cli.py` + 1 `test_pre1_pg_delete_events.py`); TZ=Europe/Moscow — тоже 1530 passed.
- `pytest -q -o addopts= -m pg`: **8 passed, 1522 deselected, 0 skipped**; без DSN — 1 skipped (ожидаемо).
- Регрессия 25: **12 passed**; `capture_regression_baseline.py --check` → **CHECK OK**, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; три baseline-файла SHA совпали и не перезаписаны.
- `scripts/check_all.py`: **ИТОГ: OK** (без TZ и TZ=Europe/Moscow), rc=0.
- `pyflakes griga scripts`: **0**; `migrate_0_2/0_8 --check`: **CHECK OK**; все `--check` 0.1: OK; LLM whitelist **3 / вне 0**; `test_0_3_no_direct` — 6 passed.
- Блоки тестов: 0.2 — 51, 0.4 — 65, 0.5 — 6/5/7, 0.6 — 48, 0.7 — 74, 0.8 — 59, 0.9 — 52.

## Изоляция и рабочая БД

- SQL-снимок до/после идентичен (`core_sha256=f4c2e980…`): Даша **18/6**; «пользователь» **203/258** с оговоркой — pre-existing сессия `d9bc30c6…` open и не тронута (3 `answer_trace`, 10 событий 2973–2982, quarantine 1 ребро/0 узлов, sessions=1, quota=1/4, pool 1/16); Саша **5/4**; 8 таблиц; `trust_sources=8`; `temp_users=0`; NULL `scope/origin` 0/0; узлов рефлексии/construction/pattern не добавлено.
- `[pg]` работал только с отдельной тестовой БД (`griga_v01_test` vs рабочая `griga_v01`), остатков `pre1`/временных пользователей 0.

## Артефакты pre-Phase 1

- `00-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`
- `10-stepa-plan.md`, `13-dasha-requirements.md`
- `20-anton-report.md` (реализация 2/4/5, 17 083 байта)
- `22-dasha-report.md` (приёмка, 11/11 PASS, 37 507 байт)
- `99-final-report.md` — этот файл

## Изменения в рабочем дереве (не закоммичены)

- Новые: `griga/interfaces/reflect_cli.py`, `tests/test_pre1_reflect_cli.py`, `tests/test_pre1_pg_delete_events.py`
- Изменённые: `griga/interfaces/cli.py`, `griga/interfaces/agent.py`, `tests/test_m13_events.py`, `tests/test_m16_context.py`
- Также untracked — новые артефакты `bug-reports/pre-phase1/`. Вне индекса по-прежнему 17 удалённых `bug-reports/*.md` и личный `docs/то что должно получиться в итоге.txt`; `main`, тег, baseline, `.env`, docs не тронуты.

## Замечания приёмки (не блокируют)

- Д-01 (низкий): **исправлен после приёмки** — неиспользуемый импорт `pytest` удалён из `tests/test_pre1_reflect_cli.py`; `pyflakes` по файлам 2/4/5 — 0.
- З-02: `git diff` показывает удаления 17 файлов и 4 изменённых файла; `check_all.py` с системным Python может ругаться на версии vulture/pyflakes — через `.venv\Scripts\python.exe` CHECK OK.
- З-03: `/reflect help`/неизвестная подкоманда в легаси/`enabled=false` дают guard-сообщение (по плану §1.2).
- З-04 (известное ограничение, принято): `[pg]`-тест использует приватный `storage._cursor()` и `init_schema()` на тестовой БД; без fallback/`truncate_all`; закрыть в Phase 1 при переработке pg-тестов.

## Статус Phase 1

**Разблокирована по критериям 2/4/5, но неформально закрыта до закрытия пунктов 3 (живые доки) и 6 (ADR 0.2–0.9) пользователем, а также коммита/пуша 2/4/5 по команде пользователя.** Baseline `09b0c2a9…` не перезаписан, рабочая БД не менялась.
