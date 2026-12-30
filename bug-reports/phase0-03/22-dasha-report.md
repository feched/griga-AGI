# 22-dasha-report.md — Отчёт о приёмке блока 0.3 «Контракт метаданных сессии»

- **Автор:** Даша, тестировщик Griga AGI.
- **Дата:** 30.12.2026.
- **Ветка:** `foundation`, HEAD `79bdea4`; `main`/`origin/main` = `985463a`; `v0.10.1` → `518569c` (коммитов/тегов/веток при приёмке не создавалось).
- **Связанные файлы:** `21-dasha-scenarios.md` (тест-кейсы), `20-anton-report.md`, `13-dasha-requirements.md`.
- **Итог:** ТС-01…ТС-09 — **PASS**; **ТС-10 — FAIL** (подтверждены 2 известных Антону расхождения: `capture_regression_baseline.py --check` и `migrate_0_2.py --check`). Дефекты 0.3 в коде/тестах не выявлены; оба FAIL — внешние/предсуществующие артефакты, зафиксированы для решения лида/Антона.

## Сводная таблица

| ТС | PASS/FAIL | Факт | Доказательство (команда / вывод / файл / строка) |
|---|---|---|---|
| ТС-01 Контракт `SessionMeta`/`SessionBudget`/`Channel` | **PASS** | `Channel` — `StrEnum`, 5 значений (`cli`, `agent`, `api`, `telegram`, `test`), `Channel("other")` и `SessionMeta(channel="other")` → `ValueError("unknown channel 'other'")`; поля и `frozen=True` верны; `is_idle`/`slots_free`/`disk_free_mb` — свойства (не поля), значения 3 и 499.5; валидация пустого id/naive/отрицательных/used>limit работает; легаси-мета `Channel.TEST` + нулевой бюджет | `pytest tests/test_0_3_session_meta.py -q -o addopts=` (зелёный в составе 58 passed); фактический вывод скрипта: `channels [('CLI','cli',True),…]`, `meta_fields [... "idle_threshold_seconds"]`, `budget_fields ['slots_limit','slots_used','disk_limit_mb','disk_used_mb']`, `budget_free 3 499.5`, `frozen_ok`, ошибки `session_id must be a non-empty string` / `timestamp must be timezone-aware` / `unknown channel 'other'`; `griga/session/models.py:23-198` |
| ТС-02 `TimeProvider` | **PASS** | `SystemTimeProvider` возвращает aware UTC (`UTC`, offset `0:00:00`); `FakeTimeProvider` start/advance/set работает, negative/naive → `ValueError`; `legacy_session_meta(clock=fake)` даёт `timestamp=fake.now()`; `time.time` замокан — ошибок нет; `griga/time/` отсутствует (`Test-Path` → `False`); `parser.py:1135,1139`, `timeutil.py:27,29`, `episode.py:27,29` используют `SystemTimeProvider`; `test_m19_timeline.py` зелёный | `pytest tests/test_0_3_time_provider.py tests/test_m19_timeline.py -q -o addopts=` → `13 passed`; вывод: `fake_now 2026-05-01T10:00:00+00:00`, `fake_advance 2026-05-01T10:01:30+00:00`, `legacy Channel.TEST ... False`, `system_tz UTC 0:00:00`; `Test-Path griga\time` → `False`; `Select-String ... SystemTimeProvider` |
| ТС-03 `SessionRegistry` | **PASS** | DDL `sessions` подтверждён фактически (8 колонок, индексы `idx_sessions_owner_started`, `idx_sessions_status_activity`, CHECK `channel IN (...)`, CHECK `status IN ('open','closed')`, FK `owner_id`); `is_idle`/статуса `idle` нет; методы/кэш/refresh/перезапуск Memory и `[pg]` работают; `Dialogue.turn` обновляет `last_activity_at`; `SessionEpisode` не дублируется: узел `NodeType.EVENT`, `kind='session_episode'`, `session_id='ep-sess'`, совпадает с `sessions.session_id`; ходы не копируются | `pytest tests/test_0_3_session_registry.py -q -o addopts=` (в составе 58 passed); `pytest -q -o addopts= -m pg` → `2 passed, 1285 deselected`; SQL: `sessions [('session_id','text'),…,('metadata','jsonb')]`, `sessions_indexes ['idx_sessions_owner_started','idx_sessions_status_activity','sessions_pkey']`, `sessions_status_check CHECK (status = ANY (ARRAY['open','closed']))`; фактический вывод: `episode_node … NodeType.EVENT session_episode ep-sess`, `sessions_row_keys ['channel','closed_at','last_activity_at','metadata','owner_id','session_id','started_at','status']` |
| ТС-04 `ResourceManager` + `user_quotas` + `resource_pool` | **PASS** | DDL и CHECK `used <= limit` созданы; `resource_pool.global` = `slots_limit=16, disk_limit_mb=4096.0, used=0`; `acquire`/`release`, раздельный лимит/использование, отказ `user:slots`/`user:disk`, компенсация пула, backfill, clamp на 0, sync пула из конфига — зелёные; `[pg]` атомарный тест прошёл; CLI при квоте 0 вернул rc=2 и не создал сессию; runtime-mock диска зелёный | `pytest tests/test_0_3_resource_manager.py -q -o addopts=` (в составе 58 passed); `-m pg` → `2 passed`; SQL: `resource_pool [{'pool_id':'global','slots_limit':16,'slots_used':0,'disk_limit_mb':4096.0,'disk_used_mb':0.0}]`, CHECK `chk_user_quotas_slots CHECK (slots_used <= slots_limit)`, `chk_resource_pool_disk CHECK (disk_used_mb <= disk_limit_mb)`; CLI smoke временного пользователя: вывод `Недоступно: quota exceeded: user:slots ...`, `QUOTA_CLI_EXIT=2`, `sessions_for_quota_user 0` |
| ТС-05 Конфиг `[sessions]` / `SessionConfig` | **PASS** | `config.toml` строки 89–98 содержат `[sessions]` с 6 ключами и дефолтами; `SessionConfig` frozen, `Config.sessions` присутствует; отсутствие секции → дефолты; 6 невалидных кейсов → `ValueError`; порог из конфига влияет на `registry.idle()`; `tests/test_config.py` зелёный | `pytest tests/test_0_3_config.py tests/test_config.py -q -o addopts=` → зелёные (вместе с `test_m19_timeline.py`: `13 passed`); вывод `Select-String config.toml`: `idle_threshold_seconds = 1800.0`, `idle_check_interval_seconds = 60.0`, `default_slots_limit = 4`, `default_disk_limit_mb = 512.0`, `global_slots_limit = 16`, `global_disk_limit_mb = 4096.0`; `griga/config.py:137-145,160,200,294-313,362-383` |
| ТС-06 Прокидывание `SessionMeta` | **PASS** | `cli.py` создаёт `SessionMeta(channel=Channel.CLI)`, `agent.py` — `Channel.AGENT`; `/user` закрывает старую сессию (`registry.close`) и создаёт новую; CLI smoke временного пользователя: ответ получен, exit=0, в `sessions` строка `channel='cli'`, `status='closed'`, `closed_at` заполнен, квота освобождена (`slots_used=0`); легаси-диалог работает (`Channel.TEST`, нулевой бюджет); mismatch → `ValueError`; graph/spreader/parser/deep_parser принимают мету; глобалов/`ContextVar` нет; временный пользователь полностью удалён | `pytest tests/test_0_3_integration.py -q -o addopts=` (в составе 58 passed); `Select-String cli.py/agent.py` (строки создания меты и release/close); фактический CLI smoke: `Гриша: Запомнил: ты любишь яблоко.`, `CLI_EXIT=0`, SQL `sessions [{'channel':'cli','status':'closed',...}]`, `quota … slots_used 0`; после очистки `user_left 0, nodes_left 0, edges_left 0, sessions_left 0, quota_left 0`; проверка `ContextVar=False module_SESSION_META=False` по 5 файлам |
| ТС-07 Запрет прямых чтений | **PASS** | Статический скан: 0 нарушений; allowlist-попадания только в разрешённых файлах (7 строк, включая реализацию `time_provider.py`); логика сканера на синтетике ловит нарушение вне allowlist; импорт `Channel` только из `griga.session`/`griga.interfaces`; runtime-mock `os.statvfs`/`shutil.disk_usage` зелёный | `pytest tests/test_0_3_no_direct.py -q -o addopts=` (в составе 58 passed); фактический скан: `VIOLATIONS= 0`, `ALLOWLIST_HITS= 7` (`edge_service.py:650`, `reflection.py:734`, `logger.py:33`, `time_provider.py:4,25`, `memory.py:215`, `snapshot.py:173`); синтетика: `clean []`, `bad ['griga/bad.py:1: datetime.now(']`, `allow []`; `test_runtime_no_disk_or_clock_reads_and_fake_time` — PASS |
| ТС-08 ADR-вход и документы | **PASS** | `12-adr-input.md` содержит поля/правила/альтернативы/ограничения, таблицу «кто заполняет/читает/при отсутствии», вычисляемые свойства, enum, `TimeProvider`, `SessionRegistry`, `ResourceManager`, `[sessions]`, синхронизацию с 0.2; явно зафиксировано «ADR пишет пользователь» (строка 3); документы `10,11,12,13,20` на месте, `20` заполнен; ADR 0.3 в `docs/adr/` отсутствует, что ожидаемо; открытые вопросы §10 зафиксированы | `Get-ChildItem bug-reports\phase0-03 -Name` (10 файлов `00…13,20,99` до записи 21/22); `Select-String 12-adr-input.md` (выдержки: `ADR пишет **пользователь**`, `SessionMeta`, `SessionBudget`, `Channel`, `TimeProvider`, `SessionRegistry`, `ResourceManager`, `[sessions]`, `0.2`); `Get-ChildItem docs\adr -Name` — файла ADR 0.3 нет; `10-stepa-plan.md` §10 |
| ТС-09 Тесты 3.8 | **PASS** | Собрано и пройдено 58 тестов 0.3; все 8 пунктов DoD §3.8 покрыты и зелёные; `[pg]`-тесты реально выполнены (2 passed), не skip | `pytest tests/test_0_3_*.py --collect-only` → `58 tests collected`; прогон 7 файлов → `58 passed, 264 warnings in 4.16s`; `-m pg` → `2 passed, 1285 deselected in 0.64s`; таблица сопоставления в `21-dasha-scenarios.md` (ТС-09) |
| ТС-10 Регрессия и гигиена | **FAIL** | Полный pytest `1281 passed, 6 skipped, 0 failed` (+58 к 1223/6); 25 реплик `9 passed`, `total=25 allowed=25 failed=0`; **baseline `--check` → CHECK FAIL (реплики 2, 18, `struct_sha256`)**; `pyflakes` — 4 `imported but unused` (3 известных + `scripts/demo_validation.py`, до 0.3); 0.1-скрипты все `CHECK OK`; **`migrate_0_2.py --check` → CHECK FAILED (`nodes have NULL scope/origin`, 4 узла Даши)**; графы: Даша `18/6` (5 user, 1 session) до/после, «пользователь» `200/258` без изменений; три профиля; git-гигиена соблюдена | `pytest -q -o addopts=` → `1281 passed, 6 skipped, 0 failed in 77.29s`; `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed`; `capture_regression_baseline.py --check` → `total=25 allowed=25 failed=0 pytest_passed=9` + `CHECK FAIL: реплика 2/18`, exit=1; `pyflakes griga scripts` → 4 строки; `map_llm_traces/triage_debt/collect_dead_code --check` → `CHECK OK`; `migrate_0_2.py --check` → `CHECK FAILED`, exit=1; SQL графов до/после; `git status --porcelain`, `git diff --cached --name-only` (пусто), `git rev-parse main origin/main` → оба `985463a` |

