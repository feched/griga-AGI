# 24-dasha-recheck-report.md — Повторная приёмка блока 0.3 после фиксов Д-1 и Д-2

- **Автор:** Даша, тестировщик Griga AGI.
- **Дата:** 30.12.2026.
- **Ветка:** `foundation`, HEAD `79bdea4`; `main`/`origin/main` = `985463a`; коммитов/пуша нет.
- **Основание:** `23-anton-fix-report.md` (исправления Д-1 и Д-2), `22-dasha-report.md` §4, `21-dasha-scenarios.md`, `03-brief-dasha.md`, `13-dasha-requirements.md`.
- **Ограничения соблюдены:** код/тесты/скрипты не правились; `git add`/`stash`/`restore` не использовались; `migrate_0_2.py` запускался только с `--check` (`--apply`/`--backup`/`--dry-run` не запускались); в граф Даши узлы/рёбра не добавлялись (только чтение/SQL-считать); `.env` не читался; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не трогались.
- **Итог:** **ТС-01…ТС-09 — PASS повторно (без регрессии); ТС-10 — PASS после фиксов.** **0.3 — ПРИНЯТ.**

## Сводная таблица ТС

| ТС | PASS/FAIL | Факт | Доказательство (команда / вывод / файл / строка) |
|---|---|---|---|
| ТС-01 Контракт `SessionMeta`/`SessionBudget`/`Channel` | **PASS (повторно)** | Код и тесты 0.3 не менялись после 22-отчёта; тесты контракта зелёные в полном прогоне | `pytest -q -o addopts=` → `1281 passed, 6 skipped`; сбор 7 файлов 0.3 → `58 tests collected`; `griga/session/models.py`, `tests/test_0_3_session_meta.py` (не менялись: в `git status` нет `M` для них) |
| ТС-02 `TimeProvider` | **PASS (повторно)** | Без изменений; тесты провайдера/таймлайна зелёные в полном прогоне | `pytest -q -o addopts=` → `1281 passed, 6 skipped`; `tests/test_0_3_time_provider.py`, `tests/test_m19_timeline.py` |
| ТС-03 `SessionRegistry` | **PASS (повторно)** | Без изменений; `[pg]`-тесты выполнены, не skip | `pytest -m pg -q -o addopts=` → `2 passed, 1285 deselected in 0.99s`; `tests/test_0_3_session_registry.py` |
| ТС-04 `ResourceManager` + `user_quotas` + `resource_pool` | **PASS (повторно)** | Без изменений; `resource_pool` `global` = `slots_limit=16, slots_used=0, disk_limit_mb=4096.0, disk_used_mb=0.0`; `user_quotas_total 0`; `[pg]` → `2 passed` | `pytest -q -o addopts=` → `1281 passed`; SQL: `resource_pool [('global', 16, 0, 4096.0, 0.0)]`, `user_quotas_total 0`; `-m pg` → `2 passed` |
| ТС-05 Конфиг `[sessions]` / `SessionConfig` | **PASS (повторно)** | Без изменений; `config.toml` в `git status` — ожидаемое изменение 0.3, тесты конфига зелёные | `pytest -q -o addopts=` → `1281 passed`; `tests/test_0_3_config.py`, `tests/test_config.py` |
| ТС-06 Прокидывание `SessionMeta` | **PASS (повторно)** | Без изменений; интеграционные тесты зелёные; временных пользователей/сессий не осталось | `pytest -q -o addopts=` → `1281 passed`; SQL: `sessions_total 0`, `user_quotas_total 0`; `users` — три профиля |
| ТС-07 Запрет прямых чтений | **PASS (повторно)** | Без изменений; `tests/test_0_3_no_direct.py` зелёный в полном прогоне | `pytest -q -o addopts=` → `1281 passed, 6 skipped`; `58 tests collected` по 7 файлам 0.3 |
| ТС-08 ADR-вход и документы | **PASS (повторно)** | Документы `10,11,12,13,20,21,22,23` на месте; ADR 0.3 по-прежнему пишет пользователь (ожидаемо отсутствует) | `bug-reports/phase0-03/` (файлы 00…13, 20, 21, 22, 23, 99 + этот 24); `12-adr-input.md` не менялся |
| ТС-09 Тесты 3.8 | **PASS (повторно)** | Собрано 58 тестов 0.3; все зелёные; `[pg]` выполнены, не skip | `pytest ... --collect-only -q -o addopts=` → `58 tests collected in 0.30s`; `pytest -q -o addopts=` → `1281 passed, 6 skipped, 0 failed`; `-m pg` → `2 passed, 1285 deselected` |
| ТС-10 Регрессия и гигиена | **PASS (после фиксов Д-1 и Д-2)** | `pytest` 1281/6/0; 25 реплик 9 passed; baseline `--check` **CHECK OK** exit 0, baseline-файлы не изменены; `pyflakes` 4 известных; все `--check` 0.1 `CHECK OK`; `migrate_0_2.py --check` **CHECK OK** exit 0 (`dasha 18/6`); `[pg]` 2 passed; графы Даша 18/6 (5 user + 1 session), «пользователь» 200/258, NULL 0/0; git-гигиена соблюдена | см. §1–§3 ниже |

