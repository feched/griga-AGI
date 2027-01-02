# 99-final-report.md — Итоговый отчёт: Phase 0 — блок 0.9 «Хвосты» и закрытие Phase 0

- **Дата:** 01.01.2027.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`.
- **HEAD:** `81c4436` = `origin/foundation`; **изменения 0.9 находятся в рабочем дереве и не закоммичены**; коммитов/пуша/стейджа нет.
- **`main` / `origin/main`:** `985463a` — не тронуты.
- **Тег `v0.10.1`:** аннотированный объект `ee36c65` → коммит `518569c` — не тронут.
- **Статус:** **0.9 ПРИНЯТ.** **ТС-01…ТС-18 — PASS (18 из 18), FAIL — 0** (`24-dasha-recheck-report.md`). Цикл приёмки: первый прогон `22-dasha-report.md` — **15 PASS / 3 FAIL** (ТС-06, ТС-07, ТС-17) и дефекты **D-09-01…D-09-04** (+ замечание по TZ) → исправления Антона `23-anton-fix-report.md` → повторная проверка Даши `24-dasha-recheck-report.md` — **18/18 PASS, FAIL 0**.
- **Автор отчёта:** Стёпа, архитектор. Финальный отчёт создан только чтением артефактов и git-состояния; изменён только этот файл `bug-reports/phase0-09/99-final-report.md`; `00–13/20–24` не перезаписывались; код/тесты/конфиг/`docs/` не правились; коммитов/пуша нет.
- **Итог:** **Phase 0 (0.1–0.9) закрыта**, фундамент приведён в порядок и готов к Phase 1; коммит/пуш 0.9 — по команде лида/пользователя.

---

## 1. Шапка и итог приёмки

| Параметр | Значение |
|---|---|
| Дата отчёта | 01.01.2027 (артефакты фиксов/повторной проверки `23`/`24` датированы 02.01.2027) |
| Ветка | `foundation` |
| HEAD | `81c4436` = `origin/foundation`; изменения 0.9 в рабочем дереве, не закоммичены |
| `main` / `origin/main` | `985463a` — не тронуты |
| Тег `v0.10.1` | аннотированный `ee36c65` → `518569c` — не тронут |
| Первый прогон Даши | **15 PASS / 3 FAIL** (ТС-06, ТС-07, ТС-17; D-09-01…D-09-04; TZ-замечание) — `22-dasha-report.md` |
| Фиксы Антона | D-09-01…D-09-04 и TZ исправлены — `23-anton-fix-report.md` |
| Повторная проверка Даши | **18/18 PASS, FAIL 0** — `24-dasha-recheck-report.md` |
| Итог 0.9 | **0.9 ПРИНЯТ**, DoD 0.9 выполнен |
| Phase 0 | **закрыта (0.1–0.9)**, готова к переходу в Phase 1 после коммита/пуша по команде |

---

## 2. Что реализовано (9 результатов / P1–P9)

### 2.1. P1 — мёртвый код (результат 1)
- Канон инвентаризации 0.1 — `bug-reports/phase0-01/15-dead-code.json` (`commit=518569c`, sha256 `61af5bc2…`): **90 записей — 27 candidate, 61 excluded_dynamic, 2 needs_manual** (в исходном плане 0.9 указаны 23/7/60 — это числа до решений `pre0.2/10-stepa-decisions.md` §5/§7; фактический канон и `--check` — 27/61/2; сверка — §5).
- **Candidate: 27 проверены по HEAD** (static `git grep`, dynamic grep 9 паттернов, AST/ревью): **25 удалено, 2 оказались устаревшими** (`tests/test_m47_5_arbiter.py` отсутствует с 0.5; в `tests/test_m48_dialog_regression.py` уже нет импорта `json`). Удалены:
  - production/scripts: `griga/graph/azbuka._data`, `azbuka_case_sensitive_words`; `griga/graph/graph.for_owner`, `neighbors`; импорт `Edge` в `griga/learning/forgetting.py`; `SELF_NAME_LABEL`, `EVENT_TIME_LABEL` в `griga/perception/models.py`; `PerceptionParser._best_event_object`; `SyntaxTree.adjectives_of`; импорт `lru_cache` в `griga/speech/constructions.py`; импорт `GraphPattern` в `griga/speech/generator.py`; `Verifier._numeric_claims`; импорт `RelationType` в `scripts/demo_validation.py`;
  - 12 неиспользуемых импортов в тестах (`test_reflection_flow`, `test_m13_events`, `test_m45_verifier`, `test_m47_2_coreference` ×5, `test_m47_2_identity`, `test_m49_language_profile`, `test_m50_shared_scope`, `test_validation`).
- **needs_manual:** `working_ttl_turns` удалён полностью (поле `MemoryConfig`, чтение `load_config`, ключ `[memory] working_ttl_turns` в `config.toml`); `xpos` оставлен как публичное поле `SyntaxToken`, заполняется `parse_conllu` и покрыт тестом `test_0_9_dead_code.py::test_syntax_token_keeps_xpos`. Исторические 7 needs_manual уже были переведены в excluded_dynamic в pre0.2 (29.12.2026); текущих needs_manual после P1 — 0.
- **61 excluded_dynamic не тронуты** (включая `NodeType.CONSTRUCTION`, `last_activation`/`last_memory`, callback'и визуализатора и др.); **LLM-атрибуты повторно не удалялись** (0.5 уже удалил LLM-инфраструктуру; `last_llm_*` на HEAD отсутствуют; grep LLM — 3 whitelist/0 вне).
- `pyflakes griga scripts` = **0**; тесты не удалялись/не скипались; `tests/test_0_9_dead_code.py` — 5 passed.

### 2.2. P2 — DEBT-015 / `delete_user` (результат 8)
- Новый `griga/memory/retention.py`: `DeleteUserReport`, `delete_user_data(storage_or_graph, user_id, dry_run=False)`.
- `UserDirectory.delete_user` (`griga/memory/users.py`); `TrustManager.forget_user` (`griga/graph/trust.py`); storage API в `MemoryStorage` и `PostgresStorage`: `delete_user`, `delete_sessions_for_user`, `delete_quota`, `delete_trust_source`, `delete_graph_events(..., session_id=...)`.
- **Полный каскад:** все узлы/рёбра владельца (включая гештальты, `answer_trace`, `dream_replay`, эпизоды, M51-рефлексии, USER-узел); `graph_events` по `owner_id`/`entity_id`/`session_id` (включая pre-existing create-аудит 0.2 с сырыми `metadata`/`source`); `trust_sources user:<id>`; сессии; `user_quotas`; освобождение фактически занятых слотов/диска в `resource_pool`; строка `users` — последней; для Postgres — единая транзакция.
- **Сохранены:** `origin:*` в `trust_sources` (5 ключей), анонимные глобальные агрегаты `reflection_aggregate_global`/`general_reflection_global`, чужие `user:*`/данные других пользователей; системные узлы/рёбра без owner.
- **Сирот нет** (`remaining_orphans=0`), повторный вызов идемпотентен (нули), `dry_run` ничего не меняет; `dry-run` — режим CLI по умолчанию (`scripts/delete_user.py`, `--apply` только явно).
- Исправления после первой приёмки: **D-09-02** (не перерасходовать пул за закрытую сессию), **D-09-03** (освобождать пул по квоте без сессий), **D-09-04** (явный `--dry-run` приоритетнее `--apply`) — см. §4. Тесты: `tests/test_0_9_delete_user.py` — 5 passed; `docs/DEBT.md` — DEBT-015 closed.

### 2.3. P3 — D-05: ACL по умолчанию (результат 9)
- `KnowledgeGraph(enforce_acl=True)` (по умолчанию) проверяет запись **всегда**, независимо от `owner_id`: `scope="global"` без владельца разрешён только при `origin in {"system", "promoted"}` или явном `system_context=True`; `system_context=True` + `owner_id` → `ValueError("system_context requires owner_id=None")`; проверка распространяется на `add_node`/`add_edge` и metadata `scope`/`origin`; `for_session`/`reload`/`for_owner` прокидывают флаг.
- `griga/reflection/aggregates.py::_system_graph` создаёт/использует граф с `system_context=True` для анонимных глобальных агрегатов.
- `enforce_acl=False` в `griga/` и `tests/` отсутствует (проверено grep = 0 и тестом); легаси-фикстуры переведены: автоматическая миграция **276 вызовов в `tests/`**, 111 существующих тестовых файлов (в основном явный `system_context=True`), точечные хелперы 0.6/0.7/0.8, CLI ingest, eval-раннер, baseline-инструменты; регрессия 25 — с `system_context=True`, baseline сохранён.
- Тесты: `tests/test_0_9_acl_default.py` — 9 passed (включая запрет записи в `general` без `owner_id` для node/edge/через metadata, разрешение `system_context=True`/`origin=system`, owner-граф, `apply_parse`/`Dialogue` без owner → `ScopeViolationError`).

### 2.4. P4 — свип retention и приватность create-аудита (результаты 2/5/11)
- **Свип:** `scripts/sweep_retention.py` — `--dry-run` по умолчанию, `--apply`, `--dry-run`, `--now`, `--retention-days`, `--owner-id`, `--json`, `--storage`, `--dsn`; `purge_expired_answer_traces` только явный; `retention_days=7` сохранён (`Config`/`load_config`/`config.toml`), валидация `<1` осталась; **автосвип не включён** — нет потоков/таймеров/вызовов из `Dialogue.__init__/turn/close_session` (spy = 0); `close_session` по-прежнему чистит только трассы своей сессии после 0.7-рефлексии. Тесты `tests/test_0_9_retention_sweep.py` — 4 passed; 0.6 (48)/0.7 (74) зелёные.
- **Create-аудит (наблюдение 0.8 §5.1):** `KnowledgeGraph._audit_entity_payload` — белый список: `id`, `type`/`relation_type`, `confidence`/`weight`, `status`, `scope`, `origin`, `owner_id`, `metadata_keys` (без значений), `metadata_sha256`, для node — `name_sha256`, для edge — `source_id`/`target_id`; без сырых metadata/имён/фраз. `graph_events.source` — короткий код (`^[a-z0-9_:-]{1,32}$`) или `redacted`; `_audit_source_code`; короткие коды `answer_trace`/`gestalt`/`dream_replay`/`reflection` сохранены (тесты 0.6/0.7/0.8 зелёные). Старые события не переписываются (удаляются только `delete_user` для владельца); `test_graph_postgres.py::test_audit_log_keeps_source_text` сохранён, ожидание переведено на `source="redacted"` и отсутствие сырой фразы/metadata (7 `[pg]` passed). Тесты `tests/test_0_9_create_audit_privacy.py` — 4 passed. Остаточное ограничение: сырой `metadata.source`/`phrase` в самих фактовых узлах/рёбрах остаётся (не в новых create-событиях), зафиксировано в 10/11/12.

### 2.5. P5 — хвосты долгов и документации (результаты 2/7)
- **DEBT-101:** `ResourceManager.reconcile(dry_run=True)` + `ReconcileReport` (`griga/session/resources.py`): сверяет `user_quotas` с фактическим использованием открытых сессий (max бюджета), освобождает подвисшие слоты/диск, пересчитывает пул по целевым квотам, не уводит в минус, идемпотентен; `dry-run` не меняет. `scripts/reconcile_slots.py` (dry-run по умолчанию/`--apply`/`--json`). Тесты `tests/test_0_9_slots_reconcile.py` — 4 passed. Транзакционная атомарность графа+аудита не вводилась (принято как ограничение single-process: идемпотентность/компенсация; отражено в 12-adr-input).
- **DEBT-014:** критерий ADR-005 (asserted-факт → durable; вопрос/эмоция — нет) закреплён `tests/test_0_9_memory_criterion.py` — 3 passed; закрыт в `docs/DEBT.md`.
- **DEBT-107:** закрыт по факту структурных JSONL-логов 0.4 (`logger.py`, schema v1, `dt_ms`, счётчики); отдельные метрики — Phase 1.
- **DEBT-111:** `tomli` сохранён в `requirements.txt` (нужен Python 3.10, `config.py:12–15`); `DeprecationWarning` pymorphy2 (`inspect.getargspec()`) отфильтрован узко на время `MorphAnalyzer()` в `Morphology.__init__`; тест `-W error::DeprecationWarning` — rc=0 (`normal_form: кошка`, `tomli ok`).
- **`docs/DEBT.md`:** перегенерирован по триажу 0.1: **130 уникальных ID** (130 строк основной таблицы; закрыто `closed=83`); триаж 93/11/7/6/5/3/3/2; закрыты 7 Phase 0.9 (`DEBT-004, 107, 110, 111, 301, 303, 304`) + `DEBT-015, 328, 101, 014`; ранее закрытые не переоткрыты; `DEBT-001` остаётся open (Phase 1), `DEBT-013` — open «позже» (Phase 1/2); артефакты `13-debt-triage.csv` sha `688285b2…`, `15-dead-code.json` sha `61af5bc2…` не изменены. `DEBT-328` closed с исправленной записью (202 паттерна, строгий AST-тест, en/zh — Phase 2).
- **ADR/доки (P7):** `docs/ARCHITECTURE.md` (§2.4 схема metadata, §10 актуальные открытые вопросы, §11 ADR-051 + пометки отсутствующих 0.2–0.8/0.9), `docs/README.md` (статусы ADR), `docs/adr/README.md` (Phase 0: ADR 0.2–0.8 отсутствуют, текст — пользователь; вход 0.9 — `12-adr-input.md`; пропуск ADR-007 сохранён; 0052+ не заняты). Тексты ADR 0.2–0.8/0.9 не писались; существующие ADR не изменялись; живые `README.md`/`CHANGELOG.md`/`docs/USAGE.md`/`docs/Home.md`/`docs/VISION.md`/`docs/ROADMAP.md` не тронуты.

### 2.6. P6 — парсер полностью на декларативных паттернах (результат 3)
- `NodeType.PATTERN = "pattern"` добавлен в `griga/graph/node.py` (аддитивно; не metadata/CONSTRUCTION).
- Новые модули: `griga/perception/pattern_nodes.py`, `pattern_bank.py`, `pattern_engine.py`; данные `griga/perception/parser_patterns.json`.
- Pattern-узлы живут только в системном in-memory графе (`load_pattern_graph`, `MemoryStorage`, `system_context=True`, `scope=global`, `origin=system`, `service=True`, `owner_id=None`); в рабочей БД pattern-узлов **0**. Roundtrip node↔spec; `sync_pattern_nodes` идемпотентен; валидация id/kind/priority/enabled/match/emit/regex/дублей — `ValueError("parser pattern ...")`; кэш банка по `(resolved_path, mtime_ns, size)` с инвалидацией и `clear_pattern_bank_cache`; `enabled=false` отключает правило.
- **После D-09-01:** **202 паттерна** (`lexicon 139 / regex 43 / ontology 15 / frame 5`), все `language="ru"`, из них **76 `lexicon.runtime_*`**; строгий AST-скан `parser.py`/`deep_parser.py`: **0** кириллических не-docstring литералов, **0** `re.compile`; все таблицы/регулярки/онтология читаются через `self.patterns`/`_C(...)`; `pattern_engine.py` — язык-независимые `PatternContext`/matchers/`emit`, без русских данных; `_EMOTION_LEXICON` оставлен ленивым Mapping-адаптером для внешнего импорта.
- Поведение сохранено (`test_parser.py`, `DeepParser`, 1518 passed, регрессия 25/baseline); изменение pattern-узла меняет разбор без правки кода, `enabled=false` отключает правило — покрыто `tests/test_0_9_parser_patterns.py` — 10 passed. DEBT-328 закрыт; en/zh — Phase 2.

### 2.7. P8 — CI и единая команда (результат 5)
- `requirements-dev.txt`: `pyflakes==4.0.3`.
- `scripts/check_all.py`: полный `pytest -q -o addopts=`, `pytest -m pg`, `pyflakes griga scripts`, отчёт `pyflakes tests`, регрессия `capture_regression_baseline.py --check`, `migrate_0_2.py --check`, `migrate_0_8.py --check`, SHA трёх baseline-артефактов, git-status; `--no-db`/`--quick`, `--json`; подпроцессам **принудительно** выставляется `TZ=UTC` (после TZ-фикса — §4).
- `.github/workflows/ci.yml`: push/pull_request, `ubuntu-latest`, Python 3.10, сервис PostgreSQL 16 (`griga_v01_test`), `GRIGA_TEST_DATABASE_URL`, установка `requirements.txt` + `requirements-dev.txt`, `python scripts/check_all.py`; без `GRIGA_DATABASE_URL`, секретов, LLM-ключей и опасных `--apply`/`delete_user`/`sweep_retention`.
- **Критерий зелёного — сценарий:** полный pytest (1466+52) passed / 0 skipped, `-m pg` 7 passed / 0 skipped, регрессия 25 = baseline, целевые 0.2/0.4/0.5/0.6/0.7/0.8 и сценарные проверки; только unit-зелёный без сценария не считается зелёным. Тесты `tests/test_0_9_ci_contract.py` — 8 passed. `PyYAML` в окружении отсутствует — `ci.yml` проверен структурно/контрактным тестом (не библиотечным YAML-парсером).

### 2.8. P9 — отчёт исполнителя
- `20-anton-report.md`; уточнения/исправления — `23-anton-fix-report.md`; финальные числа и приёмка — `24-dasha-recheck-report.md`; итог — этот файл.

---

## 3. Ход работ

1. **Стёпа (архитектор):** `10-stepa-plan.md` (22 ответа, P1–P9, риски, DoD, срок), `11-0-9-contract.md` (канон), `12-adr-input.md` (вход/индекс ADR), `13-dasha-requirements.md` (ТС-01…ТС-18). `00`/`01` не перезаписывались.
2. **Антон (P1–P9):** реализованы мёртвый код, delete_user, D-05, retention sweep, create-аудит, DEBT-101/014/107/111, docs/DEBT.md, ADR-пометки, pattern-парсер, CI/`check_all.py`; первый отчёт `20-anton-report.md`: **1513 passed / 0 failed / 0 skipped** (1466 + 47 новых), 9 файлов `test_0_9_*` = 47 тестов.
3. **Даша, первая приёмка (`21-dasha-scenarios.md`, `22-dasha-report.md`):** **15 PASS / 3 FAIL** — ТС-06 (D-09-01: в парсере оставались 152+26 русских литералов, DEBT-328 закрыт преждевременно), ТС-07 (D-09-02/03/04: пул/квоты/CLI dry-run в delete_user/reconcile_slots), ТС-17 (сводный closure из-за ТС-06/07). Дополнительно замечание: `check_all.py` не переопределял `TZ` при не-UTC родительском окружении (граничные тесты дат). Данные/гит/изоляция — OK.
4. **Антон, исправления (`23-anton-fix-report.md`):** D-09-01…D-09-04 и TZ исправлены; добавлены тесты; повторные прогоны: **1518 passed / 0 failed / 0 skipped** (1466 + 52 новых), 9 файлов `test_0_9_*` = 52 теста, 202 паттерна.
5. **Даша, повторная проверка (`24-dasha-recheck-report.md`):** D-09-01…D-09-04 и TZ подтверждены; ТС-06 PASS, ТС-07 PASS, ТС-17 PASS; **итог 18/18 PASS, FAIL 0**; приёмка 0.9 пройдена.
6. **Стёпа:** финальный отчёт `99-final-report.md` (этот файл); коммит/пуш не выполнялись.

---

## 4. Дефекты первой приёмки и исправления

### D-09-01 (ТС-06, блокирующий) — парсер не полностью на декларативных паттернах; DEBT-328 закрыт преждевременно
- **Факт:** AST-скан всех не-docstring строковых констант с кириллицей: `parser.py` — **152**, `deep_parser.py` — **26**; примеры `{"я","меня","мне","мной"}`, `{"не","ни"}`, `"поэтому"`, `"если"`, `{"помогать","помочь"}` и др.; тест проверял только top-level Assign и аргументы `re.*` (ложно зелёный); DEBT-328 закрыт при 126 паттернах.
- **Исправление:** все оставшиеся литералы вынесены в pattern-данные: добавлены **76** lexicon-паттернов `lexicon.runtime_*`; всего **202 паттерна** (`lexicon 139 / regex 43 / ontology 15 / frame 5`), все `ru`; в `parser.py` заменено 149 констант + 3 f-строки, в `deep_parser.py` — 26; доступ через `_C(...)` → `PatternBank`. Строгий AST-скан: `parser.py` — **0**, `deep_parser.py` — **0** кириллических констант вне docstring; `re.compile` — 0. Тест `test_parser_sources_have_no_hardcoded_regex_or_russian_tables` обходит все `ast.Constant` (кроме docstring) и проверяет аргументы `re.*`; добавлен `test_runtime_words_live_in_pattern_data` (`runtime_*` в банке/графе, `>=200` паттернов). `docs/DEBT.md`: DEBT-328 closed с корректной записью (202 паттерна, строгий AST-тест, en/zh — Phase 2; убрана старая формулировка M49/`UserDirectory.set_language`).
- **Проверка:** `tests/test_0_9_parser_patterns.py` — 10 passed; `test_parser.py`/`test_m31_deep_parser.py`, 0.2/0.4/0.5/0.6/0.7/0.8 и регрессия 25 зелёные; поведение не изменилось (1518 passed; baseline `09b0c2a9…`).

### D-09-02 (ТС-07, существенный) — `delete_user` перерасходовал `resource_pool` за закрытую сессию
- **Факт:** закрытая сессия A (бюджет 1/10, квота/пул уже освобождены) + открытая сессия/квота B 1/10, пул 1/10 → `delete_user_data(A)` возвращал 1 слот из пула, пул становился 0/0, учёт B терялся (суммировались бюджеты всех сессий, включая закрытые).
- **Исправление:** возврат пула считается по фактической `user_quotas` (`slots_used`, `disk_used_mb`) с ограничением текущим использованием пула, а не по бюджетам всех сессий. Ручной сценарий: A закрыт 1/10/квота 0/0, B открыт 1/10, пул 1/10 → `delete_user_data(A)` → `sessions=1, quotas=1, pool_slots_released=0, remaining_orphans=0`; пул **1/10**, квота B **1/10**, данные B целы. Тест `test_delete_user_does_not_release_closed_session_budget_again` passed.

### D-09-03 (ТС-07, существенный) — не освобождался пул при «подвисшей» квоте без сессий
- **Факт:** A — квота `slots_used=2, disk=20`, сессий нет; B — 1/10; пул 3/30 → удаление A давало `pool_slots_released=0`, пул оставался 3/30 (2 слота/20 MB удалённого A не освобождены; `remaining_orphans` ложно 0).
- **Исправление:** при удалении освобождаются фактические слоты/диск из `user_quotas` (с ограничением пула), затем квота удаляется. Ручной сценарий: A 2/20 без сессий, B 1/10, пул 3/30 → `delete_user_data(A)` → `sessions=0, quotas=1, pool_slots_released=2, remaining_orphans=0`; пул **1/10**; повтор → `pool_slots_released=0`, пул 1/10. Тест `test_delete_user_releases_quota_without_sessions` passed.

### D-09-04 (ТС-07, средний/безопасность) — `--apply --dry-run` выполнял удаление/применение
- **Факт:** `scripts/delete_user.py --apply --dry-run` удалял пользователя (`dry_run=false`); аналогично `scripts/reconcile_slots.py` применял изменения; противоречило help/`sweep_retention.py`.
- **Исправление:** `dry_run = bool(args.dry_run) or not bool(args.apply)` в `scripts/delete_user.py:49` и `scripts/reconcile_slots.py:52`. Проверено: `--apply --dry-run` и `--dry-run --apply` → `dry_run=true`/`mode=dry-run`, ничего не меняется, rc=0; `--apply` → удаляет/применяет. Тесты `test_delete_user_cli_dry_run_wins_over_apply` и расширенный `test_reconcile_script_dry_run_and_apply` passed.

### TZ в `scripts/check_all.py` (замечание первой приёмки)
- **Факт:** `env.setdefault("TZ", "UTC")` не переопределял не-UTC `TZ` родителя; при `TZ=Europe/Moscow` около полуночи 3 pre-existing date-boundary теста (`test_m13_events::test_event_turn_is_acknowledged_as_story`, `test_m16_context::test_event_time_is_metadata_not_graph_node`, `test_m16_context::test_snapshot_exposes_event_time_for_tooltip`) сравнивают локальный `date.today()` с UTC `SystemTimeProvider`.
- **Исправление:** `_run()` после слияния env явно ставит `run_env["TZ"] = "UTC"`; `run_checks()` — `env["TZ"] = "UTC"`; тест `test_check_all_forces_utc_even_with_non_utc_parent_env` passed. Фактически: `TZ=Europe/Moscow python scripts/check_all.py` → **ИТОГ: OK, rc=0**, полный pytest **1518 passed**; `--no-db` → **ИТОГ: OK, rc=0**, 1518 passed, явная строка про пропуск `[pg]`. Сами 3 date-boundary теста остаются pre-existing граничным дефектом (не регрессия 0.9; кандидат в Phase 1/мелкий фикс).

---

## 5. Фактические проверки (итог 0.9)

### 5.1. Тесты и регрессия
| Проверка | Результат |
|---|---|
| Полный `pytest -q -o addopts=` (TZ=UTC) | **1518 passed, 0 failed, 0 skipped** (`102.06s`; **1466 базовых + 52 новых**) |
| Новые `tests/test_0_9_*.py` (9 файлов) | **52 passed**: `acl_default` 9, `ci_contract` 8, `create_audit_privacy` 4, `dead_code` 5, `delete_user` 5, `memory_criterion` 3, `parser_patterns` 10, `retention_sweep` 4, `slots_reconcile` 4 |
| Существующие тесты | не удалены, не скипнуты; 111 существующих тестовых файлов изменены (в основном `system_context=True` легаси-фикстур) |
| `pytest -q -o addopts= -m pg` | **7 passed, 0 skipped** (1511 deselected) на тестовой БД; без БД — только корректный `skip` `[pg]`, без падений |
| Целевые блоки | 0.2 — 51 passed; 0.4 — 65 passed; 0.5 (`no_llm`/`russian_only`/`construction_nodes`) — 6/5/7 = **18 passed**; 0.6 — 48 passed; 0.7 — 74 passed; 0.8 — 59 passed; `test_0_3_no_direct.py` — 6 passed |
| Регрессия 25 | `test_0_5_realizer_regression.py` + `test_m45_dialog_regression.py`: **12 passed** |
| Baseline | `capture_regression_baseline.py --check`: **CHECK OK**, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline **не перезаписан**; SHA: json `2A0E43EA…`, md `AAE9B2BC…`, realizer `AB63E059…` — совпали |
| `pyflakes` | `griga scripts` — **0** предупреждений (rc=0); `tests` — **38** информационных (не удалялись) |
| `scripts/check_all.py` (TZ=Europe/Moscow) | **ИТОГ: OK, rc=0**; pytest 1518 passed, `-m pg` 7 passed/0 skipped, pyflakes 0, baseline CHECK OK, `migrate_0_2/0_8` CHECK OK, 3 SHA OK |
| `scripts/check_all.py --no-db` (TZ=Europe/Moscow) | **ИТОГ: OK, rc=0**; pytest 1518 passed; явно `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped…`; migrate checks CHECK OK |
| `migrate_0_2.py --check` / `migrate_0_8.py --check` | **CHECK OK** / **CHECK OK** (`ok=true`; только `--check`, без `--apply`) |
| 0.1 `--check` | `collect_dead_code.py --check` OK (`items=90 candidates=27`, sha `61af5bc2…`); `triage_debt.py --check` OK (`rows=130 sha256=688285b2…`); `map_llm_traces.py --check` OK (`rows=1661 sha256=713d7956…`); `capture_regression_baseline.py --check` OK |
| LLM-критерий | 285 файлов, **3 whitelist-строки / 0 вне whitelist** (`test_0_5_no_llm.py` 6 passed) |
| Parser/bank | **202 паттерна** (`lexicon 139 / regex 43 / ontology 15 / frame 5`), 76 `lexicon.runtime_*`, все `ru`; graph/bank 202; AST кириллицы 0/0; `re.compile` 0; pattern-узлов в рабочей БД 0 |
| DEBT.md | 130 уникальных ID, 130 строк основной таблицы, `closed=83`; DEBT-328 closed (запись исправлена: 202 паттерна, строгий AST-тест, en/zh — Phase 2); `13-debt-triage.csv` sha `688285b2…`, `15-dead-code.json` sha `61af5bc2…`, `0051-reflection-v0.md` sha `fb79dce8…` не изменены |

### 5.2. SQL read-only и неизменность рабочей БД
- Снимок до/после: `core_sha256=f4c2e980eef484bc922f61ba33e697eb3c6b59fc9233a9f4f75459a26f0934fb` — совпал (и совпадает со снимком предыдущей приёмки). Рабочая БД не менялась; на ней выполнялись только read-only SELECT и `migrate_0_2/0_8 --check`; `--apply` миграций/delete_user/sweep/reconcile не запускались.
- Таблицы (8): `edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users` — новых DDL/таблиц нет.
- Итоги: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`; `temp_users=0`, `temp_user_keys=0`; `NULL scope/origin` 0/0.
- **Даша** (`d4b6fc2d-…`) — **18/6** (`user/legacy` 18; рёбра `session/user` 1, `user/legacy` 4, `user/user` 1; trust 0.5 ×6; `answer_trace=0`).
- **«Пользователь»** (`a4a19732-…`) — **203/258 с обязательной оговоркой**: 200 базовых + 3 `answer_trace` (`user/inferred`, pre-existing); `sessions=1`, `user_quotas=1` (1/4, disk 0/512), пул 1/16, 10 событий 2973–2982 (8 с `session_id=d9bc…`, 2 `safety allow` без session_id), карантин 1 ребро/0 узлов. 200/258/`answer_trace=0`/`sessions=0` — только по отдельной команде лида, в 0.9 не достигался.
- **Третий профиль** (`9ed291b6-…`, Саша) — **5/4**.
- Сессия `d9bc30c63080479cac86887c267fddfa` не тронута: `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`, `closed_at=NULL`.
- `trust_sources=8`: 5 `origin:*` (`system 1.0`, `user 0.5`, `legacy 0.5`, `promoted 0.8`, `inferred 0.5`) + 3 `user:<uuid>` 0.5; счётчики 0/0, неизвестных ключей 0.
- `docs/DEBT.md`: 130 уникальных ID, 130 строк, `closed=83`; `DEBT-328` closed с корректной записью; артефакты триажа/инвентаризации не изменены.

