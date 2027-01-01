# 22-dasha-report.md — Отчёт приёмки блока 0.8 «Доверие (минимум)» (Даша)

- **Дата:** 01.01.2027. **Роль:** Даша, тестировщик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `146a859` (`146a859fdd536f04ec2ffb9ec1bff1da295551f0`) = `origin/foundation`; `main`/`origin/main` = `985463a` (`985463ae54930f37b4c214bc2c44ab7726e57c85`); тег `v0.10.1` → `518569c` (`518569cc948eecb2db712810f4904e64ea9c5aee`).
- **Основание:** `13-dasha-requirements.md` (ТС-01…ТС-14), `03-brief-dasha.md`, `11-0-8-contract.md`, `10-stepa-plan.md`, `20-anton-report.md`.
- **Сценарии:** `bug-reports/phase0-08/21-dasha-scenarios.md`.
- **Итог приёмки:** **ТС-01…ТС-14 — PASS (14 из 14), FAIL — 0.** Дефектов, блокирующих приёмку, не найдено; три именованных теста дополнений DoD найдены по точным именам и `passed`.
- **Ограничения соблюдены:** только `MemoryStorage`/временные `uuid4()` для новых сценариев; рабочая PostgreSQL — только read-only SQL; `--apply` повторно не запускался; код/тесты/конфиг/`docs/` не правились; коммитов/пуша/стейджа нет; `main`/тег/17 удалённых/личный txt/`.env` не тронуты; живая сессия `d9bc30c6…` и подграфы не изменялись; сырые личные тексты не цитировались; в репозиторий добавлены только `21-dasha-scenarios.md` и `22-dasha-report.md`.

---

## 1. Сводная таблица результатов

