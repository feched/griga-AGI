# 20-anton-report.md — Отчёт о реализации блока 0.8 «Доверие (минимум)»

- **Дата:** 01.01.2027.
- **Ветка:** `foundation`; HEAD на старте/финише `146a859` (`146a859fdd536f04ec2ffb9ec1bff1da295551f0`); `main`/`origin/main` = `985463a` (`985463ae54930f37b4c214bc2c44ab7726e57c85`); тег `v0.10.1` → `518569c` (`518569cc948eecb2db712810f4904e64ea9c5aee`).
- **Статус:** P1–P6 выполнены; коммитов/пуша нет; рабочая PostgreSQL мигрирована (`--apply` с бэкапом), `--check` OK; baseline не перезаписан.
- **Ограничения соблюдены:** `main`/тег не тронуты; 17 удалённых `bug-reports/*.md` только ` D`, не в индексе; личный txt в `docs/` не тронут; `.env` не читался/не изменялся вручную; `docs/`, `griga/reflection/*`, `griga/learning/episode.py`, `griga/tracing/*`, `griga/speech/*`, `griga/session/*`, `griga/environment/*`, `griga/graph/graph.py`/`edge.py`/`layers.py`, `griga/interfaces/cli.py`, `scripts/migrate_0_2.py`, baseline-файлы не изменялись; артефакты `00/01/10/11/12/13` не перезаписывались; Phase 2/0.9/генеративная модель/en/zh не делались.

## 1. Что сделано (P1–P6)

