# 23-anton-fix-report.md — Отчёт Антона об исправлении Д-1 и Д-2 (блок 0.3)

- **Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `79bdea4`; `main`/`origin/main` = `985463a`.
- **Основание:** `22-dasha-report.md` §4 (Дефекты и расхождения Д-1, Д-2); решение лида (заморозка часов для `--check` baseline без перезаписи снимка; минимальный backfill метаданных 4 узлов Даши штатной миграцией 0.2 со свежим бэкапом).
- **Коммитов/пуша нет.** `.env` не читался; `git add -A/.`, `commit -a`, `restore .`, `checkout -- .`, `stash`, `clean` не использовались; `SessionMeta` не трогает `scope`/`origin`/ACL; код 0.3 (`scope`/`origin`/ACL) не изменялся.

## 1. Д-1 — `capture_regression_baseline.py --check`

### Причина
Baseline снят 29.12.2026 (`14-regression-baseline.json`, `created_at=2026-12-29T13:11:51+00:00`). Прогон 30.12.2026 брал системную дату, поэтому относительные даты («сегодня»/«вчера») в нормализованных объектах фактов реплик 2 и 18 менялись (`..._2026-12-29` → `..._2026-12-30`), и `struct_sha256` этих реплик расходился со снимком. `response_sha256` всех 25 реплик совпадали, `allowed=25`, pytest 9 passed. Регрессии логики 0.3 нет — зависимость от даты прогона была и до неё.

### Внесённые изменения
Файл: `bug-reports/phase0-01/tools/capture_regression_baseline.py` (единственный изменённый файл кода/скриптов).
- `run_turns(fixed_dt: datetime | None = None)`: при переданном `fixed_dt` создаётся `PerceptionParser(config, clock=lambda: fixed_dt)` и передаётся в `Dialogue(..., parser=parser, learning=False)`; без `fixed_dt` поведение прежнее (системные часы).
- В `main()` при `--check` сначала проверяется наличие снимка (сообщение `CHECK FAIL: снимок отсутствует...` прежнее) и читается сохранённый `14-regression-baseline.json`; дата берётся из его `created_at` (`datetime.fromisoformat`, naive дополняется UTC) и передаётся в `run_turns(fixed_dt=...)`. При некорректном `created_at` — `CHECK FAIL`.
- Без `--check` свежий снимок снимается как раньше — на системном времени.
- Baseline-файлы `14-regression-baseline.json` и `14-regression-baseline.md` не перезаписывались и не изменились.

### Проверка
```
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f (нормализованный JSON без created_at; стабилен между запусками)
raw_json_sha256=72855a1bd3770322ec087ec012ac8824c8956c6e7124b66b8b3cfd4aa24debbc (свежий JSON с created_at; меняется от запуска к запуску)
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
EXIT=0
```
`git diff -- bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md` — пусто.

## 2. Д-2 — backfill метаданных 4 узлов Даши (`migrate_0_2.py`)

