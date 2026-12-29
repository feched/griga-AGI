# 0.2 — Формальные сценарии приёмки Даши (ТС-01…ТС-10)

- **Автор:** Даша, тестировщик Griga AGI.
- **Основание:** `13-dasha-requirements.md` (ТС-01…ТС-10), `10-stepa-plan.md` §6/§8, `12-acl-input.md`, `11-schema-migration.md`, `03-brief-dasha.md`.
- **Среда:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `e2c248b`, PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`; `main` и `origin/main` = `985463a`.
- **Правила:** профиль «Даша» (`id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, 14 узлов, 4 ребра) не засоряется; сценарии изоляции/карантина/промоушена — на временных пользователях и `MemoryStorage`; `.env` не читается; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются; правки в `griga/`, `tests/`, `scripts/`, `docs/` не вносятся.
- **Критерий «зелёный ТС»:** все ожидания выполнены полностью, доказательство воспроизводимо. Частичное выполнение = FAIL с перечнем непроверенного.

---

## ТС-01. Self-слой

**Цель:** подтвердить, что self-core всегда видим (`scope='global'`, `origin='system'`), динамические self-рёбра — `scope='self'`, `answer_self`/ADR-043 работают в пользовательской сессии, DEBT-257 закрыт по сути, DEBT-259 реализован.

**Предусловия:** рабочая копия 0.2; SQLite/MemoryStorage; временный пользователь (не «Даша»).

**Данные:** self-model seed (`seed="self_model"`, узел `NodeType.SELF` «Гриша»); динамическое self-ребро с `scope='self'`.

**Шаги:**
1. Проверить сид self-core в `griga/dialogue.py` (`_seed_self_model`): узлы/рёбра `scope='global'`, `origin='system'`.
2. Загрузить обычный срез пользователя (`include_self=False`) — self-core виден, динамические self-рёбра отсутствуют.
3. Загрузить self-путь (`include_self=True` / `SelfFactsProvider`) — динамические self-рёбра видны.
4. Проверить `answer_self`/`tell_about_self`/ADR-043 в обычной сессии (временный пользователь): ответ использует CAN/CANNOT из self-core, без `include_self=True`.
5. Проверить, что self-узел/seed-ребро не участвуют в world-активации (`Spreader`), т.е. self-факт не выдан как мир (DEBT-257).
6. Проверить DEBT-259: `answer_self` перечисляет все `CAN`/`CANNOT` (тест `test_debt_259_all_cannot_listed`).

**Ожидаемый результат:** п.1–6 выполнены; self-core виден в обычном срезе, динамические self-рёбра — только в self-срезе; self-факт не выходит за self-ветку.

**Доказательство:** `pytest tests/test_0_2_self_path.py -o addopts= -q` (6 passed); `git diff griga/dialogue.py` (scope/origin сида); `tests/test_0_2_self_path.py::test_self_core_global_system_dynamic_self_scope`, `test_ordinary_session_graph_has_no_self_edges_and_dialogue_seeds_core`, `test_debt_259_all_cannot_listed`.

**Критерий PASS/FAIL:** PASS — все 6 пунктов подтверждены тестами/кодом; FAIL — хотя бы один пункт не подтверждён.

---

## ТС-02. Канон + зеркало

**Цель:** канон ребра живёт в слое владельца субъекта; `mirror_of` ставит только `EdgeService`; `sync_batch` идемпотентен; рефлексия/дедупликация не считают зеркало отдельным фактом; Hebb/Reflection/ретракция/negate/restore идут через `EdgeService`.

**Предусловия:** `EdgeService` в `griga/graph/edge_service.py`; временный пользователь A в `MemoryStorage`.

**Данные:** канон-ребро (owner=A), зеркало через `ensure_mirror(canon, scope=..., owner_id=...)`.

