# Отчёт Антона — блок 0.2 «Разграничение и достройка»

- Дата: 29.12.2026, ветка `foundation`, HEAD `e2c248b`, коммитов/пуша нет.
- Выполнено по `10-stepa-plan.md`, `11-schema-migration.md`, `12-acl-input.md`, `13-dasha-requirements.md`.

## 1. Изменённые и новые файлы

Изменены:
- `config.toml` — секции `[trust]` и `[promotion]` (дефолты плана).
- `griga/config.py` — `TrustPolicy`, `PromotionConfig`, валидация `min_distinct_owners >= 2`, парсинг секций.
- `griga/storage/schema.sql` — аддитивный DDL 0.2 (колонки/CHECK/индексы/частичные уникальные).
- `griga/storage/postgres.py` — `scope/origin` в `save_node/save_edge`, `ON CONFLICT (id)`, `save_edges_batch`, `load_all_*` с `include_self/include_quarantine`, `log_event(owner_id, scope)`.
- `griga/storage/memory.py` — те же фильтры, `save_edges_batch`, `owner_id/scope` в событиях.
- `griga/graph/edge.py` — `SCOPE_SELF/SCOPE_QUARANTINE`, `ORIGIN_*`, `VALID_ORIGINS`, `ScopeViolationError`, поля `scope/origin`, `effective_scope`, `is_mirror`, `canonical_edge_id`.
- `griga/graph/node.py` — `scope/origin`, `effective_scope`.
- `griga/graph/graph.py` — `include_self/include_quarantine/enforce_acl`, фильтрация слоёв, ACL-запрет записи в general, аудит с `owner_id/scope`.
- `griga/perception/materialize.py` — мировые факты пользовательской сессии → `quarantine` (owner NULL), origin при записи, `effective_scope` через колонку.
- `griga/thinking/spreader.py` — `quarantine`/`self` отсекаются, self-слой только при `include_self`.
- `griga/learning/hebb.py`, `forgetting.py`, `supervised.py` — изменения веса через `EdgeService`.
- `griga/dialogue.py` — `EdgeService`, `SelfFactsProvider`, self-core `scope='global', origin='system'`, self-core всегда видим.
- `griga/speech/verifier.py` — `self_provider`, self-факты подмешиваются только в self-интенте.
- `griga/speech/generator.py` — DEBT-259: перечисление всех `CAN`/`CANNOT` в `answer_self`.
- `griga/interfaces/cli.py` — команды `promote`/`unpromote` (`--user`, edge_id, `--reason`, `--admin`), аудит `cli:promote`/`cli:unpromote`.
- `tests/test_m21_functional.py` — ожидания обновлены под DEBT-259 (все CAN/CANNOT).

Новые:
- `griga/graph/edge_service.py` — `EdgeService`, `EdgeChange`, `BatchResult`: запись/вес/статусы, `ensure_mirror`, `sync_batch`, `reconcile_mirrors`, `quarantine_candidates`, trust, `promote`/`unpromote`, анонимизация metadata.
- `griga/graph/self_view.py` — `SelfFactsProvider`.
- `scripts/migrate_0_2.py` — `--backup`, `--dry-run` (по умолчанию), `--apply`, `--check`, `--backup-file`.
- `tests/test_0_2_acl.py` (ACL-01…ACL-12), `test_0_2_scope_origin.py`, `test_0_2_promotion.py`, `test_0_2_migration.py`, `test_0_2_self_path.py`.
- `bug-reports/phase0-02/11-migration-dryrun.json`, `11-migration-apply.json`, `20-anton-report.md`.

## 2. DDL (`griga/storage/schema.sql`)

Аддитивны: `nodes.scope/origin`, `edges.scope/origin` с CHECK (`shared` в CHECK edges не входит), `graph_events.owner_id UUID REFERENCES users(id) ON DELETE SET NULL`, `graph_events.scope`; индексы `idx_nodes_owner_type`, `idx_nodes_owner_scope`, `idx_edges_owner_scope`, `idx_edges_owner_relation`, `idx_graph_events_owner`, `idx_graph_events_scope`; `ux_edges_triple` снят, созданы частичные `ux_edges_global_triple/user/self/quarantine` и `idx_edges_session_scope`; узлы — `ux_nodes_global/self/quarantine_name_type` (user оставлен). JSONB-индекс не создавался (решение 0.2).

## 3. Миграция данных