## 1. Фактические результаты по ТС

### ТС-01 — PASS
```
channels [('CLI', 'cli', True), ('AGENT', 'agent', True), ('API', 'api', True), ('TELEGRAM', 'telegram', True), ('TEST', 'test', True)]
Channel(bad) ValueError: unknown channel 'other'
meta_fields ['user_id', 'session_id', 'channel', 'timestamp', 'language', 'budget', 'last_activity_at', 'idle_threshold_seconds']
budget_fields ['slots_limit', 'slots_used', 'disk_limit_mb', 'disk_used_mb']
budget_free 3 499.5
frozen_ok
meta_bad empty -> session_id must be a non-empty string
meta_bad naive -> timestamp must be timezone-aware
meta_bad other -> unknown channel 'other'
```
Тесты: `tests/test_0_3_session_meta.py` (входит в общий прогон 58 passed). `legacy_session_meta` с fake clock → `Channel.TEST`, `SessionBudget(0,0,0.0,0.0)`, `is_idle=False`.

### ТС-02 — PASS
```
fake_now 2026-05-01T10:00:00+00:00
fake_advance 2026-05-01T10:01:30+00:00
legacy Channel.TEST 2026-05-01T10:01:30+00:00 SessionBudget(slots_limit=0, slots_used=0, disk_limit_mb=0.0, disk_used_mb=0.0) False
system_tz UTC 0:00:00
```
`pytest tests/test_0_3_time_provider.py tests/test_m19_timeline.py -q -o addopts=` → `13 passed`. `Test-Path griga\time` → `False`. `parser.py`: `self.clock = clock or SystemTimeProvider().now` (строка 1139); `timeutil.py:29`, `episode.py:29` — `SystemTimeProvider().now`.

