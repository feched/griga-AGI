# 13-dasha-requirements.md — Требования приёмки блока 0.9 «Хвосты» (Даша)

- **Дата:** 01.01.2027. **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = `origin/foundation` (0.8 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `11-0-9-contract.md` (канон), `10-stepa-plan.md` (решения/задачи), `12-adr-input.md`, `00-source-plan-0.9.md`, `01-brief-stepa.md`, `20-anton-report.md` (отчёт исполнителя).
- **Что делает Даша:** формальные сценарии `21-dasha-scenarios.md`, факты/команды/выводы — `22-dasha-report.md`, статус по каждому ТС (`PASS`/`FAIL`), фиксация ограничений; дефекты — без правки кода Дашей (фиксирует и передаёт Антону/Стёпе). Требования архитектора не переписывает; `00/01/10/11/12/13` не перезаписывает.
- **Ограничения для Даши (жёстко):** не править код/тесты/конфиги/`docs/`/`data/`; не коммитить/не пушить; не трогать `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, baseline-файлы (`bug-reports/phase0-01/14-regression-baseline.{json,md}`, `bug-reports/phase0-05/30-regression-realizer.json`), `15-dead-code.*`, `13-debt-triage.*`; не перезаписывать `00/01/10/11/12/13`; писать только `bug-reports/phase0-09/21-dasha-scenarios.md` и `22-dasha-report.md` (плюс `24-dasha-recheck-report.md` при повторной проверке после фиксов). Новые сценарии/пользователи/рёбра/узлы — **только** `MemoryStorage` и временные `uuid4()`; временные пользователи в рабочей PostgreSQL **не создаются**. Рабочая БД — только read-only SELECT-сверка; никаких `--apply` (`migrate_0_2/0_8`, `delete_user`, `sweep_retention`, `reconcile_slots`) на рабочей БД; `migrate_0_8 --check`/`migrate_0_2 --check` допустимы (read-only). Не вводить команды в живую консоль Даши/пользователя; безопасный CLI-прогон (если нужен) — только команды без ходов (`/status`, `/history`, `/exit`) с фиксацией до/после и удалением созданной им сессии/квоты из тестовой БД/через безопасный путь, не на рабочей БД; содержимое `logs/session_*` не цитировать. Сырые личные тексты из БД/логов не цитировать; только счётчики/хэши/имена kind/структуры/строки кода.
- **Формат сценария:** для каждого ТС — цель, шаги (команда/код/скрипт), ожидаемый результат, факт, вывод (`PASS`/`FAIL` + ограничение). `FAIL` — если ожидание не выполнено буквально; частичное выполнение не выдавать за `PASS`. Дефекты — в `22-dasha-report.md` с шагами воспроизведения; цикл фиксов: `23-anton-fix-report.md` → `24-dasha-recheck-report.md`.

## Базовые факты/эталоны на старте 0.9 (HEAD `81c4436`)

- Полный `pytest -q -o addopts=`: **1466 passed, 0 failed, 0 skipped** (база 0.7 `1407` + 0.8 `59`; `--collect-only` = 1466). `[pg]`: **7 passed, 0 skipped** на тестовой БД (`GRIGA_TEST_DATABASE_URL` → `griga_v01_test`); без БД `[pg]` делают `pytest.skip` (`test_graph_postgres.py:19–25`, `test_0_4_scope_origin.py:278–284`).
- Регрессия 25: `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → **12 passed**; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; SHA-256 baseline-файлов: `14-regression-baseline.json` = `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`, `14-regression-baseline.md` = `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`, `30-regression-realizer.json` = `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`.
- Блоки: 0.2 — 51 passed; 0.6 — 48; 0.7 — 74; 0.8 — 59; `pyflakes griga scripts` на старте — 4 известных предупреждения; LLM grep-критерий — 3 строки белого списка / 0 вне (268 файлов).
- Данные: **Даша `d4b6fc2d-…` — 18 узлов / 6 рёбер** (`user/legacy` 18; рёбра `session/user` 1, `user/legacy` 4, `user/user` 1; trust 0.5 ×6); **«пользователь» `a4a19732-…` — 203 узла / 258 рёбер** = 200 базовых + 3 `answer_trace`-узла `user/inferred` (оговорка); третий профиль `9ed291b6-…` — 5/4; `NULL scope/origin` 0/0; `temp_users=0`; 8 таблиц (`edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`); всего `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1`, `trust_sources=8`, `answer_trace=3`.
- **Pre-existing сессия `d9bc30c63080479cac86887c267fddfa` не тронута:** `channel=cli`, `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `answer_trace=3`, `sessions=1`, `user_quotas=1` (слот 1/4, `disk_limit_mb=512.0`, `disk_used_mb=0.0`), `resource_pool` 1/16, 10 `graph_events` id 2973–2982. Эталон 200/258/`answer_trace=0`/`sessions=0` — **только по отдельной команде лида**; в 0.9 не достигается и не должен достигаться.

---

## ТС-01. Изоляция графа, консоли и данных Даши/пользователя

**Цель:** ни один сценарий 0.9 не меняет рабочие графы Даши/пользователя/третьего профиля, их сессии/квоты/события; все новые проверки — `MemoryStorage`/временные `uuid4()`; рабочая БД — только read-only; живая консоль не трогается.
**Шаги/проверки:**
1. До/после сценариев — read-only SQL-снимок (счётчики по таблицам/слоям/`owner_id`, `sessions`, `user_quotas`, `resource_pool`, `trust_sources`, `graph_events`, `answer_trace`, сессия `d9bc30c6…`): все значения совпадают; `temp_users=0`, `temp_user_keys=0`, `NULL scope/origin=0/0`.
2. Проверить, что в тестах/сценариях 0.9 нет подключения к рабочей БД для изменений и нет временных пользователей в рабочей БД: `git grep` новых тестов на `GRIGA_DATABASE_URL`/`PostgresStorage` — только read-only/`[pg]`-тестовая БД (`GRIGA_TEST_DATABASE_URL`), либо `MemoryStorage`; в новых файлах нет `--apply` на рабочую БД.
3. Не вводить ничего в живую консоль; если в отчёте Антона есть безопасный CLI-прогон — проверить, что он был на тестовом/временном пользователе и без ходов; содержимое `logs/session_*` не цитировать.
4. `--apply`/`delete_user --apply`/`sweep --apply`/`reconcile --apply` на рабочей БД не запускались (в `20-anton-report.md` — только dry-run/`--check`/SELECT).
**Ожидаемо:** PASS; любое изменение рабочей БД/графа Даши/сессии `d9bc30c6…`/появление temp user — FAIL.

---

## ТС-02. Эталон Даши 18/6

**Цель:** подтвердить неизменность графа Даши (18 узлов / 6 рёбер) после 0.9-работ, миграций 0.9 нет.
**Шаги:** read-only SQL/скрипт Антона (или `scripts/migrate_0_2.py --check`/`migrate_0_8.py --check`, оба read-only): профиль `Даша` (`d4b6fc2d-…`): nodes=18 (`user/legacy` 18), edges=6 (`session/user` 1, `user/legacy` 4, `user/user` 1), trust 0.5 ×6, `answer_trace=0`, `gestalt/dream_replay/reflection_aggregate/general_reflection=0`, `construction_nodes=0`.
**Ожидаемо:** PASS; любое изменение числа узлов/рёбер/слоёв/trust/сессионных данных Даши — FAIL.

---

## ТС-03. «Пользователь» 203/258 с обязательной оговоркой

**Цель:** зафиксировать эталон 203/258 только с оговоркой о pre-existing сессии `d9bc30c6…`; не путать с 200/258.
**Шаги:** read-only сверка профиля `пользователь` (`a4a19732-…`): nodes=203 (`global/system` 1, `user/legacy` 199, `user/inferred` 3 — 200 базовых + 3 `answer_trace`), edges=258 (`global/legacy` 15, `global/system` 10, `self/legacy` 7, `session/legacy` 1, `user/legacy` 225), trust `legacy=0.5×248`, `system=1.0×10`, `answer_trace=3` (только pre-existing сессия).
**Ожидаемо:** PASS только при 203/258 **и** явной оговорке в `22-dasha-report.md`: 3 `answer_trace`-узла и параметры сессии `d9bc30c6…` — pre-existing, не результат 0.9; «эталон 200/258/`answer_trace=0`/`sessions=0` — по отдельной команде лида, в 0.9 не достигался». Если в отчёте 200/258 без оговорки или сессия изменена — FAIL.

---

## ТС-04. Pre-existing сессия `d9bc30c6…` не тронута

**Цель:** подтвердить, что сессия и связанные с ней записи не удалялись/не закрывались/не менялись.
**Шаги:** read-only SELECT по `sessions`/`user_quotas`/`resource_pool`/`trust_sources`/`answer_trace`/`graph_events`: `session_id=d9bc30c63080479cac86887c267fddfa`, `channel=cli`, `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `answer_trace=3`; `sessions=1`; `user_quotas=1` (slots 1/4, disk 512/0); пул 1/16; 10 events 2973–2982; сравнить снимок до/после сценариев Даши.
**Ожидаемо:** PASS; любое изменение/удаление/закрытие/очистка сессии — FAIL. Напоминание: 200/258 — только по отдельной команде лида; Даша её не выполняет.

---

## ТС-05. Мёртвый код: 27/2/61 (канон 0.1) и решения needs_manual

**Цель:** 27 кандидатов (по канону 0.1; 23–27 — см. оговорку о пересчёте по HEAD) проверены и удалены; 2 текущих needs_manual решены; 61 excluded_dynamic не тронуты; LLM дважды не удалён; `pyflakes griga scripts` = 0; тесты/регрессия зелёные.
**Шаги/проверки:**
1. `20-anton-report.md` содержит таблицу пересчёта по HEAD: исходные 23/60/7 → канон 0.1 JSON 27/61/2 → фактические удаления на HEAD (учесть: `tests/test_m47_5_arbiter.py` отсутствует с 0.5; `json` в `test_m48_dialog_regression.py` уже отсутствует; строки сдвинуты). Даша сверяет выборочно 8–10 кандидатов через `git grep -n -w "<symbol>" -- griga scripts tests` (0 ссылок кроме определения) + dynamic grep 9 паттернов.
2. Удалены/исправлены production-кандидаты (по контракту §3.2: `_data`, `azbuka_case_sensitive_words`, `for_owner`, `neighbors`, `_best_event_object`, `adjectives_of`, `_numeric_claims`, импорты `Edge`/`lru_cache`/`GraphPattern`, константы `SELF_NAME_LABEL`/`EVENT_TIME_LABEL`, импорт в `scripts/demo_validation.py`) и тестовые импорты (14 записей; отсутствующие на HEAD — зафиксированы).
3. `working_ttl_turns`: поля/чтения в `griga/config.py` и ключа `[memory] working_ttl_turns` в `config.toml` нет; `Config`/`load_config` работают; grep по репо — 0 (кроме, возможно, bug-reports/docs — не код).
4. `xpos`: поле `SyntaxToken.xpos` осталось, `parse_conllu` его заполняет; новый тест `test_0_9_dead_code.py::test_syntax_token_keeps_xpos` passed.
5. 61 excluded_dynamic не тронуты: в частности `last_llm_text`/`last_llm_verification`/`last_activation`/`last_memory` в `dialogue.py`/`spreader.py`, `CONSTRUCTION` в `NodeType`, `exc_type`/`tb`, `log_message`/`do_GET`/`do_POST`/`daemon_threads`/`allow_reuse_address` в `visualization/server.py`; `test_0_5_no_llm.py` зелёный (3 whitelist/0 вне).
6. `pyflakes griga scripts` → нет предупреждений (0); `pytest -q -o addopts=` → **1466+N passed, 0 failed, 0 skipped**; `capture_regression_baseline.py --check` OK; baseline-файлы SHA не изменились.
**Ожидаемо:** PASS; удаление живого/LLM-атрибута/неполное удаление/новые pyflakes в `griga scripts` — FAIL.

---

## ТС-06. Парсер полностью на декларативных pattern-узлах (DEBT-328)

**Цель:** `NodeType.PATTERN` + `griga/perception/parser_patterns.json` + загрузка/кэш; `parser.py`/`deep_parser.py` без русских таблиц/`re.compile`; изменение pattern-узла меняет разбор без правки кода; DEBT-328 закрыт; 1466/0.2/0.4/0.5/регрессия 25 не сломаны.
**Шаги/проверки:**
1. `NodeType.PATTERN` существует (`node.py`), значение `"pattern"`; `load_pattern_graph()` возвращает in-memory `KnowledgeGraph(MemoryStorage())` с узлами только `NodeType.PATTERN`, `owner_id=None`, `scope=global`, `origin=system`, `service=True`, `metadata` с обязательными ключами контракта §2.2; в PostgreSQL/пользовательском графе pattern-узлов 0.
2. `load_patterns_from_graph(graph) ==` данным `parser_patterns.json` (roundtrip `pattern_to_metadata`/`pattern_from_node`), валидация ошибок (`kind`, пустой id, дубль id, regex, enabled) — `ValueError`; `sync_pattern_nodes` идемпотентен (created/updated/unchanged), кэш `load_pattern_bank` инвалидируется при изменении файла (тест с `tmp_path`).
3. `griga/perception/parser.py` и `deep_parser.py`: AST/`grep` не находит русских словарных литералов/`re.compile` с русскими паттернами (технические константы допустимы); все правила берутся из `PatternBank`; `azbuka.json` не дублирован.
4. Поведенческий тест: на временном pattern-банке/графе добавить/отключить правило (например, новое приветствие или lexicon-слово) → `PerceptionParser.parse`/`DeepParser.parse_deep` меняют результат без правки `parser.py`; `enabled=false` отключает правило; `language="ru"`; en/zh-данных нет.
5. Полный `pytest -q -o addopts=` → 1466+N passed/0 skipped; 0.2 (51), 0.4, 0.5 (`test_0_5_no_llm/russian_only/construction_nodes` — 175/36), 0.6/0.7/0.8 зелёные; регрессия 25 `12 passed`, baseline `09b0c2a9…` не перезаписан; дифференциальный снимок `ParseResult` до/после (в отчёте Антона) — расхождений нет (или каждое расхождение объяснено и не ломает тесты).
6. `docs/DEBT.md`: DEBT-328 `closed` с формулировкой 0.9 (язык-независимый движок + ru-данные; en/zh — Phase 2); `13-debt-triage.*` не изменён.
**Ожидаемо:** PASS; хардкод русских правил в parser/deep_parser, pattern-узлы в Postgres, слом 1466/0.2/0.4/0.5/25 — FAIL.

---

## ТС-07. DEBT-015 / `delete_user` — полный каскад и отсутствие сирот

**Цель:** удалить все персональные данные владельца; сирот нет; чужие/общие/анонимные данные не тронуты; pre-existing create-аудит удалён; повтор идемпотентен.
**Шаги/проверки (новый `tests/test_0_9_delete_user.py` + ручной сценарий на `MemoryStorage`/временных `uuid4()`):**
1. Создать владельца A с: USER-узлом, личными фактами, `answer_trace`, гештальтом (`kind="gestalt"`), `dream_replay`, M51-рефлексией/эпизодом, сессией + квотой (`SessionBudget`), `trust_sources user:<A>` + `origin:system`/`origin:user`, `graph_events` (`create`/`trust_change`/`promote`/`update`), включая pre-existing create-событие с `metadata.source="сырая личная фраза"`; владельца B с данными; глобальные агрегаты `reflection_aggregate_global`/`general_reflection_global`.
2. `delete_user_data(storage_or_graph, A, dry_run=True)` — ничего не меняет, возвращает ненулевой план; `dry_run=False` — удалены все узлы/рёбра A, все события по `owner_id`/`entity_id`/`session_id` (включая pre-existing create с сырым source), `trust_sources user:<A>`, `sessions`/`user_quotas` A; слоты/диск в `resource_pool` освобождены; `DeleteUserReport.remaining_orphans == 0`.
3. Не удалены: B (узлы/рёбра/сессии/квота/события/trust `user:<B>`), `origin:system`/`origin:user`/`origin:legacy`/`origin:promoted`/`origin:inferred` в `trust_sources`, глобальные агрегаты (без UUID/имён/текста A), системные узлы/рёбра без owner; удаление A повторно — нулевые счётчики/без ошибок; `UserDirectory.delete_user` работает; опционально `[pg]`-тест на тестовой БД (`GRIGA_TEST_DATABASE_URL`, не рабочая).
4. Проверить `docs/DEBT.md`: DEBT-015 closed; 0.8/0.7/0.6/0.2 тесты (59/74/48/51) зелёные; полный `pytest` — 1466+N passed/0 skipped.
**Ожидаемо:** PASS; оставшаяся строка `trust_sources user:<A>`, сироты `graph_events`/`sessions`/`user_quotas`, удалённые `origin:*`/глобальные агрегаты/чужие данные, неидемпотентность — FAIL.

---

## ТС-08. D-05 — ACL по умолчанию и запрет записи в general без owner_id

**Цель:** запись `scope="global"` без владельца и без явного `system_context=True`/`origin in {system, promoted}` запрещена; легаси-фикстуры переведены; 1466/регрессия 25 не сломаны.
**Шаги/проверки:**
1. `tests/test_0_9_acl_default.py`: `KnowledgeGraph(MemoryStorage())` (owner_id None, system_context default False) + `add_node(Node(..., scope="global", origin="user"))` → `ScopeViolationError`; `add_edge(Edge(..., scope="global", origin="user"))` → `ScopeViolationError`; то же через `metadata={"scope": "global", "origin": "user"}`; с `system_context=True` — разрешено; `origin="system"` — разрешено; `owner_id` + `system_context=True` → `ValueError`; owner-граф по-прежнему запрещает general с `origin=user` и разрешает `quarantine`/`user`.
2. Через `materialize.apply_parse`/`Dialogue` без owner попытка записать world-факт с `origin=user` → отказ (`ScopeViolationError`), пользовательский контекст по-прежнему уводит world в `quarantine`.
3. Легаси-фикстуры: в изменённых тестах нет `enforce_acl=False`; «мировые» unit-тесты и регрессия 25 используют явный `system_context=True`; персональные/диалоговые — временного `owner_id`/`MemoryStorage`; `grep -R "enforce_acl=False"` по `griga/`, `tests/` — 0 (или только явно разрешённый тест, не для обхода).
4. Полный `pytest -q -o addopts=` → 1466+N passed/0 failed/0 skipped; 0.2 — 51; регрессия 25 — `12 passed`; baseline `09b0c2a9…` и SHA файлов не изменились; `test_0_4_scope_origin` (включая `[pg]` на тестовой БД) зелёный.
**Ожидаемо:** PASS; сохранение обхода по `owner_id=None`, `enforce_acl=False` в фикстурах, слом baseline/1466 — FAIL.

---

## ТС-09. Свип retention — явный вызов/команда; автосвип не включён

**Цель:** `purge_expired_answer_traces` вызывается только явно (функция/скрипт/опциональный метод), не автоматически; `retention_days=7` сохранён; поведение 0.6/0.7 не сломано.
**Шаги/проверки:**
1. `tests/test_0_9_retention_sweep.py`: просроченная `answer_trace` (created_at старше 7 дней относительно `now`) удаляется вместе с её `graph_events`; свежая и чужая (другой owner) остаются; отсутствие/битый `created_at` удаляется (как в 0.6); фильтр `owner_id` работает; явный вызов с `now` — воспроизводим.
2. `scripts/sweep_retention.py`: `--dry-run` (по умолчанию) не меняет граф, печатает счётчики; `--apply` удаляет только просроченные; `--retention-days` по умолчанию равен `Config().tracing.retention_days` (7); `--now`/`--owner-id` работают; на рабочей БД не запускался (в отчёте — только `--dry-run` на MemoryStorage/тестовой БД либо без запуска).
3. Автосвип: spy на `purge_expired_answer_traces` при создании `Dialogue`, `Dialogue.turn`, `Dialogue.close_session` → **0 вызовов** (включая `test_0_7_two_phase_retention.py:208–233`); в коде нет потоков/таймеров/`sleep`/фоновых вызовов; `close_session` чистит только трассы своей сессии после 0.7-рефлексии (порядок не изменён).
4. `[tracing] retention_days = 7` в `config.toml`/`Config`/`load_config`; валидация `<1` осталась; 0.6 (48)/0.7 (74) зелёные.
**Ожидаемо:** PASS; автоматический вызов/изменение retention 7/удаление чужих или свежих трасс — FAIL.

---

## ТС-10. Create-аудит: приватность без сырых metadata/source

**Цель:** новые `graph_events action="create"` не содержат сырых значений metadata/source; короткие коды сохраняются; 0.2/0.6/0.7/0.8 не сломаны; старые события не переписываются.
**Шаги/проверки:**
1. `tests/test_0_9_create_audit_privacy.py`: `add_node`/`add_edge` с `metadata={"source": "сырая личная фраза", "phrase": "ещё текст"}` → в событии `create` `after` не содержит `metadata` со значениями и подстроки «сырая личная фраза»; есть `metadata_keys`/`metadata_sha256`; `graph_events.source` — короткий код/`redacted`, не сырая фраза; для `source="answer_trace"`/`"gestalt"`/`"dream_replay"`/`"reflection"` код сохраняется.
2. Pre-existing create-событие с сырым metadata, созданное искусственно в MemoryStorage для владельца A, удаляется `delete_user_data(A)`; у B остаётся (пересечение с ТС-07).
3. 0.6/0.7/0.8 тесты (48/74/59) зелёные (проверки `event["source"]`, `after.trust`, `after.consent` и т.п. не сломаны); полный `pytest` 1466+N passed/0 skipped.
4. В `10/11/12` зафиксировано остаточное ограничение: `metadata.source`/`phrase` в самом графе фактов не мигрируются (удаляются с сущностью/пользователем; миграция формата — Phase 1+).
**Ожидаемо:** PASS; сырой текст в новых create-событиях/`graph_events.source`, слом 0.6–0.8 тестов — FAIL.

---

## ТС-11. DEBT-101 reconcile слота, DEBT-014 критерий памяти, DEBT-111 pymorphy2/tomli

**Цель:** закрыть три долга фактическими проверками.
**Шаги/проверки:**
1. **DEBT-101:** `ResourceManager.reconcile`/`scripts/reconcile_slots.py` (`--dry-run` по умолчанию / `--apply`): на `MemoryStorage` создать открытую сессию с занятым слотом/квотой и «подвисший» `slots_used`; dry-run не меняет; apply приводит `user_quotas`/`resource_pool.slots_used` к фактическим открытым сессиям (освобождает лишние слоты, не уводит в минус, чужие квоты/пул не ломает); повтор идемпотентен; на рабочей БД не запускался.
2. **DEBT-014:** `tests/test_0_9_memory_criterion.py`: asserted-факт (`Statement.is_fact`/через `apply_parse`) попадает в durable-граф; вопрос/эмоция (не asserted/не факт) в граф не пишутся; критерий соответствует ADR-005; DEBT-014 закрыт в `docs/DEBT.md` со ссылкой на ADR-005 + тест.
3. **DEBT-111:** `python -W error::DeprecationWarning -c "from griga.perception.morphology import Morphology; Morphology()"` (или тест) не даёт падения/предупреждения `inspect.getargspec()`; `tomli` остался в `requirements.txt`, `config.py:12–15` fallback `tomllib/tomli` работает на Python 3.10; поведение морфологии не изменено (целевые тесты парсера/морфологии зелёные); DEBT-111 закрыт.
4. **DEBT-107:** в `docs/DEBT.md` закрыт со ссылкой на 0.4 (JSONL-логи/`dt_ms`/счётчики; отдельные метрики — Phase 1); код логов не ломался.
**Ожидаемо:** PASS; неработающий reconcile/минус в слотах/новое предупреждение pymorphy2/сломанный tomli — FAIL.

---

## ТС-12. `docs/DEBT.md` и ADR-индекс

**Цель:** `docs/DEBT.md` обновлён по триажу 0.1 (130 ID, статусы/закрытия); ADR 0.2–0.8 не подменены; отсутствующие помечены; живые доки не тронуты.
**Шаги/проверки:**
1. `docs/DEBT.md`: 130 уникальных ID (19 дублей закрытых — одна запись; проверить парсингом/подсчётом); разделы A/B/C/C2–C8/D/Закрытые долги сохранены; решения триажа отражены: `выкинуть` 93 (72 closed + 21 open/partial), `Phase 1` 11, `Phase 0.9` 7 (004, 107, 110, 111, 301, 303, 304), `0.3` 6, `0.4` 5, `0.5` 3, `0.2` 3, `0.8` 2; 7 Phase 0.9 закрыты; дополнительно closed: DEBT-015, DEBT-328, DEBT-101, DEBT-014; закрытые ранее не переоткрыты; DEBT-001 остаётся Phase 1; DEBT-013 — позже (Phase 1/2); `13-debt-triage.*`/`15-dead-code.*` не изменены (SHA проверить).
2. ADR: `12-adr-input.md` содержит индекс 0.2–0.8 «отсутствует — пишет пользователь» и вход 0.9; текстов ADR 0.2–0.8/0.9 в `docs/adr/` не появилось (нет новых файлов, подменяющих ADR); ADR-051 не изменён; ADR-007 — пропуск сохранён; если `docs/adr/README.md` правился — только строки-пометки отсутствующих/синхронизация существующих, без выдуманных названий/номеров.
3. Живые доки: `README.md` корня, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md` не изменены (сверить `git status`/SHA с HEAD); `docs/ARCHITECTURE.md` — только §2.4/§10/таблица ADR (DEBT-301/303/304) без переписывания голоса; `docs/README.md` — только статусы ADR.
**Ожидаемо:** PASS; <130 ID, переоткрытые closed, переписанный триаж, выдуманный ADR/подмена, изменения живых доков — FAIL.

---

## ТС-13. Полный pytest: 1466 + новые, 0 skipped; `[pg]`/skip

**Цель:** все существующие 1466 тестов зелёные, новые тесты 0.9 добавлены и зелёные, 0 failed/0 skipped в полном прогоне с тестовой БД; `[pg]` проходит/скипает по правилам.
**Шаги/проверки:**
1. `.venv\Scripts\python.exe -m pytest -q -o addopts=` с заданным `GRIGA_TEST_DATABASE_URL` (тестовая БД `griga_v01_test`, не рабочая) → `1466 + N_new passed, 0 failed, 0 skipped`; число собранных тестов ≥ 1466 (удаления/скипания тестов не допускаются); проверить, что новые `tests/test_0_9_*.py` собраны и passed.
2. `.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg` → `7 + новые passed, 0 skipped, 0 failed` на тестовой БД; без БД — корректный `skip` только для `[pg]` (`pytest.skip("GRIGA_TEST_DATABASE_URL / GRIGA_DATABASE_URL is not set")`/недоступна БД), без падений; при полном прогоне в режиме с БД skip = 0.
3. Ни один существующий тест не удалён и не помечен skip/xfail; число тестовых функций не уменьшилось (кроме удаления несуществующих на HEAD записей — не тестов); `tests/test_0_9_*` покрывают dead-code/delete_user/ACL/retention/create-audit/parser/reconcile/memory-criterion/CI.
4. Целевые 0.2/0.6/0.7/0.8: 51/48/74/59 passed; `test_0_3_no_direct.py`, `test_0_5_no_llm.py` (3/0), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36) зелёные.
**Ожидаемо:** PASS; любое падение/новый skip в полном прогоне с БД/уменьшение базы 1466 — FAIL.

---

## ТС-14. Регрессия 25 и baseline `09b0c2a9…`

**Цель:** регрессия 25 не ухудшена, baseline не перезаписан.
**Шаги:** `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed`; `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; SHA-256 трёх baseline-файлов совпадают с эталоном (см. шапку); 25/25 `allowed=True`, `failed=0`, `response_sha256` = baseline, `construction_id != "fallback"`.
**Ожидаемо:** PASS; любое изменение baseline-файлов/SHA/response_sha256 — FAIL.

---

## ТС-15. CI и единая команда; критерий зелёного — сценарий

**Цель:** есть рабочая единая команда и GitHub Actions; зелёный означает сценарный прогон, а не только unit.
**Шаги/проверки:**
1. `scripts/check_all.py` существует и запускается (`python scripts/check_all.py`; локально `.venv\Scripts\python.exe scripts/check_all.py`): выполняет полный pytest, `-m pg` (при доступной тестовой БД), pyflakes, regression baseline check, `migrate_0_2/0_8 --check` (без `--apply`), проверку SHA baseline; возвращает rc=0 при всех OK; в `--no-db`/quick-режиме явно печатает пропуск `[pg]` и не скрывает его.
2. `.github/workflows/ci.yml` существует, валидный YAML: `on: [push, pull_request]`, Python 3.10, установка `requirements.txt` + `requirements-dev.txt` (pyflakes), тестовая PostgreSQL `griga_v01_test` через `GRIGA_TEST_DATABASE_URL`, без `.env`/LLM-ключей/секретов, без `--apply` на рабочей БД, шаги вызывают `scripts/check_all.py`.
3. Критерий зелёного: в `22-dasha-report.md` зафиксировано, что CI/команда проверяют сценарий: полный pytest (1466+N) passed/0 skipped, `-m pg` passed/0 skipped, регрессия 25 = baseline, сценарные/диалоговые проверки (регрессия 25 + сценарии 0.9) прошли; только unit-зелёный без сценарного блока не PASS.
4. Рабочую БД CI/команда не трогают; секреты не утекают (grep по workflow/скриптам: нет паролей/токенов, DSN только тестовый/через env).
**Ожидаемо:** PASS; отсутствие файлов/падающая команда/секреты/подмена сценарного критерия — FAIL.

---

## ТС-16. Мультиязычность и границы Phase 0

**Цель:** шаблонов достаточно; полной мультиязычности/отказа от шаблонов/en/zh-заглушек нет; LLM нет; Phase 1/2 не начаты.
**Шаги/проверки:** `test_0_5_russian_only.py` и `test_0_5_construction_nodes.py` зелёные (175 конструкций/36 intent, exception `clarify_definition_unclear`); `test_0_5_no_llm.py` зелёный (3 строки whitelist/0 вне, 268 файлов или актуальное число); grep по `griga/`/`scripts/`/`interfaces/`/`tests/` — нет `en`/`zh`-веток/заглушек (кроме кодов `language.py`), нет LLM-модулей; `data/azbuka.json`/`constructions.json` не изменены (SHA); парсер ru-паттерны, en/zh данных нет; новые DDL/таблицы отсутствуют (8 таблиц).
**Ожидаемо:** PASS; добавленные en/zh-заглушки/шаблоны/LLM/новые таблицы — FAIL.

---

## ТС-17. Phase 0 closure, данные и git-гигиена

**Цель:** сводный критерий закрытия Phase 0 выполнен; данные/гит не повреждены.
**Шаги/проверки:**
1. DoD 0.9: мёртвый код (ТС-05), DEBT-015 (ТС-07), D-05 (ТС-08), retention (ТС-09), create-аудит (ТС-10), DEBT-101/014/111/107 (ТС-11), парсер/DEBT-328 (ТС-06), DEBT.md/ADR (ТС-12), тесты/CI (ТС-13–15), мультиязычность/границы (ТС-16) — все PASS; в `22-dasha-report.md` итог по каждому.
2. SQL read-only: Даша 18/6; «пользователь» 203/258 с оговоркой; третий профиль 5/4; сессия `d9bc30c6…` не тронута; `temp_users=0`, `temp_user_keys=0`; `NULL scope/origin=0/0`; 8 таблиц; `nodes=1002, edges=1094, graph_events=2960` (или зафиксированные фактические значения после 0.9, совпадающие с отчётом Антона, без изменений от сценариев Даши); `trust_sources=8` (если не удалялся временный пользователь в тестовой БД — рабочая не тронута); `answer_trace=3` только pre-existing; `sessions=1`; `user_quotas=1`; пул 1/16.
3. Git: ветка `foundation`; `HEAD` = `81c4436` или новый коммит только по команде лида (в 0.9 коммитов/пуша нет — если есть, сверить с `20-anton-report.md`); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; staged пуст; 17 удалённых `bug-reports/*.md` — только ` D` вне индекса; личный txt в `docs/` не в индексе; `.env` не читался/не изменялся; `logs/`/`*.jsonl` в `.gitignore`; backup вне git; baseline-файлы не изменены; `00/01/10/11/12/13` не перезаписаны; `20` есть.
4. `docs/DEBT.md` и `12-adr-input.md` на месте; `99-final-report.md` — за архитектором (не Даша); ADR 0.2–0.8 отсутствуют (зона пользователя), 0.9 не подменяет.
**Ожидаемо:** PASS; любое расхождение данных/гита/незакрытый DoD — FAIL (перечень в отчёт).

---

## ТС-18. Формат отчётов Даши и цикл дефектов

**Цель:** артефакты приёмки полные и проверяемые.
**Шаги/проверки:**
1. `21-dasha-scenarios.md`: по каждому ТС-01…ТС-17 — цель, шаги (команды/код/скрипт), ожидаемый результат, факт; сырые личные тексты не цитируются; только счётчики/хэши/структуры/строки кода.
2. `22-dasha-report.md`: таблица ТС → PASS/FAIL + ограничение/примечание; итог `PASS N/N, FAIL 0`; перечень дефектов (если есть) с шагами воспроизведения; подтверждение, что код/тесты/доки не правились Дашей; git-статус/артефакты.
3. При FAIL/дефектах: `23-anton-fix-report.md` (Антон) → `24-dasha-recheck-report.md` (Даша, повторная проверка затронутых ТС и регрессий); `PASS` только после фактического исправления; частичное выполнение не считается PASS; `00–13`, `20` не перезаписываются.
4. Регрессия после фиксов: полный pytest, `-m pg`, 0.2/0.6/0.7/0.8, regression 25 baseline, SQL-снимок до/после (read-only) — повторно.
**Ожидаемо:** PASS; неполные отчёты/скрытый FAIL/правка кода Дашей/перезапись артефактов — FAIL.

---

## Сводный чек-лист приёмки 0.9

- [ ] ТС-01 Изоляция графа/консоли/рабочей БД — PASS.
- [ ] ТС-02 Даша 18/6 — PASS.
- [ ] ТС-03 «Пользователь» 203/258 с оговоркой — PASS.
- [ ] ТС-04 Сессия `d9bc30c6…` не тронута — PASS.
- [ ] ТС-05 Мёртвый код (27/2/61; needs_manual; `working_ttl_turns`/`xpos`; pyflakes; LLM не дважды) — PASS.
- [ ] ТС-06 Парсер на `NodeType.PATTERN`/`parser_patterns.json`/pattern_nodes/bank/engine; DEBT-328 closed; 0.2/0.4/0.5/25 — PASS.
- [ ] ТС-07 delete_user полный каскад/сироты/trust/aggregates/pre-existing create — PASS.
- [ ] ТС-08 D-05 ACL default/запрет general без owner/фикстуры/тест — PASS.
- [ ] ТС-09 Retention sweep явный/авто 0/retention 7 — PASS.
- [ ] ТС-10 Create-аудит без сырых metadata/source — PASS.
- [ ] ТС-11 DEBT-101 reconcile/DEBT-014 критерий/DEBT-111 pymorphy2+tomli/DEBT-107 — PASS.
- [ ] ТС-12 docs/DEBT.md 130 ID/7 Phase 0.9 + 015/328/101/014; ADR-индекс/пометки; живые доки не тронуты — PASS.
- [ ] ТС-13 pytest 1466+N passed/0 failed/0 skipped; `[pg]` 7+N passed/0 skipped тестовая БД; skip-политика — PASS.
- [ ] ТС-14 Регрессия 25 `12 passed`/baseline `09b0c2a9…`/SHA — PASS.
- [ ] ТС-15 CI/`scripts/check_all.py`/`.github/workflows/ci.yml`; критерий зелёного — сценарий — PASS.
- [ ] ТС-16 Мультиязычность/границы (шаблоны, нет en/zh/LLM/Phase 1/2) — PASS.
- [ ] ТС-17 Phase 0 closure/данные/git-гигиена — PASS.
- [ ] ТС-18 Отчёты/цикл дефектов/артефакты — PASS.
**Итог:** 0.9 ПРИНЯТ только при `18/18 PASS, FAIL 0` и итоговом `99-final-report.md` архитектора; все ограничения (pre-existing сессия `d9bc30c6…`, ADR 0.2–0.8 за пользователем, живые доки за пользователем, остаточный сырой `metadata.source` фактов/старые create-события, `retention_days=7`) зафиксированы в отчёте.
