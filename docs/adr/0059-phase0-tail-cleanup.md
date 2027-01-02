# ADR-059: Хвосты Phase 0: мёртвый код, декларативные паттерны, delete_user, retention, reconcile, CI (блок 0.9)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-003, ADR-005, ADR-014, ADR-046, ADR-052, ADR-053, ADR-054, ADR-055, ADR-056, ADR-057, ADR-058;
блок 0.9 — `bug-reports/phase0-09/12-adr-input.md`, `11-0-9-contract.md`, `99-final-report.md`;
pre-Phase 1 — `bug-reports/pre-phase1/99-final-report.md`;
код — `griga/perception/{parser_patterns.json,pattern_nodes.py,pattern_bank.py,pattern_engine.py,parser.py,deep_parser.py}`, `griga/memory/retention.py`, `griga/graph/{graph.py,node.py,trust.py}`, `griga/session/resources.py`, `griga/reflection/aggregates.py`, `scripts/{check_all.py,delete_user.py,reconcile_slots.py,sweep_retention.py}`, `.github/workflows/ci.yml`, `requirements-dev.txt`, `docs/DEBT.md`;
тесты — `tests/test_0_9_{acl_default,ci_contract,create_audit_privacy,dead_code,delete_user,memory_criterion,parser_patterns,retention_sweep,slots_reconcile}.py`, `tests/test_pre1_reflect_cli.py`, `tests/test_pre1_pg_delete_events.py`

## Контекст

После принятия блоков 0.2–0.8 Phase 0 требовала закрытия накопленных хвостов; отсутствие ADR-текстов 0.2–0.8 не блокировало работу. Оставались:

- мёртвый код по канону инвентаризации 0.1 (`bug-reports/phase0-01/15-dead-code.json`: 90 записей — 27 `candidate`, 61 `excluded_dynamic`, 2 `needs_manual`; числа 23/7/60 в раннем плане устарели);
- `DEBT-328` — парсер всё ещё содержал русские таблицы и `re.compile` в коде;
- `DEBT-015` — «право на забвение»: полного каскада `delete_user` не было (в 0.6 был только хук `purge_answer_traces_for_user` и примитивы `delete_node`/`delete_graph_events`);
- **D-05** — ACL не действовал в легаси-контексте без `owner_id` (митигация 0.2, перенесена из 0.5);
- retention-свип существовал чистой функцией, но не имел явной команды;
- `DEBT-101` — возможный «подвисший» слот при аварии между списанием пользователя и пула (не-ACID, компенсация);
- `DEBT-014`, `DEBT-107`, `DEBT-110`, `DEBT-111`;
- приватность create-аудита 0.2: в событие `create` попадали сырые `metadata`/`source` фактов (наблюдение 0.8 §5.1);
- расхождения таблиц ADR/DEBT и отсутствие единой команды/CI.

Принцип блока: «не работает — удалить; работает неправильно — понять, нужно ли; если нужно — починить, если нет — удалить»; рабочую БД в 0.9 не менять, новые DDL не вводить, `main`/тег/baseline/`.env`/удалённые файлы не трогать.

## Решение

### 1. Мёртвый код: 27 candidate → удалено 25

Канон `15-dead-code.json` перепроверен по HEAD (static `git grep`, dynamic grep 9 паттернов, AST/ревью): **25 удалено, 2 оказались устаревшими** (`tests/test_m47_5_arbiter.py` отсутствует с 0.5; в `test_m48_dialog_regression.py` уже нет импорта `json`). Удалены:

