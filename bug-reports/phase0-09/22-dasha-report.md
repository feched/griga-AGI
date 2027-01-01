# 22-dasha-report.md — Отчёт приёмки блока 0.9 «Хвосты» (Phase 0, закрытие)

- **Дата:** 02.01.2027. **Исполнитель:** Даша, тестировщик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Статус приёмки:** **0.9 НЕ ПРИНЯТ**: **PASS 15/18, FAIL 3** (ТС-06, ТС-07, ТС-17). По `13-dasha-requirements.md` для принятия требуется 18/18 PASS, FAIL 0; Phase 0 closure не достигнут из-за дефектов D-09-01…D-09-04.
- **Число ТС:** фактический чек-лист `13-dasha-requirements.md` содержит ТС-01…ТС-18 (18 пунктов); в `03-brief-dasha.md` и постановке указано «ТС-01…ТС-15» — расхождение нумерации; проверены все 18 пунктов `13`.
- **Вход:** `00-source-plan-0.9.md`, `03-brief-dasha.md`, `10-stepa-plan.md`, `11-0-9-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, код/тесты/скрипты/docs на HEAD + рабочие изменения 0.9.
- **Формальные сценарии:** `bug-reports/phase0-09/21-dasha-scenarios.md` (создан; по каждому ТС цель/шаги/ожидание/факт/вывод).

## Итоговая таблица ТС

| ТС | PASS/FAIL | Факт | Доказательство |
|---|---|---|---|
| ТС-01 Изоляция | **PASS** | Снимок рабочей БД до/после идентичен; `temp_users=0`, `temp_user_keys=0`, NULL scope/origin 0/0; новые тесты — MemoryStorage/тестовая БД; живая консоль не трогалась | Read-only SQL-снимок до/после: `core_sha256=f4c2e980eef484bc922f61ba33e697eb3c6b59fc9233a9f4f75459a26f0934fb` (равны, `identical=True`); `git grep` по `tests/test_0_9_*.py`: нет `PostgresStorage`/`GRIGA_DATABASE_URL`; `20-anton-report.md`: только dry-run/`--check`/SELECT |
| ТС-02 Даша 18/6 | **PASS** | Даша `d4b6fc2d-…`: 18 узлов / 6 рёбер; узлы `user/legacy 18`; рёбра `session/user 1`, `user/legacy 4`, `user/user 1`; trust 0.5 ×6; `answer_trace=0`, 0.7/construction=0 | SQL-снимок до/после (та же `core_sha256`); см. §SQL |
| ТС-03 «Пользователь» 203/258 | **PASS** | 203/258; узлы `global/system 1`, `user/legacy 199`, `user/inferred 3` (3 `answer_trace`); рёбра 15/10/7/1/225; trust 0.5×248, 1.0×10; **оговорка**: 3 `answer_trace` и сессия `d9bc30c6…` — pre-existing, не результат 0.9; 200/258/`answer_trace=0`/`sessions=0` в 0.9 не достигался и только по отдельной команде лида | SQL-снимок; оговорка зафиксирована в `21` и `22` |
| ТС-04 Сессия `d9bc30c6…` | **PASS** | `d9bc30c63080479cac86887c267fddfa`: `channel=cli`, `status=open`, `closed_at=NULL`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `answer_trace=3`, `sessions=1`, `user_quotas=1` (1/4, disk 0/512), пул 1/16, 10 событий 2973–2982 (8 с session_id, 2 `safety allow` без session_id), карантин 0 узлов/1 ребро; снимок до/после совпал | SQL-снимок до/после: `core_sha256=f4c2e980…`; §SQL ниже |
| ТС-05 Мёртвый код | **PASS** | 27 candidate: 25 удалены + 2 устарели (нет `test_m47_5_arbiter.py`; нет `import json` в `test_m48_dialog_regression.py`); 61 excluded не тронуты (54 есть в WT и HEAD; 7 `last_llm_*` уже отсутствуют в HEAD, не удалялись повторно); `working_ttl_turns` удалён из config.py/config.toml; `xpos` сохранён и покрыт тестом; `pyflakes griga scripts`=0; LLM не удалён дважды | `15-dead-code.json` sha `61af5bc2…` (counts 27/61/2); точный AST/`git grep` по 27 кандидатам; `test_0_9_dead_code.py` 5 passed; `test_0_5_no_llm.py` 6 passed (285 файлов, 3 whitelist/0 вне); `pyflakes griga scripts` 0 (tests: 38 информационно); `xpos`: `syntax.py:33,195` |
| ТС-06 Парсер на паттернах | **FAIL** | Pattern-слой есть: `NodeType.PATTERN`, `parser_patterns.json` 126 (`lexicon 63/regex 43/ontology 15/frame 5`, все `ru`), in-memory граф 126 узлов, `sync_pattern_nodes` идемпотентен, кэш инвалидируется, `re.compile` в parser/deep_parser 0, поведенческие тесты 9 passed; **но** в `parser.py` 152 и в `deep_parser.py` 26 не-docstring русских словарных литералов в телах функций (примеры: `parser.py:3393` `{"я","меня","мне","мной"}`, `:3395` `{"ты","тебя","тебе","тобой"}`, `:1550` `{"не","ни"}`, `:2699` `{"это","является","есть"}`, `:4276` `{"в","на"}`; `deep_parser.py:902` `"поэтому"`, `:1033` `"если"`, `:1080` `{"помогать","помочь"}`, `:1323`/`:1331`); тест проверяет только top-level Assign и аргументы `re.*`, поэтому проходит ложно; DEBT-328 закрыт преждевременно | AST-скан (152/26 литералов; `re.compile`=0); `test_0_9_parser_patterns.py` 9 passed; `parser_patterns.json` (126, все ru); pattern-граф 126; pattern-узлов в БД 0; целевые 0.2 51/0.4 65/0.5 18/0.6 48/0.7 74, регрессия 12 passed, pytest 1513 passed. Дефект **D-09-01** |
| ТС-07 delete_user | **FAIL** | Основной каскад и тесты проходят: dry-run не меняет, apply удаляет узлы/рёбра/события A (включая pre-existing create), `user:<A>`, сессию/квоту; `origin:*` и глобальные агрегаты, B сохранены; `orphans=0`; повтор нулевой; `UserDirectory.delete_user` работает. **Дефекты:** (а) закрытая сессия A с бюджетом 1/10 (штатный выход CLI: сессия закрыта, квота/пул уже освобождены) при открытой сессии/квоте B 1/10 → удаление A списывает 1 слот с общего пула: пул 1→0, учёт B потерян; (б) квота A `slots_used=2/disk=20` без сессий → удаление удаляет квоту, но `pool_slots_released=0`, пул остаётся `3/30` (2 слота/20 MB удалённого A не освобождены), `remaining_orphans` ложно 0; (в) `scripts/delete_user.py --apply --dry-run` выполняет удаление (`dry_run=false`), явный `--dry-run` игнорируется; аналогично `reconcile_slots.py` | `test_0_9_delete_user.py` 2 passed; ручной сценарий MemoryStorage (dry-run `nodes=7/edges=1/events=13/sessions=1/quotas=1/trust=1/pool=1/orphans=0`, apply те же, повтор нули); воспроизведения дефектов — в §Дефекты **D-09-02**, **D-09-03**, **D-09-04**; 0.2/0.6/0.7/0.8 51/48/74/59; pytest 1513 passed |
| ТС-08 D-05 ACL | **PASS** | ACL активен при `enforce_acl=True` всегда; `global` без owner запрещён для `origin=user/legacy` (node/edge/metadata/default), разрешён при `system`/`promoted` или `system_context=True`; `system_context=True` + owner → `ValueError`; owner-граф блокирует general, разрешает user/quarantine; `apply_parse`/`Dialogue` без owner → `ScopeViolationError`; `enforce_acl=False` в griga/tests 0; легаси-фикстуры переведены (111 файлов) | `test_0_9_acl_default.py` 9 passed; ручные проверки ACL (all expected errors/OK); `git grep enforce_acl=False -- griga tests` rc=1; 0.2 51 passed, 0.4 65, регрессия 25 12 passed/baseline `09b0c2a9…`, pytest 1513 passed |
| ТС-09 Retention sweep | **PASS** | `--dry-run` по умолчанию не меняет; `--apply --dry-run` → dry-run; apply удаляет просроченные/без даты/битые и их события, свежие остаются (owner-фильтр unit-тестом); `retention_days=7`; `<1` rc=2; автосвипа нет (spy 0, нет потоков/таймеров/вызовов из Dialogue); `close_session` чистит только свою сессию после 0.7-рефлексии | `test_0_9_retention_sweep.py` 4 passed; ручной прогон MemoryStorage/sweep CLI; `git grep purge_expired_answer_traces`: только определение `tracing/service.py:264`, `scripts/sweep_retention.py:26,139`, тесты; 0.6 48/0.7 74 passed |
| ТС-10 Create-аудит | **PASS** | Новые create-события node/edge: `after` whitelist (`id/type/confidence/scope/origin/owner_id/metadata_keys/metadata_sha256/name_sha256` или `source_id/target_id/relation_type/weight/status`), без сырых metadata/имени; `source=redacted` для сырого текста; короткие коды `answer_trace/gestalt/dream_replay/reflection` сохранены; старое событие при новом create не переписано; `test_graph_postgres` ждёт `redacted` (допустимо по приватности 0.9); остаточное ограничение `metadata.source` фактов зафиксировано в 10/11/12 | `test_0_9_create_audit_privacy.py` 4 passed; ручная проверка полей события и неизменности старого события; `pytest -m pg` 7 passed; 0.6/0.7/0.8 48/74/59; pytest 1513; оговорка в §Ограничения |
| ТС-11 DEBT-101/014/111/107 | **PASS** | Reconcile dry-run/apply освобождает подвисшие слоты, не уводит в минус, чужие квоты/пул не ломает, идемпотентен; asserted-факт → durable, вопрос/эмоция — нет; `Morphology()` с `-W error::DeprecationWarning` без предупреждений, `tomli` работает и в requirements; DEBT-101/014/111/107 closed | `test_0_9_slots_reconcile.py` 4 passed; `test_0_9_memory_criterion.py` 3 passed; ручной `reconcile_slots --storage memory`: dry-run users=0 changes=0; `-W error::DeprecationWarning` rc=0 (`normal_form: кошка`, `tomli ok`); `test_0_9_ci_contract.py` 7 passed; `docs/DEBT.md` |
| ТС-12 DEBT.md/ADR | **PASS** | `docs/DEBT.md`: 130 уникальных ID, 130 строк, статусы `closed 83 / open 41 / partial 6`; триаж 93/11/7/6/5/3/3/2; 10 open→closed + 1 partial→closed (7 Phase 0.9 + 015/328/101/014); закрытые не переоткрыты; DEBT-001 open Phase 1, DEBT-013 open «позже»; ADR: 21 ADR-файл, новых 0.2–0.9 нет, ADR-007 пропуск, ADR-051 sha не изменён; 12-adr-input содержит индекс 0.2–0.8 «отсутствует/пользователь» и вход 0.9; живые доки не изменены; 13-debt-triage.*/15-dead-code.* не изменены | Разбор DEBT.md + CSV `13-debt-triage.csv`; SHA `13-debt-triage.csv=688285b2…`, `15-dead-code.json=61af5bc2…`, `0051-reflection-v0.md=fb79dce8…`; все `--check` 0.1: `collect_dead_code` CHECK OK (`items=90 candidates=27`), `triage_debt` CHECK OK (`rows=130 sha256=688285b2…`), `map_llm_traces` CHECK OK (`rows=1661 sha256=713d7956…`); `git diff --name-only HEAD -- README.md CHANGELOG.md docs/USAGE.md docs/Home.md docs/VISION.md docs/ROADMAP.md` пусто; `git status docs/adr` только `M README.md`. Замечание: закрытие DEBT-328 оспаривается по ТС-06; старая формулировка вопроса DEBT-328 про M49 — косметика |
| ТС-13 Полный pytest | **PASS** | **1513 passed, 0 failed, 0 skipped** (TZ=UTC; 1466 база + 47 новых); 9 файлов `test_0_9_*.py` — 47 passed (9/7/4/5/2/3/9/4/4); существующие тесты не удалены (`def test_` удалено 0), skip/xfail не добавлены; `[pg]` **7 passed, 0 skipped** (1506 deselected); без БД `[pg]` **7 skipped**, rc=0; 0.2 51, 0.4 65, 0.5 no_llm/russian/construction 6/5/7, 0.6 48, 0.7 74, 0.8 59; `test_0_3_no_direct` 6 passed | Вывод pytest: `1513 passed in 102.92s (0:01:42)`; `-m pg`: `7 passed, 1506 deselected in 1.18s`; без БД: `7 skipped, 1506 deselected in 16.61s`; `git diff HEAD -- tests` (удалённых `def test_` 0); per-file counts; §Числа |
| ТС-14 Регрессия 25 | **PASS** | 12 passed; baseline CHECK OK `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a9…`; SHA 3 baseline-файлов совпали; 25 turns все `allowed=True`, `failed=0`, `fallback` нет, `response_sha256` заполнены | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py`: `12 passed in 5.22s`; `capture_regression_baseline.py --check`: `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; SHA `2A0E43EA…`/`AAE9B2BC…`/`AB63E059…` |
| ТС-15 CI/check_all | **PASS** | `check_all.py` rc=0 (`ИТОГ: OK`): pytest 1513 passed, `-m pg` 7 passed/0 skipped, pyflakes griga scripts 0, pyflakes tests 38 (отчёт), baseline CHECK OK, migrate_0_2/0_8 `--check` CHECK OK, 3 SHA baseline OK; `--no-db` rc=0 и явно печатает пропуск `[pg]`; `ci.yml` 34 строки: push/pull_request, Ubuntu, postgres:16, `griga_v01_test`, `GRIGA_TEST_DATABASE_URL`, Python 3.10, requirements+requirements-dev, `python scripts/check_all.py`; нет запрещённых `GRIGA_DATABASE_URL`/секретов/LLM/`--apply`/`delete_user`/`sweep`; `requirements-dev.txt` pyflakes==4.0.3; критерий зелёного — сценарий (полный pytest+pg+регрессия 25 baseline+0.9, не только unit) | Вывод `check_all.py`: `ИТОГ: OK` rc=0 (и в `--no-db`: строка `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped…`, rc=0); структурная проверка ci.yml (без табов, все обязательные строки); `test_0_9_ci_contract.py` 7 passed; PyYAML в окружении отсутствует — библиотечная YAML-валидация не выполнялась, структура проверена чтением/контрактным тестом |
| ТС-16 Мультиязычность/границы | **PASS** | `test_0_5_no_llm.py` 6 passed (285 файлов, 3 whitelist/0 вне); `russian_only` 5 passed (175 конструкций/exception); `construction_nodes` 7 passed (175/36); en/zh-веток/заглушек 0; `parser_patterns.json` все 126 `ru`; `data/azbuka.json`/`constructions.json`/`schema.sql` не изменены; таблиц 8; pattern-узлов в БД 0 | Выводы pytest; grep en/zh 0; `git diff --name-only HEAD -- data/azbuka.json griga/speech/constructions.json griga/storage/schema.sql` пусто; SQL-снимок: tables=8, `pattern_nodes_total=0`, `construction_total=0` у профилей |
| ТС-17 Phase 0 closure/данные/гит | **FAIL** | DoD 0.9 не выполнен: ТС-06 FAIL (D-09-01) и ТС-07 FAIL (D-09-02/03/04); 18/18 PASS не достигнуто, Phase 0 не закрыта. Данные/гит-гигиена при этом в порядке: Даша 18/6, пользователь 203/258 с оговоркой, третий 5/4, сессия не тронута, temp 0/0, NULL 0/0, 8 таблиц, totals 1002/1094/2960, trust 8, answer_trace 3, sessions 1, quota 1, pool 1/16; снимок до/после совпал; ветка/HEAD/main/тег/staged/17 D/личный txt/`.env`/baseline/`00–13`/`20`/`99` в норме | SQL-снимок `core_sha256=f4c2e980…`; git: `foundation`, HEAD `81c4436`=`origin/foundation`, main `985463a`, тег `518569c`, staged пуст, 17 ` D` только `bug-reports/*.md`, личный txt untracked не в индексе, `.env` не в индексе (mtime 23.11.2026 23:39:45), `logs/`/`*.jsonl` в `.gitignore`; baseline не перезаписан; `99` отсутствует |
| ТС-18 Отчёты/цикл дефектов | **PASS** | `21`/`22` созданы; 18 сценариев/строк; FAIL не скрыт (3 FAIL); дефекты D-09-01…D-09-04 с шагами воспроизведения; Дашей не правились код/тесты/конфиг/docs; коммитов/стейджинга нет; `00–13`/`20` не перезаписаны; `99` отсутствует; `23`/`24` — следующий шаг цикла после исправлений | `21-dasha-scenarios.md`, `22-dasha-report.md` (единственные созданные файлы); git status: в `bug-reports/phase0-09/` только новые 21/22; mtime 00–13/20 не менялись |

**Итог:** **PASS 15/18, FAIL 3** (ТС-06, ТС-07, ТС-17). По критерию `13-dasha-requirements.md` (18/18 PASS, FAIL 0) блок 0.9 **не принят**; требуется цикл `23-anton-fix-report.md` → `24-dasha-recheck-report.md` и повторная приёмка.

---

## Дефекты (с шагами воспроизведения; Дашей не исправлялись)

### D-09-01 (блокирующий, ТС-06/ТС-12/ТС-17): парсер не полностью на декларативных паттернах; DEBT-328 закрыт преждевременно

**Ожидание:** в `griga/perception/parser.py` и `deep_parser.py` нет русских словарных литералов/таблиц и `re.compile`; все правила берутся из `PatternBank`; изменение pattern-узла меняет разбор; AST-тест ловит нарушения.

**Факт / шаги воспроизведения:**
1. Запустить `pytest -q -o addopts= tests/test_0_9_parser_patterns.py` → `9 passed` (тест зелёный, но имеет слепое пятно).
2. Выполнить AST-скан всех строковых констант вне docstring в `parser.py`/`deep_parser.py`:
   ```powershell
   .\.venv\Scripts\python.exe -c "import ast; from pathlib import Path; ..."
   ```
   (сканировать все `ast.Constant(str)` с кириллицей, исключая docstring'и) → `parser.py`: **152**, `deep_parser.py`: **26** не-docstring кириллических литералов.
3. Примеры (проверяются `grep -n`):
   - `griga/perception/parser.py:3393` — `if form in {"я", "меня", "мне", "мной"}:`
   - `griga/perception/parser.py:3395` — `if form in {"ты", "тебя", "тебе", "тобой"}:`
   - `griga/perception/parser.py:1550` — `return bool(negating & {"не", "ни"})`
   - `griga/perception/parser.py:2699` — `if normalize_word(word) in {"это", "является", "есть"}:`
   - `griga/perception/parser.py:4276` — `if normalized in {"в", "на"}:`
   - `griga/perception/parser.py:1834` — `if form not in {"потому", "поскольку", "так"}:`
   - `griga/perception/deep_parser.py:902` — `if "поэтому" in sentence.casefold():`
   - `griga/perception/deep_parser.py:1033` — `if normalize_word(token.form) != "если":`
   - `griga/perception/deep_parser.py:1080` — `if self._verb_lemma(verb) not in {"помогать", "помочь"}:`
   - `griga/perception/deep_parser.py:1323`/`:1331` — множества `{"я", "меня", "мне", "мной"}` / `{"ты", "тебя", "тебе", "тобой"}`
4. Тест `tests/test_0_9_parser_patterns.py::test_parser_sources_have_no_hardcoded_regex_or_russian_tables` проверяет только `tree.body` (назначения верхнего уровня) и строковые аргументы вызовов `re.search/match/split/findall/sub`; литералы внутри методов/условий не проверяются, поэтому тест ложно зелёный.
5. `docs/DEBT.md` помечает DEBT-328 `closed` с формулировкой про `NodeType.PATTERN/parser_patterns.json/pattern_nodes|bank|engine`; фактически часть правил остаётся в коде, значит закрытие не обосновано.

**Ожидаемое исправление:** перенести оставшиеся русские таблицы/решения в `parser_patterns.json` (lexicon/ontology/frame/syntax) и читать через `PatternBank`; усилить AST-тест на все тела функций (с явным белым списком технических констант, если нужны); после исправления перепроверить `test_0_5_russian_only`, `test_0_9_parser_patterns`, 0.2/0.4/0.5/0.6/0.7, регрессию 25 и baseline.

### D-09-02 (ТС-07, существенный): `delete_user` перерасходует общий `resource_pool` при закрытой сессии

**Шаги воспроизведения (MemoryStorage, временные `uuid4()`):**
1. Создать пользователя A, сохранить закрытую сессию `sa` с `SessionBudget(slots_used=1, disk_used_mb=10)` (штатный сценарий CLI: `griga/interfaces/cli.py:708–715` закрывает сессию и затем освобождает квоту/пул в `finally`, при этом `sessions.metadata.budget` остаётся с `slots_used=1`); квота A после выхода CLI: `slots_used=0, disk_used_mb=0`.
2. Создать пользователя B с открытой сессией `sb` и квотой `slots_used=1, disk_used_mb=10`; `sync_pool("global", 16, 4096)` и `reserve_pool("global", 1, 10.0)` (в пуле занят только слот B).
3. Вызвать `delete_user_data(storage, A, dry_run=False)`.
4. Наблюдаемый результат: `DeleteUserReport(pool_slots_released=1, …)`; `resource_pool['global']` становится `slots_used=0, disk_used_mb=0`, хотя у B остаются открытая сессия и квота `1/10`. Учёт ресурсов B в общем пуле уменьшен (чужие/общие данные затронуты).
5. Причина: `griga/memory/retention.py::delete_user_data` суммирует `session.budget.slots_used/disk_used_mb` по всем сессиям владельца (`_load_sessions` без фильтра `status='open'` и без ограничения фактически занятой квотой) и вызывает `storage.release_pool("global", slots_to_release, disk_to_release)`; `release_pool` вычитает из общего счётчика с `GREATEST(0, …)`.

**Ожидание:** освобождать только фактически занятые удалённым владельцем слоты/диск (например, по `user_quotas` / с учётом уже освобождённых квот и открытых сессий), не уменьшать пул других пользователей; добавить тест на закрытую сессию + другого пользователя.

### D-09-03 (ТС-07, существенный): `delete_user` не освобождает пул при «подвисшей» квоте без сессий

**Шаги воспроизведения (MemoryStorage):**
1. Пользователь A: `save_quota(A, slots_limit=4, slots_used=2, disk_limit_mb=100, disk_used_mb=20)`, сессий у A нет ( состояние подвисшей квоты DEBT-101).
2. Пользователь B: `save_quota(B, slots_limit=4, slots_used=1, disk_limit_mb=100, disk_used_mb=10)`.
3. `sync_pool("global", 16, 4096); reserve_pool("global", 3, 30.0)`.
4. Вызвать `delete_user_data(storage, A, dry_run=False)`.
5. Наблюдаемый результат: `quotas=1`, `pool_slots_released=0`, `remaining_orphans=0`, а `resource_pool` остаётся `slots_used=3, disk_used_mb=30` — 2 слота/20 MB удалённого A не освобождены. `remaining_orphans` не считает расхождение пула.
6. Причина: `slots_to_release/disk_to_release` считаются только по бюджетам сессий; строка `user_quotas` загружается для отчёта, но её `slots_used/disk_used_mb` не участвуют в освобождении пула.

**Ожидание:** при удалении освободить фактические слоты/диск пользователя и из квоты (с `max(0, …)`), не трогая B; проверять согласованность пула в отчёте/тесте.

### D-09-04 (ТС-07, средний/безопасность): `scripts/delete_user.py --apply --dry-run` выполняет удаление; аналогично `reconcile_slots.py`

**Шаги воспроизведения:**
1. Подготовить MemoryStorage с пользователем `d1` (узел/без узлов не важно), вызвать `scripts.delete_user.run(build_parser().parse_args(['--user','d1','--apply','--dry-run','--json']), storage=storage)`.
2. Наблюдаемый результат: JSON `{"dry_run": false, ...}`, пользователь удалён (при `--json`/обычном запуске). `--dry-run` без `--apply` работает корректно (`dry_run: true`, пользователь остаётся).
3. Причина: `scripts/delete_user.py:52` — `dry_run = not args.apply`; явный `--dry-run` не учитывается при наличии `--apply`. В `scripts/reconcile_slots.py:44` — `dry_run = not bool(args.apply)` (аналогично `--apply --dry-run` применяет изменения), тогда как `scripts/sweep_retention.py:120` использует `apply = bool(args.apply) and not bool(args.dry_run)` (dry-run приоритетен).
4. Help `scripts/delete_user.py --dry-run`: «только план (значение по умолчанию)» — поведение противоречит help.

**Ожидание:** явный `--dry-run` должен иметь приоритет над `--apply` (или возвращать ошибку несовместимых флагов); привести CLI-скрипты к единой безопасной семантике.

---

## Фактические числа проверок

| Проверка | Результат |
|---|---|
| Полный `pytest -q -o addopts=` (TZ=UTC) | **1513 passed, 0 failed, 0 skipped** (`102.92s`; 1466 базовых + 47 новых; 0.9 — 9 файлов/47 tests) |
| `pytest -q -o addopts= -m pg` (тестовая БД) | **7 passed, 0 skipped**, 1506 deselected (`1.18s`) |
| `[pg]` без доступной БД (несуществующий DSN) | **7 skipped**, 1506 deselected (`16.61s`), rc=0 (только skip `[pg]`, падений нет) |
| Новые `tests/test_0_9_*.py` | **47 passed**: acl_default 9, ci_contract 7, create_audit_privacy 4, dead_code 5, delete_user 2, memory_criterion 3, parser_patterns 9, retention_sweep 4, slots_reconcile 4 |
| Целевые блоки | 0.2 — **51 passed**; 0.4 — **65 passed**; 0.5 (`no_llm`/`russian_only`/`construction_nodes`) — **6/5/7 passed**; 0.6 — **48**; 0.7 — **74**; 0.8 — **59**; `test_0_3_no_direct` — **6 passed** |
| Регрессия 25 | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py`: **12 passed** (`5.22s`) |
| Baseline `capture_regression_baseline.py --check` | **CHECK OK: total=25 allowed=25 failed=0**, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; 25/25 `allowed=True`, `failed=0`, fallback 0; SHA файлов `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…` совпали; baseline не перезаписан |
| `pyflakes` | `pyflakes griga scripts`: **0** предупреждений; `pyflakes tests`: **38** информационных предупреждений |
| `scripts/check_all.py` | **ИТОГ: OK, rc=0**: pytest 1513 passed, `-m pg` 7 passed/0 skipped, pyflakes 0, baseline CHECK OK, `migrate_0_2.py --check` CHECK OK, `migrate_0_8.py --check` CHECK OK, 3 SHA baseline OK |
| `scripts/check_all.py --no-db` | **ИТОГ: OK, rc=0**: full pytest 1513 passed; явный вывод `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped…` |
| `migrate_0_2.py --check` / `migrate_0_8.py --check` | **CHECK OK** / **CHECK OK** (`ok=true`; только `--check`, без `--apply`) |
| 0.1 `--check` инструменты | `collect_dead_code.py --check` CHECK OK (`items=90 candidates=27`, sha `61af5bc2…`); `triage_debt.py --check` CHECK OK (`rows=130 sha256=688285b2…`); `map_llm_traces.py --check` CHECK OK (`rows=1661 sha256=713d7956…`); `capture_regression_baseline.py --check` CHECK OK |
| DEBT-111 | `python -W error::DeprecationWarning -c "from griga.perception.morphology import Morphology; m=Morphology(); print(m.normal_form('кошки')); import tomli"` → `normal_form: кошка`, `tomli ok`, rc=0 |
| Grep LLM | 285 файлов, **3** whitelist-строки / **0** вне whitelist (`test_0_5_no_llm.py` 6 passed) |
| Grep `enforce_acl=False` | `git grep -n "enforce_acl=False" -- griga tests` → **0** совпадений |
| `test_graph_postgres.py` ожидание `redacted` | Допустимо по `11-0-9-contract.md` §7.2–7.3 и приватности 0.9: тест не удалён/не skip, 7 `[pg]` passed |

### SQL read-only (рабочая БД; до = после)

- Таблицы (8): `edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`.
- Итоги: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`.
- Профили:
  - **Даша** (`d4b6fc2d-…`): **18/6**; узлы `user/legacy 18`; рёбра `session/user 1`, `user/legacy 4`, `user/user 1`; trust 0.5 ×6; `answer_trace=0`, 0.7/construction=0.
  - **«Пользователь»** (`a4a19732-…`): **203/258 с оговоркой**; узлы `global/system 1`, `user/legacy 199`, `user/inferred 3` (3 `answer_trace`); рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`; trust `0.5×248`, `1.0×10`; 3 `answer_trace` — pre-existing; 200/258/`answer_trace=0`/`sessions=0` только по отдельной команде лида, в 0.9 не достигался.
  - **Третий профиль** (`9ed291b6-…`): **5/4**.
- `NULL scope/origin`: узлы `0/0`, рёбра `0/0`; `temp_users=0`, `temp_user_keys=0`; `trust_sources=8` (5 `origin:*`: system 1.0, user 0.5, legacy 0.5, promoted 0.8, inferred 0.5; 3 `user:<uuid>` 0.5; счётчики 0/0; неизвестных ключей 0).
- Сессия `d9bc30c63080479cac86887c267fddfa`: `channel=cli`, `status=open`, `closed_at=NULL`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; квота `1/4`, disk `0/512`; пул `global` `1/16`, disk `0/4096`; `answer_trace=3`; события 2973–2982 — 10 шт. (8 с `session_id=d9bc…`, 2 `safety allow` без session_id), `session_events=8`; карантин: узлов 0, рёбер 1.
- `graph_events`: всего 2960, id 1…2982; действия: allow 134, anomaly 3, confirm 2, create 2107, negate 4, restore 1, set_status 4, update_weight 705; по owner: `9ed291b6…=8`, `a4a19732…=473`, `d4b6fc2d…=64`, NULL=2415; `trust_change/promote/unpromote=0`.
- **Снимок до/после:** `core_sha256` до = `f4c2e980eef484bc922f61ba33e697eb3c6b59fc9233a9f4f75459a26f0934fb`, после = тот же; JSON полностью идентичен (`identical=True`). Рабочая БД не изменялась; `--apply` на рабочей БД не запускались.

---

## Подтверждение изоляции и неизменности

- **Графы:** Даша 18/6, «пользователь» 203/258 с обязательной оговоркой, третий 5/4 — совпали со стартом и между снимками до/после; NULL 0/0; `temp_users=0`, `temp_user_keys=0`.
- **Сессия `d9bc30c6…`:** не удалена, не закрыта, не изменялась; времена/статус/квота/пул/события совпали; эталон 200/258 не применялся.
- **Рабочая БД:** только read-only SELECT и `migrate_0_2/0_8 --check`; `delete_user`/`sweep_retention --apply`/`reconcile_slots --apply`/`migrate_0_8 --apply` на рабочей БД не запускались; все новые тесты и ручные сценарии — `MemoryStorage`/временные `uuid4()`, `[pg]` — тестовая БД `griga_v01_test`.
- **Консоль/логи:** команды в живую консоль Даши/пользователя не вводились; содержимое `logs/session_*` не читалось и не цитировалось; сырые личные тексты из БД в отчёты не попали.
- **Файлы:** Дашей созданы только `bug-reports/phase0-09/21-dasha-scenarios.md` и `bug-reports/phase0-09/22-dasha-report.md` (временные скрипты проверки — вне репозитория, в `%TEMP%\gigatool`); код/тесты/конфиг/`docs/` не правились; коммиты/стейджинг не выполнялись.
- **Git:** ветка `foundation`; HEAD `81c4436`=`origin/foundation`; `main`/`origin/main`=`985463a`; тег `v0.10.1`→`518569c`; staged пуст; 17 удалённых `bug-reports/*.md` — только ` D` вне индекса; личный txt `docs/…txt` — untracked, не в индексе; `.env` не в индексе (mtime `23.11.2026 23:39:45`, не изменён); `logs/` и `*.jsonl` в `.gitignore`; baseline-файлы/SHA не изменены; `13-debt-triage.*`/`15-dead-code.*` не изменены; `00–13`/`20` не перезаписаны (mtime прежние), `99-final-report.md` отсутствует.
- **Статус отчётов 21/22:** оба созданы и заполнены; `21` — сценарии ТС-01…ТС-18; `22` — этот отчёт; `23-anton-fix-report.md`/`24-dasha-recheck-report.md` не создавались (следующий шаг цикла после исправлений Антона; по ограничению Даша пишет только 21/22).

---

## Замечания по docs/ADR

- Правки `docs/ARCHITECTURE.md` (§2.4 «Схема метаданных узлов и рёбер», §10 «Открытые вопросы», §11 таблица ADR: добавлены ADR-051 и строки отсутствующих 0.2–0.8/0.9), `docs/README.md` (статусы существующих ADR и пометка отсутствующих Phase 0) и `docs/adr/README.md` (блок Phase 0: 0.2–0.8 отсутствуют — текст пользователя; вход 0.9 — `bug-reports/phase0-09/12-adr-input.md`; ADR-007 пропуск сохранён; 0052+ не занимать) соответствуют контракту `11-0-9-contract.md` §9 и `12-adr-input.md`: тексты ADR 0.2–0.8/0.9 не создавались, существующие ADR не изменялись, выдуманных номеров/названий нет.
- `docs/adr/`: 22 `.md` = 21 ADR (`0001–0006, 0008–0010, 0014, 0015, 0041–0048, 0050, 0051`) + `README.md`; новых файлов ADR 0.2–0.9 нет; ADR-007 отсутствует (пропуск сохранён); `0051-reflection-v0.md` SHA `fb79dce8…` не изменён; `git status docs/adr` — только `M README.md`.
- `bug-reports/phase0-09/12-adr-input.md` содержит индекс 0.2–0.8 «отсутствует/текст — пользователь», перечень существующих ADR, пропуск ADR-007, рекомендуемый диапазон 0052–0059, вход/проект 0.9 (не текст ADR).
- Живые доки (`README.md` корня, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`) не изменены (`git diff --name-only HEAD` пусто); `docs/DEBT.md` обновлён по триажу 0.1 (разрешено контрактом); `13-debt-triage.*` и `15-dead-code.*` не изменены.
- **Замечание 1:** DEBT-328 в `docs/DEBT.md` помечен `closed`, но это закрытие фактически не обосновано из-за D-09-01 (парсер содержит захардкоженные русские таблицы); после исправления D-09-01 запись можно сохранить, иначе требуется коррекция.
- **Замечание 2:** в основной строке DEBT-328 сохранена старая формулировка вопроса про M49/`UserDirectory.set_language` (из 0.8), примечание 0.9 относится к парсеру — косметическое несоответствие описания, на счёт ID/статусов не влияет.
- **Замечание 3:** в `docs/README.md` статусы ADR перечислены диапазонами (001–006, 008–010, 014, 015; 041–048, 050, 051) — все существующие ADR покрыты, но пофайлового перечня нет (не нарушение контракта).

## Замечания по TZ=UTC

- Полный pytest и целевые прогоны выполнены с `TZ=UTC`: **1513 passed, 0 failed, 0 skipped**. `scripts/check_all.py` выставляет `TZ=UTC` подпроцессам через `env.setdefault("TZ", "UTC")`; в окружении без предустановленного `TZ` это сработало (check_all rc=0).
- Без `TZ=UTC` в 00:55 MSK (UTC — предыдущие сутки, 2027-01-01 vs локально 2027-01-02) воспроизводятся 3 падения: `tests/test_m13_events.py::test_event_turn_is_acknowledged_as_story`, `tests/test_m16_context.py::test_event_time_is_metadata_not_graph_node`, `tests/test_m16_context.py::test_snapshot_exposes_event_time_for_tooltip` (сравнение локального `date.today()` с UTC-датой `SystemTimeProvider`). Это **pre-existing** граничный дефект дат, не регрессия 0.9 (зафиксирован в `20-anton-report.md`); в 0.9 не исправлялся.
- **Замечание:** `env.setdefault("TZ", "UTC")` в `scripts/check_all.py`/`_run` не переопределяет `TZ`, если он уже задан в родительском окружении не-UTC; для детерминированности в CI/локально лучше явно задавать `TZ=UTC` (или документировать требование). В CI (`ubuntu-latest`) `TZ` не задан — UTC по умолчанию.
- `scripts/check_all.py --no-db` корректно и явно печатает пропуск `[pg]`; полный прогон с тестовой БД — 0 skipped.

## Остаточные ограничения (приняты/зафиксированы)

1. Pre-existing сессия `d9bc30c6…` и 3 `answer_trace`-узла «пользователя»: не удаляются/не закрываются/не меняются; «пользователь» 203/258 только с оговоркой; 200/258 — по отдельной команде лида.
2. ADR 0.2–0.8 отсутствуют — зона пользователя; 0.9 не подменяет их; вход/индекс в `12-adr-input.md`; живые доки — за пользователем.
3. Сырой `metadata.source`/`phrase` в самих узлах/рёбрах фактов не мигрируется (в новых create-событиях устранён); старые create-события в рабочей БД не переписываются, удаляются только `delete_user`; зафиксировано в 10/11/12.
4. `retention_days=7` сохранён; свип только явный (`scripts/sweep_retention.py`), автосвип не включён; на рабочей БД `--apply` не запускался.
5. `test_graph_postgres.py::test_audit_log_keeps_source_text` изменён под `redacted` — принято как соответствующее контракту приватности 0.9; тест не удалён/не skip; 7 `[pg]` passed.
6. `PyYAML` отсутствует в окружении; `ci.yml` проверен структурно и контрактным тестом, без библиотечного YAML-парсера.

## Phase 0 closure

Со стороны данных, git-гигиены, тестов 0.2–0.8, CI/check_all, docs/ADR и SQL-изоляции состояние зелёное, **но Phase 0 не может быть закрыта**: DoD 0.9 требует 18/18 PASS, а ТС-06 (D-09-01) и ТС-07 (D-09-02…D-09-04) — FAIL; ТС-17 (сводный closure) — FAIL. Требуется исправление Антоном (с `23-anton-fix-report.md`), повторная проверка Дашей (`24-dasha-recheck-report.md`) с повторным полным прогоном (pytest 1513+, `-m pg`, 0.2/0.6/0.7/0.8, регрессия 25 baseline, SQL-снимок до/после), после чего — `99-final-report.md` архитектора.