### 5.3. Git-гигиена
- Ветка `foundation`; HEAD `81c4436` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; staged пуст; коммитов/пуша 0.9 нет.
- 17 удалённых `bug-reports/*.md` — только ` D` вне индекса (pre-existing); личный txt в `docs/` — untracked, не в индексе; `.env` не в индексе/не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline-файлы, `13-debt-triage.*`, `15-dead-code.*` не изменены.
- `bug-reports/phase0-09/00…13, 20…24` не перезаписывались (создан только `99-final-report.md`); Дашей создавались только `21/22/24`, Антоном — `20/23`; все `10/11/12/13` — архитектором.
- Изменения 0.9 в рабочем дереве (не закоммичены): **новые** `griga/perception/{parser_patterns.json, pattern_nodes.py, pattern_bank.py, pattern_engine.py}`, `griga/memory/retention.py`, `scripts/{check_all.py, delete_user.py, reconcile_slots.py, sweep_retention.py}`, `.github/workflows/ci.yml`, `requirements-dev.txt`, `tests/test_0_9_*.py` (9 файлов), артефакты `bug-reports/phase0-09/`; **изменённые** `config.toml`, `griga/{config.py, graph/graph.py, graph/node.py, graph/azbuka.py, graph/trust.py, memory/users.py, session/resources.py, reflection/aggregates.py, perception/parser.py, perception/deep_parser.py, perception/models.py, perception/syntax.py, perception/morphology.py, interfaces/cli.py, evaluation/multi_turn.py, learning/forgetting.py, speech/constructions.py, speech/generator.py, speech/verifier.py}`, `scripts/demo_validation.py`, `docs/{DEBT.md, ARCHITECTURE.md, README.md, adr/README.md}`, `bug-reports/phase0-01/tools/capture_regression_baseline.py`, `bug-reports/phase0-05/tools/capture_regression_realizer.py`, 111 существующих test-файлов (в основном `system_context=True`); pre-existing 17 ` D` и личный txt не трогались.