### ТС-03 — PASS
- DDL фактически в PostgreSQL:
  - `sessions`: `session_id text`, `owner_id uuid`, `channel text`, `started_at timestamptz`, `last_activity_at timestamptz`, `closed_at timestamptz`, `status text`, `metadata jsonb`;
  - индексы: `idx_sessions_owner_started`, `idx_sessions_status_activity`, `sessions_pkey`;
  - ограничения: `sessions_channel_check CHECK (channel = ANY (ARRAY['cli','agent','api','telegram','test']))`, `sessions_status_check CHECK (status = ANY (ARRAY['open','closed']))`, `sessions_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL`;
  - колонки/статуса `idle` нет.
- `pytest tests/test_0_3_session_registry.py` — зелёный (Memory + `[pg]`). `-m pg` → `2 passed, 1285 deselected`.
- `SessionEpisode`: узел `эпизод_5f52dd81258a4fc4b79030f8ade881b7` имеет `node_type=NodeType.EVENT`, `metadata.kind='session_episode'`, `metadata.session_id='ep-sess'`; `sessions` строка для `'ep-sess'` имеет `status='closed'`, `metadata` содержит `started_at/language/budget/idle_threshold_seconds`, ключей с ходами нет (`sessions_row_keys ['channel','closed_at','last_activity_at','metadata','owner_id','session_id','started_at','status']`).

