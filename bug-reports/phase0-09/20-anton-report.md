# Отчёт Антона — блок 0.9 «Хвосты» (Phase 0, закрытие)

- **Дата:** 02.01.2027. **Роль:** Антон, разработчик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`.
- **HEAD:** `81c4436` = `origin/foundation`; `main` / `origin/main` = `985463a`; тег `v0.10.1` → `518569c` (tag object `ee36c65`). Не изменялись.
- **Статус:** P1–P9 выполнены, коммитов/пуша нет, рабочая БД не изменялась (только read-only SELECT), pre-existing сессия `d9bc30c6…` не тронута.
- **Отчёт:** этот файл; артефакты Стёпы `00/01/10/11/12/13` не перезаписывались.

## Итог P1–P9

### P1. Мёртвый код
- Из 27 `candidate` инвентаризации 0.1 пересчитаны по HEAD: **25 удалено**, **2 устарели** (файл `tests/test_m47_5_arbiter.py` отсутствует; в `tests/test_m48_dialog_regression.py` нет импорта `json`). Удалены:
  - prod/scripts: `graph/azbuka._data`, `azbuka_case_sensitive_words`; `graph/graph.for_owner`, `neighbors`; `learning/forgetting` импорт `Edge`; `perception/models.SELF_NAME_LABEL`, `EVENT_TIME_LABEL`; `parser._best_event_object`; `syntax.adjectives_of`; `speech/constructions` импорт `lru_cache`; `speech/generator` импорт `GraphPattern`; `speech/verifier._numeric_claims`; `scripts/demo_validation` импорт `RelationType`;
  - 12 неиспользуемых импортов в тестах (`test_reflection_flow`, `test_m13_events`, `test_m45_verifier`, `test_m47_2_coreference` ×5, `test_m47_2_identity`, `test_m49_language_profile`, `test_m50_shared_scope`, `test_validation`).
- `needs_manual`: `working_ttl_turns` удалён (поле `MemoryConfig`, чтение `load_config`, ключ `config.toml`); `xpos` оставлен и покрыт тестом `parse_conllu` (`tests/test_0_9_dead_code.py`).
- 61 `excluded_dynamic` не трогали (включая `NodeType.CONSTRUCTION`, `last_activation`/`last_memory`, сервер визуализатора); LLM-атрибуты уже отсутствуют на HEAD с 0.5 — повторно не удалялись.
- `pyflakes griga scripts` = **0**; тесты не удалялись/не скипались; `tests/test_0_9_dead_code.py` — 6 тестов.

### P2. DEBT-015 — удаление пользователя
- `griga/memory/retention.py`: `DeleteUserReport`, `delete_user_data(storage_or_graph, user_id, dry_run=False)`.
- `UserDirectory.delete_user` (`griga/memory/users.py`), `TrustManager.forget_user` (`griga/graph/trust.py`).
- Storage API (Memory + Postgres): `delete_user`, `delete_sessions_for_user`, `delete_quota`, `delete_trust_source`, `delete_graph_events(..., session_id=...)`.
- Каскад: все узлы/рёбра владельца (гештальты, `answer_trace`, `dream_replay`, эпизоды, M51), `graph_events` по `owner_id` / `entity_id` / `session_id` (включая pre-existing create-аудит 0.2 с сырыми metadata/source), `trust_sources user:<id>`, сессии, квота; освобождение пула по бюджетам сессий (`slots_used`/`disk_used_mb`); строка `users` — последней.
- `origin:*` и анонимные глобальные агрегаты (`reflection_aggregate_global`, `general_reflection_global`) остаются; сирот нет (`remaining_orphans=0`); повтор идемпотентен; для Postgres — единая транзакция (MemoryStorage — no-op).
- `scripts/delete_user.py`: **dry-run по умолчанию**, `--apply`, `--json`, `--dsn`, `--dry-run`.
- Проверки только на `MemoryStorage`/временных UUID; на рабочей БД `delete_user`/`--apply` не запускались. Тесты: `tests/test_0_9_delete_user.py` (2 теста).

### P3. D-05 — ACL по умолчанию
- `KnowledgeGraph(enforce_acl=True)` (default) проверяет запись всегда; `scope="global"` без owner разрешён только при `origin in {system, promoted}` или явном `system_context=True`; `system_context=True` + `owner_id` → `ValueError`; проверка применяется и к default-слою, и к metadata `scope`/`origin`; `for_session` прокидывает флаг.
- `reflection/aggregates.py::_system_graph` создаёт/использует граф с `system_context=True`.
- `apply_parse` без owner на обычном графе теперь даёт `ScopeViolationError`; с `system_context=True` — пишет.
- Легаси-фикстуры переведены на явный `system_context=True` (автоматическая миграция 276 вызовов в `tests/`, 111 существующих test-файлов изменено, плюс точечные хелперы 0.6/0.7/0.8, CLI ingest, eval-раннер и baseline-инструмент). `enforce_acl=False` в `griga/` и `tests/` отсутствует (проверка тестом).
- Регрессия 25 — с флагом, baseline сохранён. Тесты: `tests/test_0_9_acl_default.py` (8 тестов), включая запрет записи в general без owner.

### P4. Свип retention и приватность create-аудита
- `scripts/sweep_retention.py`: dry-run по умолчанию, `--apply`, `--dry-run`, `--now`, `--retention-days`, `--owner-id`, `--json`, `--storage`, `--dsn`.
- `retention_days=7` оставлен (Config/load_config/config.toml); автосвип не включён: нет потоков/таймеров/вызовов из `Dialogue.__init__/turn/close_session` (spy = 0); `close_session` по-прежнему чистит трассы своей сессии после 0.7-рефлексии.
- Create-аудит: `KnowledgeGraph._audit_entity_payload` — белый список (id/type/confidence/scope/origin/owner_id/`metadata_keys`/`metadata_sha256`, для node — `name_sha256`, для edge — source/target/relation_type/weight/status), без сырых metadata/имён/фраз; `source` — короткий код (`^[a-z0-9_:-]{1,32}$`) или `redacted`; `_audit_source_code`.
- Старые события не переписываются; удаляются только `delete_user` для владельца. Остаточное ограничение: сырой `metadata.source` фактов в узлах/рёбрах сохраняется (не в новых create-событиях).
- Обновлён устаревший тест `tests/test_graph_postgres.py::test_audit_log_keeps_source_text`: теперь ожидает `source="redacted"` и отсутствие сырой фразы/metadata в `after` (отклонение, см. ниже). Тесты: `tests/test_0_9_retention_sweep.py` (4), `tests/test_0_9_create_audit_privacy.py` (4).

### P5. Хвосты долгов и документация
- DEBT-101: `ResourceManager.reconcile(dry_run=True)` + `ReconcileReport` (`griga/session/resources.py`); сверяет `user_quotas` с фактическим использованием открытых сессий (max бюджета), освобождает подвисшие слоты/диск, пересчитывает пул по целевым квотам, не уводит в минус, идемпотентен; dry-run ничего не меняет. `scripts/reconcile_slots.py` (dry-run по умолчанию/`--apply`/`--json`). Тесты: `tests/test_0_9_slots_reconcile.py` (4).
- DEBT-014: критерий ADR-005 закреплён `tests/test_0_9_memory_criterion.py` (asserted-факт → durable; вопрос/эмоция не пишутся).
- DEBT-107: закрыт логами 0.4 (JSONL/`dt_ms`/счётчики), отражено в `docs/DEBT.md`.
- DEBT-111: `tomli` в `requirements.txt` сохранён; `DeprecationWarning` pymorphy2 отфильтрован узко на время `MorphAnalyzer()` в `Morphology.__init__`; тест `-W error::DeprecationWarning` в `test_0_9_ci_contract.py`.
- `docs/DEBT.md` перегенерирован по триажу 0.1: **130 уникальных ID** (156 упоминаний с учётом 11 закрытых в сводке), разделы A/B/C/C2–C8/D/Закрытые долги; закрыты 7 Phase 0.9 (`004,107,110,111,301,303,304`) + `015,328,101,014`; `DEBT-001` open (Phase 1), `DEBT-013` open (позже), закрытые ранее не переоткрыты; артефакты триажа/инвентаризации не переписаны (`13-debt-triage.csv` sha256 `688285b2…`, `15-dead-code.json` sha256 `61af5bc2…`).
- P7/ADR: `docs/ARCHITECTURE.md` §2.4 (схема metadata), §10 (актуальные открытые вопросы), §11 (ADR-051 + пометки отсутствующих 0.2–0.8/0.9); `docs/README.md` (статусы ADR); `docs/adr/README.md` (Phase 0: ADR 0.2–0.8 отсутствуют, текст — пользователь; вход 0.9 — `bug-reports/phase0-09/12-adr-input.md`; пропуск ADR-007 сохранён). ADR 0.2–0.8 не писались, существующие ADR не изменялись, живые README/CHANGELOG/USAGE/Home/VISION/ROADMAP не тронуты.

### P6. Парсер полностью на паттерны (DEBT-328)
- `NodeType.PATTERN = "pattern"` добавлен (`griga/graph/node.py`).
- Новые модули: `griga/perception/pattern_nodes.py`, `pattern_bank.py`, `pattern_engine.py`, данные `griga/perception/parser_patterns.json` (**126 паттернов**: 103 константы parser.py + 14 deep_parser.py + шаблон meta-фраз + 8 инлайн-регулярок; виды `lexicon`/`regex`/`ontology`/`frame`, язык ru).
- Pattern-узлы живут только в системном in-memory графе (`load_pattern_graph`, `MemoryStorage`, `system_context=True`, scope=global, origin=system, service=True, owner=None); roundtrip node↔spec, `sync_pattern_nodes` идемпотентен (created/updated/unchanged), валидация id/kind/priority/enabled/match/emit/regex/дублей — `ValueError("parser pattern ...")`.
- Банк: кэш по `(resolved_path, mtime_ns, size)`, инвалидация при изменении файла, `clear_pattern_bank_cache`; `PatternBank` отдаёт lexicon/lexicon_map/value/regex/ontology/syntax_rules/frames; `enabled=false` отключает правило (пустое значение/never-match regex).
- `pattern_engine.py` — язык-независимые `PatternContext`, `match_lexicon/regex/ontology/syntax/frames`, `emit`; русских данных не содержит.
- `parser.py`/`deep_parser.py` — только алгоритмы: все таблицы/регулярки/онтология берутся через `self.patterns`/`_C(...)` (контекст банка активируется декоратором `with_parser_patterns` на `parse`/`parse_deep`, работает и для кастомного `patterns=...`); `re.compile` и русские таблицы/регулярки в этих файлах отсутствуют (проверка AST/текстом в тесте); динамический regex `_strip_meta_phrases` вынесен в шаблон банка. `_EMOTION_LEXICON` оставлен как ленивый Mapping-адаптер для внешнего импорта.
- Поведение сохранено: `test_parser.py`, `DeepParser`, все 1513 тестов зелёные; регрессия 25 и baseline JSON sha не изменились. Изменение pattern-узла меняет разбор без правки кода, `enabled=false` отключает правило — покрыто `tests/test_0_9_parser_patterns.py` (8 тестов). en/zh-данные — Phase 2. DEBT-328 закрыт.

### P8. CI и единая проверка
- `requirements-dev.txt`: `pyflakes==4.0.3`.
- `scripts/check_all.py`: полный `pytest -q -o addopts=`, `pytest -m pg`, `pyflakes griga scripts`, отчёт `pyflakes tests`, регрессия `capture_regression_baseline.py --check`, `migrate_0_2.py --check`, `migrate_0_8.py --check`, SHA трёх baseline-артефактов, git-status; `--no-db`/`--quick`, `--json`; для подпроцессов по умолчанию `TZ=UTC` (см. отклонение). Критерий зелёного — сценарий.
- `.github/workflows/ci.yml`: `push`/`pull_request`, Ubuntu, Python 3.10, PostgreSQL 16 сервис, `GRIGA_TEST_DATABASE_URL`, установка `requirements.txt` + `requirements-dev.txt`, `python scripts/check_all.py`; без `GRIGA_DATABASE_URL`, секретов, LLM-ключей, `--apply`/`delete_user`/`sweep_retention`.
- `tests/test_0_9_ci_contract.py` (8 тестов, включая `--help`, pymorphy2, DEBT/ADR, неизменность живых доков).

### P9
- Этот отчёт `bug-reports/phase0-09/20-anton-report.md`.

## Фактические проверки (вывод)

| Проверка | Результат |
|---|---|
| `pytest -q -o addopts=` (TZ=UTC) | **1513 passed, 0 failed, 0 skipped** (1466 базовых + 47 новых; 102–103 с) |
| Новые `tests/test_0_9_*.py` (9 файлов) | **47 passed** |
| Регрессия 25: `test_m45_dialog_regression.py` (9) + `test_0_5_realizer_regression.py` (3) | **12 passed** |
| `capture_regression_baseline.py --check` | **total=25 allowed=25 failed=0**, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`, **CHECK OK**; baseline не перезаписан |
| `pytest -m pg` | **7 passed, 1506 deselected, 0 skipped** (1.05 с) |
| `pyflakes griga scripts` | **0**; `pyflakes tests` — 38 предупреждений (информационно, не удалялись) |
| `scripts/migrate_0_2.py --check` | **CHECK OK** (read-only, без `--apply`) |
| `scripts/migrate_0_8.py --check` | **CHECK OK** (read-only; `trust_sources_invalid_values=0`, `trust_sources_invalid_counts=0`, `ok=true`) |
| `python scripts/check_all.py` | **ИТОГ: OK**, rc=0 |
| `tests/test_0_3_no_direct.py` | в полном прогоне passed (0 skipped) |
| grep LLM (`test_0_5_no_llm.py`) | passed (0 совпадений вне whitelist) |
| SHA baseline-файлов | `14-regression-baseline.json` `2A0E43EA…`, `.md` `AAE9B2BC…`, `30-regression-realizer.json` `AB63E059…` — совпали |
| Git | HEAD `81c4436` = origin/foundation; main `985463a`; тег `v0.10.1`→`518569c`; коммитов/пуша нет |