---

## 6. DoD 0.9 и закрытие Phase 0

### 6.1. Чек-лист DoD 0.9
- [x] **Мёртвый код:** 27 candidate разобраны по HEAD (25 удалено + 2 устарели), 2 needs_manual решены (`working_ttl_turns` удалён, `xpos` оставлен + тест), 61 excluded_dynamic не тронуты (включая 7 бывших manual и LLM-атрибуты — LLM не удалён дважды); `pyflakes griga scripts` = 0; тесты зелёные.
- [x] **Сломанное починено/закрыто:** DEBT-101 (reconcile слота; не-ACID атомарность — принятое ограничение), DEBT-014 (критерий ADR-005 + тест), DEBT-015 (delete_user), DEBT-107 (логи 0.4), DEBT-110/111 (CI; pymorphy2/tomli), DEBT-328 (pattern-парсер), D-05 (ACL default), свип retention (явный), create-аудит (приватность), needs_manual, `docs/DEBT.md`.
- [x] **Парсер полностью на декларативных паттернах:** `NodeType.PATTERN`, `parser_patterns.json` (202 паттерна, 76 runtime), in-memory pattern-граф, кэш, `parser.py`/`deep_parser.py` без кириллических литералов/`re.compile`; DEBT-328 closed; 1466+52 passed / 0 skipped; регрессия 25 baseline.
- [x] **Мультиязычность:** шаблонов (175 ru) достаточно; полная мультиязычность/отказ от шаблонов — Phase 2; en/zh-заглушек/данных нет; коды языка — параметр сессии.
- [x] **Тесты/CI:** регрессия 25 (12 passed, baseline `09b0c2a9…` не перезаписан, SHA файлов совпали) + новые `tests/test_0_9_*.py` (52 passed) на 0.9; 0.2/0.4/0.5/0.6/0.7/0.8 зелёные; `scripts/check_all.py` + `.github/workflows/ci.yml` + `requirements-dev.txt`; критерий зелёного — сценарий; `TZ=UTC` принудительно в `check_all.py`.
- [x] **ADR/DEBT.md:** `docs/DEBT.md` по триажу 0.1 (130 ID, `closed=83`; закрыты 7 Phase 0.9 + 015/328/101/014; DEBT-001/013 — позже); ADR 0.2–0.8 не подменены, вход/индекс/пометки в `12-adr-input.md` и таблицах; живые доки не тронуты; `13-debt-triage.*`/`15-dead-code.*` не изменены.
- [x] **DEBT-015/delete_user:** полный каскад, pre-existing create-аудит удалён, `origin:*`/глобальные агрегаты/чужие данные сохранены, сирот 0, идемпотентно, dry-run по умолчанию; D-09-02/03/04 исправлены.
- [x] **D-05:** ACL по умолчанию, запрет записи в `general` без `owner_id` (тест), легаси-фикстуры переведены, `enforce_acl=False` нет, регрессия 25 baseline сохранён.
- [x] **Свип retention:** `scripts/sweep_retention.py` dry-run/`--apply`, `retention_days=7`, автосвип отсутствует (spy 0), рабочая БД не менялась.
- [x] **Create-аудит:** новые create-события — whitelist/`metadata_sha256`/`redacted`, старые события не переписываются; остаточный сырой `metadata.source` фактов зафиксирован.
- [x] **Phase 0 closure:** нет LLM (3 whitelist/0 вне), три графа/слои разграничены и защищены ACL/trust, тело v0 работает (Dialogue/realizer/Verifier/CLI/agent; 0.2–0.8 контракты зелёные), хвосты закрыты, мёртвого кода нет (`pyflakes griga scripts` 0), всё стабильно: **1518 passed / 0 failed / 0 skipped**, `[pg]` 7 passed/0 skipped, регрессия 25 baseline, `check_all.py` OK (TZ=Europe/Moscow и `--no-db`), `migrate_0_2/0_8 --check` OK, все `--check` 0.1 OK.
- [x] **Данные/гит:** Даша 18/6; «пользователь» 203/258 с оговоркой; третий 5/4; сессия `d9bc30c6…` не тронута; temp_users=0; NULL 0/0; 8 таблиц; `trust_sources=8`; рабочая БД не менялась (`core_sha256` совпал); main/тег/17 удалённых/личный txt/`.env`/baseline не тронуты; `00–13/20–24` не перезаписаны; коммит 0.8 `81c4436` подтверждён.