- **P1. Конфиг `[trust]`:** `TrustPolicy` получил `initial_system=1.0`, `initial_user=0.5`, `initial_legacy=0.5`, `initial_promoted=0.8`, `initial_inferred=0.5`; валидация `0 <= initial_* <= 1` (`trust.<name> must be in [0, 1]`); `load_config` читает `initial_*`; `config.toml` дополнен комментариями; старые ключи/валидация и `[promotion]` не менялись; старые конфиги без `initial_*` работают с дефолтами. `min_trust` = `trust_threshold` (0.7), отдельный ключ не вводился.
- **P2. Хранение:** `edges.metadata["trust"]` (JSONB, без новой колонки `edges`); новая аддитивная таблица `trust_sources` (`source_key` PK, `trust` CHECK 0..1, `confirmation_count`, `conflict_count`, `updated_at`) — 8-я таблица; `PostgresStorage`/`MemoryStorage`: `load_trust_source`, `load_trust_sources`, `save_trust_source`, `ensure_trust_source`; `truncate_all` обновлён. `Edge.weight`, `to_row/from_row`, существующие таблицы/индексы не менялись.
- **P3. `TrustManager` и `EdgeService`:** новый `griga/graph/trust.py` (`TrustManager`, `TrustChange`, `PromotionDecision`); `EdgeService.trust_manager` — единый писатель trust в рантайме. Формулы: `base = min(1.0, distinct_owner_weight * distinct_owners)`; конфликт — умножение `round(base * conflict_penalty, 6)` идемпотентно на активный конфликт; `system=1.0`, `promoted=0.8` (при конфликте promoted `0.4`); `compute_trust` сохраняет возвраты 0.2 (1→0.5, 2→1.0, 2+конфликт→0.5, 1+конфликт→0.25). Агрегат источника: старт `origin:*` 1.0/0.5/0.5/0.8/0.5, `user:<uuid>` 0.5; подтверждение `t + w*(1-t)` (0.5→0.75), конфликт `t*p` (0.5→0.25). Повышение — только новый валидный `owner_id` (UUID), не сессии/повторы/зеркала/NULL; `min_distinct_owners=2` жёсткий минимум. `trust != weight`: TrustManager не вызывает `update_weight`/не пишет вес. Аудит `graph_events action="trust_change"` (`before/after`, `source`, `scope`, `owner_id`, `source_keys/source_before/source_after`). `add_edge` инициализирует trust по origin и сообщает о новом владельце; `_maybe_auto_promote` через `evaluate_promotion` с сохранением `trust_penalty`; `promote` ставит `origin="promoted"`, `trust=0.8`, `consent` tri-state (`True` / `False` / отсутствие + ≥2 владельцев = совместимость 0.2), `admin` обходит `consent=False`; `unpromote` → `quarantine`/`legacy`, `trust=0.5`; `system`/`system_sources` вне промоушена; ручной `promote`/`unpromote` 0.2 (права/ошибки/анонимизация/аудит) сохранены. Зеркала — проекция канона (trust синхронизируется, владельцев не добавляют). Легаси-граф без владельца (`owner_id=None`, `edge.owner_id=None`, `scope=global`): trust/`trust_change` не пишутся, чтение через ленивый fallback.
- **P4. Отчётчики:** `Reflection` M51 `_mark_conflict` (`conflict_triple`) вызывает `report_conflict(reason="conflict_triple", source="reflection:conflict_triple")`; `conflict_slot` trust не штрафует; `repeat`/тот же владелец не повышает. `materialize`: validator-конфликт / `negate` / `retract` сообщают через `report_conflict` при переданном `service`; `service=None` — no-op; `Verifier` не изменялся и read-only (trust/`trust_sources`/события не меняются); `answer_trace` на trust не влияет. `griga/reflection/*`, `episode.py`, `tracing/*` не менялись.
- **P5. Миграция:** новый `scripts/migrate_0_8.py` (`--backup` → `--dry-run` → `--apply` → `--check`, `--backup-file`, sha256-проверка, `--apply` без бэкапа rc=2); чистые `_plan_edges_0_8`/`_plan_sources`; бэкап в `%TEMP%\griga\backup-0.8\`; меняет только `edges.metadata->'trust'` и строки `trust_sources`; `graph_events` не пишет; `init_schema` идемпотентно создаёт `trust_sources`; ленивый fallback чтения в `trust_of`.
- **P6. Проверки/отчёт:** полный прогон, 0.2/0.6/0.7, регрессия 25, baseline, pyflakes, `[pg]`, `--check` 0.1/0.2/0.8, SQL до/после, git-гигиена; этот отчёт.

## 2. Файлы

**Изменены:**
- `griga/config.py` (`TrustPolicy` initial_* + чтение)
- `config.toml` (`[trust]` initial_*)
- `griga/graph/edge_service.py` (`trust_manager`, `add_edge`, `_maybe_auto_promote`, `compute_trust`, `promote`, `unpromote`, `ensure_mirror`, аудит)
- `griga/learning/reflection.py` (`_mark_conflict` → `report_conflict`)
- `griga/perception/materialize.py` (`validate_conflict`/`negate`/`retract` → `report_conflict`)
- `griga/storage/schema.sql` (`CREATE TABLE IF NOT EXISTS trust_sources` аддитивно)
- `griga/storage/postgres.py` (4 метода `trust_sources`, `truncate_all`)
- `griga/storage/memory.py` (`trust_sources`, 4 метода, `truncate_all`)

**Новые:**
- `griga/graph/trust.py`
- `scripts/migrate_0_8.py`
- `tests/test_0_8_trust_config.py`
- `tests/test_0_8_trust_manager.py`
- `tests/test_0_8_promotion.py`
- `tests/test_0_8_migration.py`
- `tests/test_0_8_reporters.py`
- `bug-reports/phase0-08/20-anton-report.md`

**Не изменялись:** `griga/speech/verifier.py`, `griga/reflection/*`, `griga/learning/episode.py`, `griga/tracing/*`, `griga/session/*`, `griga/environment/*`, `griga/graph/graph.py`/`edge.py`/`layers.py`, `griga/interfaces/cli.py`, `scripts/migrate_0_2.py`, baseline-файлы, `docs/`, `00/01/10/11/12/13` в `bug-reports/phase0-08/`.

## 3. Три именованных теста дополнений DoD

- `tests/test_0_8_promotion.py::test_0_8_untrusted_source_not_in_general` — passed (подкейсы: один владелец, trust ниже порога через `distinct_owner_weight=0.2`, активный конфликт; во всех случаях ребро остаётся `quarantine`/`origin=user`, события `promote` нет).
- `tests/test_0_8_promotion.py::test_0_8_trusted_source_promoted_to_global` — passed (2 владельца, `trust>=0.7`, без конфликта, `consent=True` → `global`, `origin="promoted"`, `metadata["trust"]==0.8`, `promoted_from="quarantine"`, анонимизация сохранена, есть `promote` и `trust_change`).
- `tests/test_0_8_promotion.py::test_0_8_new_user_starts_trust_05_and_changes` — passed (новый `user:<uuid>` и его ребро 0.5 — стартовый дефолт из конфига; конфликт 0.5→0.25 по ребру/источникую; подтверждение новым владельцем повышает trust/источник по формуле; повтор того же владельца — no-op; значение меняется при `initial_user=0.6`; `weight` не меняется).

## 4. Фактические результаты проверок

### 4.1. Тесты

- **Полный прогон:** `.venv\Scripts\python.exe -m pytest -q -o addopts=` → **`1466 passed, 11892 warnings in 113.34s`** (`1407` базовых + `59` новых, **0 failed, 0 skipped**). До новых тестов: `1407 passed, 0 skipped`.
- **Новые тесты 0.8:** `tests/test_0_8_trust_config.py tests/test_0_8_trust_manager.py tests/test_0_8_promotion.py tests/test_0_8_migration.py tests/test_0_8_reporters.py` → **`59 passed`**.
- **0.2:** `tests/test_0_2_*.py` → **`51 passed`**.
- **0.7:** `tests/test_0_7_*.py` → **`74 passed`**.
- **0.6:** `tests/test_0_6_*.py` → **`48 passed`**.
- **`[pg]`:** `pytest -q -o addopts= -m pg` → **`7 passed, 1459 deselected`** (новых `[pg]`-тестов 0.8 не добавлялось).
- **Статические/граничные:** `test_0_3_no_direct.py`, `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_4_scope_origin.py` → **`46 passed`** (в составе полного прогона; allowlist 0.3 не расширялся, новые токены 0.5 отсутствуют).
- **Регрессия 25:** `tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py` → **`12 passed`**; было `total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0`.
- **Baseline check:** `.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check` →
  `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
  SHA-256 baseline-файлов до/после совпадают: `14-regression-baseline.json` `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`, `14-regression-baseline.md` `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`, `30-regression-realizer.json` `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` (не перезаписывались).
- **Pyflakes:** `pyflakes griga scripts` → ровно 4 известных предупреждения (`griga/learning/forgetting.py:14`, `griga/speech/constructions.py:13`, `griga/speech/generator.py:39`, `scripts/demo_validation.py:14`), новых нет.
- **`--check` 0.1/0.2/0.8:**
  - `capture_regression_baseline.py --check` → `CHECK OK` (см. выше);
  - `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03`;
  - `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`;
  - `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1`;
  - `scripts/migrate_0_2.py --check` → `CHECK OK` (`violations: []`, `dasha: 18/6`);
  - `scripts/migrate_0_8.py --check` → `CHECK OK` (`ok: true`, `violations: []`, 8 таблиц, Даша 18/6, профиль «пользователь» 203/258).

### 4.2. Миграция рабочей PostgreSQL

- **Бэкап:** `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.8\manifest.json`; формат `json_tables`; файл `0.8-20270101T191754Z.json`, `3175388` байт, sha256 `0008e50a0c8552fd6fa7833d403bebfe7e0bc8e6ee1ec7e06536e7e7d7689373`; вне git.
- **Dry-run до apply:** `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, answer_trace=3`; `edges_by_origin`: `system=120, user=3, legacy=971, promoted=0, inferred=0`; `edges_missing_trust=1093`, `edges_with_existing_trust=1`, `edges_to_set_trust=1093`; `trust_sources_to_create=8` (5 origin + 3 user), `tables_count=7`; Даша 18/6; профиль «пользователь» 203/258; warnings [].
- **Apply (с `--backup-file`, sha256 проверен):** `applied`: `edges_trust=1093`, `trust_sources=8` (`origin=5`, `user=3`); `before`/`after` totals идентичны; `plan_after`: `edges_missing_trust=0`, `edges_with_existing_trust=1094`, `edges_to_set_trust=0`, `trust_sources_to_create=0`; встроенный check: `ok=true`, `violations=[]`, `tables_count=8`.
- **Значения после:** trust рёбер: `system=1.0` ×120, `legacy=0.5` ×971, `user=0.5` ×3; `trust_sources`: `origin:system=1.0`, `origin:user=0.5`, `origin:legacy=0.5`, `origin:promoted=0.8`, `origin:inferred=0.5`, 3 ключа `user:<uuid>` со значением `0.5`, счётчики 0/0; `trust_change` событий `0` (миграция не пишет `graph_events`).
- **Повторный dry-run после apply:** `edges_to_set_trust=0`, `trust_sources_to_create=0` (идемпотентно); `--check` OK.
- **Сверка с бэкапом:** 1094 ребра до/после, `missing=0`, `changed_outside_trust=0` (изменён только `edges.metadata.trust`, прочие поля/metadata не изменились); `nodes=1002`, `edges=1094`, `graph_events=2960` (max id 2982), `users=3`, `sessions=1`, `user_quotas=1`, `resource_pool=1`, `answer_trace=3` — без изменений.
- **Профили/инварианты:** три профиля: Даша `18/6`, «пользователь» `203/258` (с оговоркой), третий `5/4`; `nodes/edges` NULL scope/origin `0/0`; `edges_quarantine=1`, `nodes_quarantine=0`; `temp_users=0` (3 существующих пользователя); `pool_global`: `slots_limit=16, slots_used=1, disk_limit_mb=4096.0`; `user_quotas`: `slots_limit=4, slots_used=1, disk_limit_mb=512.0`.
- **Pre-existing сессия `d9bc30c6…` не тронута:** `status=open`, `started_at=2026-12-31 21:54:32.429196+03:00`, `last_activity_at=2026-12-31 21:55:29.224043+03:00` (как до миграции); `sessions_total=1`, `user_quotas_count=1`, `answer_trace_total=3`, пул `1/16`; события сессии не менялись. Оговорка: эталон 200/258 и `answer_trace=0`/`sessions=0` в 0.8 не достигался и не должен достигаться.

## 5. Отклонения/уточнения и открытые вопросы

1. **Источник первого `trust_change` при validator-конфликте:** поскольку `materialize` создаёт ребро через `EdgeService.add_edge`, `on_edge_created` первым вызывает `report_conflict(reason="validation_conflict")` — событие пишется с `source="trust_manager:validation_conflict"`; последующий явный вызов из `materialize` с `source="materialize:validator"` идемпотентен и является no-op (по контракту §8.2 повторный вызов идемпотентен). Тест проверяет `reason="validation_conflict"`, один `trust_change` на ребро и допустимый `source` из двух. Если приёмка потребует строго `source="materialize:validator"`, можно передавать причину/источник в `add_edge` или не вызывать `report_conflict` в `on_edge_created` при наличии service — решение за архитектором.
2. **Первый владелец ребра не считается «подтверждением» для агрегата источника:** `on_edge_created` инициализирует `metadata["distinct_owners"]` фактическим числом владельцев, поэтому первое утверждение владельца не поднимает `user:<uuid>`/`origin:<origin>` с 0.5; при появлении второго различного `owner_id` доверие/источник растут по формуле (`0.5→0.75` у нового владельца и origin-агрегата; trust ребра `0.5→1.0`). Это соответствует именованному тесту «новый пользователь 0.5 — живёт и меняется» и §5.2 (no-op при `owner_id` уже в owners и `distinct_owners` совпал).
3. **Проекция trust на зеркала:** при изменении trust канона `TrustManager` синхронизирует `metadata["trust"]`/`conflict` существующих зеркал (`mirror_of`), не добавляя владельцев/источники и не трогая вес; `trust_of(зеркала)` и до этого возвращал значение канона.
4. **Легаси без владельца:** `report_conflict`/`on_confirmation`/`on_edge_created` для `graph.owner_id is None` + `edge.owner_id is None` + `scope="global"` не пишут trust/события; чтение — ленивый fallback по origin. У системных рёбер в пользовательском графе trust=1.0 и они вне промоушена.
5. **Новые `[pg]`-тесты не добавлялись** (по контракту 0.8 — не обязательны, сохранены 7 существующих passed); методы `PostgresStorage` для `trust_sources` задействованы в `init_schema` и SQL-миграции (`--apply`/`--check`), API `MemoryStorage` покрыт юнит-тестами.
6. **`inferred`:** `trust_origin` трактует `metadata["inferred"] is True` как `inferred` (0.5), даже если колонка `origin="user"`; `origin="inferred"` в M51 не добавлялся, поведение 0.7/0.2 сохранено.
7. **Одно ребро рабочей БД уже имело `metadata["trust"]` до миграции** (совпало с ожидаемым initial, поэтому `edges_to_set_trust=1093` из 1094); после apply `edges_missing_trust=0`, все 1094 имеют корректный trust в [0,1].
8. Противоречий контракту, блокирующих приёмку, не выявлено; открытых вопросов, требующих решения до приёмки Даши, нет (п.1 — уточнение источника события, поведение функционально соответствует контракту).

## 6. Git-гигиена

- `HEAD` = `146a859fdd536f04ec2ffb9ec1bff1da295551f0`; `main` = `origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85`; `v0.10.1` = `518569cc948eecb2db712810f4904e64ea9c5aee`.
- `git diff --cached --name-only` пуст; коммитов/пуша нет.
- Изменены только файлы из карты §12 контракта; новые файлы перечислены в §2; 17 удалённых `bug-reports/*.md` остались ` D` вне индекса; личный txt в `docs/` и `.env` не тронуты.
- Временные артефакты (бэкап, SQL-снимки/диагностические скрипты) — вне репозитория (`%TEMP%`); в отчёт не включены ПДн/сырые фразы/пароли/DSN с паролем.