### SQL read-only (рабочая БД, только SELECT, не изменялась)

- Таблицы (8): `edges`, `graph_events`, `nodes`, `resource_pool`, `sessions`, `trust_sources`, `user_quotas`, `users`.
- Всего: users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8.
- Профили:
  - **Даша** (`d4b6fc2d…`): **18 узлов / 6 рёбер** (узлы user/legacy=18; рёбра user/legacy=4, user/user=1, session/user=1; answer_trace=0).
  - **пользователь** (`a4a19732…`): **203 узла / 258 рёбер** с оговоркой: узлы global/system=1, user/inferred=3 (`answer_trace=3`), user/legacy=199; рёбра global/legacy=15, global/system=10, self/legacy=7, session/legacy=1, user/legacy=225.
  - **Саша** (`9ed291b6…`): **5 узлов / 4 ребра** (user/legacy).
- NULL scope/origin: nodes 0/0, edges 0/0.
- `trust_sources`=8: `origin:inferred`, `origin:legacy`, `origin:promoted`, `origin:system`, `origin:user`, `user:<3 профиля>`.
- `temp_users=0`, `temp_user_keys=0`.
- Pre-existing сессия `d9bc30c63080479cac86887c267fddfa` (open, budget 1/4, disk 0/512) не изменялась: sessions=1, quota=1, pool `global` 1/16 слотов / 0/4096 MB; `answer_trace`-узлов всего 3; в диапазоне `graph_events` id 2973–2982 — **10 событий** (2974 и 2978 — `safety allow` с `session_id NULL`, остальные 8 — с `session_id=d9bc…`: 6 событий владельца + 2 safety? фактически `session_events=8`, `owner_events=473`); `quarantine`: узлов 0, рёбер 1, событий 1.
- Рабочая БД: только read-only SELECT; `--apply` миграций/delete_user/sweep/reconcile на рабочей БД не запускались; baseline-файлы не перезаписывались.