### 6.2. Phase 0 closure (0.1–0.9): подтверждение
**Phase 0 (0.1–0.9) ЗАКРЫТА.** Основания по блокам:
- **0.1** — инвентаризация мёртвого кода (90 записей: 27/61/2), триаж 130 ID, LLM-трассы, baseline регрессии 25, приёмка ТС-01…ТС-07 PASS — `bug-reports/phase0-01/99-final-report.md`; все инструменты `--check` OK в 0.9.
- **0.2** — слои `scope`/`origin`, ACL-01…ACL-12, канон+зеркало/`EdgeService`, промоушен; **0.2 ПРИНЯТ** (D-01/D-02/D-03 исправлены; D-04/D-05 записаны, D-05 закрыт 0.9); 51 passed — `bug-reports/phase0-02/99-final-report.md`.
- **0.3** — сессии/квоты/пул/`TimeProvider`/каналы; **0.3 ПРИНЯТ** (ТС-01…ТС-09 PASS, ТС-10 PASS после фиксов); `test_0_3_no_direct` 6 passed — `bug-reports/phase0-03/99-final-report.md`.
- **0.4** — relative time, JSONL-логи schema v1, `Environment`/`BackgroundLoop`/`Body`; **0.4 ПРИНЯТ** (ТС-01…ТС-11 PASS); 65 passed — `bug-reports/phase0-04/99-final-report.md`.
- **0.5** — realizer без LLM (`ResponsePlan`, эпистемика, 175 конструкций/36 intent, только ru MVP, LLM удалён); **0.5 ПРИНЯТ** (ТС-01…ТС-12 PASS, ТС-10 после DEF-05-01); no_llm/russian_only/construction_nodes 6/5/7 = 18 passed — `bug-reports/phase0-05/99-final-report.md`.
- **0.6** — `answer_trace`, service-фильтр, объяснение без LLM, purge/retention; **0.6 ПРИНЯТ** (12/12 PASS); 48 passed — `bug-reports/phase0-06/99-final-report.md`.
- **0.7** — гештальты, фон, сон-реплей, частная/общая рефлексия, двухфазность; **0.7 ПРИНЯТ** (15/15 PASS после фикса ТС-02 п.5); 74 passed — `bug-reports/phase0-07/99-final-report.md`.
- **0.8** — trust на ребре, `trust_sources`, `TrustManager`, промоушен, миграция 0.8; **0.8 ПРИНЯТ** (14/14 PASS); 59 passed; baseline `09b0c2a9…` — `bug-reports/phase0-08/99-final-report.md`.
- **0.9** — хвосты закрыты, pattern-парсер, delete_user, ACL default, свип, create-аудит, DEBT/ADR/CI; **0.9 ПРИНЯТ** (18/18 PASS); 52 новых теста; 1518 passed/0 skipped; **Phase 0 закрыта → Phase 1** (после коммита/пуша 0.9 по команде лида).