### ТС-04 — PASS
- DDL `user_quotas`/`resource_pool` и CHECK фактически подтверждены (см. выше и `22` SQL-выгрузку); `resource_pool` строка `'global'`: `slots_limit=16, slots_used=0, disk_limit_mb=4096.0, disk_used_mb=0.0`.
- `pytest tests/test_0_3_resource_manager.py` — зелёный; `-m pg` → `2 passed`.
- Фактический отказ CLI по квоте (временный пользователь `tmp03quota_8480bf2a`, `metadata={slots_limit:0,disk_limit_mb:0}`):
  ```
  Недоступно: quota exceeded: user:slots (owner=a4624e60-2e3a-4688-b241-d5c992b22898, slots=1, disk_mb=0.0)
  QUOTA_CLI_EXIT=2
  sessions_for_quota_user 0
  quota_rows 1
  nodes 0
  user_left 0
  ```
  Временный пользователь и его квота удалены (`user_left 0`).
- `test_runtime_no_disk_or_clock_reads_and_fake_time` зелёный.

### ТС-05 — PASS
Фактический `config.toml:89-98`:
```toml
[sessions]
idle_threshold_seconds = 1800.0
idle_check_interval_seconds = 60.0
default_slots_limit = 4
default_disk_limit_mb = 512.0
global_slots_limit = 16
global_disk_limit_mb = 4096.0
```
`tests/test_0_3_config.py` + `tests/test_config.py` зелёные (`13 passed` вместе с `test_m19_timeline.py` в отдельном прогоне; полный прогон включает все).