**Шаги:**
1. Создать канон в слое владельца субъекта (`source.owner_id` задан → `user`, глобальный субъект → `global`).
2. Проверить, что `mirror_of` появляется только через `EdgeService` (`ensure_mirror`/`sync_batch`/`promote`), вручную через `KnowledgeGraph.add_edge` — не появляется; зеркало имеет свой `id`, тот же триплет, целевой слой, `metadata["mirror_of"] = str(canonical.id)`.
3. Проверить идемпотентность `sync_batch`, обработку `failed`/`retry` (без транзакций, DEBT-101).
4. Проверить, что `Hebb`/`Forgetting`/`Supervised` используют `EdgeService`, и проверить, что `reflection.py` и `materialize.py` не пишут в `graph`/`storage` напрямую.
5. Проверить, что рефлексия/дедупликация/trust не считают зеркало отдельным фактом (ACL-05), число канонических фактов = 1.

**Ожидаемый результат:** п.1–3, 5 — выполнены; п.4 — вызовы `reflection.py` (`update_edge_weight`/`add_edge`/`save_edge`) и `materialize.apply_parse` (`graph.add_edge`) заменены/обёрнуты `EdgeService`.

**Доказательство:** `pytest tests/test_0_2_acl.py::test_acl_05_mirror_is_not_separate_fact`; `grep` по `griga/learning/reflection.py` (строки 315, 452, 457, 517, 692) и `griga/perception/materialize.py` (516, 533); `git status` (нет `tests/test_0_2_canon_mirror.py`); `git diff griga/learning/hebb.py griga/learning/forgetting.py griga/learning/supervised.py`.

**Критерий PASS/FAIL:** PASS — п.1–5 выполнены полностью; FAIL — п.4 не выполнен (частичное выполнение).

---

## ТС-03. `shared` и `origin`

**Цель:** `shared` без происхождения → `quarantine`, с происхождением → `global`; `origin` проставлен у новых записей и у существующих global по seed/системным меткам; новые `SCOPE_SHARED` не пишутся; `origin='legacy'` не запускает авто-промоушен.

**Предусловия:** `scripts/migrate_0_2.py`; `config.toml` (`[promotion].system_sources`).

**Данные:** артефакты `11-migration-dryrun.json`, `11-migration-apply.json`; фикстуры `shared` с/без происхождения; азбука/синонимы (`azbuka`, `synonyms`, `seed`).

**Шаги:**
1. Прогнать `migrate_0_2.py --dry-run`/`--check`; проверить счётчики `origin_system`, `origin_legacy`, `edges_shared_to_global`, `edges_shared_to_quarantine`, `warnings`.
2. Проверить правила миграции shared с/без происхождения и origin (`system`/`legacy`) юнит-тестами.
3. Проверить origin новых записей: `user`, `inferred`, `promoted`, `system`, `legacy`.
4. Проверить запрет нового `shared`: через `EdgeService`/`materialize`; `[pg]` CHECK в `schema.sql` (shared не входит в CHECK edges.scope).
5. Проверить, что `origin='legacy'` не запускает авто-промоушен.

**Ожидаемый результат:** правила выполняются; новых `shared` нет; `--check` OK; `warnings=[]`, `duplicates=0`.

**Доказательство:** `11-migration-dryrun.json` (`origin_system=120`, `origin_legacy=971`, `warnings=[]`, `duplicates=0`), `11-migration-apply.json`; `pytest tests/test_0_2_scope_origin.py` (6 passed); `tests/test_0_2_migration.py::test_shared_with_and_without_provenance`, `test_azbuka_and_synonyms_get_system_origin`, `test_new_shared_is_not_written_via_service`; `python scripts/migrate_0_2.py --check` → CHECK OK.

**Критерий PASS/FAIL:** PASS — все правила подтверждены тестами и артефактами; FAIL — любое расхождение. Примечание: в рабочей БД строк `shared` не оказалось (счётчики 0), правило проверено юнит-тестом.

---

## ТС-04. `graph_events` и индексы

**Цель:** в `graph_events` есть `owner_id UUID` (FK `ON DELETE SET NULL`) и `scope`; миграция аддитивна, backfill частичный, NULL = «неизвестно»; CHECK на `scope`/`origin` на nodes/edges; композитные индексы существуют; JSONB-индекс не создавался (решение 0.2).

**Предусловия:** `griga/storage/schema.sql`; БД Postgres `griga_v01` доступна (миграция применялась).