- Бэкап вне git: `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\0.2-20261229T145303Z.json` (json_tables fallback, 2 861 963 байт, sha256 `8a0242cdc93d695699721f3514485fcd28ba7c6a1be9382308cb6988003c1d6f`); `manifest.json` рядом. `pg_dump` в PATH не сработал/отсутствовал — использован JSON-дамп таблиц.
- Dry-run (`11-migration-dryrun.json`): users=3, nodes=995, edges=1091, graph_events=2892; planned: self-core nodes 88, user nodes 218, global legacy 689; self-core edges 20, dynamic self 7, origin system 120/legacy 971, events owner backfilled 493/scope 58/left null 2386; warnings=[]; duplicates=0; «Даша» 14/4.
- Применение: первый `--apply` упал на FK `graph_events.owner_id → users` (в событиях UUID удалённых пользователей); backfill ограничен существующими `users`, повторный идемпотентный `--apply` прошёл. Итог: totals до=после (3/995/1091/2892), обновлено `graph_events` 493; `--check` → `CHECK OK`; `events_without_owner=2402`, `events_without_scope=2834` (NULL = «до миграции/неизвестно»); «Даша» 14 узлов / 4 ребра до и после.
- Идемпотентность: повторный план даёт `edges_* = 0`, `events_backfilled = 0`.

## 4. Результаты проверок

- `pytest -q -o addopts=` → **1213 passed, 6 skipped, 0 failed** (до 0.2: 1172 passed, 6 skipped; +41 новых тестов 0.2).
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**.
- `capture_regression_baseline.py --check` → **CHECK OK**, total=25 allowed=25 failed=0, json_sha256 `09b0c2a9…` (baseline не перезаписывался).
- `pyflakes griga scripts` → только известные 3 unused в `griga` (`forgetting.Edge`, `constructions.lru_cache`, `generator.GraphPattern`) и существующий `scripts/demo_validation.py`; новых ошибок 0.2 нет.
- `--check` скриптов 0.1: `map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline` → все **CHECK OK**.
- `scripts/migrate_0_2.py --dry-run` и `--check` → OK; «Даша» 14/4.
- Коммитов/пуша нет; `main` не тронут; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не тронуты/не стейджены; `.env` не читался/не цитировался.

## 5. План коммитов (для лида после приёмки Даши)

1. `feat(storage): add scope/origin columns, graph_events owner/scope and 0.2 indexes`
2. `feat(graph): scope-aware loading, quarantine/self filters and ACL write guard`
3. `feat(graph): EdgeService canonical/mirror writes and batch sync`
4. `feat(config): TrustPolicy and PromotionConfig for quarantine promotion`
5. `feat(cli): promote/unpromote quarantine edges with graph_events audit`
6. `feat(speech): verifier self-path and self-core answers (DEBT-257, DEBT-259)`
7. `feat(migration): scripts/migrate_0_2.py dry-run/apply/check with backup`
8. `test(0.2): ACL refusal tests, scope/origin, promotion, canon/mirror, self-path`
9. `docs(phase0.2): anton report and migration outputs`

## 6. Ограничения и что осталось / открытые вопросы

- **DEBT-260 (минимальная часть) не реализована**: не правил отбрасывание фактов того же диалога при событиях в `dialogue.py/reflection.py`; тест не добавлен. Нужно решение/доделка до приёмки DoD 0.2 или фиксация частичного закрытия (вопрос лиду/Стёпе).
- **Не все вызовы переведены на EdgeService**: Hebb/Forgetting/Supervised и создание сервиса в `Dialogue` сделаны; `materialize.apply_parse` по-прежнему пишет через `graph` (ACL-карантин и origin работают), `reflection.py` напрямую вызывает `kg.update_edge_weight/add_edge/save_edge` (обёртка сервиса не встроена). Зеркала `ensure_mirror/sync_batch/reconcile_mirrors` реализованы и покрыты тестом ACL-05, но автоматических зеркал в рантайме нет (по плану 0.2 — только явный вызов).
- **ACL-03 в легаси-контексте**: запрет прямой записи в general и уход мира в карантин включаются для графа с владельцем (`owner_id` задан) и сессией; граф без владельца/сессии сохраняет прежнее поведение, иначе ломались 1172 старых теста (риск-митигация плана).
- **Полезные тесты `[pg]` отдельно не добавлялись**; проверка Postgres — существующими `[pg]`-тестами (входят в общий прогон) и `migrate_0_2.py --apply/--check` на рабочей БД.
- **Бэкап**: формат `json_tables` (fallback), не `pg_dump`; восстановление из JSON-дампа скриптом не автоматизировано (оговорено в плане, восстановление вручную/по manifest).
- Открытые вопросы Стёпе/лиду: (1) доделывать ли DEBT-260 в 0.2; (2) переводить ли `reflection.py`/`materialize.py` полностью на EdgeService до приёмки; (3) судьба `SCOPE_SHARED` после 0.2 (оставлена только для чтения легаси).