- production/scripts: `griga/graph/azbuka._data`, `azbuka_case_sensitive_words`; `griga/graph/graph.for_owner`, `neighbors`; импорт `Edge` в `griga/learning/forgetting.py`; `SELF_NAME_LABEL`, `EVENT_TIME_LABEL` в `griga/perception/models.py`; `PerceptionParser._best_event_object`; `SyntaxTree.adjectives_of`; импорт `lru_cache` в `griga/speech/constructions.py`; импорт `GraphPattern` в `griga/speech/generator.py`; `Verifier._numeric_claims`; импорт `RelationType` в `scripts/demo_validation.py`;
- 12 неиспользуемых импортов в тестах (`test_reflection_flow`, `test_m13_events`, `test_m45_verifier`, `test_m47_2_coreference` ×5, `test_m47_2_identity`, `test_m49_language_profile`, `test_m50_shared_scope`, `test_validation`).

Решения по `needs_manual`:

- `working_ttl_turns` удалён полностью: поле `MemoryConfig`, чтение в `load_config`, ключ `[memory] working_ttl_turns` в `config.toml`;
- `xpos` оставлен как публичное поле `SyntaxToken`, заполняется `parse_conllu` и покрыт тестом `test_0_9_dead_code.py::test_syntax_token_keeps_xpos`.