**Данные:** DDL-дифф `schema.sql`; `11-migration-apply.json` (`applied.graph_events=493`, before=after: users 3, nodes 995, edges 1091, graph_events 2892); `--check` (events_without_owner=2402, events_without_scope=2834).

**Шаги:**
1. Проверить наличие колонок `graph_events.owner_id UUID REFERENCES users(id) ON DELETE SET NULL`, `graph_events.scope`, колонок `scope`/`origin` и CHECK на `nodes`/`edges` по `schema.sql`.
2. Проверить наличие индексов `idx_nodes_owner_type`, `idx_nodes_owner_scope`, `idx_edges_owner_scope`, `idx_edges_owner_relation`, `idx_graph_events_owner`, `idx_graph_events_scope`; отсутствие JSONB-индекса; снятие `ux_edges_triple` и частичные уникальные индексы.
3. Проверить аддитивность/идемпотентность миграции: `--dry-run` до и после apply, `--check`.
4. Проверить, что backfill частичный и NULL не владелец (ACL-12, `test_events_backfill_is_partial_and_idempotent`).
5. Зафиксировать отсутствие JSONB-индекса как решение, не дефект.

**Ожидаемый результат:** п.1–3 подтверждены DDL/артефактами; п.4 — тестами.

**Доказательство:** `git diff griga/storage/schema.sql`; `11-migration-apply.json`; `pytest tests/test_0_2_migration.py` (9 passed); `ptyest tests/test_0_2_acl.py::test_acl_12_null_event_owner_is_not_owner`; `--check` CHECK OK. Примечание: отдельного `[pg]`-теста на вставку недопустимого `scope` в 0.2 нет (дефект D-03); проверка CHECK — по DDL и существующим `test_graph_postgres.py` (7 passed).

**Критерий PASS/FAIL:** PASS — колонки/CHECK/индексы/backfill подтверждены; FAIL — отсутствует обязательный элемент или он не работает.

---

## ТС-05. Карантин + trust + промоушен

**Цель:** `scope='quarantine'` не виден в обычном срезе; авто-промоушен при `trust ≥ 0.7`, `distinct_owners ≥ 2`, без конфликта; системные вне промоушена; один владелец не промоутится; CLI `promote`/`unpromote`; `graph_events` `action='promote'/'unpromote'`; анонимизация личного опыта; политика в конфиге.

**Предусловия:** `config.toml` `[trust]`/`[promotion]`; временный пользователь/`MemoryStorage`; `EdgeService`, `cli.py`.