### Причина
4 узла в подграфе Даши (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`), созданные 30.12.2026 15:15–15:21 до работ 0.3, имели `scope=NULL, origin=NULL`; `migrate_0_2.py --check` падал с `nodes have NULL scope/origin`. Это единственные NULL-узлы в БД.

### Шаги и результат
1. **Свежий бэкап:** `.\.venv\Scripts\python.exe scripts\migrate_0_2.py --backup` → `BACKUP OK`.
   - Манифест: `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\manifest.json`, sha256 `68b568632b8509b3a70dfd554435e9437038c40eeeb2ea1dcef34433d31d2114`, `created_at=2026-12-30T13:11:26.705350+00:00`.
   - Файл данных: `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\0.2-20261230T131126Z.json`, 3140850 байт, sha256 `c242a920f15bb7ea78d3002f7d0cbf266d254055956a2e5626548e186aa1825b`.
   - Состояние на бэкапе: `totals users=3, nodes=999, edges=1093, graph_events=2944; dasha 18/6`.
2. Исходные байты отслеживаемого `bug-reports/phase0-02/11-migration-apply.json` сохранены (sha256 `5b66660b6853a973ae6a342f2270356e2436211e3d07014330edec88036dc674`). `--dry-run` **не запускался**.
3. **Применение:** `.\.venv\Scripts\python.exe scripts\migrate_0_2.py --apply --backup-file C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\manifest.json` → `APPLY OK`, exit 0.
   - `before`/`after`: `users=3, nodes=999, edges=1093, graph_events=2944` (без изменений).
   - `applied`: `nodes=4, edges=0, graph_events=0`.
   - `check.ok=true`, `violations=[]`, `dasha 18/6`.
   - Обновлённые узлы (`scope='user'`, `origin='legacy'`):
     - `эпизод_5fa342c51f274b93935178dfa8d0c765` (event, id `44dd5240-2983-448c-9f6c-c9313f10d4b4`);
     - `рефлексия_5fa342c51f274b93935178dfa8d0c765` (event, id `d816ef41-6488-4ad6-87a5-2a600e390def`);
     - `проект` (concept, id `53f0661b-8fe5-449a-9626-cbf2d345ceb3`);
     - `граф` (concept, id `e678d450-4442-4a02-a2d8-29d8a147b9a3`).
4. Исходное содержимое `bug-reports/phase0-02/11-migration-apply.json` восстановлено (sha256 после восстановления `5b66660b6853a973ae6a342f2270356e2436211e3d07014330edec88036dc674`); `11-migration-dryrun.json` не изменён (sha256 `864045348efff4ee8f358aaa054a1bc7f05f5d719d92854e3c6e811676cffa63` до и после). `git status --porcelain -- bug-reports/phase0-02` пуст.
5. **Проверка:** `.\.venv\Scripts\python.exe scripts\migrate_0_2.py --check` → `CHECK OK`, exit 0:
   ```json
   {"ok": true, "violations": [], "info": {"events_without_owner": 2407, "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}
   ```
   Примечание по наблюдению Даши (`2406/2875` против `2405/2874` у Антона): сейчас `events_without_owner=2407`, `events_without_scope=2876`; счётчики растут из-за событий, создаваемых прогонами/тестами между проверками, на графы и на `ok` не влияют.

### SQL-сверка после миграции
```
dasha_nodes 18
dasha_edges 6
dasha_edge_scopes [('session', 1), ('user', 5)]
user_nodes 200
user_edges 258
total_null_nodes 0
total_null_edges 0
dasha_null_nodes []
fixed_nodes: 4 узла выше — scope='user', origin='legacy'
```
`python -m griga users` — три профиля: `пользователь`, `Саша`, `Даша`.

## 3. Обязательные проверки после фиксов

| Проверка | Результат |
|---|---|
| `pytest -q -o addopts=` | **1281 passed, 6 skipped, 0 failed** (80.51s; без новых поломок) |
| `pytest tests/test_m45_dialog_regression.py -o addopts= -q` | **9 passed** |
| `capture_regression_baseline.py --check` | **CHECK OK**, exit 0; `total=25 allowed=25 failed=0 pytest_passed=9` |
| `pyflakes griga scripts` | новых ошибок нет; 4 известных `imported but unused`: `forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType` (exit=1 — как до 0.3) |
| `map_llm_traces.py --check` | **CHECK OK** (`csv_rows=1661`, sha256 `713d7956...`) |
| `triage_debt.py --check` | **CHECK OK** (`rows=130`, sha256 `688285b2...`) |
| `collect_dead_code.py --check` | **CHECK OK** (`items=90`, sha256 `61af5bc2...`) |
| `scripts/migrate_0_2.py --check` | **CHECK OK**, exit 0 (`dasha: 18/6`) |
| `pytest -m pg -q -o addopts=` | **2 passed, 1285 deselected** |
| `git diff --cached --name-only` | пусто |
| `git rev-parse main origin/main` | оба `985463a` |
| `git status --porcelain` | только ожидаемые файлы 0.3, изменённый `bug-reports/phase0-01/tools/capture_regression_baseline.py` и untracked `bug-reports/phase0-03/` (включая этот отчёт); 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве, не в индексе; личный txt в `docs/` не тронут |

## 4. Остаточное ограничение (для 0.4)
Код `scope`/`origin`/ACL в 0.3 не изменялся. Корневая причина появления `scope=NULL, origin=NULL` у новых узлов, создаваемых вне штатной миграции 0.2 (например, при работе приложения до/вне backfill), не устранена: миграция 0.2 лишь backfill-ит уже существующие узлы, а новые узлы, создаваемые в обход проставляющих `scope/origin` путей, снова могут оказаться с NULL. Требуется отдельная задача 0.4: проставлять `scope`/`origin` при создании узлов (единая точка создания / дефолты + проверка), не полагаясь на ручной backfill.

## 5. План коммита (коммитит лид; Антон не коммитил)
Предлагается добавить к плану из `20-anton-report.md` §5 два коммита:
1. `fix(0.1): freeze baseline --check clock to snapshot created_at` — `bug-reports/phase0-01/tools/capture_regression_baseline.py`.
2. `docs(0.3): Anton fix report for Д-1/Д-2` — `bug-reports/phase0-03/23-anton-fix-report.md`.

Данные PostgreSQL (backfill 4 узлов Даши) в git не входят; бэкап лежит вне репозитория в `%TEMP%\griga\backup-0.2\`.

## 6. Открытые вопросы
- Нет блокирующих. Остаётся открытым ограничение §4 (NULL `scope/origin` у новых узлов — задача 0.4) и ранее зафиксированные вопросы 0.3 (`DEBT-101`, отсутствие планировщика `idle_check_interval_seconds`, адаптеров `api`/`telegram`, ADR 0.3 пишет пользователь).