### ТС-06 — PASS
- `cli.py`: строки 205–221 (`SystemTimeProvider`, `resources.acquire(user.id, Channel.CLI, slots=1, disk_mb=0.0)`, `SessionMeta(... channel=Channel.CLI ...)`, `timestamp=now`), строки 294–297 (`resources.release`), закрытие через `finally`.
- `agent.py`: строки 362–376 (`Channel.AGENT`, `acquire`, `SessionMeta`), строки 480–502 (`/user`: новый `acquire`, `registry.close(meta.session_id)` строка 489, `resources.release` строки 493, новая мета `Channel.AGENT`), строка 566 (`registry.close(meta.session_id)` в завершении).
- CLI smoke временного пользователя `tmp03dasha_2178818c`: вывод `Гриша: Запомнил: ты любишь яблоко.`, `CLI_EXIT=0`; в `sessions`: `channel='cli'`, `status='closed'`, `closed_at` заполнен; `user_quotas.slots_used=0`; временный пользователь и 4 узла/1 ребро/5 graph_events/сессия/квота удалены (`user_left 0`).
- Проверка глобалов: `dialogue.py`, `graph.py`, `spreader.py`, `parser.py`, `deep_parser.py` — `ContextVar=False`, `module_SESSION_META=False`.
- `pytest tests/test_0_3_integration.py` зелёный.

### ТС-07 — PASS
Статический скан:
```
VIOLATIONS= 0
ALLOWLIST_HITS= 7
griga/graph/edge_service.py:650: "promoted_at": datetime.now(timezone.utc).isoformat(),
griga/learning/reflection.py:734: "timestamp": datetime.now().isoformat(),
griga/logger.py:33: started = datetime.now()
griga/session/time_provider.py:4: docstring ...
griga/session/time_provider.py:25: return datetime.now(timezone.utc)
griga/storage/memory.py:215: "created_at": datetime.now(),
griga/visualization/snapshot.py:173: generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
```
Синтетическая проверка логики сканера: `clean []`, `bad ['griga/bad.py:1: datetime.now(']`, `allow []`. `tests/test_0_3_no_direct.py` — зелёный в составе 58 passed.

### ТС-08 — PASS
- `12-adr-input.md`: строка 3 — `**Кто пишет ADR:** ... ADR пишет **пользователь** ... не ADR, а **вход/проект**`; §2 п.1–10 содержат `SessionMeta`, `SessionBudget`, `Channel`, `TimeProvider`, `SessionRegistry`, `ResourceManager`, `[sessions]`, прокидывание, запрет прямых чтений, синхронизацию с 0.2; §3 — таблица «Кто заполняет / кто читает / что при отсутствии»; §4 — альтернативы; §5 — ограничения.
- Документы `10`, `11`, `12`, `13`, `20` на месте; `20-anton-report.md` заполнен (файлы, DDL, проверки, план коммитов, ограничения).
- `docs/adr/` содержит ADR до `0051-reflection-v0.md`; отдельного ADR 0.3 нет — ожидаемо (его создаёт пользователь).
- Открытые вопросы §10 зафиксированы как известные, не блокирующие.