**Данные:** дефолты `trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `auto_promote=true`, `require_manual_confirm=false`, `system_sources=["self_model","azbuka","synonyms","seed"]`; карантин-ребро с contributors A; contributors A+B; конфликт; системное ребро; личное ребро.

**Шаги:**
1. Создать мировое утверждение из сессии → `scope='quarantine'`, `owner_id=NULL`; проверить невидимость в обычном срезе (ACL-06) и видимость через `include_quarantine`/`quarantine_candidates`.
2. Проверить trust: 1 владелец → 0.5, авто-промоушена нет; 2 владельца → 1.0, авто-промоушен (без конфликта); конфликт → снижение trust и блок промоушена.
3. Проверить отказ промоушена системных (`origin='system'`) (ACL-08).
4. Проверить ручной CLI `promote`/`unpromote`: контрибьютор → успех + событие `promote` (`owner_id`/`scope`/`source='cli:promote'`); не-контрибьютор → отказ без события; `unpromote` возвращает в quarantine, системное/непромоушенное — отказ.
5. Проверить анонимизацию личного опыта (удалены `source`, `session_id`, `asserted_by`, `user_id`, `owner_id`; `anonymized=True`; личные фразы не в global) и отказ для личного ребра.
6. Проверить, что политика берётся из конфига (изменение `min_distinct_owners=3` меняет поведение без правки кода).

**Ожидаемый результат:** п.1–6 выполнены.

**Доказательство:** `pytest tests/test_0_2_promotion.py` (8 passed); `pytest tests/test_0_2_acl.py::test_acl_06_quarantine_hidden_in_ordinary_slice`, `test_acl_08_system_edge_not_promoted_or_unpromoted`, `test_acl_10_promotion_without_right_or_single_owner_refused`, `test_acl_11_permissions_and_promote_unpromote_work`; `config.toml` (строки 77–87); `grep` по `griga/interfaces/cli.py` (команды promote/unpromote).

**Критерий PASS/FAIL:** PASS — все 6 пунктов; FAIL — хотя бы один не подтверждён.

---

## ТС-06. Матрица ACL (вход)

**Цель:** `12-acl-input.md` заполнен и согласован с поведением; отказные тесты ACL-01…ACL-12 зелёные; ADR пишет пользователь (вход готов и передан).

**Предусловия:** `12-acl-input.md`, `tests/test_0_2_acl.py`.

**Шаги:**
1. Проверить полноту `12-acl-input.md` (§2 таблица актор×слой×read/write; §3 ACL-01…ACL-12; §4 вопросы для ADR).
2. Сопоставить каждое правило таблицы §2 с кодом (`materialize._apply_scope`, `graph._is_edge_visible`, `spreader._edge_allowed`, `edge_service`, `verifier`).
3. Прогнать `tests/test_0_2_acl.py -v` и сверить ID → имя теста → PASS.
4. Зафиксировать, что ADR по ACL не подменяется текстом архитектора/Даши (пишет пользователь).

**Ожидаемый результат:** 12/12 ACL-тестов PASS; таблица §2 соответствует коду; ADR не подменён.

**Доказательство:** `12-acl-input.md`; `pytest tests/test_0_2_acl.py -v` (12 passed, 0 skipped).

**Критерий PASS/FAIL:** PASS — 12/12 + соответствие; FAIL — расхождение.

---

## ТС-07. Верификатор self-путь

**Цель:** провайдер `SelfFactsProvider` (`griga/graph/self_view.py`) читает self-слой лениво и только в self-интенте; `include_self=True` только в self-сессии; в обычной сессии self-факт не выдаётся за мир; второй полный граф не создаётся.

**Предусловия:** `self_view.py`, `verifier.py` (`self_provider`), `dialogue.py` (self-ветка).

**Шаги:**
1. Проверить, что `SelfFactsProvider` читает `load_all_edges(owner_id, include_self=True, include_quarantine=False)` и отдаёт `scope='self'` + self-core (`scope='global'`, `origin='system'`, `seed='self_model'`).
2. Проверить, что в обычном ходе верификатор не вызывает провайдер (`test_provider_not_called_in_ordinary_verifier_intent`), а в self-интенте вызывает (`test_provider_called_only_in_self_intent`).
3. Проверить `include_self=False` в обычной сессии и отсутствие self-фактов в world-ответе (ACL-04).
4. Проверить, что `answer_self`/ADR-043 в обычной сессии работают через self-core без `include_self=True`.
5. Проверить по коду, что `SelfFactsProvider` не создаёт второй полный `KnowledgeGraph` (ленивое чтение из storage).

**Ожидаемый результат:** п.1–5 выполнены.

**Доказательство:** `griga/graph/self_view.py` (строки 30–60: чтение только self/core); `git diff griga/speech/verifier.py` (`self_provider`); `pytest tests/test_0_2_self_path.py` (6 passed); `test_acl_04_self_fact_is_not_world_fact`.

**Критерий PASS/FAIL:** PASS — все пункты; FAIL — утечка self в обычный ход или вызов провайдера вне self-ветки.

---

## ТС-08. Миграция

**Цель:** бэкап до изменений; dry-run без записи; apply идемпотентен; правила применены; регрессия 25 реплик не хуже baseline; подграф «Даша» = 14 узлов, 4 ребра до и после.

**Предусловия:** `scripts/migrate_0_2.py`; БД `griga_v01`; бэкап в `%TEMP%\griga\backup-0.2\`; baseline `14-regression-baseline.json`.

**Шаги:**
1. Проверить `manifest.json`: путь, `format`, размер файла, sha256, totals (users 3, nodes 995, edges 1091, graph_events 2892), `dasha 14/4`; файл не пуст; бэкапа нет в git.
2. Запустить `--dry-run` и `--check`; сравнить totals и planned до/после apply; проверить идемпотентность (после apply planned edges_*=0, events_*=0).
3. Проверить `11-migration-apply.json`: before=after по totals; `check.ok=true`, violations=[]; `dasha 14/4`.
4. Проверить регрессию: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK (total=25 allowed=25 failed=0, json_sha256 `09b0c2a9…`); baseline не перегенерирован.
5. Проверить подграф «Даша» через `--check`/dry-run: 14 узлов / 4 ребра; `python -m griga users` показывает «Дашу»; тестовые пользователи не задели её подграф.

**Ожидаемый результат:** все пункты подтверждены; бэкап — JSON-fallback допустим по плану (оговорено в отчёте Антона).

**Доказательство:** `manifest.json` (2 861 963 байт, sha256 `8a0242cd…`), `11-migration-dryrun.json`, `11-migration-apply.json`; вывод `--dry-run` (planned edges=0, events_backfilled=0), `--check` → CHECK OK; 9 passed; CHECK OK.

**Критерий PASS/FAIL:** PASS — все пункты; FAIL — несоответствие инвариантов или регрессия хуже baseline.

---

## ТС-09. Тесты на отказы (5 обязательных + дополнительные)

**Цель:** подтвердить 5 обязательных отказов DoD и ACL-06…ACL-12 зелёными.

**Предусловия:** `tests/test_0_2_acl.py`; `MemoryStorage` и существующие `[pg]`-тесты.

**Данные:** ACL-01…ACL-12 из `12-acl-input.md`.

**Шаги:**
1. Прогнать `pytest tests/test_0_2_acl.py -v` и сопоставить ID → функция.
2. Подтвердить 5 обязательных: ACL-01 (A не видит B), ACL-02 (активация не тянет из `user:{other}`), ACL-03 (прямая запись в general запрещена), ACL-04 (self-узел не выводится как факт о мире), ACL-05 (`mirror_of` не считается отдельным фактом).
3. Подтвердить дополнительные: ACL-06…ACL-12.
4. Зафиксировать, что `[pg]`-тесты существующие — 7 passed; новых `[pg]`-тестов 0.2 нет (отражено в отчёте, не PASS по умолчанию).

**Ожидаемый результат:** 12/12 PASS, 0 skipped.

**Доказательство:** `tests/test_0_2_acl.py` (строки 51, 78, 102, 136, 175, 204, 229, 249, 269, 291, 341, 379); `pytest tests/test_0_2_acl.py -v` → 12 passed; `pytest tests/test_graph_postgres.py -q` → 7 passed.

**Критерий PASS/FAIL:** PASS — все 12 и 5 обязательных зелёные; FAIL — любой отказ не подтверждён/падает.

---

## ТС-10. Регрессия и гигиена

**Цель:** полный pytest 0 failed с зафиксированными числами; 25 реплик 9 passed; pyflakes без новых ошибок; все `--check` 0.1 OK; гигиена git соблюдена.

**Предусловия:** текущая рабочая копия, ветка `foundation`, HEAD `e2c248b`.

**Шаги:**
1. `pytest -q -o addopts=` — зафиксировать passed/skipped/failed.
2. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK.
3. `pyflakes griga` и `pyflakes scripts` — только известные 3 unused (`forgetting.Edge`, `constructions.lru_cache`, `generator.GraphPattern`) и существующий `scripts/demo_validation.py`.
4. `--check` скриптов 0.1: `map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline` → CHECK OK.
5. `git status --porcelain`/`git diff --stat`: только утверждённые изменения 0.2 + `bug-reports/phase0-02/`; 17 удалённых `bug-reports/*.md` не в индексе (статус ` D`); личный untracked txt в `docs/` не в индексе; `main`/`origin/main` = `985463a`; коммитов/пуша нет; `.env` не читался.

**Ожидаемый результат:** п.1–5 выполнены.

**Доказательство:** выводы команд (см. `22-dasha-report.md`).

**Критерий PASS/FAIL:** PASS — все пункты; FAIL — падения/лишние файлы в индексе/изменённые main/origin/main.
