# 0.2 — Отчёт Даши о приёмке блока «Разграничение и достройка»

- **Дата:** 29.12.2026. **Среда:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `e2c248b`, PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`; `main` = `origin/main` = `985463a`.
- **Сценарии:** `bug-reports/phase0-02/21-dasha-scenarios.md`.
- **Профиль «Даша»:** `python -m griga users` → `a4a19732… пользователь`, `9ed291b6… Саша`, `d4b6fc2d-940e-4c40-8d75-3eeb7717d608 Даша`; подграф «Даша» = **14 узлов / 4 ребра** (dry-run, `--check`, manifest — до и после apply). Профиль не засорялся: все сценарии изоляции/карантина/промоушена — на временных пользователях/`MemoryStorage`.

---

## 1. Итоговая таблица ТС

| ТС | PASS/FAIL | Факт | Доказательство |
|---|---|---|---|
| **ТС-01** Self-слой | **PASS** | self-core `scope='global'`, `origin='system'`; динамические self-рёбра `scope='self'`; self-core виден в обычном срезе; `answer_self`/ADR-043 работают в пользовательской сессии; DEBT-257 закрыт по сути; DEBT-259 реализован (все `CAN`/`CANNOT`). | `pytest tests/test_0_2_self_path.py -o addopts= -q` → 6 passed; `tests/test_0_2_self_path.py::test_self_core_global_system_dynamic_self_scope`, `test_ordinary_session_graph_has_no_self_edges_and_dialogue_seeds_core`, `test_debt_259_all_cannot_listed`; `git diff griga/dialogue.py` (сид `scope/origin`). |
| **ТС-02** Канон + зеркало | **FAIL** (частично) | Канон+зеркало и `mirror_of` через `EdgeService` работают; `sync_batch`; ACL-05 зелёный. **Не выполнено п.4:** `griga/learning/reflection.py` по-прежнему пишет напрямую `self.kg.update_edge_weight/add_edge/save_edge` (строки 315, 452, 457, 517, 692), `griga/perception/materialize.py` — `graph.add_edge` (516, 533); файл `tests/test_0_2_canon_mirror.py` из плана P3/ТС-02 отсутствует (зеркало покрыто только ACL-05). | `grep` по `reflection.py`/`materialize.py`; `git status` (reflection.py не изменён; `tests/test_0_2_canon_mirror.py` нет); `pytest tests/test_0_2_acl.py::test_acl_05_mirror_is_not_separate_fact` PASSED. |
| **ТС-03** `shared` и `origin` | **PASS** | Правила `shared` (без происхождения → quarantine, с происхождением → global), `origin` (`system`/`legacy`/`user`/`inferred`/`promoted`), новые `shared` не пишутся — подтверждены тестами; `--dry-run`/`--check`: `origin_system=120`, `origin_legacy=971`, `warnings=[]`, `duplicates=0`. В рабочей БД строк `shared` не было (счётчики 0), правила проверены юнит-тестами миграции. | `11-migration-dryrun.json`, `11-migration-apply.json`; `pytest tests/test_0_2_scope_origin.py -o addopts= -q` → 6 passed; `tests/test_0_2_migration.py::test_shared_with_and_without_provenance`, `test_azbuka_and_synonyms_get_system_origin`, `test_new_shared_is_not_written_via_service`. |
| **ТС-04** `graph_events` + индексы | **PASS** (с замечанием) | DDL аддитивен: `graph_events.owner_id UUID REFERENCES users(id) ON DELETE SET NULL`, `graph_events.scope`, `scope`/`origin` + CHECK на `nodes`/`edges`; индексы `idx_nodes_owner_type`, `idx_nodes_owner_scope`, `idx_edges_owner_scope`, `idx_edges_owner_relation`, `idx_graph_events_owner`, `idx_graph_events_scope`; `ux_edges_triple` снят, частичные уникальные созданы; JSONB-индекса нет (решение 0.2). Backfill частичный: `applied.graph_events=493`, NULL допустимы (`events_without_owner=2402`, `events_without_scope=2834`), `--check` OK; `before=after` totals. **Замечание:** отдельного `[pg]`-теста на вставку недопустимого `scope` в 0.2 нет. | `git diff griga/storage/schema.sql`; `11-migration-apply.json`; `pytest tests/test_0_2_migration.py -o addopts= -q` → 9 passed; `test_acl_12_null_event_owner_is_not_owner`; `migrate_0_2.py --check` → `CHECK OK`. |
| **ТС-05** Карантин + trust + промоушен | **PASS** | `quarantine` не виден в обычном срезе; trust по различным `owner_id` (1 → 0.5, 2 → 1.0), пороги из `config.toml` (`trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `auto_promote=true`, `require_manual_confirm=false`, `system_sources=[...]`); конфликт снижает trust и блокирует авто-промоушен; системные вне промоушена; CLI `promote`/`unpromote` с аудитом `graph_events`; анонимизация metadata; политика из конфига. | `pytest tests/test_0_2_promotion.py -o addopts= -q` → 8 passed; `tests/test_0_2_acl.py::test_acl_06`, `test_acl_08`, `test_acl_10`, `test_acl_11` PASSED; `config.toml` строки 77–87; `griga/interfaces/cli.py` (promote/unpromote). |
| **ТС-06** Матрица ACL (вход) | **PASS** | `12-acl-input.md` заполнен (§2 таблица актор×слой×read/write, §3 ACL-01…ACL-12, §4 вопросы для ADR); 12/12 отказных тестов зелёные; ADR не подменён — вход готов и передан пользователю. | `12-acl-input.md`; `pytest tests/test_0_2_acl.py -v` → 12 passed, 0 skipped. |
| **ТС-07** Верификатор self-путь | **PASS** | `SelfFactsProvider` (`griga/graph/self_view.py`) лениво читает self-слой + self-core; в обычном интенте не вызывается, в self-интенте вызывается; `include_self=True` только в self-ветке; второй полный граф не создаётся (чтение из storage). | `griga/graph/self_view.py:16–80`; `git diff griga/speech/verifier.py`; `pytest tests/test_0_2_self_path.py` → 6 passed (`test_provider_not_called_in_ordinary_verifier_intent`, `test_provider_called_only_in_self_intent`); `test_acl_04_self_fact_is_not_world_fact`. |
| **ТС-08** Миграция | **PASS** | Бэкап JSON-fallback (допустим планом): `0.2-20261229T145303Z.json`, 2 861 963 байт, sha256 `8a0242cdc93d695699721f3514485fcd28ba7c6a1be9382308cb6988003c1d6f`, `manifest.json` totals (3/995/1091/2892), `dasha 14/4`; бэкап вне git. `--dry-run`/`--check` OK; идемпотентность: после apply `edges_*=0`, `events_backfilled=0`; `--check` OK; «Даша» 14/4. Регрессия 25 реплик: 9 passed; baseline CHECK OK (total=25 allowed=25 failed=0, `json_sha256=09b0c2a9…`), baseline не перегенерирован. | `manifest.json`; `11-migration-dryrun.json`; `11-migration-apply.json`; вывод `scripts/migrate_0_2.py --dry-run/--check`; `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK. |
| **ТС-09** Тесты на отказы (5 обязательных + доп.) | **PASS** | ACL-01…ACL-12 зелёные, 0 skipped; 5 обязательных подтверждены по именам: `test_acl_01_a_does_not_see_b`, `test_acl_02_activation_does_not_pull_other_user_edges`, `test_acl_03_direct_general_write_refused`, `test_acl_04_self_fact_is_not_world_fact`, `test_acl_05_mirror_is_not_separate_fact`. Существующие `[pg]`-тесты: 7 passed; новых `[pg]` 0.2 нет (замечание). | `pytest tests/test_0_2_acl.py -v` → 12 passed; `tests/test_0_2_acl.py:51,78,102,136,175,204,229,249,269,291,341,379`; `pytest tests/test_graph_postgres.py -q` → 7 passed. |
| **ТС-10** Регрессия и гигиена | **PASS** | `pytest -q -o addopts=` → **1213 passed, 6 skipped, 0 failed** (подтверждает отчёт Антона; 6 skipped — старые регрессии m46/m47_2/m48 из-за отсутствия локальных логов). 25 реплик → 9 passed; baseline CHECK OK. `pyflakes griga` → только известные 3 unused (`forgetting.Edge`, `constructions.lru_cache`, `generator.GraphPattern`); `pyflakes scripts` → существующий `scripts/demo_validation.py`. Все 4 `--check` скриптов 0.1 → CHECK OK. `git status`: только утверждённые изменения 0.2 + `bug-reports/phase0-02/`; 17 удалённых `bug-reports/*.md` не в индексе (` D`); личный untracked txt в `docs/` не в индексе (`??`); `git diff --cached` пуст; `main`=`origin/main`=`985463a`; коммитов/пуша нет (HEAD `e2c248b`); `.env` не читался. | Выводы команд раздела 2. |

---

## 2. Фактические выводы команд (копии)

- Полный прогон: `1213 passed, 6 skipped, 11916 warnings in 83.36s (0:01:23)`; пропущены только 6 старых тестов (m46/m47_2/m48 — отсутствуют локальные логи).
- Новые тесты 0.2 (5 файлов): `41 passed` (acl 12 + scope_origin 6 + promotion 8 + migration 9 + self_path 6). Файла `tests/test_0_2_canon_mirror.py` нет.
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed`; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`.
- `scripts/migrate_0_2.py --dry-run` → `DRY-RUN OK`; totals 3/995/1091/2892; planned edges_*=0, events_backfilled=0, `events_left_null=2389`; `dasha 14/4`; `warnings=[]`, `duplicates=0`.
- `scripts/migrate_0_2.py --check` → `CHECK OK`; `events_without_owner=2402`, `events_without_scope=2834`, `dasha 14/4`.
- `pyflakes griga` → 3 известных unused; `pyflakes scripts` → `demo_validation.py`.
- `map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check` → все `CHECK OK`.
- `git rev-parse main origin/main` → оба `985463ae54930f37b4c214bc2c44ab7726e57c85`; `HEAD` = `e2c248b`; `git diff --cached --name-only` пуст.
- `python -m griga users` → три профиля, включая `d4b6fc2d-940e-4c40-8d75-3eeb7717d608 Даша`.

---

## 3. Оценка незакрытых пунктов `20-anton-report.md` и блокировка DoD 0.2

| № | Пункт | Блокирует DoD 0.2? | Обоснование (по `10-stepa-plan.md` §6/§8, `13-dasha-requirements.md`) |
|---|---|---|---|
| 1 | **DEBT-260 (минимальная часть) не реализована** | **ДА — блокер** | DoD §8 прямо требует: «DEBT-260 — минимальная часть + решение по остатку»; §1 п.3 и P7.1 — в 0.2; `griga/learning/reflection.py` не изменён, правки в `dialogue.py` по фактам того же диалога нет, тест отсутствует. Вторая часть («тон беседы») — вне DoD (открытый вопрос). |
| 2 | **`reflection.py`/`materialize.py` не полностью через `EdgeService`** | **ДА — блокер ТС-02** (не обязательно DoD-строки про mirror) | `13-dasha-requirements.md` ТС-02 п.4 требует, чтобы вызовы `learning/` и `materialize.py` были заменены/обёрнуты; фактически `reflection.py:315,452,457,517,692` и `materialize.py:516,533` пишут напрямую. DoD §8 «mirror_of ставит только EdgeService; sync_batch идемпотентен» при этом выполнен (ACL-05), поэтому это дефект ТС-02, а не срыв строки DoD про зеркала. |
| 3 | **Бэкап — JSON-дамп (fallback), не `pg_dump`; восстановление не автоматизировано** | Нет | План §10/`11-schema-migration.md` §3 явно допускают JSON-fallback при отсутствии `pg_dump` и оговаривают ручное восстановление по manifest; `manifest.json` валиден (размер/sha256/totals). Замечание P3 на 0.3. |
| 4 | **ACL-запрет в легаси-контексте (`owner_id=None`) не включается** | Нет | Риск-митигация плана §7: легаси-тесты сохраняют поведение; ACL-03 проверяется в пользовательском графе. Замечание/долг P3 (в 0.3 — включить по умолчанию и переписать легаси-фикстуры). |
| 5 | **Зеркала только по явному вызову** | Нет | Решение 0.2 (вопрос 3/11 плана): автоматические зеркала не создаются; сервис `ensure_mirror/sync_batch` реализован и покрыт ACL-05. Не дефект. |
| 6 | **Нет отдельных `[pg]`-тестов 0.2** | Нет (замечание P2/P3) | `13-dasha-requirements.md` ТС-04 п.3/ТС-09 предполагают `[pg]`-проверку CHECK; Postgres доступен (существующие `test_graph_postgres.py` — 7 passed, миграция `--check` OK), поэтому отсутствие `[pg]`-тестов на `scope='shared'`/недопустимый `scope` и storage-фильтры — пробел покрытия, не срыв функциональности. |
| 7 | **Нет `tests/test_0_2_canon_mirror.py`** | Нет (замечание P2) | План P3 и ТС-02 называют этот файл; фактически канон/зеркало проверяются только `test_acl_05` в `test_0_2_acl.py`; `sync_batch` failure/retry-сценарий не покрыт отдельным тестом. |

**Вывод по блокировке:** DoD 0.2 в полном объёме **не выполнен** минимум из-за п.1 (DEBT-260 минимальная часть — прямая строка чек-листа §8) и частичного ТС-02 (п.4). Пункты 3–5 — допустимые планом ограничения; 6–7 — пробелы тестового покрытия.

---

## 4. Дефекты для Антона (Даша не исправляла)

### D-01 [P1, блокер приёмки] DEBT-260 минимальная часть не реализована
- **Ожидание:** при наличии событий в контексте рефлексия не отбрасывает факты того же диалога (`dialogue.py:829–847`, `reflection.py`); тест добавлен (план §1 п.3, P7.1, DoD §8).
- **Факт:** `griga/learning/reflection.py` не изменён (`git status` его не показывает); в `dialogue.py` нет правки по фактам того же диалога; теста DEBT-260 в `tests/test_0_2_*.py` нет.
- **Шаги воспроизведения:**
  1. `git status --porcelain griga/learning/reflection.py` → пусто.
  2. `Select-String -Path griga/learning/reflection.py -Pattern "самого диалога|same_dialogue|events"` → нет реализации.
  3. `Select-String -Path tests/test_0_2_*.py -Pattern "260|same_dialogue"` → нет теста.
- **Критерий закрытия:** реализована минимальная часть + unit-тест; решение по «тону беседы» зафиксировано лиду (вне DoD).

### D-02 [P2, блокер ТС-02] `reflection.py` и `materialize.apply_parse` пишут в обход `EdgeService`
- **Ожидание:** вызовы `graph.update_edge_weight/add_edge/save_edge` из `learning/reflection.py` и `materialize.py` заменены/обёрнуты `EdgeService`; в `graph_events` есть записи (ТС-02 п.4, P3).
- **Факт:** `griga/learning/reflection.py:315, 452, 457, 517, 692` — прямые `self.kg.update_edge_weight/add_edge` и `self.kg.storage.save_edge`; `griga/perception/materialize.py:516, 533` — `graph.add_edge(candidate/edge, session_id=...)` (сервис не передаётся). Hebb/Forgetting/Supervised переведены.
- **Шаги воспроизведения:**
  1. `Select-String -Path griga\learning\reflection.py -Pattern "update_edge_weight|add_edge|save_edge"` → 5 прямых вызовов.
  2. `Select-String -Path griga\perception\materialize.py -Pattern "add_edge"` → 516, 533.
  3. `git diff griga/learning/reflection.py` → пусто.
- **Критерий закрытия:** все перечисленные вызовы идут через `EdgeService` (или обёрнуты), регрессия 25 реплик и полный pytest — без ухудшения.

### D-03 [P2] Отсутствует `tests/test_0_2_canon_mirror.py` и покрытие `sync_batch`
- **Ожидание:** отдельный файл `tests/test_0_2_canon_mirror.py` (план P3, `13-dasha-requirements.md` ТС-02) с проверкой канона, `mirror_of`, идемпотентности `sync_batch`, `failed`/`retry`.
- **Факт:** файла нет; канон/зеркало покрыты только `tests/test_0_2_acl.py::test_acl_05_mirror_is_not_separate_fact`.
- **Шаги воспроизведения:** `Test-Path tests\test_0_2_canon_mirror.py` → `False`; `Select-String -Path tests\*.py -Pattern "sync_batch"` → нет тестов.
- **Критерий закрытия:** добавлен файл/тесты на `ensure_mirror`, `sync_batch` (идемпотентность, ошибка элемента → `failed`/`retry`), `reconcile_mirrors`.

### D-04 [P3, замечание] Нет `[pg]`-тестов на CHECK 0.2 и storage-фильтры; бэкап — JSON-fallback без автоматического restore
- **Факт:** Postgres доступен (миграция `--check` OK, `test_graph_postgres.py` 7 passed), но новых `[pg]`-тестов 0.2 нет (`Select-String -Path tests\test_0_2_*.py -Pattern "postgres|\[pg\]"` → пусто). Бэкап — `json_tables` (разрешён планом), автоматическое восстановление не реализовано.
- **Шаги воспроизведения:** выполнить grep по новым тестам; прочитать `manifest.json` (`format: json_tables`).
- **Критерий закрытия:** добавить `[pg]`-тесты на `save_edge` (`scope/origin` CHECK, `scope='shared'` отвергается) и на `load_all_*` фильтры; описать процедуру восстановления из JSON в 0.3 (или включить `pg_dump` в окружение).

### D-05 [P3, долг] ACL-запрет не включается в легаси-контексте (`owner_id=None`)
- **Факт:** план §7 явно сохраняет легаси-поведение `KnowledgeGraph(storage)` без владельца; ACL-03 проверяется в пользовательском графе.
- **Шаги воспроизведения:** `git diff griga/graph/graph.py` — проверка `enforce_acl` включается при `owner_id`/`session_id`.
- **Критерий закрытия:** решение лида/Стёпы на 0.3 (включить запрет по умолчанию и адаптировать легаси-фикстуры).

---

## 5. Вердикт

**0.2 НЕ ПРИНЯТ.**

Причина: не выполнена прямая строка DoD §8 «DEBT-260 — минимальная часть + решение по остатку» (D-01) и частично не выполнен ТС-02 п.4 (D-02, плюс D-03 пробел покрытия). Остальные ТС-01, ТС-03…ТС-10 — PASS; полный прогон 1213 passed / 6 skipped / 0 failed, регрессия 25 реплик 9 passed и baseline CHECK OK, миграция идемпотентна (dry-run после apply = 0 изменений), подграф «Даша» 14/4 не изменён, гигиена git соблюдена (`main`/`origin/main` = `985463a`, 17 удалённых и личный txt не в индексе, коммитов нет).

**Для повторной приёмки:** закрыть D-01, D-02, D-03 (по возможности D-04), прогнать полный `pytest -q -o addopts=`, 25 реплик, `capture_regression_baseline.py --check`, `migrate_0_2.py --dry-run/--check`, `pyflakes griga`, сверить «Даша» 14/4.

---

## 6. Артефакты

- `bug-reports/phase0-02/21-dasha-scenarios.md` — формальные сценарии ТС-01…ТС-10.
- `bug-reports/phase0-02/22-dasha-report.md` — этот отчёт.
- Входные/сопутствующие: `11-migration-dryrun.json`, `11-migration-apply.json`, `12-acl-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `manifest.json` (вне git: `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\manifest.json`).