### ТС-09 — PASS
`58 tests collected`; прогон 7 файлов `tests/test_0_3_*.py` → `58 passed, 264 warnings in 4.16s`; `-m pg` → `2 passed, 1285 deselected`. Сопоставление пунктов DoD §3.8 с тестами приведено в `21-dasha-scenarios.md` (ТС-09).

### ТС-10 — FAIL
Фактические результаты:
1. `pytest -q -o addopts=` → `1281 passed, 6 skipped, 12216 warnings in 77.29s` (0 failed; до 0.3 — 1223 passed / 6 skipped; +58 новых тестов; старые тесты не менялись — в `git status` нет изменённых файлов `tests/` кроме новых).
2. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed, 36 warnings in 3.64s`.
3. `capture_regression_baseline.py --check`:
   ```
   total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
   json_sha256=e8a4181d89d74a3cc3c4b21277942cac1446761df4c361987725cde4fa41e0bf
   CHECK FAIL: реплика 2: struct_sha256 изменился
   CHECK FAIL: реплика 18: struct_sha256 изменился
   EXIT=1
   ```
   `allowed=True` ×25 (`allowed=25`), `failed=0`, `pytest_passed=9`; расходится только `struct_sha256` реплик 2 и 18. Baseline не перезаписывался (скрипт запускался только с `--check`; файл baseline в `git status` не изменён).
4. `pyflakes griga scripts` (exit=1):
   ```
   griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
   griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
   griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
   scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
   ```
   3 известных из 0.1/0.2 + существовавший до 0.3 `scripts/demo_validation.py` (файл не менялся); новых ошибок 0.3 нет.
5. `--check` скриптов 0.1:
   - `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 …` (exit=0);
   - `triage_debt.py --check` → `CHECK OK: rows=130 …` (exit=0);
   - `collect_dead_code.py --check` → `CHECK OK: items=90 …` (exit=0).
6. `scripts/migrate_0_2.py --check`:
   ```
   {
     "ok": false,
     "violations": ["nodes have NULL scope/origin"],
     "info": {
       "events_without_owner": 2406,
       "events_without_scope": 2875,
       "dasha": {"nodes": 18, "edges": 6}
     }
   }
   CHECK FAILED
   EXIT=1
   ```
7. `[pg]`-тесты: `2 passed, 1285 deselected in 0.64s` — новые тесты `sessions`/`user_quotas`/`resource_pool` и перезапуск реестра выполнены, не skip.
8. Графы (SQL до и после всех прогонов) и профили — см. §2.
9. Git-гигиена — см. §3.

**Причина FAIL:** пункты 3 и 6 не достигли требуемого `CHECK OK`. Это подтверждённые Антоном расхождения (см. §4), не вызванные приёмкой; решение — за лидом/Антоном.

## 2. Графы до и после приёмки (SQL)

До приёмки:
```
BEFORE
dasha_nodes 18
dasha_edges 6
dasha_edge_scopes [scope=session: 1, scope=user: 5]
user_nodes 200
user_edges 258
```
После всех прогонов и очистки временных пользователей:
```
AFTER dasha_nodes 18
AFTER dasha_edges 6
AFTER dasha_edge_scopes [{'scope': 'session', 'c': 1}, {'scope': 'user', 'c': 5}]
AFTER user_nodes 200
AFTER user_edges 258
sessions_total 0
user_quotas_total 0
resource_pool [{'pool_id': 'global', 'slots_limit': 16, 'slots_used': 0, 'disk_limit_mb': 4096.0, 'disk_used_mb': 0.0}]
```
`python -m griga users`:
```
a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [ru]
9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша  [ru]
d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша  [ru]
```
**Вывод:** граф Даши остался `18/6` (5 `scope=user`, 1 `scope=session`), граф «пользователь» — `200/258`; новых узлов/рёбер в графе Даши нет; временные пользователи (`tmp03dasha_2178818c`, `tmp03quota_8480bf2a`) удалены полностью.

## 3. Git-гигиена

- `git status --porcelain`: 17 удалённых `bug-reports/*.md` показаны как ` D` (рабочее дерево), в индексе отсутствуют; личный untracked `docs/то что должно получаться в итоге.txt` — `??`, в индексе отсутствует; присутствуют ожидаемые изменения 0.3 (`config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/agent.py`, `griga/interfaces/cli.py`, `griga/learning/episode.py`, `griga/perception/deep_parser.py`, `griga/perception/parser.py`, `griga/perception/timeutil.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/storage/schema.sql`, `griga/thinking/spreader.py`, `pyproject.toml`, `bug-reports/phase0-02/11-migration-dryrun.json`) и новые `griga/session/`, `tests/test_0_3_*.py`, `bug-reports/phase0-03/`.
- `git diff --cached --name-only` — пусто (ничего не застейджено).
- `git rev-parse main origin/main HEAD` → `985463ae54930f37b4c214bc2c44ab7726e57c85` (main), `985463ae54930f37b4c214bc2c44ab7726e57c85` (origin/main), `79bdea4e4f96ea45f1c3dd0ee2042aab7aab584c` (HEAD).
- Ветка `foundation`; тегов на HEAD нет; коммитов/веток/тегов Даша не создавала; `.env` не читалась.
- В рабочую копию добавлены только `bug-reports/phase0-03/21-dasha-scenarios.md` и `22-dasha-report.md` (не застейджены).

## 4. Дефекты и расхождения (для Антона; сама не исправляла)

### Дефект Д-1. `capture_regression_baseline.py --check` → `CHECK FAIL` по репликам 2 и 18
- **Где:** `bug-reports/phase0-01/tools/capture_regression_baseline.py` (baseline регрессии 25 реплик).
- **Шаги воспроизведения:**
  1. Открыть PowerShell в `H:\GRISHA\griga-v01`.
  2. Выполнить:
     ```powershell
     .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
     ```
  3. Посмотреть блок `CHECK FAIL` и `struct_sha256` реплик 2 и 18.
- **Фактический результат:** `total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0`, но:
  ```
  CHECK FAIL: реплика 2: struct_sha256 изменился
  CHECK FAIL: реплика 18: struct_sha256 изменился
  EXIT=1
  ```
  `json_sha256=e8a4181d89d74a3cc3c4b21277942cac1446761df4c361987725cde4fa41e0bf`.
- **Ожидаемый результат по ТС-10:** `CHECK OK`, baseline не перезаписан.
- **Причина (подтверждена фактически/по отчёту Антона):** baseline снят 29.12.2026 (`created_at=2026-12-29T13:11:51+00:00`), прогон 30.12.2026; в репликах 2 и 18 объекты фактов содержат относительные даты (`сегодня`/`вчера`), поэтому изменилась дата в нормализованном объекте (`..._2026-12-29` → `..._2026-12-30`), а `response_sha256` совпадают. Это не регрессия логики 0.3 (и до 0.3 парсер/timeutil брали ту же системную дату).
- **Важно:** baseline не перезаписывать.
- **Возможное решение (на усмотрение лида/Антона):** переснять baseline на новую дату либо заморозить часы/инжектировать `TimeProvider` в скрипт baseline.

### Дефект Д-2. `scripts/migrate_0_2.py --check` → `CHECK FAILED` из-за 4 узлов подграфа Даши с `NULL scope/origin`
- **Где:** подграф Даши (`owner_id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) в PostgreSQL; проверка `scripts/migrate_0_2.py --check`.
- **Шаги воспроизведения:**
  1. Открыть PowerShell в `H:\GRISHA\griga-v01`.
  2. Выполнить:
     ```powershell
     .\.venv\Scripts\python.exe scripts\migrate_0_2.py --check
     ```
  3. Для деталей выполнить SQL:
     ```sql
     SELECT id, name, type, scope, origin, created_at
     FROM nodes
     WHERE owner_id = 'd4b6fc2d-940e-4c40-8d75-3eeb7717d608'
       AND (scope IS NULL OR origin IS NULL)
     ORDER BY name;
     ```
- **Фактический результат:**
  ```
  {
    "ok": false,
    "violations": ["nodes have NULL scope/origin"],
    "info": {
      "events_without_owner": 2406,
      "events_without_scope": 2875,
      "dasha": {"nodes": 18, "edges": 6}
    }
  }
  CHECK FAILED
  EXIT=1
  ```
  Найдено 4 узла (созданы 30.12.2026 15:15–15:21 MSK, до работ 0.3; не трогала):
  - `эпизод_5fa342c51f274b93935178dfa8d0c765` (`type=event`, `created_at=2026-12-30 15:15:31.808154+03`, `scope=NULL`, `origin=NULL`, id `44dd5240-2983-448c-9f6c-c9313f10d4b4`);
  - `рефлексия_5fa342c51f274b93935178dfa8d0c765` (`type=event`, `created_at=2026-12-30 15:15:31.819522+03`, `scope=NULL`, `origin=NULL`, id `d816ef41-6488-4ad6-87a5-2a600e390def`);
  - `проект` (`type=concept`, `created_at=2026-12-30 15:20:52.813516+03`, `scope=NULL`, `origin=NULL`, id `53f0661b-8fe5-449a-9626-cbf2d345ceb3`);
  - `граф` (`type=concept`, `created_at=2026-12-30 15:21:12.161375+03`, `scope=NULL`, `origin=NULL`, id `e678d450-4442-4a02-a2d8-29d8a147b9a3`).
- **Ожидаемый результат по ТС-10:** `CHECK OK`.
- **Пояснение:** 0.3 не меняет `scope`/`origin` и не трогает граф Даши; 4 узла возникли до 0.3 (её сессия 0.2). Их миграция/исправление — изменение её графа, требует явного разрешения пользователя/лида; не выполнялась.
- **Фактическое состояние рёбер Даши:** 6 рёбер, из них 5 `scope='user'` и 1 `scope='session'` (`origin='user'`), что не совпадает с формулировкой старого брифа «все рёбра `scope=user`»; числа 18/6 не изменились.
- **Наблюдение (не отдельный дефект, проверить Антону):** в выводе `migrate_0_2.py --check` сейчас `events_without_owner=2406`, `events_without_scope=2875`; в отчёте Антона — `2405` и `2874` (+1). На графы Даши/пользователя и на состав 4 NULL-узлов это не влияет; причина расхождения не устанавливалась (возможна активность между прогонами/тестами).

## 5. Итог и ограничения

- **Проверено фактически:** ТС-01…ТС-09 — PASS; ТС-10 — FAIL по двум подтверждённым внешним расхождениям (baseline `--check` и `migrate_0_2.py --check`).
- **Не проверено/ограничения:** ADR 0.3 пользователем ещё не создан (ожидаемо; `12-adr-input.md` готов); `[pg]`-тесты выполнены (2 passed), не пропущены; `idle_check_interval_seconds` — только параметр конфига (фонового планировщика нет, по плану); `api`/`telegram` — только значения enum/CHECK, адаптеров нет (по плану).
- **Графы:** Даша 18/6 (5 user + 1 session) до и после; «пользователь» 200/258 — без изменений; временные пользователи удалены; три профиля на месте.
- **Git:** индекс пуст; коммитов/тегов/веток нет; `main`/`origin/main` = `985463a`; рабочее дерево содержит только ожидаемые изменения 0.3 и артефакты `bug-reports/phase0-03/`; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не в индексе.