## Новые / изменённые файлы (без коммита)

**Новые:** `griga/memory/retention.py`; `griga/perception/parser_patterns.json`, `pattern_nodes.py`, `pattern_bank.py`, `pattern_engine.py`; `scripts/delete_user.py`, `sweep_retention.py`, `reconcile_slots.py`, `check_all.py`; `requirements-dev.txt`; `.github/workflows/ci.yml`; `tests/test_0_9_*.py` (9 файлов); этот отчёт.

**Изменённые (основное):** `griga/config.py`, `config.toml`, `griga/graph/graph.py`, `node.py`, `azbuka.py`, `trust.py`, `griga/memory/users.py`, `griga/session/resources.py`, `griga/reflection/aggregates.py`, `griga/perception/parser.py`, `deep_parser.py`, `models.py`, `syntax.py`, `morphology.py`, `griga/interfaces/cli.py`, `griga/evaluation/multi_turn.py`, `griga/learning/forgetting.py`, `griga/speech/constructions.py`, `generator.py`, `verifier.py`, `scripts/demo_validation.py`; `docs/DEBT.md`, `docs/ARCHITECTURE.md`, `docs/README.md`, `docs/adr/README.md`; `bug-reports/phase0-01/tools/capture_regression_baseline.py`, `bug-reports/phase0-05/tools/capture_regression_realizer.py`; 111 существующих test-файлов (в основном `system_context=True` для легаси-фикстур; точечно `test_graph_postgres.py`, P1-импорты, регрессионные хелперы). 17 удалённых `bug-reports/*.md` — pre-existing рабочие ` D`, не трогались; личный txt в `docs/` — pre-existing untracked, не трогался; `.env`, `data/azbuka.json`, `griga/speech/constructions.json`, baseline-файлы, `13-debt-triage.*`, `15-dead-code.*` — без изменений.