| ТС | PASS/FAIL | Факт | Доказательство |
|---|---|---|---|
| ТС-01 | **PASS** | Trust в `edges.metadata["trust"]` + `trust_sources` (не USER-узел); `system=1.0/user=0.5/legacy=0.5/promoted=0.8/inferred=0.5`; `user:<uuid>=0.5`; живое 0.5→0.25 (конфликт) и 0.25→0.5 с источником 0.75/0.625 (подтверждение), сохраняется в `MemoryStorage`; `weight` 0.5 без изменений; `nodes_with_trust=0`, `find_user_node=None` | `dasha_08_scen_a.py` (все проверки ok=true); `tests/test_0_8_trust_manager.py` в составе 59 passed; grep писателей ([§4.5](#45-статический-анализ-и-grep)) |
| ТС-02 | **PASS** | `test_0_8_new_user_starts_trust_05_and_changes` passed; новый пользователь 0.5 (источник и ребро); конфликт 0.5→0.25, новый owner → trust 0.5, source 0.75, origin 0.625; повтор того же owner — no-op; `initial_user=0.6` (Config и временный toml) → 0.6; «скептич/skeptic» не встречается | `pytest tests/test_0_8_promotion.py -k ...` → `3 passed, 6 deselected`; `dasha_08_scen_a.py`; grep `скептич\|skeptic` — 0 |
| ТС-03 | **PASS** | `EdgeService.trust_manager` — `TrustManager`; `compute_trust` `(0.5,1,F)/(1.0,2,F)/(0.5,2,T)/(0.25,1,T)`; конфликт `*0.5` `0.5→0.25`, `1.0→0.5`, `0.8→0.4`, повтор no-op; подтверждение 0.5→1.0, 3-й cap 1.0; system 1.0 no-op; promoted 0.8 и unpromote 0.5; аудит `trust_change` 7 событий с полной схемой; `trust_penalty`; `update_weight` не вызван; weight 0.7 и `metadata` без weight | `dasha_08_scen_a.py` (все проверки ok=true); 59 passed; grep writers ([§4.5](#45-статический-анализ-и-grep)) |
| ТС-04 | **PASS** | `conflict_triple` (ops=2): validation=conflict, trust e1/e2 0.25, weight 0.475 ≠ trust, 1 `trust_change` reason conflict_triple/source reflection; повтор не удваивает; `conflict_slot` (ops=2): stale/asserted, trust 0.5/0.5, delta событий 0; materialize validator 0.25/weight 0.15/source trust_manager:validation_conflict, negate/retract 0.25/weight 0.05/materialize:negate|retract; legacy service=None — trust_sources 0, trust_change 0; Verifier вердикты contradicted/unsupported — trust 0.5, sources равны, events_delta 0; verifier.py без trust-кода | `tests/test_0_8_reporters.py` в составе 59 passed; `dasha_08_scen_b.py` (23 проверки ok=true); 0.7 74 / 0.6 48 passed; diff без `reflection/*`, `tracing/*`, `session/*` |
| ТС-05 | **PASS** | 1 owner 0.5/distinct 1/quarantine; та же сессия/др. сессия/повтор — distinct 1, trust 0.5, assertion_count 2 без роста; 2-й owner → trust 1.0, distinct 2, source 0.75 count 1; 3-й — cap 1.0, distinct 3; NULL owner event не владелец; mirror — проекция (0.5, confirm None, distinct 1, other source 0.5); 1 owner при source 0.95 не промоутится; `min_distinct_owners=3` блокирует 2; ручной promote 1 owner разрешён (0.8) | `dasha_08_scen_c.py` (11 проверок ТС-05 ok=true); 59 passed; 0.2 51 passed |
| ТС-06 | **PASS** | 3 именованных теста passed; `auto_promote=false`/`require_manual_confirm=true` — авто нет, ручной 0.8; consent=False — авто блок, ручной `consent denied`, admin обходит (0.8); consent absent+2 → auto global/promoted/0.8 consent_source=contributors; system trust 1.0 вне промоушена, ValueError promote/unpromote; конфиг `[promotion]`/`[trust]` эталонный; ручной promote/unpromote 0.2 + анонимизация + события + trust 0.8/0.5; повтор unpromote ValueError; сырой текст только в pre-existing create-событии 0.2, не в trust/promote/unpromote | `pytest ... -k` → 3 passed; `dasha_08_scen_c.py` (ТС-06 все ok=true); 51 passed 0.2; §4.6 |
| ТС-07 | **PASS** | `scripts/migrate_0_8.py` есть, режимы; `--apply` без бэкапа rc=2 (unit-тест); бэкап-манифест: `json_tables`, файл 3175388 байт, sha256 `0008e50a…` совпал с файлом; `--dry-run` после apply: `edges_to_set_trust=0`, `trust_sources_to_create=0`, `trust_missing=0`, warnings `[]`; `--check` ok/violations `[]`; сверка с бэкапом: 0 изменений вне trust, nodes/events/users/sessions/quotas/pool равны; 7 чистых тестов миграции passed | `scripts/migrate_0_8.py --check/--dry-run`; `pytest tests/test_0_8_migration.py` (7 passed); manifest; SQL-сверка (§4.3); `20-anton-report.md` (apply выполнен Антоном) |
| ТС-08 | **PASS** | 5 новых тестовых файлов, 59 passed; полный pytest **1466 passed, 0 failed, 0 skipped** (1407+59); 0.2 51, 0.7 74, 0.6 48; `[pg]` 7 passed, 1459 deselected; конфиг и валидация; pyflakes ровно 4 известных; `migrate_0_2 --check` OK; 7 статических/граничных файлов 46 passed; LLM-скан 3 строки whitelist/0 вне; schema.sql +15/-0 только `trust_sources`, 8 таблиц | Команды и выводы (§4.1, §4.2, §4.7) |
| ТС-09 | **PASS** | Регрессия 25: 12 passed; baseline check `total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`; SHA-256 baseline-файлов `2A0E43EA…`/`AAE9B2BC…`/`AB63E059…` совпали; легаси `owner_id=None/service=None` не пишет trust/события (ТС-04), новых узлов/событий нет | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py`; `capture_regression_baseline.py --check`; Get-FileHash (§4.4) |
| ТС-10 | **PASS** | Даша 18/6: узлы `user/legacy 18`; рёбра `session/user 1, user/legacy 4, user/user 1`; trust рёбер 0.5 (legacy 4, user 2); `answer_trace=0`, 0.7-схем нет; «пользователь» 203/258 с оговоркой `d9bc30c6…` (сессия open, started 21:54:32.429196+03:00, last_activity 21:55:29.224043+03:00; `answer_trace=3`, `sessions=1`, `user_quotas=1`, пул 1/16, события 2973–2982 — 10 шт.); слои рёбер пользователя совпали (15/10/7/1/225); узлы: global/system 1, user/legacy 199, user/inferred 3 (3 answer_trace сессии); NULL scope/origin 0/0; 3 профиля 5/4, 203/258, 18/6; `temp_users=0`; `trust_sources` 8; `graph_events` 2960, `trust_change=0`; снимок до/после совпал | Read-only SQL (`dasha_08_sql_check.py`); сверка с бэкапом (§4.3); `migrate_0_8 --check`; core_sha256 `d729ca388a3cc38ffd0a292936767d098ac89d35d86c49b047bdf5296c485f69`; backup sessions/users/quotas/pool equal=true |
| ТС-11 | **PASS** | Тесты 0.8 — только `MemoryStorage`/временные uuid4 (единственное упоминание DSN в `test_0_8_migration.py:152` — monkeypatch строки и DummyConn без подключения); `temp_user_keys=0`, `temp_users=0`; `[pg]` использует `GRIGA_TEST_DATABASE_URL` → `127.0.0.1/griga_v01_test`: 7 passed, 0 skipped; рабочая БД — только read-only SELECT | grep `PostgresStorage|psycopg|GRIGA_` по `test_0_8_*.py`; env-проверка имён БД без паролей; SQL-снимок (§4.3); `[pg]` вывод |
| ТС-12 | **PASS** | `20-anton-report.md` заполнен (файлы, API/формулы, тесты, backup-манифест, dry-run/apply/check, Даша 18/6, пользователь 203/258 с оговоркой, 8 таблиц, `graph_events_total=2960`, `migrate_0_2 --check` OK, git-статус, ограничения; ПДн/сырых фраз/DSN с паролем нет); `21`/`22` заполнены; ограничения 0.8 зафиксированы (§6); `00/01/10/11/12/13` не перезаписывались (mtime/размеры прежние) | `20-anton-report.md`; `21-dasha-scenarios.md`; этот отчёт; grep чувствительных шаблонов в 20 — 0 |
| ТС-13 | **PASS** | `griga/reflection/*`, `episode.py`, `tracing/*`, `speech/verifier.py`, `session/*`, `environment/*`, `graph.py`/`edge.py`/`layers.py`, `cli.py`, `migrate_0_2.py` — без диффа; изменены только файлы карты §12; 0.6 48 / 0.7 74 / 0.2 51 passed; `answer_trace` на trust не влияет (ТС-04); границы Phase 2/0.9/delete_user/DEBT-015/D-05/retention/en/zh/LLM не нарушены; weight/ACL/карантин 0.2 целы; main/тег/baseline/17 удалённых/личный txt/`.env` не тронуты | `git diff --name-only`; тесты; `dasha_08_scen_b.py`; git-статус (§4.8) |
| ТС-14 | **PASS** | В `bug-reports/phase0-08/` есть `00,01,02,03,10,11,12,13,20,21,22` (`99` — позже архитектор); `foundation`, HEAD `146a859`, main/origin/main `985463a`, тег `v0.10.1→518569c`; `git diff --cached --name-only` пуст; 17 удалённых — ` D` вне индекса; личный txt untracked не в индексе; `.env` не читался/не изменялся; `logs/` и `*.jsonl` в `.gitignore`; baseline не изменён; код/тесты/конфиг/`docs/` не правились Дашей; backup вне git | git-команды (§4.8); git status после добавления 21/22 — только новые 21/22 |

**Обязательная оговорка:** «Пользователь» — **203/258** из-за pre-existing живой CLI-сессии `d9bc30c63080479cac86887c267fddfa` (`answer_trace=3`, `sessions=1`, `user_quotas_count=1`, пул 1/16, 10 `graph_events` id 2973–2982). Это не результат 0.8; сессия не удалялась, не закрывалась и не изменялась; эталон 200/258 (`answer_trace=0`, `sessions=0`) в 0.8 не достигался и достигается только по отдельной команде лида.

---

## 2. Статус отчётов

- `bug-reports/phase0-08/21-dasha-scenarios.md` — **создан** (формальные сценарии ТС-01…ТС-14, шаги/ожидания/факт/вывод).
- `bug-reports/phase0-08/22-dasha-report.md` — **создан** (этот отчёт: таблица ТС/PASS/факт/доказательство, числа, ограничения, дефекты).
- `00-source-plan-0.8.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` — не перезаписывались (чтение; размеры/mtime прежние: 16051/6078/99202/63563/41517/41048 байт).
- `20-anton-report.md` — прочитан, не изменялся; `99-final-report.md` — ожидается от архитектора.

---

## 3. Методика и изоляция

- Формальные сценарии — `21-dasha-scenarios.md`; результаты — этот отчёт.
- Независимые сценарии ТС-01…ТС-06 выполнены временными скриптами вне репозитория (`%TEMP%\gigatool\dasha_08_common.py`, `dasha_08_scen_a.py` — ТС-01…ТС-03, `dasha_08_scen_b.py` — ТС-04, `dasha_08_scen_c.py` — ТС-05/06) только на `MemoryStorage` с временными `uuid4()`; все проверки `ok=true` (после двух уточнений методики: чистый setup для system-правил из-за дедупликации `graph.add_edge` 0.2 и проверка отсутствия сырого текста именно в `trust_change`/`promote`/`unpromote`, а не в pre-existing `create`-событии 0.2).
- SQL-снимки рабочей БД — скрипт `%TEMP%\gigatool\dasha_08_sql_check.py`, подключение с `conn.set_session(readonly=True)`, только SELECT; `dasha_08_sql_check.py --backup-only` — сверка с backup-JSON.
- Временные пользователи/узлы/рёбра/события в рабочую PostgreSQL не создавались; `[pg]`-тесты шли в отдельную БД `griga_v01_test`; `migrate_0_8.py --apply` повторно не запускался.
- `logs/session_*` не читались/не цитировались; сырые личные тексты из БД не выводились.

---

## 4. Доказательства и фактические результаты

### 4.1. Тесты 0.8 и полный прогон

```
.\.venv\Scripts\python.exe -m pytest tests/test_0_8_promotion.py -k "test_0_8_untrusted_source_not_in_general or test_0_8_trusted_source_promoted_to_global or test_0_8_new_user_starts_trust_05_and_changes" -q -o addopts=
3 passed, 6 deselected in 0.10s

.\.venv\Scripts\python.exe -m pytest tests/test_0_8_trust_config.py tests/test_0_8_trust_manager.py tests/test_0_8_promotion.py tests/test_0_8_migration.py tests/test_0_8_reporters.py -q -o addopts=
59 passed, 12 warnings in 3.23s

.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1466 passed, 11892 warnings in 113.75s (0:01:53)

0.2: 51 passed, 144 warnings in 4.17s
0.7: 74 passed, 348 warnings in 5.28s
0.6: 48 passed, 372 warnings in 5.42s
```

- Новых тестов: **59** (5 файлов `test_0_8_*.py`), база 0.7 — 1407, итого **1466 passed, 0 failed, 0 skipped**.
- Новых `[pg]`-тестов 0.8 нет; `[pg]` — см. §4.2.

### 4.2. `[pg]`, статика, граничные тесты

```
GRIGA_TEST_DATABASE_URL -> 127.0.0.1/griga_v01_test
GRIGA_DATABASE_URL      -> 127.0.0.1/griga_v01

.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
7 passed, 1459 deselected in 1.70s

.\.venv\Scripts\python.exe -m pytest tests\test_0_3_no_direct.py tests\test_0_5_no_llm.py tests\test_0_5_russian_only.py tests\test_0_5_construction_nodes.py tests\test_0_4_logs.py tests\test_0_5_logs_plan.py tests\test_0_4_scope_origin.py -q -o addopts=
46 passed, 288 warnings in 5.71s

LLM-скан (tests/test_0_5_no_llm.py): whitelisted_lines=3, outside_whitelist=0, files_scanned=268
```

- `[pg]` 7 passed, 0 skipped (БД тестовая доступна; рабочая не используется).
- `test_0_3_no_direct.py` зелёный, allowlist не расширялся; в новом `griga/graph/trust.py` нет `datetime.now(`/`time.time(` (используется `TimeProvider`/`SystemTimeProvider`).
- `test_0_5_no_llm.py`: 3 строки белого списка, 0 вне; токены сканера: `llm, model_router, ollama, qwen, saiga, stylist, ллм, модельный роутер, сайга, стилист, языковая модель`.

### 4.3. Миграция, бэкап, SQL-сверка

**Бэкап (выполнен Антоном до apply):**
- `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.8\manifest.json`
- `format=json_tables`, `created_at=2027-01-01T19:17:54.883047+00:00`
- файл `0.8-20270101T191754Z.json`, `3175388` байт, sha256 `0008e50a0c8552fd6fa7833d403bebfe7e0bc8e6ee1ec7e06536e7e7d7689373` — фактический размер и sha256 файла совпали с манифестом и `20-anton-report.md`; backup вне git; таблицы бэкапа — 7 (`users, nodes, edges, graph_events, sessions, user_quotas, resource_pool`).

**`scripts/migrate_0_8.py --check` (rc=0):**
```
ok: true, violations: []
nodes_total=1002, edges_total=1094, users_total=3, graph_events_total=2960,
sessions_total=1, user_quotas_count=1, resource_pool_count=1, answer_trace_total=3
tables: edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users (8)
dasha: 18/6; user_profile: 203/258
scope_origin_null_nodes=0, scope_origin_null_edges=0
edges_missing_trust=0, edges_invalid_trust_type=0, edges_trust_out_of_range=0
trust_sources_count=8, origin_sources: 5, missing_user_sources=0
trust_sources_invalid_values=0, trust_sources_invalid_counts=0
CHECK OK
```
`scripts/migrate_0_2.py --check` → `ok: true, violations: [], dasha: 18/6`, `CHECK OK` (rc=0).

**`--dry-run` после apply (идемпотентность):**
```
totals: users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, answer_trace=3
planned: edges_total=1094; edges_by_origin {system:120, user:3, legacy:971, promoted:0, inferred:0};
edges_missing_trust=0; edges_with_existing_trust=1094; edges_to_set_trust=0;
trust_sources_to_create=0; origin_sources=5; user_sources=3; trust_sources_total=8; users_total=3
tables_count=8; trust_sources_count=8; dasha=18/6; user_profile=203/258; warnings=[]; ok=true
DRY-RUN OK
```

**Сверка текущей БД с backup-JSON (read-only):**
- `edges`: 1094/1094, `same_id_set=true`, `changed_outside_trust=0` (не изменились `weight/status/scope/origin/source_id/target_id/relation_type/owner_id` и metadata без `trust`), `trust_present_before=1`, `trust_missing_before=1093`.
- `nodes`: 1002/1002, `same_id_set=true`, `changed=0` (metadata/scope/origin/owner/type совпали).
- `graph_events`: 2960/2960, `same_ids=true`, max_id `2982`, `actions_equal=true`.
- `users` 3/3 `equal=true`; `sessions` 1/1 `equal=true`; `user_quotas` 1/1 `equal=true`; `resource_pool` 1/1 `equal=true`.
- Значения trust рёбер: `system=1.0 ×120`, `legacy=0.5 ×971`, `user=0.5 ×3`; `missing=0`, `invalid=0`, `mismatch_vs_initial_by_origin=0`.
- `trust_sources` (8): `origin:system=1.0`, `origin:user=0.5`, `origin:legacy=0.5`, `origin:promoted=0.8`, `origin:inferred=0.5`, `user:9ed291b6…=0.5`, `user:a4a19732…=0.5`, `user:d4b6fc2d…=0.5`; все `confirmation_count=0`, `conflict_count=0`; `unknown_keys=[]`, `missing_user_keys=[]`, `temp_user_keys=0`.
- Рабочая БД (финальный снимок): `users=3`, `nodes=1002`, `edges=1094`, `graph_events=2960`, `sessions=1`, `user_quotas=1`, `resource_pool=1`, `trust_sources=8`, `answer_trace=3`; профили: `9ed291b6…` 5/4, `a4a19732…` 203/258, `d4b6fc2d…` 18/6; `NULL scope/origin` 0/0; `construction_nodes` у профилей 0; `trust_change=0`, `promote=0`, `unpromote=0`, `trust_penalty=0` в `graph_events`; `core_sha256=d729ca388a3cc38ffd0a292936767d098ac89d35d86c49b047bdf5296c485f69`.
- Ключевые поля снимка до сценариев Даши (после pytest/pg) и финального снимка совпали; сверка с бэкапом подтверждает, что миграция изменила только `edges.metadata.trust` и создала `trust_sources`.

**Даша (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`):**
- `18 узлов / 6 рёбер`; узлы `user/legacy 18` (concept 5, event 12, user 1); рёбра `session/user 1, user/legacy 4, user/user 1`; trust рёбер `legacy=0.5 ×4, user=0.5 ×2`; `nodes_with_trust_key=0`, `user_nodes_with_trust=0`; `construction_nodes=0`; `answer_trace=0`; 0.7-схем нет; `user:d4b6fc2d…=0.5`.

**«Пользователь» (`a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`):**
- `203 узла / 258 рёбер`; слои узлов: `global/system 1`, `user/legacy 199`, `user/inferred 3` (3 answer_trace-узла pre-existing сессии; 200 базовых + 3 = 203 — с оговоркой); слои рёбер: `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`; trust рёбер: `legacy=0.5 ×248`, `system=1.0 ×10`; `nodes_with_trust_key=0`, `user_nodes_with_trust=0`; `construction_nodes=0`; `answer_trace=3` (схема `griga.answer_trace.v1`); `user:a4a19732…=0.5`.
- Pre-existing сессия `d9bc30c63080479cac86887c267fddfa`: `channel=cli`, `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `sessions=1`, `user_quotas=1` (`slots 1/4`, `disk_limit_mb=512.0`, `disk_used_mb=0.0`), `resource_pool=1` (`global`, `slots 1/16`, `disk_limit_mb=4096.0`), `answer_trace=3`; `graph_events` id 2973–2982 — 10 событий; снимок до/после и сверка с бэкапом: без изменений.
- Оговорка: эталон 200/258 и `answer_trace=0`/`sessions=0` в 0.8 не достигался и достигается только по отдельной команде лида.

### 4.4. Регрессия 25 и baseline

```
.\.venv\Scripts\python.exe -m pytest tests\test_0_5_realizer_regression.py tests\test_m45_dialog_regression.py -q -o addopts=
12 passed, 84 warnings in 5.56s

.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK (rc=0)
```

SHA-256 baseline-файлов (совпали с эталоном):
- `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`
- `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`
- `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`

### 4.5. Статический анализ и grep

**`pyflakes griga scripts` (rc=1 из-за предупреждений):** ровно 4 известных предупреждения, новых нет:
```
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```

**Все `--check` 0.1:**
- `capture_regression_baseline.py --check` → `CHECK OK` (см. §4.4)
- `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03`
- `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`
- `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1`

**Grep писателей `metadata["trust"]`:**
- `griga/graph/trust.py`: строки 206 (`ensure_edge_trust`), 461 (синхронизация зеркал), 543 (`on_confirmation` promoted), 640 (`report_conflict`), 720 (`compute_trust`) — единый TrustManager.
- `griga/graph/edge_service.py`: `:682/:704` (`promote` — `promoted_trust = trust_manager.initial_trust(ORIGIN_PROMOTED)` в whitelist metadata), `:803/:810` (`unpromote` — `legacy_trust = trust_manager.initial_trust(ORIGIN_LEGACY)`) — разрешённые контрактом §4 пути promote/unpromote.
- `scripts/migrate_0_8.py`: SQL `jsonb_set(...,'{trust}', ...)` — только в `--apply` (Дашей не запускался).
- `griga/learning/reflection.py` и `griga/perception/materialize.py`: только вызовы `trust_manager.report_conflict(...)`, прямой записи trust нет; `griga/speech/verifier.py`: вхождений `trust_manager`/`metadata["trust"]`/`trust_sources` нет.
- В `griga/graph/trust.py` нет прямых `datetime.now(`/`time.time(`; в `edge_service.py:703` и `reflection.py:746` — существующие (0.2/0.7) метки времени, разрешённые allowlist 0.3; `scripts/migrate_0_8.py` (вне сканера `griga`) использует `datetime.now` только для отчёта/манифеста.

### 4.6. Промоушен и ручной 0.2

- Три именованных теста (точные имена): `test_0_8_untrusted_source_not_in_general`, `test_0_8_trusted_source_promoted_to_global`, `test_0_8_new_user_starts_trust_05_and_changes` — `3 passed` (все найдены и зелёные).
- `tests/test_0_8_promotion.py` — 9 test-функций passed в составе 59; покрывают подкейсы недоверенного (1 владелец; trust ниже порога при `distinct_owner_weight=0.2` → 0.4; активный конфликт), доверенного (2 владельца, consent=True → global/promoted/0.8, анонимизация, promote + trust_change), нового пользователя, `auto_promote=false`/`require_manual_confirm=true`, `min_distinct_owners=3`, consent tri-state, system вне промоушена (`ValueError`), ручной promote/unpromote 0.2, конфликт с `trust_penalty`.
- Независимый прогон `dasha_08_scen_c.py`: все проверки ТС-05/ТС-06 `ok=true`; конфиг: `promotion=(True, False, ['self_model','azbuka','synonyms','seed'])`, `trust=(0.7, 2, 0.5, 0.5)`, `initial=(1.0, 0.5, 0.5, 0.8, 0.5)`.
- Ручной 0.2 (EdgeService): non-contributor → `PermissionError("promoter is not a contributor of this edge")`; promote → `global/promoted/trust 0.8/promoted_from=quarantine`, анонимизация удаляет `source/session_id/contributors`, событие `promote` с owner/scope/source/after.trust=0.8; unpromote → `quarantine/legacy/trust 0.5`, события `unpromote` + `trust_change(reason=unpromote)`; повтор unpromote → `ValueError("only promoted global edge can be unpromoted")`. CLI не изменялся (`griga/interfaces/cli.py` вне диффа), 0.2-тесты ACL/промоушена зелёные.
- Сырой личный маркер в событиях `trust_change`/`promote`/`unpromote` отсутствует; pre-existing `create`-событие 0.2 сохраняет metadata ребра (см. §5).

### 4.7. Конфиг и схема

- `config.toml [trust]`: `trust_threshold=0.7, min_distinct_owners=2, distinct_owner_weight=0.5, conflict_penalty=0.5, initial_system=1.0, initial_user=0.5, initial_legacy=0.5, initial_promoted=0.8, initial_inferred=0.5`.
- `[promotion]`: `auto_promote=true, require_manual_confirm=false, system_sources=["self_model","azbuka","synonyms","seed"]` (без изменений).
- Старый конфиг без `initial_*` грузится с дефолтами; кастомный `initial_user=0.6` (Config и временный toml) даёт 0.6 — подтверждено сценарием и `tests/test_0_8_trust_config.py`.
- Валидация: `initial_*` в `[0,1]` (`trust.<name> must be in [0, 1]`), `min_distinct_owners>=2` — тесты зелёные.
- `griga/storage/schema.sql`: `git diff --numstat` — `15 0` (только аддитивный блок `CREATE TABLE IF NOT EXISTS trust_sources`); всего 8 `CREATE TABLE IF NOT EXISTS`; существующие таблицы/колонки/индексы не менялись; `init_schema` идемпотентна (pg-тесты и миграция `--check`).

### 4.8. Git-гигиена

- Ветка `foundation`; HEAD `146a859fdd536f04ec2ffb9ec1bff1da295551f0` = `origin/foundation`; `main`=`origin/main`=`985463ae54930f37b4c214bc2c44ab7726e57c85`; тег `v0.10.1` → `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронуты.
- `git diff --cached --name-only` пуст; коммитов/пуша нет.
- Изменены tracked-файлы (только 0.8 Антона, Дашей не правились): `config.toml`, `griga/config.py`, `griga/graph/edge_service.py`, `griga/learning/reflection.py`, `griga/perception/materialize.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/storage/schema.sql`; новые: `griga/graph/trust.py`, `scripts/migrate_0_8.py`, 5 `tests/test_0_8_*.py`.
- 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, в индексе 0; личный untracked txt в `docs/` не в индексе; `.env` не читался и не изменялся Дашей; `logs/` (`.gitignore:42`) и `*.jsonl` (`.gitignore:39`) игнорируются; backup-файлов/manifest в git нет (`BACKUP_IN_GIT=0`).
- Baseline-файлы SHA-256 не изменились (§4.4); `00/01/10/11/12/13` не перезаписывались; `20-anton-report.md` не изменялся и не содержит ПДн/сырых фраз/паролей/DSN с паролем (grep — 0).
- После создания отчётов в рабочем дереве добавляются только `?? bug-reports/phase0-08/21-dasha-scenarios.md` и `?? bug-reports/phase0-08/22-dasha-report.md`; staged пуст.

---

## 5. Дефекты и наблюдения

**Дефектов, блокирующих приёмку (FAIL), не найдено.** Наблюдения (не дефекты 0.8, ограничения зафиксированы):

1. **Pre-existing 0.2 `create`-аудит содержит metadata ребра.** В событии `create` (`graph._audit` 0.2) сохраняется `metadata` ребра, включая поле `source`; события 0.8 `trust_change`/`promote`/`unpromote` сырых текстов не содержат, промоушен анонимизирует metadata по whitelist 0.2. Это поведение 0.2, 0.8 его не менял; на приёмку 0.8 не влияет, но полезно учесть в 0.9/DEBT по приватности аудита.
2. **Прямая установка trust в `EdgeService.promote`/`unpromote`** (`edge_service.py:704`, `:810`) использует `trust_manager.initial_trust(ORIGIN_*PROMOTED/LEGACY)` и разрешена контрактом §4 и ТС-03 п.7; других писателей формул trust вне `TrustManager`/миграции нет.
3. **Узлы «пользователя»: 203 = 200 базовых + 3 `answer_trace`-узла** pre-existing сессии (слой `user/inferred`); это объясняет отличие перечня слоёв 0.7 (200) от текущего 203 и входит в обязательную оговорку; миграция 0.8 узлы не меняла (сверка с бэкапом: `changed=0`).
4. **Первый владелец ребра не считается подтверждением агрегата источника** (описано в `20-anton-report.md` §5.2): инициализация даёт trust 0.5/distinct 1, рост начинается со второго различного `owner_id`; совпадает с именованным тестом «новый пользователь 0.5 — живёт и меняется» и контрактом §5.2.
5. **Дедупликация `graph.add_edge` 0.2** (возврат существующего ребра при совпадении триплета) требует чистых фикстур для проверки system/promoted-правил; это свойство 0.2, не 0.8; тесты 0.8 это учитывают.
6. **Новых `[pg]`-тестов 0.8 нет** (не обязательны по контракту; сохранены 7 существующих passed).

---

## 6. Ограничения блока 0.8 (зафиксированы)

- Полная trust-модель (история конфликтов, автоматическое восстановление trust после снятия конфликта/`restore_edge`, кросс-пользовательские конфликты) и «скептичность по умолчанию» — Phase 2; в 0.8 trust после конфликта остаётся пониженным.
- Агрегат источника `trust_sources` — наблюдаемый/живой показатель; в 0.8 не является дополнительным гейтом промоушена и не заменяет начальный trust нового ребра по origin.
- `consent` отсутствует + утверждения ≥ `min_distinct_owners` различных владельцев трактуется как согласие (`consent_source="contributors"`) — совместимость 0.2; явный `consent=False` блокирует (кроме `admin`); строгий `consent=True` — Phase 2/миграция.
- `conflict_slot` M51 trust не штрафует (вытеснение значения слота — не конфликт истинности).
- `Verifier` read-only; `answer_trace`/вердикты `contradicted`/`unsupported` и 0.7-гештальты/сон на trust в 0.8 не влияют.
- Миграция `--apply` нормализует trust всех существующих рёбер по origin и меняет только `edges.metadata.trust` + `trust_sources`; `graph_events` не пишет; повторный apply после живых изменений не рекомендуется; `--apply` выполнен Антоном, Дашей не повторялся.
- `inferred` = 0.5 (в т.ч. при `metadata["inferred"]=True` и `origin="user"`); явный `origin="inferred"` в M51 не добавлялся.
- Pre-existing живая сессия `d9bc30c6…` не удалялась/не закрывалась/не изменялась; «пользователь» 203/258 — с оговоркой; эталон 200/258 — только по отдельной команде лида.
- `ADR` 0.2–0.8 пишет пользователь; `99-final-report.md` — архитектор; коммит/пуш 0.8 — только по отдельной команде лида.

---

## 7. Подтверждение неизменности графов/сессии

- **Даша:** 18 узлов / 6 рёбер, слои и trust совпали с эталоном; `answer_trace=0`, 0.7-схем нет; в профиле Даши ходов/записей не выполнялось.
- **«Пользователь»:** 203/258 с оговоркой; `answer_trace=3`, `sessions=1`, `user_quotas=1`, пул 1/16, события 2973–2982 (10 шт.), сессия `d9bc30c6…` `status=open`, `started_at`/`last_activity_at` без изменений; сверка с бэкапом: `sessions/user_quotas/resource_pool/users equal=true`, `graph_events same_ids/actions`, `nodes changed=0`, `edges changed_outside_trust=0`.
- **Третий профиль:** 5/4; три профиля на месте; NULL scope/origin 0/0; `temp_users=0`; `temp_user_keys=0`.
- **SQL-снимок до/после проверок Даши совпал** по всем счётчикам; финальный `core_sha256=d729ca388a3cc38ffd0a292936767d098ac89d35d86c49b047bdf5296c485f69`; рабочая БД после проверок Даши не изменялась (`--apply` не запускался; только SELECT).
- **Git:** `HEAD=146a859`, `main/origin/main=985463a`, `v0.10.1→518569c`, staged пуст, 17 удалённых только ` D`, baseline-файлы не изменены, `.env` не читался/не изменялся; созданы только `21-dasha-scenarios.md` и `22-dasha-report.md`.