---

## 7. Открытые пункты и что дальше

1. **ADR 0.2–0.9 — за пользователем.** Тексты ADR 0.2–0.8 отсутствуют; 0.9 их не подменяет. Вход/индекс — `bug-reports/phase0-09/12-adr-input.md` (индекс блоков, рекомендуемый свободный диапазон 0052–0059, не жёстко; ADR-007 — пропуск сохранён; ADR-051 не изменён). `docs/adr/README.md`/`docs/ARCHITECTURE.md`/`docs/README.md` содержат только фактическую синхронизацию и пометки «отсутствует — текст пользователя».
2. **Живые доки — за пользователем.** `README.md` корня, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md` и исторические описания не тронуты (проверено `git diff --name-only HEAD` — пусто). В 0.9 обновлены только `docs/DEBT.md` и точечно фактические таблицы `docs/ARCHITECTURE.md` (§2.4/§10/§11), `docs/README.md`, `docs/adr/README.md`.
3. **Pre-existing сессия `d9bc30c6…`** оставлена как есть; «пользователь» — **203/258 с оговоркой** (3 `answer_trace`, `sessions=1`, `user_quotas=1` 1/4, пул 1/16, 10 событий 2973–2982); эталон **200/258/`answer_trace=0`/`sessions=0`** — только по отдельной команде лида; в 0.9 не достигался и не должен достигаться; не чистить.
4. **Сырой `metadata.source`/`phrase` фактов** в узлах/рёбрах — остаточное ограничение Phase 0: новые create-события очищены (whitelist/`metadata_sha256`/`redacted`), старые create-события в рабочей БД не переписываются и удаляются `delete_user` для владельца; миграция формата metadata фактов — Phase 1+ (если потребуется).
5. **`PyYAML` отсутствует** в окружении: `.github/workflows/ci.yml` проверен структурно/контрактным тестом (`scripts/check_all.py`/`test_0_9_ci_contract.py`), библиотечная YAML-валидация не выполнялась; при появлении PyYAML можно добавить парсер-проверку.
6. **TZ-граница дат (pre-existing):** 3 теста (`test_m13_events`, `test_m16_context`) сравнивают локальный `date.today()` с UTC; `check_all.py` принудительно ставит `TZ=UTC`, полный прогон 1518 passed подтверждён при `TZ=Europe/Moscow` через `check_all.py`; прямой `pytest` без `TZ=UTC` около полуночи может дать эти 3 падения — кандидат в Phase 1/мелкий фикс, не блокирует.
7. **Мультиязычность:** шаблонов достаточно; паттерны ru-ориентированные; полная мультиязычность/отказ от шаблонов/en/zh-контент — Phase 2; en/zh-заглушек нет.
8. **Коммиты/пуш 0.9 не выполнены** — только по явной команде лида/пользователя. Зоны для коммита:
   - новые: `griga/memory/retention.py`; `griga/perception/{parser_patterns.json, pattern_nodes.py, pattern_bank.py, pattern_engine.py}`; `scripts/{check_all.py, delete_user.py, reconcile_slots.py, sweep_retention.py}`; `.github/workflows/ci.yml`; `requirements-dev.txt`; `tests/test_0_9_*.py` (9 файлов); `bug-reports/phase0-09/` (артефакты 00–03, 10–13, 20–24, 99);
   - изменённые: `config.toml`; `griga/config.py`, `griga/graph/{graph.py, node.py, azbuka.py, trust.py}`, `griga/memory/users.py`, `griga/session/resources.py`, `griga/reflection/aggregates.py`, `griga/perception/{parser.py, deep_parser.py, models.py, syntax.py, morphology.py}`, `griga/interfaces/cli.py`, `griga/evaluation/multi_turn.py`, `griga/learning/forgetting.py`, `griga/speech/{constructions.py, generator.py, verifier.py}`, `scripts/demo_validation.py`, `docs/{DEBT.md, ARCHITECTURE.md, README.md, adr/README.md}`, `bug-reports/phase0-01/tools/capture_regression_baseline.py`, `bug-reports/phase0-05/tools/capture_regression_realizer.py`, 111 существующих тестовых файлов (в основном `system_context=True` легаси-фикстур; точечно `test_graph_postgres.py` — ожидание `redacted`, P1-импорты, регрессионные хелперы);
   - **не включать в коммит 0.9:** 17 удалённых `bug-reports/*.md` (pre-existing ` D`), личный txt в `docs/` (untracked), `.env`, `logs/`/`*.jsonl`, baseline-файлы, `13-debt-triage.*`, `15-dead-code.*`, backup вне git.
9. **Следующий этап — Phase 1:** после коммита/пуша 0.9 по команде лида; 0.9 не начинает Phase 1 (память/понимание/когнитивные функции, будущее время, фоновый цикл, гормоны/полная trust-модель, Telegram/API — вне 0.9). Фундамент готов: декларативный pattern-парсер, ACL default, delete_user, явный retention, безопасный create-аудит, CI/`check_all.py`, актуальный `docs/DEBT.md`, ADR-входы/индекс.

---

## 8. Артефакты и ссылки

- **Вход/брифы:** `00-source-plan-0.9.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md` — не перезаписывались.
- **Архитектор:** `10-stepa-plan.md` (22 ответа, архитектура, задачи P1–P9, риски/урезание, DoD, срок), `11-0-9-contract.md` (канон), `12-adr-input.md` (вход/проект ADR и индекс Phase 0), `13-dasha-requirements.md` (ТС-01…ТС-18), `99-final-report.md` (этот файл).
- **Исполнитель/приёмка:** `20-anton-report.md` (Антон, P1–P9), `21-dasha-scenarios.md` (сценарии ТС-01…ТС-18), `22-dasha-report.md` (первая приёмка: 15/18 PASS, 3 FAIL: ТС-06, ТС-07, ТС-17; D-09-01…D-09-04), `23-anton-fix-report.md` (фиксы D-09-01…D-09-04 и TZ), `24-dasha-recheck-report.md` (повторная проверка: 18/18 PASS, FAIL 0).
- **Код/данные 0.9:** `griga/perception/{parser_patterns.json, pattern_nodes.py, pattern_bank.py, pattern_engine.py}`; `griga/memory/retention.py`; `scripts/{check_all.py, delete_user.py, reconcile_slots.py, sweep_retention.py}`; `.github/workflows/ci.yml`; `requirements-dev.txt`; `tests/test_0_9_*.py` (9 файлов).
- **Не изменялись/не перезаписывались:** `00–03`, `10–13`, `20–24`; baseline 0.1 (`14-regression-baseline.{json,md}`: `2A0E43EA…`/`AAE9B2BC…`, нормализованный `09b0c2a9…`), `30-regression-realizer.json` (`AB63E059…`), `13-debt-triage.*` (`688285b2…`), `15-dead-code.*` (`61af5bc2…`), `docs/adr/0051-reflection-v0.md` (`fb79dce8…`), существующие ADR, живые доки (`README.md`, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`), `data/azbuka.json`, `griga/speech/constructions.json`, `griga/storage/schema.sql`, `main`/тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, рабочая БД/графы/сессия `d9bc30c6…`.
- **Бэкапы/рабочая БД:** новых миграций/DDL в 0.9 нет; `migrate_0_2/0_8 --check` OK; `--apply` на рабочей БД не запускались; рабочая БД не изменялась (`core_sha256=f4c2e980…` до/после).

---

## 9. Итог

Блок **0.9 завершён и принят**: **ТС-01…ТС-18 — 18/18 PASS, FAIL 0**; дефекты D-09-01…D-09-04 и TZ исправлены и подтверждены; полный pytest (TZ=UTC) — **1518 passed, 0 failed, 0 skipped** (1466 базовых + 52 новых; 0.9 — 52 теста в 9 файлах), `[pg]` — 7 passed, регрессия 25 — 12 passed / baseline `09b0c2a9…` не перезаписан, `pyflakes griga scripts` — 0, `scripts/check_all.py` — OK (в т.ч. `TZ=Europe/Moscow` и `--no-db`), `migrate_0_2/0_8 --check` OK, все `--check` 0.1 OK, LLM — 3 whitelist/0 вне; SQL-снимок до/после совпал (Даша 18/6, «пользователь» 203/258 с оговоркой о pre-existing сессии `d9bc30c6…`, третий 5/4, 8 таблиц, trust_sources=8, temp_users=0, NULL 0/0; рабочая БД не менялась). **Phase 0 (0.1–0.9) закрыта**; открытые пункты — ADR 0.2–0.9 и живые доки за пользователем, pre-existing сессия `d9bc30c6…`, остаточный сырой `metadata.source` фактов, структурная проверка `ci.yml` без PyYAML, TZ-граница дат (pre-existing), en/zh — Phase 2; коммит/пуш 0.9 — по команде лида/пользователя → **Phase 1**.