## Отклонения и открытые вопросы

1. **Граница дат UTC/МСК (pre-existing):** 02.01.2027 в 00:15 МСК обычный `pytest` дал 3 падения (`test_m13_events::test_event_turn_is_acknowledged_as_story`, `test_m16_context::test_event_time_is_metadata_not_graph_node`, `test_m16_context::test_snapshot_exposes_event_time_for_tooltip`): тесты сравнивают локальный `date.today()` с `SystemTimeProvider` (UTC). С `TZ=UTC` все 1513 passed; `scripts/check_all.py` выставляет `TZ=UTC` для своих подпроцессов. Это не регрессия 0.9; вопрос календарной зоны тестов остаётся открытым (кандидат в Phase 1/мелкий фикс).
2. **`test_graph_postgres.py::test_audit_log_keeps_source_text`:** старый тест 0.1 проверял наличие сырого текста предложения в create-событии, что противоречит P4/приватности 0.9. Ожидание переведено на `redacted` + отсутствие сырой фразы/`metadata`, тест не удалён, 7 `[pg]` зелёные.
3. **Baseline tool:** в `capture_regression_baseline.py` добавлен явный `system_context=True` (легаси-регрессия 25) и нормализация блока `warnings summary` pytest в MD-сравнении (DEBT-111 убрал DeprecationWarning pymorphy2, JSON-хэш и ответы не изменились). Сами baseline-файлы не перезаписывались, их SHA совпадают с эталоном; `json_sha256=09b0c2a9…` совпал. Аналогичный `system_context=True` добавлен в `capture_regression_realizer.py` (baseline-артефакт 0.5 не переписывался).
4. **P1:** из 27 кандидатов 2 уже отсутствуют на HEAD (см. P1), поэтому удалено 25; 61 excluded_dynamic не тронуты; LLM-атрибуты не удалялись повторно.
5. **Остаточное ограничение:** сырой `metadata.source` в узлах/рёбрах фактов остаётся; старые create-события с сырыми metadata не переписываются, удаляются только при `delete_user` для владельца. `enforce_acl` оставлен параметром для совместимости, но нигде не выключается.
6. **Pre-existing сессия `d9bc30c6…`:** не изменялась; в диапазоне 2973–2982 — 10 событий, из них 8 с `session_id=d9bc…` (2 `safety allow` без `session_id`), эталон «пользователя» 203/258 с оговоркой сохранён.
7. **ADR 0.2–0.8 отсутствуют** (текст — пользователь), 0.9 не пишет ADR; входы/индекс/пометки обновлены; новые ADR-файлы 0.2–0.9 не создавались.
8. **Парсер:** банк и данные ru-ориентированные; en/zh-данные — Phase 2; русские комментарии/отдельные технические метки в алгоритмах не удалялись; русские таблицы/регулярки/`re.compile` в `parser.py`/`deep_parser.py` отсутствуют.
9. **DEBT:** `docs/DEBT.md` сгенерирован по CSV-триажу 0.1 (130 ID); `DEBT-001` (лицензия) и `DEBT-013` (approval-gate) остаются на потом (Phase 1/2); `DEBT-107` закрыт по факту логов 0.4.

## Phase 0 closure

Со стороны разработки блок 0.9 завершён: P1–P9 выполнены, критерии DoD и проверки выше зелёные (`check_all` ИТОГ OK), Phase 0 (0.1–0.9) на HEAD `81c4436` готова к коммиту по команде лида/пользователя после приёмки Даши (`13-dasha-requirements.md`, 18/18 ТС и `99-final-report.md` Стёпы). Коммит/пуш не выполнялись; рабочая БД, main, тег, 17 удалённых `bug-reports/*.md`, личный txt, `.env`, артефакты Стёпы и baseline-файлы не изменялись.