**61 `excluded_dynamic` не тронуты** (включая `NodeType.CONSTRUCTION`, `last_activation`/`last_memory`, callback'и визуализатора); LLM-атрибуты повторно не удалялись (`last_llm_*` на HEAD отсутствуют, 0.5 уже удалил инфраструктуру). Текущих `needs_manual` — 0. `pyflakes griga scripts` = **0**; тесты не удалялись и не скипались; `tests/test_0_9_dead_code.py` — 5 passed; артефакты `15-dead-code.*`/`13-debt-triage.*` не перезаписывались.

### 2. Парсер полностью на декларативных паттернах (DEBT-328)

- Введён `NodeType.PATTERN = "pattern"` (аддитивно; не metadata на `CONCEPT` и не `CONSTRUCTION` — последний занят банком 175 конструкций).
- Pattern-узлы живут **только в системном in-memory графе** (`load_pattern_graph`, `MemoryStorage`, `system_context=True`, `scope="global"`, `origin="system"`, `service=True`, `owner_id=None`), никогда в PostgreSQL; в рабочей БД pattern-узлов 0.
- Данные — `griga/perception/parser_patterns.json` (schema `griga.parser_patterns.v1`, `kind` ∈ `lexicon|regex|syntax|ontology|frame`, `language="ru"`, поля `priority`/`enabled`/`match`/`emit`). Загрузка — `pattern_nodes.py` (`load_pattern_graph`, `sync_pattern_nodes`, `pattern_from_node`), кэш и компиляция regex — `pattern_bank.py` (ключ `(resolved_path, mtime_ns, size)`, инвалидация, `clear_pattern_bank_cache`), движок — `pattern_engine.py` (язык-независимые `PatternContext`/matchers/`emit`, без русских данных).
- `parser.py` и `deep_parser.py` содержат только алгоритмы: **0** кириллических не-docstring литералов и **0** `re.compile`; все таблицы/регулярки/онтология читаются через `self.patterns`/`_C(...)`. `azbuka.json` остаётся отдельным декларативным источником; `_EMOTION_LEXICON` оставлен ленивым Mapping-адаптером для внешнего импорта `griga/learning/reflection.py`.
- Итог после исправления D-09-01: **202 паттерна** — `lexicon 139 / regex 43 / ontology 15 / frame 5`, все `language="ru"`, из них **76 `lexicon.runtime_*`** (первый прогон приёмки выявил 152+26 оставшихся русских литералов и преждевременное закрытие DEBT-328 — исправлено переносом данных в банк и строгим AST-сканом по всем `ast.Constant`, кроме docstring).
- Валидация id/kind/priority/enabled/match/emit/regex/дублей — `ValueError("parser pattern ...")`; `enabled=false` отключает правило; изменение pattern-узла меняет разбор без правки кода. Поведение сохранено (`test_parser.py`, `DeepParser`, регрессия 25); `tests/test_0_9_parser_patterns.py` — 10 passed. `DEBT-328` закрыт; en/zh-данных/заглушек нет, полная мультиязычность — Phase 2 (DEBT-205).

### 3. `delete_user` / DEBT-015 («право на забвение»)

- `griga/memory/retention.py`: `DeleteUserReport`, `delete_user_data(storage_or_graph, user_id, dry_run=False)`; `UserDirectory.delete_user`; `TrustManager.forget_user`; storage-API в `MemoryStorage`/`PostgresStorage`: `delete_user`, `delete_sessions_for_user`, `delete_quota`, `delete_trust_source`, `delete_graph_events(..., session_id=...)`.
- **Полный каскад:** все узлы/рёбра владельца (включая гештальты через `purge_gestalts_for_user`, `answer_trace` через `purge_answer_traces_for_user`, `dream_replay`, эпизоды, M51-рефлексии, USER-узел); все `graph_events` по `owner_id`/`entity_id`/`session_id` (включая pre-existing create-аудит 0.2 с сырыми `metadata`/`source`); `trust_sources user:<id>` (персональный ключ); `sessions`; `user_quotas`; освобождение фактически занятых слотов/диска в `resource_pool`; строка `users` — последней. Для PostgreSQL всё удаление выполняется в одной транзакции.
- **Сохраняются:** ключи `origin:*` в `trust_sources` (5 общих ключей без ПДн), анонимные глобальные агрегаты `reflection_aggregate_global`/`general_reflection_global` (`owner_id=None`, только счётчики/коды без UUID/имён/текста), чужие `user:*` и данные других пользователей, системные узлы/рёбра без владельца.
- Сирот нет (`remaining_orphans==0`), повторный вызов идемпотентен (нули), `dry_run` ничего не меняет. CLI `scripts/delete_user.py`: **dry-run по умолчанию**, `--apply` только явно; при `--apply --dry-run` приоритет у `--dry-run` (D-09-04).
- Исправления после первой приёмки: **D-09-02** — возврат пула считается по фактической `user_quotas` с ограничением текущим использованием пула, а не по бюджетам всех сессий (закрытая сессия не возвращает слот повторно); **D-09-03** — освобождение фактических слотов/диска «подвисшей» квоты без сессий; **D-09-04** — явный `--dry-run` приоритетнее `--apply` в `scripts/delete_user.py` и `scripts/reconcile_slots.py`. `tests/test_0_9_delete_user.py` — 5 passed; `docs/DEBT.md` — `DEBT-015` closed.

### 4. D-05: ACL по умолчанию

- `KnowledgeGraph(..., enforce_acl=True)` (дефолт) проверяет запись **всегда**, независимо от `owner_id`: `scope="global"` без владельца разрешён только при `origin in {"system", "promoted"}` или явном `system_context=True`; иначе `ScopeViolationError`. `system_context=True` вместе с `owner_id` → `ValueError("system_context requires owner_id=None")`.
- Проверка распространяется на `add_node`/`add_edge` и metadata `scope`/`origin`; `for_session`/`reload`/`for_owner` прокидывают флаг. `griga/reflection/aggregates.py::_system_graph` получает/использует `system_context=True` для анонимных глобальных агрегатов.
- `enforce_acl=False` — только явный тестовый escape; в `griga/` и `tests/` отсутствует (grep 0 и тест). Легаси-фикстуры переведены: автоматическая миграция **276 вызовов в 111 существующих тестовых файлах** (в основном явный `system_context=True`), точечные хелперы 0.6/0.7/0.8, CLI ingest, eval-раннер, инструменты baseline; регрессия 25 идёт с `system_context=True`, baseline сохранён.
- `tests/test_0_9_acl_default.py` — 9 passed: запрет записи в `general` без `owner_id` для node/edge/через metadata, разрешение `system_context=True`/`origin=system`, owner-граф, `apply_parse`/`Dialogue` без owner → `ScopeViolationError`. **D-05 закрыт** (ранее откладывался из 0.2 в 0.5 и 0.9).

### 5. Явный retention-свип

`purge_expired_answer_traces` остаётся чистой функцией; добавлена явная команда `scripts/sweep_retention.py`: `--dry-run` по умолчанию, `--apply`, `--now`, `--retention-days`, `--owner-id`, `--json`, `--storage`, `--dsn`. Опциональный `Dialogue.sweep_expired_answer_traces` существует, но **никогда** не вызывается из `__init__`/`turn`/`close_session` (spy count 0). `[tracing] retention_days=7` сохранён (валидация `< 1`), автосвип/таймеры/фоновые вызовы не включаются; `close_session` по-прежнему чистит только трассы своей сессии после 0.7-рефлексии. `tests/test_0_9_retention_sweep.py` — 4 passed; рабочая БД не запускалась.

### 6. Приватность create-аудита

Для `graph_events action="create"` больше не пишется `after=to_row()` целиком: `KnowledgeGraph._audit_entity_payload` применяет белый список — `id`, `type`/`relation_type`, `confidence`/`weight`, `status`, `scope`, `origin`, `owner_id`, `metadata_keys` (без значений), `metadata_sha256`, для узла `name_sha256`, для ребра `source_id`/`target_id`. `graph_events.source` — короткий код из белого списка (`^[a-z0-9_:-]{1,32}$`) либо `"redacted"` (`_audit_source_code`), а не сырой `metadata["source"]` (который у фактов равен исходному предложению). Короткие коды `answer_trace`/`gestalt`/`dream_replay`/`reflection` сохраняются (тесты 0.6/0.7/0.8 зелёные). Старые события не переписываются (удаляются `delete_user` для владельца); `test_graph_postgres.py::test_audit_log_keeps_source_text` сохранён, ожидание переведено на `source="redacted"` и отсутствие сырой фразы/metadata. `tests/test_0_9_create_audit_privacy.py` — 4 passed. Остаточное ограничение: сырой `metadata.source`/`phrase` в самих фактовых узлах/рёбрах остаётся (не в новых create-событиях), миграция формата — Phase 1+.

### 7. Хвосты долгов: reconcile слотов и закрытие DEBT

- **DEBT-101:** `ResourceManager.reconcile(dry_run=True)` + `ReconcileReport` (`griga/session/resources.py`): сверяет `user_quotas` с фактическим использованием открытых сессий (max бюджета), освобождает подвисшие слоты/диск, пересчитывает пул по целевым квотам, не уводит в минус, идемпотентен; `dry_run` ничего не меняет. `scripts/reconcile_slots.py` — dry-run по умолчанию/`--apply`/`--json` (D-09-04: `--dry-run` приоритетнее `--apply`). `tests/test_0_9_slots_reconcile.py` — 4 passed. Транзакционная атомарность графа+аудита не вводилась — принятое ограничение single-process (идемпотентность/компенсация); DEBT-101 закрыт.
- **DEBT-014:** критерий ADR-005 (asserted-факт → durable; вопрос/эмоция — нет) закреплён `tests/test_0_9_memory_criterion.py` — 3 passed; закрыт.
- **DEBT-107:** закрыт по факту структурных JSONL-логов 0.4 (`logger.py`, schema `griga.trace.v1`, `dt_ms`, счётчики); отдельные метрики — Phase 1.
- **DEBT-111:** `tomli` сохранён в `requirements.txt` (нужен Python 3.10); `DeprecationWarning` pymorphy2 (`inspect.getargspec()`) узко отфильтрован на время `MorphAnalyzer()` в `Morphology.__init__`, тест `-W error::DeprecationWarning` — rc=0. **DEBT-110** — CI/единая команда.
- **`docs/DEBT.md`** перегенерирован по триажу 0.1: **130 уникальных ID** (130 строк основной таблицы), `closed=83`; закрыты 7 Phase 0.9 (`DEBT-004`, `107`, `110`, `111`, `301`, `303`, `304`) и `DEBT-015`, `328`, `101`, `014`; ранее закрытые не переоткрыты; `DEBT-001` — open (Phase 1), `DEBT-013` — open «позже» (Phase 1/2). `13-debt-triage.csv` (sha `688285b2…`), `15-dead-code.json` (sha `61af5bc2…`) не изменялись.

### 8. CI и единая команда `check_all`

- `requirements-dev.txt`: `pyflakes==4.0.3`.
- `scripts/check_all.py`: полный `pytest -q -o addopts=`, `pytest -m pg`, `pyflakes griga scripts`, отчёт `pyflakes tests`, регрессия `capture_regression_baseline.py --check`, `migrate_0_2.py --check`, `migrate_0_8.py --check`, SHA трёх baseline-артефактов, git-status; флаги `--no-db`/`--quick`/`--json`; подпроцессам принудительно выставляется `TZ=UTC`.
- `.github/workflows/ci.yml`: `push`/`pull_request`, `ubuntu-latest`, Python 3.10, сервис PostgreSQL 16 (`griga_v01_test`), `GRIGA_TEST_DATABASE_URL`, установка `requirements.txt` + `requirements-dev.txt`, `python scripts/check_all.py`; без `GRIGA_DATABASE_URL`, секретов, LLM-ключей и опасных `--apply`/`delete_user`/`sweep_retention`.
- Критерий зелёного — сценарий: полный pytest passed / 0 skipped, `-m pg` passed / 0 skipped, регрессия 25 = baseline, целевые 0.2/0.4/0.5/0.6/0.7/0.8 и сценарные проверки; unit-only зелёный не считается зелёным. `tests/test_0_9_ci_contract.py` — 8 passed. `PyYAML` в окружении отсутствует — `ci.yml` проверен структурно/контрактным тестом (не библиотечным YAML-парсером).
- После первой приёмки исправлено принудительное `TZ=UTC` в `_run()`/`run_checks()` (`env.setdefault` не переопределял не-UTC `TZ` родителя); 3 pre-existing date-boundary теста (`test_m13_events`, `test_m16_context`) позже исправлены в pre-Phase 1 (aware-UTC `FIXED_NOW`).

### 9. Документация и синхронизация

В 0.9 обновлены только `docs/DEBT.md` и точечно фактические таблицы `docs/ARCHITECTURE.md` (§2.4, §10, §11), `docs/README.md`, `docs/adr/README.md`: 0.2–0.8 помечены как отсутствующие (текст — за пользователем), пропуск ADR-007 сохранён, 0052+ не занимались, тексты существующих ADR (`0001…0051`) не изменялись. Живые доки (`README.md` корня, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`) не тронуты. Актуальные ADR-052…059 фиксируют решения блоков 0.2–0.9.

### 10. Границы и итоги Phase 0

- Новых таблиц/DDL нет (8 таблиц); рабочая БД в 0.9 не изменялась — только read-only SELECT и `--check`; `migrate_0_2/0_8 --apply` не запускались. `core_sha256=f4c2e980…` до/после совпал.
- Рабочие данные: «Даша» 18/6; «пользователь» 203/258 с обязательной оговоркой — pre-existing открытая CLI-сессия `d9bc30c6…` (3 `answer_trace`, 1 quarantine-ребро, 10 событий 2973–2982, `sessions=1`, `user_quotas=1` 1/4, пул 1/16) не трогалась; третий профиль 5/4; `NULL scope/origin` 0/0; `temp_users=0`; узлов `construction`/`pattern`/`gestalt`/рефлексии в рабочей БД 0; `trust_sources=8`.
- Pre-Phase 1 (после 0.9, коммиты `a9ff409` и `6a25a01` в `foundation`, HEAD `6a25a01`): реализован CLI `/reflect` (`reflect_cli.py`, `/reflect` в `cli.py`/`agent.py`, 11 тестов, приёмка 11/11 PASS, M51 не изменён); TZ-фикс 3 pre-existing тестов (`tests/test_m13_events.py`, `tests/test_m16_context.py`, aware-UTC); `[pg]`-тест удаления событий `tests/test_pre1_pg_delete_events.py` (8-й pg-тест). Итог: **1530 passed, 0 failed, 0 skipped**; `-m pg` — **8 passed**.
- Вне 0.9: живая мультиязычность/отказ от шаблонов (Phase 2), память/понимание/когнитивные функции, будущее время, фоновый цикл, гормоны/полная trust-модель, Telegram/API — Phase 1+; живые доки — зона пользователя; коммит/пуш — по команде лида.

## Альтернативы и почему отклонены

- **Metadata-вид `kind="parser_pattern"` на `CONCEPT` вместо `NodeType.PATTERN`.** Смешение с пользовательскими узлами, нужны фильтры видимости/service в Spreader/intents/generator, риск утечки в ответы; отклонено.
- **Переиспользовать `NodeType.CONSTRUCTION` для паттернов.** Сломает 0.5 (175 конструкций/36 интентов, `construction_from_node`); отклонено.
- **Хранить pattern-узлы в PostgreSQL/пользовательском графе.** Лишние DDL/миграция и риск видимости; системные данные не должны жить в пользовательском графе; выбран in-memory системный граф, как у construction-графа.
- **Полный `delete_user` через SQL `DELETE FROM users`.** Оставляет сирот (`graph_events.owner_id ON DELETE SET NULL`, `sessions.owner_id SET NULL`) и не чистит `trust_sources user:<id>`; отклонено.
- **Оставить D-05 как «легаси-митигацию».** Противоречит цели «три контура защищены» и тесту запрета `general` без `owner_id`; отклонено.
- **Автосвип retention по таймеру или в `Dialogue.__init__`.** Нарушает принцип 0.4 (нет фонового цикла/таймеров), ломает spy-тест 0.7 и создаёт риск удаления трасс до чтения 0.7; отклонено.
- **Не трогать create-аудит или пометить только документально.** Сырые личные фразы в audit-log — риск приватности; выбран белый список/хэши + короткий код source.
- **Ввести транзакции графа+аудит в 0.9.** Большой объём и риск для 0.2–0.8 при single-process архитектуре; отклонено в пользу reconcile слота + идемпотентности/компенсации; атомарность — Phase 1 при необходимости (Postgres-блок).
- **Добавить en/zh-данные/заглушки.** Phase 2, запрещено планом; отклонено.

## Последствия и ограничения

- Парсер становится расширяемым данными (новый язык/правило — pattern-банк без правки движка), но требует строгой дисциплины AST-скана; полная мультиязычность (UDPipe-модели, en/zh-контент, отказ от шаблонов) остаётся Phase 2; `azbuka.json` остаётся отдельным источником.
- ACL по умолчанию закрывает легаси-обход, но требует явного `system_context=True` для системных записей и миграции фикстур (выполнена авто-миграцией 276 вызовов в 111 файлах); `enforce_acl=False` — только явный тестовый escape и нигде не используется.
- `delete_user` удаляет персональные данные и события владельца, но **не** обнуляет анонимные глобальные агрегаты (`reflection_aggregate_global`/`general_reflection_global`) — в них нет UUID/имён/текста; обнуление вклада при необходимости — отдельная админ-команда вне 0.9.
- Create-аудит новых событий очищен, старые события в рабочей БД не переписываются (удаляются `delete_user`); сырой `metadata.source`/`phrase` в фактовых узлах/рёбрах остаётся осознанным остаточным ограничением Phase 0 (миграция формата — Phase 1+, удаляется вместе с сущностью).
- `retention_days=7` не меняется; свип только явный (скрипт/команда/sweep API), автосвип отсутствует; на рабочей БД `--apply` в 0.9 не запускался.
- `reconcile` закрывает подвисшие слоты, но транзакционная атомарность «граф+аудит» не вводится — ограничение single-process принято и задокументировано.
- Pre-existing сессия `d9bc30c6…` и рабочая БД не изменялись; эталон «200/258, `answer_trace=0`, `sessions=0`» достигается только отдельной командой лида.
- `PyYAML` отсутствует: `.github/workflows/ci.yml` проверен структурно/контрактным тестом, библиотечная YAML-валидация не выполнялась.
- TZ-граница дат: 3 pre-existing теста исправлены в pre-Phase 1; `check_all.py` принудительно ставит `TZ=UTC`; полный прогон при `TZ=Europe/Moscow` — 1530 passed.
- Живые доки (`README`, `CHANGELOG`, `USAGE`, `Home`, `VISION`, `ROADMAP`) и исторические описания остаются зоной пользователя; тексты ADR `0001…0051` не переписывались.

## Проверка

- Полный `pytest -q -o addopts=` на приёмке 0.9 — **1518 passed, 0 failed, 0 skipped** (`1466` базовых + `52` новых); новые 9 файлов `tests/test_0_9_*.py` — **52 passed** (`acl_default` 9, `ci_contract` 8, `create_audit_privacy` 4, `dead_code` 5, `delete_user` 5, `memory_criterion` 3, `parser_patterns` 10, `retention_sweep` 4, `slots_reconcile` 4).
- После pre-Phase 1 — **1530 passed, 0 failed, 0 skipped** (1518 + 12: 11 `test_pre1_reflect_cli.py` + 1 `test_pre1_pg_delete_events.py`), в том числе при `TZ=Europe/Moscow`; `pytest -m pg` — **8 passed, 1522 deselected, 0 skipped** с тестовой БД (7 старых + 1 новый); без DSN — 1 skipped (ожидаемо).
- `scripts/check_all.py` — **ИТОГ: OK** (`rc=0`) без TZ и при `TZ=Europe/Moscow`, а также `--no-db` (явно пропускает `[pg]`); `pyflakes griga scripts` — **0** (было 4 известных до 0.9).
- Регрессия 25 — **12 passed**, `allowed=25`, `failed=0`; `capture_regression_baseline.py --check` — `CHECK OK`, `json_sha256=09b0c2a9…`; три baseline-файла (`2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`) и `09b0c2a9…` не перезаписаны.
- Миграции: `migrate_0_2.py --check` — `CHECK OK`, `migrate_0_8.py --check` — `CHECK OK`; все `--check` 0.1 (`collect_dead_code`, `triage_debt`, `map_llm_traces`, `capture_regression_baseline`) — OK; `13-debt-triage.csv` sha `688285b2…` и `15-dead-code.json` sha `61af5bc2…` не изменены.
- Парсер/банк: **202 паттерна** (`lexicon 139 / regex 43 / ontology 15 / frame 5`), 76 `lexicon.runtime_*`, все `ru`; AST кириллицы `0/0`, `re.compile` `0`; pattern-узлов в рабочей БД 0; `tests/test_0_9_parser_patterns.py` — 10 passed.
- LLM-критерий: 285 файлов, **3 whitelist-строки / 0 вне** (`test_0_5_no_llm.py` 6 passed); `test_0_3_no_direct.py` — 6 passed; `test_0_9_acl_default.py` — 9 passed (D-05 закрыт); `docs/DEBT.md` — 130 уникальных ID, 130 строк, `closed=83`, `DEBT-328` closed с корректной записью (202 паттерна, строгий AST-тест, en/zh — Phase 2).
- Приёмка 0.9: первая — 15 PASS / 3 FAIL (ТС-06/07/17, дефекты D-09-01…D-09-04 и TZ-замечание), после исправлений — **ТС-01…ТС-18 — 18/18 PASS, FAIL 0**.
- SQL-снимок до/после совпал (`core_sha256=f4c2e980…`): 8 таблиц; «Даша» 18/6; «пользователь» 203/258 с оговоркой о сессии `d9bc30c6…`; третий 5/4; `trust_sources=8`; `temp_users=0`; `NULL scope/origin` 0/0; рабочая БД не изменялась.