## 1. Фактические проверки ТС-10

### 1.1 Полный pytest
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1281 passed, 6 skipped, 12216 warnings in 77.91s (0:01:17)
PYTEST_EXIT=0
```
Ожидание (1281 passed, 6 skipped, 0 failed) выполнено; без новых поломок относительно приёмки 22.

### 1.2 25 реплик M45
```
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q
9 passed, 36 warnings in 3.57s
M45_EXIT=0
```

### 1.3 `capture_regression_baseline.py --check` (Д-1)
```
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f (нормализованный JSON без created_at; стабилен между запусками)
raw_json_sha256=9b9fe8d3238b4894e895311f4cd6f70612e14b446a95ed9bfa41549a5b95fe97 (свежий JSON с created_at; меняется от запуска к запуску)
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
EXIT=0
```
- Baseline-файлы не изменены: `git diff -- bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md` — пусто (также `git diff --stat -- ...` пуст).
- Поведение при ошибке/отсутствии снимка сохранено (проверено фактически и по коду):
  - Фактически: `capture_regression_baseline.py --check --out <несуществующий> --md <несуществующий>` → `CHECK FAIL: снимок отсутствует, сначала запустите без --check`, `EXIT=1`.
  - По коду (`bug-reports/phase0-01/tools/capture_regression_baseline.py`): отсутствие снимка → строки 426–428 `CHECK FAIL ... return 1`; некорректный `created_at` → строки 431–435 `CHECK FAIL ... return 1`; расхождения `response_sha256`/`struct_sha256`/JSON/md → строки 465–503 `failures` → `CHECK FAIL ... return 1`; `CHECK OK` печатается только при пустом `failures` (строки 504–506).
- Фикс: `run_turns(fixed_dt=...)` (строки 150–183) и чтение `created_at` снимка в `main()` при `--check` (строки 422–437) — реализованы как описано в `23-anton-fix-report.md`.

### 1.4 `scripts/migrate_0_2.py --check` (Д-2)
```
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --check
{
  "ok": true,
  "violations": [],
  "info": {
    "events_without_owner": 2407,
    "events_without_scope": 2876,
    "dasha": {
      "nodes": 18,
      "edges": 6
    }
  }
}
CHECK OK
EXIT=0
```
Запускался только `--check`; `--apply`/`--backup`/`--dry-run` не запускались.

### 1.5 SQL-сверка графов и метаданных (PostgreSQL, только чтение)
```
dasha_nodes 18
dasha_edges 6
dasha_edge_scopes [('session', 1), ('user', 5)]
user_nodes 200
user_edges 258
total_null_nodes 0
total_null_edges 0
fixed_node ('граф', 'concept', 'user', 'legacy', 'e678d450-4442-4a02-a2d8-29d8a147b9a3')
fixed_node ('проект', 'concept', 'user', 'legacy', '53f0661b-8fe5-449a-9626-cbf2d345ceb3')
fixed_node ('рефлексия_5fa342c51f274b93935178dfa8d0c765', 'event', 'user', 'legacy', 'd816ef41-6488-4ad6-87a5-2a600e390def')
fixed_node ('эпизод_5fa342c51f274b93935178dfa8d0c765', 'event', 'user', 'legacy', '44dd5240-2983-448c-9f6c-c9313f10d4b4')
dasha_null_nodes 0
dasha_null_edges 0
sessions_total 0
user_quotas_total 0
resource_pool [('global', 16, 0, 4096.0, 0.0)]
users [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'), ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'), ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
```
- У Даши 18 узлов / 6 рёбер (5 `scope=user`, 1 `scope=session`), NULL scope/origin — 0 (узлы и рёбра).
- 4 узла Даши (`эпизод_5fa...`, `рефлексия_5fa...`, `проект`, `граф`) имеют `scope=user, origin=legacy`, id совпадают с 23-отчётом.
- Граф «пользователь»: 200 узлов / 258 рёбер — не изменён.
- `python -m griga users` — три профиля: `пользователь`, `Саша`, `Даша`.
- Новых временных пользователей/сессий не осталось (`sessions_total 0`, `user_quotas_total 0`).

### 1.6 `pyflakes griga scripts`
```
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
PYFLAKES_EXIT=1
```
Новых ошибок нет; те же 4 известных `imported but unused`, что и в 22/23-отчётах.

### 1.7 `--check` скриптов 0.1
- `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba` (exit 0);
- `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1` (exit 0);
- `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03` (exit 0);
- `capture_regression_baseline.py --check` → `CHECK OK` (см. §1.3, exit 0).

### 1.8 `[pg]`-тесты
```
.\.venv\Scripts\python.exe -m pytest -m pg -q -o addopts=
2 passed, 1285 deselected in 0.99s
PG_EXIT=0
```

## 2. Вердикт по дефектам

### Д-1 — `capture_regression_baseline.py --check` → **ЗАКРЫТ (PASS)**
- Причина (дата прогона) устранена заморозкой часов на `created_at` снимка при `--check`.
- Фактически: `CHECK OK`, exit 0, `total=25 allowed=25 failed=0 pytest_passed=9`.
- Baseline `14-regression-baseline.json`/`.md` не перезаписаны и не изменены (`git diff` пуст).
- Негативная проверка: при отсутствии снимка — `CHECK FAIL`, exit 1; по коду также `CHECK FAIL` при некорректном `created_at` и при любом расхождении реплик/JSON/md.
- Замечаний нет.

### Д-2 — `scripts/migrate_0_2.py --check` (4 узла Даши с NULL scope/origin) → **ЗАКРЫТ (PASS)**
- Backfill выполнен штатной миграцией 0.2 (со свежим бэкапом вне репозитория; `--apply`/`--backup` Дашей не запускались).
- Фактически: `CHECK OK`, exit 0, `violations=[]`, `dasha: {nodes: 18, edges: 6}`, `events_without_owner=2407`, `events_without_scope=2876`.
- SQL: у Даши 18/6 (5 `user` + 1 `session`), NULL узлов/рёбер 0/0; 4 узла (`эпизод_5fa...`, `рефлексия_5fa...`, `проект`, `граф`) имеют `scope=user, origin=legacy`; «пользователь» 200/258 не изменён; три профиля.
- Расхождение счётчиков `events_without_owner/scope` (2406/2875 → 2407/2876) объяснено в 23-отчёте (активность/тесты между прогонами) и на `ok`/графы не влияет.
- Остаточное ограничение 23-отчёта §4 (NULL `scope/origin` у новых узлов вне штатной миграции — задача 0.4) принято к сведению, блокером 0.3 не является.
- Замечаний нет.

## 3. Git-гигиена (фактически)

- `git status --porcelain`:
  - 17 удалённых `bug-reports/*.md` (`bug-reports/README.md`, `bug-001…bug-015`, `bug-020`) — ` D` в рабочем дереве, в индексе отсутствуют;
  - `M bug-reports/phase0-01/tools/capture_regression_baseline.py` — единственный изменённый файл скрипта (фикс Д-1);
  - ожидаемые изменения 0.3: `config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/agent.py`, `griga/interfaces/cli.py`, `griga/learning/episode.py`, `griga/perception/deep_parser.py`, `griga/perception/parser.py`, `griga/perception/timeutil.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/storage/schema.sql`, `griga/thinking/spreader.py`, `pyproject.toml`;
  - untracked: `bug-reports/phase0-03/`, `griga/session/`, `tests/test_0_3_*.py` (7 файлов), личный `docs/то что должно получаться в итоге.txt` — не в индексе.
- `git diff --cached --name-only` — пусто (ничего не застейджено).
- `git rev-parse main origin/main HEAD` → `main` = `origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85` (`985463a`), HEAD = `79bdea4e4f96ea45f1c3dd0ee2042aab7aab584c` (`79bdea4`).
- Ветка `foundation`; коммитов/тегов/веток Даша не создавала; `.env` не читалась; 17 удалённых и личный txt не тронуты.

## 4. Итог

- Повторная приёмка: ТС-01…ТС-09 — **PASS** (без регрессии, 58 тестов 0.3 и полный прогон зелёные); ТС-10 — **PASS** после исправлений.
- Д-1 — **закрыт**; Д-2 — **закрыт**. Новых дефектов не выявлено; шагов воспроизведения для Антона нет.
- Остаточные ограничения (не блокируют 0.3): задача 0.4 — проставлять `scope`/`origin` при создании узлов (23-отчёт §4); ранее зафиксированные вопросы 0.3 (`DEBT-101`, планировщик `idle_check_interval_seconds`, адаптеры `api`/`telegram`, ADR 0.3 пишет пользователь).

**0.3 — ПРИНЯТ.**
