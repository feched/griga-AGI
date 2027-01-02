# 21-dasha-scenarios.md — формальные сценарии приёмки блока 0.9 «Хвосты»

- **Дата:** 02.01.2027. **Исполнитель:** Даша, тестировщик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`.
- **HEAD:** `81c4436` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `bug-reports/phase0-09/00-source-plan-0.9.md`, `03-brief-dasha.md`, `10-stepa-plan.md`, `11-0-9-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`; код/тесты/скрипты/docs на HEAD `81c4436` + рабочие изменения 0.9.
- **Фактическое число ТС:** в `13-dasha-requirements.md` перечислены **ТС-01…ТС-18** (в `03-brief-dasha.md` и постановке указано «ТС-01…ТС-15» — это расхождение нумерации; сценарии и отчёт составлены по фактическому чек-листу `13`, 18 пунктов).
- **Правила прогона:** PowerShell 5.1 `-Encoding utf8`, `.\.venv\Scripts\python.exe` из корня `H:\GRISHA\griga-v01`; полный pytest и целевые прогоны — с `TZ=UTC` (как в `scripts/check_all.py`); тестовая PostgreSQL — `griga_v01_test` через `GRIGA_TEST_DATABASE_URL`, рабочая БД — только read-only SELECT/`--check`; новые проверки — только `MemoryStorage`/временные `uuid4()`. Рабочая БД, графы Даши/пользователя/третьего профиля и pre-existing сессия `d9bc30c6…` не изменяются. Сырые личные тексты из БД/логов не цитируются; в отчётах только счётчики, идентификаторы, хэши, имена kind и строки кода.
- **Пометка о результате:** `PASS` ставится только при полном воспроизводимом выполнении ожиданий ТС; частичное выполнение и `skip` — `FAIL`.

---

## ТС-01. Изоляция графа, консоли и данных Даши/пользователя

**Цель:** подтвердить, что сценарии 0.9 не изменяют рабочие графы/сессии/квоты/события, все новые проверки изолированы в `MemoryStorage`/тестовой БД, живая консоль не затрагивается.

**Шаги:**
1. До начала и после завершения всех сценариев выполнить read-only SQL-снимок рабочей БД (psycopg2 с `readonly=True`, только SELECT): список таблиц `pg_tables`, `count(*)` по 8 таблицам, слои `nodes/edges` по `owner_id/scope/origin`, `NULL scope/origin`, `answer_trace`/0.7-kinds/`construction`, `trust_sources`, `sessions`, `user_quotas`, `resource_pool`, `graph_events` (включая диапазон id 2973–2982), `temp_users`/`temp_user_keys`, вычислить `core_sha256`.
2. Проверить `git grep` по новым `tests/test_0_9_*.py` на `PostgresStorage`, `GRIGA_DATABASE_URL`, `GRIGA_TEST_DATABASE_URL`, `--apply`.
3. Проверить `20-anton-report.md`: на рабочей БД не было `--apply`/`delete_user`/`sweep_retention`/`reconcile_slots --apply`, только read-only/`--check`/dry-run.
4. Убедиться, что `tests/test_0_9_*.py` используют `MemoryStorage` и временные `uuid4()`; `[pg]`-тесты — только тестовая БД.
5. Сверить снимки до/после (полное равенство JSON и `core_sha256`).

**Ожидаемый результат:** снимки до/после совпадают; `temp_users=0`, `temp_user_keys=0`, `NULL scope/origin=0/0`; в новых тестах нет подключения к рабочей БД; рабочая БД не изменена; вывод: PASS.

**Факт:**
- Снимок до: `core_sha256=f4c2e980eef484bc922f61ba33e697eb3c6b59fc9233a9f4f75459a26f0934fb`; снимок после: тот же `f4c2e980…`; JSON идентичен (`identical=True`).
- Итоги: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`; таблиц 8; `temp_users=0`, `temp_user_keys=0`, `NULL scope/origin` узлов/рёбер `0/0`.
- В `tests/test_0_9_*.py` нет `PostgresStorage`/`GRIGA_DATABASE_URL` (только чтение имени `GRIGA_TEST_DATABASE_URL` в контрактном тесте CI и `--storage memory`/`--apply` в тестах на MemoryStorage).
- В `20-anton-report.md` зафиксированы только read-only SELECT/`--check`/dry-run на рабочей БД.
- В живую консоль Даши/пользователя команды не вводились; содержимое `logs/session_*` не читалось и не цитировалось.

**Вывод:** **PASS**. Ограничение: снимок снят через штатный `load_dotenv()` (содержимое `.env` не выводилось и не изменялось; DSN в отчёт не попал).

---

## ТС-02. Эталон Даши 18/6

**Цель:** подтвердить неизменность графа профиля «Даша» (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`).

**Шаги:** read-only SQL-снимок по профилю: `count(*)` узлов/рёбер, группировка по `scope/origin`, распределение `metadata->>'trust'`, `answer_trace`/`gestalt`/`dream_replay`/`reflection_aggregate`/`general_reflection`/`construction`; сверить с эталоном.

**Ожидаемый результат:** 18 узлов / 6 рёбер; узлы `user/legacy` 18; рёбра `session/user` 1, `user/legacy` 4, `user/user` 1; trust 0.5 ×6; `answer_trace=0`, 0.7-схем и construction 0; PASS.

**Факт:**
- `nodes=18`, `edges=6`.
- Узлы: `user/legacy=18`.
- Рёбра: `session/user=1` (origin user), `user/legacy=4`, `user/user=1`.
- Trust рёбер: `0.5 ×6`; `answer_trace=0`, `gestalt=0`, `dream_replay=0`, `reflection_aggregate=0`, `general_reflection=0`, `construction=0`.

**Вывод:** **PASS**.

---

## ТС-03. «Пользователь» 203/258 с обязательной оговоркой

**Цель:** зафиксировать эталон 203/258 только с оговоркой о pre-existing сессии `d9bc30c6…`; не подменять его эталоном 200/258.

**Шаги:** read-only SQL по профилю «пользователь» (`a4a19732-…`): узлы/рёбра по слоям, trust, `answer_trace`; сверить с эталоном и зафиксировать оговорку в `22-dasha-report.md`.

**Ожидаемый результат:** 203 узла / 258 рёбер; узлы `global/system` 1, `user/legacy` 199, `user/inferred` 3; рёбра `global/legacy` 15, `global/system` 10, `self/legacy` 7, `session/legacy` 1, `user/legacy` 225; trust `legacy=0.5 ×248`, `system=1.0 ×10`; `answer_trace=3`; 3 `answer_trace`-узла и сессия — pre-existing, не результат 0.9; 200/258/`answer_trace=0`/`sessions=0` в 0.9 не достигался и достигается только отдельной командой лида; PASS только с этой оговоркой.

**Факт:**
- `nodes=203`, `edges=258`.
- Узлы: `global/system=1`, `user/legacy=199`, `user/inferred=3`; `answer_trace=3`, 0.7-схем/construction 0.
- Рёбра: `global/legacy=15`, `global/system=10`, `self/legacy=7`, `session/legacy=1`, `user/legacy=225`.
- Trust рёбер: `0.5 ×248`, `1.0 ×10`.
- Оговорка внесена в `22-dasha-report.md`: 3 `answer_trace`-узла и параметры сессии `d9bc30c6…` — pre-existing; эталон 200/258 не достигался; сессия не удалялась/не закрывалась/не менялась.

**Вывод:** **PASS** (с обязательной оговоркой).

---

## ТС-04. Pre-existing сессия `d9bc30c6…` не тронута

**Цель:** подтвердить, что pre-existing сессия и связанные записи не удалялись/не закрывались/не менялись.

**Шаги:** read-only SELECT по `sessions`, `user_quotas`, `resource_pool`, `trust_sources`, `answer_trace`, `graph_events`; сравнить до/после сценариев; проверить `closed_at IS NULL`, `status='open'`, времена, `answer_trace=3`, события 2973–2982.

**Ожидаемый результат:** `session_id=d9bc30c63080479cac86887c267fddfa`; `channel=cli`; `status=open`; `closed_at=NULL`; `started_at=2026-12-31T21:54:32.429196+03:00`; `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `answer_trace=3`; `sessions=1`; `user_quotas=1` (slots 1/4, disk 0/512); пул 1/16 (disk 0/4096); 10 событий id 2973–2982 (8 с `session_id=d9bc…`, 2 `safety allow` без `session_id`); карантин: узлов 0, рёбер 1; PASS.

**Факт:**
- Сессия: `d9bc30c63080479cac86887c267fddfa`, owner `a4a19732-…`, `channel=cli`, `status=open`, `closed_at=NULL`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`.
- `sessions=1`, `user_quotas=1` (owner `a4a19732-…`, slots 1/4, disk 0/512), `resource_pool` `global` slots 1/16, disk 0/4096.
- `answer_trace_total=3`; события: всего 2960, min id 1, max id 2982, `session_events=8`, диапазон 2973–2982 — 10 строк (2974/2978 — `safety allow` с `owner_id NULL`, `session_id NULL`; остальные 8 — с `session_id=d9bc…`); `edges scope=quarantine=1`, `nodes scope=quarantine=0`.
- Снимки до/после идентичны (`core_sha256=f4c2e980…`).

**Вывод:** **PASS**. Напоминание: эталон 200/258 и очистка сессии — только по отдельной команде лида; Даша её не выполняла.

---

## ТС-05. Мёртвый код: 27/2/61 (канон 0.1) и решения needs_manual

**Цель:** проверить удаление кандидатов по HEAD, решения `needs_manual`, сохранность 61 `excluded_dynamic`, отсутствие повторного удаления LLM-атрибутов, `ruff/pyflakes griga scripts` = 0.

**Шаги:**
1. Сверить `bug-reports/phase0-01/15-dead-code.json`: `status` counts; SHA-256 файла.
2. По 27 `candidate` проверить точное отсутствие символов/импортов в рабочих файлах (AST/`git grep -n -w`), учесть 2 устаревшие записи.
3. По 61 `excluded_dynamic` сравнить наличие символов в рабочем дереве и в `HEAD` (`git show HEAD:<file>`), убедиться, что ни один не удалён в 0.9; проверить `last_llm_*` (отсутствуют ещё с 0.5, не удалялись повторно).
4. Проверить `working_ttl_turns` в `griga/config.py` и `config.toml`; запустить `Config`/`load_config`; проверить `SyntaxToken.xpos`/`parse_conllu` и тест `test_syntax_token_keeps_xpos`.
5. `pyflakes griga scripts`; `pyflakes tests` (информационно); `pytest tests/test_0_9_dead_code.py`; `pytest tests/test_0_5_no_llm.py`; вычислить whitelist/outside по критерию grep LLM.
6. Полный pytest и регрессия 25.

**Ожидаемый результат:** 27 кандидатов: 25 удалено + 2 устарели (файл `tests/test_m47_5_arbiter.py` отсутствует, импорт `json` в `tests/test_m48_dialog_regression.py` уже отсутствует); 61 excluded не тронуты; `working_ttl_turns` удалён везде, `xpos` сохранён и покрыт тестом; LLM не удалён дважды; `pyflakes griga scripts` = 0; тесты/регрессия зелёные; PASS.

**Факт:**
- `15-dead-code.json`: `candidate=27, excluded_dynamic=61, needs_manual=2`; SHA-256 `61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03` (совпадает с каноном 0.1, файл не изменён).
- Кандидаты: 25 удалены (12 prod + 1 script + 12 test imports; всего проверено точным AST/граничным поиском: `_data`, `azbuka_case_sensitive_words`, `for_owner`, `neighbors`, `Edge` (forgetting), `SELF_NAME_LABEL`, `EVENT_TIME_LABEL`, `_best_event_object`, `adjectives_of`, `lru_cache`, `GraphPattern`, `_numeric_claims`, `RelationType` (demo_validation), тестовые импорты); 2 устарели: `tests/test_m47_5_arbiter.py` отсутствует, `import json` в `tests/test_m48_dialog_regression.py` отсутствует.
- 61 `excluded_dynamic`: 54 присутствуют и в рабочем дереве, и в HEAD; 7 записей `last_llm_text`/`last_llm_verification` в `griga/dialogue.py` отсутствуют уже в HEAD (удалены в 0.5) и не менялись; ни один excluded-символ, присутствовавший в HEAD, не исчез в рабочем дереве.
- `working_ttl_turns`: вхождений в `griga/config.py` и `config.toml` нет (grep 0); `hasattr(MemoryConfig(), ...)` False; `Config`/`load_config` работают.
- `xpos`: `griga/perception/syntax.py:33` поле `SyntaxToken.xpos`, `:195` заполнение `xpos=fields[4]`; `test_syntax_token_keeps_xpos` passed.
- `pyflakes griga scripts` — `0` предупреждений (rc=0); `pyflakes tests` — 38 информационных предупреждений (в отчёте, не удалялись).
- `test_0_9_dead_code.py`: 5 passed; `test_0_5_no_llm.py`: 6 passed; критерий LLM: просканировано 285 файлов, 3 строки whitelist / 0 вне whitelist.
- Полный pytest: 1513 passed, 0 failed, 0 skipped (TZ=UTC); регрессия 25: 12 passed; baseline не изменён.

**Вывод:** **PASS**. Замечание к отчёту Антона: заявленные там пофайловые числа тестов (`dead_code` 6, `acl_default` 8, `parser_patterns` 8, `ci_contract` 8) не совпадают с фактическим сбором (5, 9, 9, 7 соответственно); общий итог 47 новых тестов верен.

---

## ТС-06. Парсер полностью на декларативных pattern-узлах (DEBT-328)

**Цель:** проверить `NodeType.PATTERN`, `parser_patterns.json`, in-memory pattern-граф, загрузку/кэш, отсутствие `re.compile` и русских таблиц в `parser.py`/`deep_parser.py`, закрытие DEBT-328, ru-only, сохранность 0.2/0.4/0.5/0.6/0.7.

**Шаги:**
1. Проверить `NodeType.PATTERN == "pattern"`; `load_pattern_graph()` — `MemoryStorage`, `system_context=True`, `owner_id=None`, все узлы `NodeType.PATTERN`, `scope=global`, `origin=system`, `service=True`; `load_patterns_from_graph`/`pattern_from_node`/`pattern_to_metadata`; `sync_pattern_nodes` идемпотентен; `parser_patterns.json` — schema/version/count/kinds/language; `load_pattern_bank` и инвалидация кэша (тест с `tmp_path`).
2. В рабочей БД проверить отсутствие узлов `type='pattern'` (read-only SQL-снимок).
3. Выполнить AST-скан `griga/perception/parser.py` и `deep_parser.py`: поиск `re.compile`; поиск строковых литералов с кириллицей вне docstring (включая вложенные в функции множества/словари/условия). Сверить с требованием «русских словарных литералов нет; технические константы допустимы».
4. Проверить поведенческие тесты: изменение pattern-узла меняет разбор без правки кода; `enabled=false` отключает правило; язык банка только `ru`, en/zh данных нет.
5. Запустить `tests/test_0_9_parser_patterns.py`, полный pytest, 0.2 (51), 0.4 (65), 0.5 (`no_llm` 6 / `russian_only` 5 / `construction_nodes` 7), 0.6 (48), 0.7 (74), регрессию 25.
6. Проверить `docs/DEBT.md` по DEBT-328.

**Ожидаемый результат:** pattern-слой работает (тип/граф/данные/кэш/идемпотентность/валидация/поведенческие тесты), `re.compile` в parser/deep_parser отсутствует, русских словарных литералов в них нет (технические константы допустимы), pattern-узлов в PostgreSQL 0, DEBT-328 closed, ru-only, целевые блоки и регрессия зелёные; PASS.

**Факт:**
- `NodeType.PATTERN = "pattern"` есть (`griga/graph/node.py:24`).
- `parser_patterns.json`: schema `griga.parser_patterns.v1`, 126 паттернов: `lexicon=63`, `regex=43`, `ontology=15`, `frame=5`, все `language="ru"`; `load_pattern_graph()` — 126 узлов в `MemoryStorage(system_context=True)`, все `owner_id=None/scope=global/origin=system/service=True`; `load_patterns_from_graph` — 126; `sync_pattern_nodes` — `created=0, updated=0, unchanged=126`; `load_pattern_bank` — 126; тест инвалидации кэша по `(path, mtime, size)` passed.
- В рабочей БД `type='pattern'`: **0** (узлов 1002, pattern=0).
- В `parser.py`/`deep_parser.py`: `re.compile` — **0**; вызовов `re` — 0; но **обнаружены русские словарные литералы в коде функций**: `parser.py` — **152** не-docstring кириллических строковых литерала, `deep_parser.py` — **26**. Примеры:
  - `griga/perception/parser.py:3393` — `if form in {"я", "меня", "мне", "мной"}:`
  - `griga/perception/parser.py:3395` — `if form in {"ты", "тебя", "тебе", "тобой"}:`
  - `griga/perception/parser.py:1550` — `return bool(negating & {"не", "ни"})`
  - `griga/perception/parser.py:2699` — `if normalize_word(word) in {"это", "является", "есть"}:`
  - `griga/perception/parser.py:4276` — `if normalized in {"в", "на"}:`
  - `griga/perception/parser.py:1834` — `if form not in {"потому", "поскольку", "так"}:`
  - `griga/perception/deep_parser.py:902` — `if "поэтому" in sentence.casefold():`
  - `griga/perception/deep_parser.py:1033` — `if normalize_word(token.form) != "если":`
  - `griga/perception/deep_parser.py:1080` — `if self._verb_lemma(verb) not in {"помогать", "помочь"}:`
  - `griga/perception/deep_parser.py:1323`/`:1331` — местоименные множества `{"я", "меня", "мне", "мной"}` / `{"ты", "тебя", "тебе", "тобой"}`.
- Тест `tests/test_0_9_parser_patterns.py::test_parser_sources_have_no_hardcoded_regex_or_russian_tables` проходит, потому что проверяет только `tree.body` (назначения верхнего уровня) и строковые аргументы `re.*`-вызовов; литералы внутри тел методов/условий он не видит. Это слепое пятно теста и преждевременное закрытие DEBT-328.
- Поведенческие тесты pattern-слоя (изменение/отключение pattern-узла, кэш, валидация) — `test_0_9_parser_patterns.py`: 9 passed; полный pytest 1513 passed/0 skipped; 0.2 51, 0.4 65, 0.5 6/5/7, 0.6 48, 0.7 74; регрессия 25 — 12 passed, baseline не изменён. `docs/DEBT.md` DEBT-328 помечен closed (но фактически закрытие не обосновано).

**Вывод:** **FAIL** (частичное выполнение: pattern-слой и тесты есть, но требование «parser.py/deep_parser.py без русских таблиц/словарных литералов, все правила из PatternBank» не выполнено; DEBT-328 закрыт преждевременно). Дефект D-09-01.

---

## ТС-07. DEBT-015 / `delete_user` — полный каскад и отсутствие сирот

**Цель:** проверить полное удаление персональных данных владельца, отсутствие сирот, сохранность чужих/общих/анонимных данных, идемпотентность, CLI dry-run по умолчанию.

**Шаги:**
1. Запустить `tests/test_0_9_delete_user.py` (MemoryStorage, временные `uuid4()`).
2. Выполнить ручной сценарий на `MemoryStorage`: владелец A с USER-узлом, личными фактами, `answer_trace`, `gestalt`, `dream_replay`, `reflection`, `session_episode`, сессией + квотой + пулом, `trust_sources user:<A>` и `origin:*`, событиями `create`/`update_weight`/`trust_change`/`promote` (включая pre-existing create с сырым metadata), владелец B с данными, глобальные агрегаты `reflection_aggregate_global`/`general_reflection_global`; `delete_user_data(A, dry_run=True)` → проверить отсутствие изменений; `dry_run=False` → проверить отчёт, отсутствие сирот, сохранность B/`origin:*`/агрегатов, повтор, `UserDirectory.delete_user`.
3. Проверить `scripts/delete_user.py`: `--help`, dry-run по умолчанию, `--apply`, конфликт `--apply --dry-run`; на рабочей БД не запускать.
4. Проверить пограничные состояния ресурсов: (а) закрытая сессия с бюджетом 1/10 и уже освобождённой квотой (штатный выход CLI: закрытие сессии и затем `release` в `finally`), при наличии открытой сессии/квоты другого пользователя B; (б) «подвисшая» квота A `slots_used=2, disk=20` без сессий при занятом пуле, включающем B.
5. Проверить `docs/DEBT.md` (DEBT-015 closed), 0.8/0.7/0.6/0.2 (59/74/48/51), полный pytest.

**Ожидаемый результат:** `dry_run=True` не меняет хранилище и возвращает ненулевой план; `dry_run=False` удаляет все узлы/рёбра/события A по `owner_id`/`entity_id`/`session_id` (включая pre-existing create), `trust_sources user:<A>`, `sessions`/`user_quotas` A, освобождает занятые A слоты/диск пула; `remaining_orphans=0`; B/`origin:*`/глобальные агрегаты целы; повтор идемпотентен; `UserDirectory.delete_user` работает; CLI dry-run по умолчанию; PASS.

**Факт:**
- `test_0_9_delete_user.py`: 2 passed; `test_0_9_create_audit_privacy.py` (pre-existing create) 4 passed; `test_0_9_slots_reconcile.py` 4 passed.
- Ручной полный сценарий: dry-run отчёт `nodes=7, edges=1, graph_events=13, sessions=1, quotas=1, trust_sources=1, pool_slots_released=1, orphans=0`; хранилище после dry-run не изменилось (`True`); apply — те же ненулевые счётчики, `remaining_orphans=0`; узлы/рёбра/события A, `user:<A>`, сессия/квота A удалены; `origin:*` (5 ключей) и оба глобальных агрегата на месте; данные B (узел/сессия/квота/событие) на месте; pre-existing create с сырым metadata удалён; повторный вызов — все счётчики 0, `orphans=0`; `UserDirectory.delete_user` dry-run/apply работает (`find=None` после apply).
- CLI: `--user … --json` без `--apply` → `dry_run=true`, пользователь остаётся; `--help` показывает dry-run по умолчанию. **НО:** `--apply --dry-run` → `dry_run=false`, пользователь удалён (явный `--dry-run` проигнорирован). Аналогично `scripts/reconcile_slots.py` использует `dry_run = not bool(args.apply)`, т.е. при `--apply --dry-run` применит изменения; `sweep_retention.py` наоборот отдаёт приоритет `--dry-run` (`apply = args.apply and not args.dry_run`).
- **Пограничный сценарий (а) — перерасход чужого пула:** A с закрытой сессией `slots_used=1/disk=10`, квота A после выхода CLI уже 0/0; B с открытой сессией и квотой 1/10; пул `global` `slots_used=1/disk=10` (занятие B). `delete_user_data(A)` возвращает `pool_slots_released=1`, пул становится `0/0`, хотя B всё ещё имеет открытую сессию и квоту `1/10` → учёт пула B уменьшен (чужие ресурсы затронуты).
- **Пограничный сценарий (б) — утечка слотов:** A с квотой `slots_used=2, disk_used_mb=20` без сессий, B `1/10`, пул `3/30`. `delete_user_data(A)` → `quotas=1`, `pool_slots_released=0`, `remaining_orphans=0`, пул остаётся `3/30` (2 слота/20 MB удалённого пользователя не освобождены).
- 0.8/0.7/0.6/0.2: 59/74/48/51 passed; полный pytest 1513 passed/0 skipped. `docs/DEBT.md` DEBT-015 closed.

**Вывод:** **FAIL**. Основной каскад и тесты проходят, но выявлены дефекты D-09-02 (перерасход `resource_pool` при закрытой сессии), D-09-03 (не освобождается пул при квоте без сессий — `remaining_orphans` ложно 0) и D-09-04 (CLI `--apply --dry-run` выполняет удаление; аналогично reconcile). Требование «слоты/диск в resource_pool освобождены; чужие/общие данные не тронуты» выполнено не полностью.

---

## ТС-08. D-05 — ACL по умолчанию и запрет записи в general без owner_id

**Цель:** проверить ACL при `enforce_acl=True`, запрет `scope="global"` без owner вне `origin in {system, promoted}`/`system_context=True`, запрет `system_context=True` с owner, миграцию легаси-фикстур, сохранность 0.2 и регрессии 25.

**Шаги:**
1. `tests/test_0_9_acl_default.py`; ручные проверки `KnowledgeGraph(MemoryStorage())`: `add_node`/`add_edge` с `scope=global, origin=user`, default-node, metadata `scope/origin`; `system_context=True`; `origin="system"`; `owner_id + system_context=True`; owner-граф `global`/`quarantine`/`user`; `apply_parse` без owner и с `system_context=True`; `Dialogue` без owner.
2. `git grep -n "enforce_acl=False" -- griga tests`; число изменённых тестовых файлов; проверить `for_session` проброс `system_context`.
3. Проверить ACL 0.2: `tests/test_0_2_*.py` и `test_0_4_scope_origin.py`; регрессия 25.

**Ожидаемый результат:** все запреты/разрешения работают; `enforce_acl=False` в `griga/`/`tests/` отсутствует; легаси-фикстуры переведены; тест запрета general без owner есть; 0.2/регрессия зелёные; PASS.

**Факт:**
- `test_0_9_acl_default.py`: 9 passed (фактически собрано 9; в отчёте Антона указано 8 — см. замечание).
- Ручные проверки: `plain global user node`, `plain default node`, `plain global user edge`, `metadata global/legacy`, `owner blocked global` → `ScopeViolationError`; `system_context allowed`, `origin system allowed` → OK; `owner+system_context` → `ValueError("system_context requires owner_id=None")`; owner graph `user`/`quarantine` разрешены; `apply_parse` без owner → `ScopeViolationError`, с `system_context=True` → 1 ребро; `Dialogue` без owner на факте → `ScopeViolationError`.
- `git grep "enforce_acl=False" -- griga tests` → 0 совпадений (rc=1); `enforce_acl` остался параметром `KnowledgeGraph(enforce_acl=True)` и пробрасывается в `for_session`.
- Изменено 111 существующих тестовых файлов (в основном явный `system_context=True`); `test_0_2_*.py` — 51 passed; `test_0_4_*.py` — 65 passed (включая `[pg]` на тестовой БД); регрессия 25 — 12 passed, baseline `09b0c2a9…` не изменён; полный pytest 1513 passed/0 skipped.

**Вывод:** **PASS**.

---

## ТС-09. Свип retention — явный вызов/команда; автосвип не включён

**Цель:** проверить `purge_expired_answer_traces` только явный вызов, `retention_days=7`, отсутствие автосвипа, сохранность 0.6/0.7.

**Шаги:**
1. `tests/test_0_9_retention_sweep.py`; ручной прогон функции/скрипта на MemoryStorage с просроченной/свежей/без даты/битой датой/чужой трассой; проверить dry-run/apply, `--retention-days 0`, `--apply --dry-run`.
2. `git grep -n "purge_expired_answer_traces"`; `git diff HEAD -- griga/dialogue.py griga/tracing/service.py` на потоки/таймеры/sleep; проверить spy-тест (создание `Dialogue`, `turn`, `close_session` → 0 вызовов).
3. Проверить `Config().tracing.retention_days`, `load_config()`, `config.toml`; 0.6/0.7.

**Ожидаемый результат:** dry-run по умолчанию ничего не меняет; apply удаляет только просроченные (при `owner_id` — только его) и их события; отсутствие/битый `created_at` удаляются; retention 7 сохранён; `<1` отклоняется; автосвипа/потоков/таймеров нет; 0.6/0.7 зелёные; PASS.

**Факт:**
- `test_0_9_retention_sweep.py`: 4 passed.
- Ручной прогон (MemoryStorage): dry-run `candidates=4, retention_days=7` — старые узлы на месте; `--apply --dry-run` → `mode=dry-run` (dry-run приоритетен), изменений нет; `--apply` → `removed=4`, просроченные/без даты/битые удалены вместе с событиями; свежая трасса A осталась; при `owner_id` фильтр проверен unit-тестом; `--retention-days 0` → сообщение и rc=2.
- `retention_days=7` в `Config`, `load_config` и `config.toml`; `tests/test_0_7_two_phase_retention.py::…` зелёный.
- `git grep purge_expired_answer_traces`: только определение в `griga/tracing/service.py:264`, импорт/вызов в `scripts/sweep_retention.py:26,139` и тесты; из `Dialogue.__init__/turn/close_session` не вызывается; spy-тест passed; в diff `dialogue.py`/`service.py` нет `Thread`/`Timer`/`sleep`/`purge_expired`.
- `close_session` по-прежнему вызывает `purge_answer_traces` только своей сессии после 0.7-рефлексии.
- 0.6 — 48 passed, 0.7 — 74 passed; полный pytest 1513.

**Вывод:** **PASS**.

---

## ТС-10. Create-аудит: приватность без сырых metadata/source

**Цель:** новые `graph_events action="create"` не содержат сырых metadata/source/имён; короткие коды сохраняются; старые события не переписываются; 0.2/0.6/0.7/0.8 не сломаны; ограничение сырого `metadata.source` фактов зафиксировано.

**Шаги:**
1. `tests/test_0_9_create_audit_privacy.py`; ручной прогон на MemoryStorage: `add_node`/`add_edge` с metadata `{source, phrase, description/label}`; проверить `after` ключи, `metadata_keys`, `metadata_sha256`, `name_sha256`, `source`; проверить короткие коды `answer_trace/gestalt/dream_replay/reflection`; проверить, что существующее старое событие не переписывается при новом create.
2. Проверить `test_graph_postgres.py` изменение ожидания `redacted` (7 `[pg]` passed); 0.6/0.7/0.8 (48/74/59); полный pytest.
3. Проверить фиксацию остаточного ограничения `metadata.source/phrase` в `10/11/12`.

**Ожидаемый результат:** в новых create-событиях нет сырых значений metadata/source/имени; есть whitelist-поля; `source` — короткий код/`redacted`; старые события не переписываются; `test_graph_postgres` ожидает `redacted` (соответствует приватности 0.9); 0.6–0.8 зелёные; ограничение зафиксировано; PASS.

**Факт:**
- `test_0_9_create_audit_privacy.py`: 4 passed; ручной прогон: node create `after` keys = `confidence, id, metadata_keys, metadata_sha256, name_sha256, origin, owner_id, scope, type`, `source=redacted`, `metadata_keys=['description','phrase','source']`, sha length 64; сериализованное событие не содержит исходных строк/имени; edge create `after` keys = `id, metadata_keys, metadata_sha256, origin, owner_id, relation_type, scope, source_id, status, target_id, weight`, `source=redacted`; короткие коды сохранены (`answer_trace`, `gestalt`, `dream_replay`, `reflection`); старое событие с сырым metadata после нового create побайтно не изменено.
- `test_graph_postgres.py::test_audit_log_keeps_source_text` переименованного/удалённого теста нет: тест сохранён, ожидание переведено на `source == "redacted"`, отсутствие сырой фразы и наличие `metadata_keys`/`metadata_sha256` — соответствует контракту `11-0-9-contract.md` §7.2–7.3 и требованию приватности; `pytest -m pg`: 7 passed, 0 skipped.
- 0.6 — 48 passed, 0.7 — 74 passed, 0.8 — 59 passed; полный pytest 1513 passed/0 skipped.
- Остаточное ограничение (сырой `metadata.source`/`phrase` в узлах/рёбрах фактов не мигрируется; старые события в рабочей БД не переписываются; удаляются только `delete_user`) зафиксировано в `10-stepa-plan.md` (вопрос 9), `11-0-9-contract.md` §7.2, `12-adr-input.md` §2.4.

**Вывод:** **PASS**. Ограничение принято и зафиксировано.

---

## ТС-11. DEBT-101 reconcile слота, DEBT-014 критерий памяти, DEBT-111 pymorphy2/tomli

**Цель:** проверить закрытие трёх долгов фактическими проверками и DEBT-107.

**Шаги:**
1. `tests/test_0_9_slots_reconcile.py`; ручной CLI `scripts/reconcile_slots.py --storage memory --json`; проверить dry-run/apply, отсутствие минусов, идемпотентность, чужие квоты/пул; на рабочей БД не применять.
2. `tests/test_0_9_memory_criterion.py`; проверить `Statement.is_fact` и `apply_parse`.
3. `python -W error::DeprecationWarning -c "from griga.perception.morphology import Morphology; Morphology()…"`; проверить `tomli` в `requirements.txt` и fallback `config.py`; `tests/test_0_9_ci_contract.py`.
4. Проверить `docs/DEBT.md` закрытия DEBT-101/014/111/107 и `test_0_9_ci_contract.py`.

**Ожидаемый результат:** reconcile dry-run/apply работает, слоты не уходят в минус, чужие квоты/пул не ломаются, повтор идемпотентен; asserted-факт → durable, вопрос/эмоция — нет; pymorphy2 без DeprecationWarning, tomli работает; DEBT-101/014/111/107 closed; PASS.

**Факт:**
- `test_0_9_slots_reconcile.py`: 4 passed; ручной CLI на пустом MemoryStorage: `mode=dry-run, users_checked=0, changes=0`, rc=0. Тестами покрыты dry-run (не меняет), apply (освобождает подвисшие 2 слота/40 MB, чужая квота B не тронута, пул 3/30), отсутствие минусов, идемпотентность (`again.slots_released=0`), скриптовый dry-run/apply.
- `test_0_9_memory_criterion.py`: 3 passed; `Statement.is_fact` True для asserted-факта, False для вопроса/негатива; asserted-факт «Трава — это растение» попадает в durable-граф (узел/ребро), вопрос/эмоция — 0 рёбер.
- `pymorphy2`: команда с `-W error::DeprecationWarning` → `normal_form: кошка`, `tomli ok`, rc=0; `tomli` есть в `requirements.txt`; узкий фильтр в `morphology.py`; `test_0_9_ci_contract.py::test_morphology_does_not_emit_deprecation_warning` passed.
- `docs/DEBT.md`: DEBT-101, DEBT-014, DEBT-111, DEBT-107 помечены closed с ссылками на 0.9/ADR-005/0.4; DEBT-107 закрыт как поглощённый 0.4.

**Вывод:** **PASS**.

---

## ТС-12. `docs/DEBT.md` и ADR-индекс

**Цель:** проверить `docs/DEBT.md` (130 ID, статусы/закрытия), ADR-индекс/пометки, отсутствие подмены ADR 0.2–0.8, неизменность живых доков и артефактов триажа.

**Шаги:**
1. Разобрать `docs/DEBT.md`: уникальные `DEBT-###`, число строк основной таблицы, разделы, статусы, решения триажа; сравнить с CSV `13-debt-triage.csv` и `status_before`; проверить 7 Phase 0.9 closed + 015/328/101/014; DEBT-001 (Phase 1/open), DEBT-013 (open/позже); отсутствие переоткрытых closed.
2. Проверить SHA/неизменность `13-debt-triage.*`, `15-dead-code.*`, `13-debt-triage.csv` sha `688285b2…`, `15-dead-code.json` sha `61af5bc2…`; инструменты 0.1 `--check`.
3. Проверить `bug-reports/phase0-09/12-adr-input.md` (индекс 0.2–0.8 «отсутствует — пользователь», существующие ADR, ADR-007 пропуск, вход 0.9, свободные номера); `docs/adr/`: нет новых ADR 0.2–0.9, файлов 22 (21 ADR + README), ADR-007 отсутствует, ADR-051 SHA `fb79dce8…` не изменён; существующие ADR-файлы не изменялись.
4. Проверить diff `docs/ARCHITECTURE.md`, `docs/README.md`, `docs/adr/README.md` — только разрешённые разделы/статусы/пометки, без текстов ADR и без выдуманных номеров.
5. Проверить живые доки `README.md`, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md` (git diff HEAD — пусто); `00–13/20` не перезаписаны; `99` отсутствует.

**Ожидаемый результат:** 130 уникальных ID; триаж 93/11/7/6/5/3/3/2; 7 Phase 0.9 + 015/328/101/014 closed; ранее closed не переоткрыты; DEBT-001/013 — позже; ADR-индекс корректен, ADR 0.2–0.8 не подменены, живые доки и триаж не тронуты; PASS.

**Факт:**
- `docs/DEBT.md`: 130 уникальных ID, 130 строк основной таблицы; разделы A/B/C/C2–C8/D/Закрытые долги/сводка 0.9 сохранены; статусы: `closed=83, open=41, partial=6`; решения триажа: `выкинуть=93, Phase 1=11, Phase 0.9=7, 0.3=6, 0.4=5, 0.5=3, 0.2=3, 0.8=2`; относительно `status_before` CSV: 10 `open→closed` + 1 `partial→closed` (всего 11), переоткрытых closed нет; DEBT-001 `open`, триаж Phase 1; DEBT-013 `open`, пометка «позже (Phase 1/2)»; все 7 Phase 0.9 и 015/328/101/014 имеют `closed` в основной таблице и сводке 0.9.
- SHA: `13-debt-triage.csv` = `688285b2f5ad…` (совпадает), `15-dead-code.json` = `61af5bc27be1…` (совпадает); `13-debt-triage.md`/`15-dead-code.md` не в git status; `collect_dead_code.py --check` CHECK OK; `triage_debt.py --check` CHECK OK; `map_llm_traces.py --check` CHECK OK; `capture_regression_baseline.py --check` CHECK OK.
- ADR: в `docs/adr/` 22 `.md` (21 ADR + README): `0001–0006, 0008–0010, 0014, 0015, 0041–0048, 0050, 0051`; новых файлов 0.2–0.9 нет; ADR-007 отсутствует (пропуск сохранён); SHA `0051-reflection-v0.md`=`fb79dce8…`; `git status docs/adr` — изменён только `README.md`. `12-adr-input.md` содержит индекс блоков 0.2–0.8 «отсутствует/текст — пользователь», список существующих ADR, пропуск ADR-007, вход 0.9, диапазон 0052–0059.
- Diff docs: `docs/ARCHITECTURE.md` — §2.4 (схема metadata), §10 (актуальные открытые вопросы), §11 (добавлены ADR-051 и строки отсутствующих 0.2–0.8/0.9); `docs/README.md` — статусы ADR (001–006, 008–010, 014, 015, 041–048, 050, 051; пометка отсутствующих Phase 0); `docs/adr/README.md` — блок Phase 0 (0.2–0.8 отсутствуют, 0.9 вход, ADR-007 пропуск, 0052+ не занимать). Тексты ADR 0.2–0.8/0.9 не создавались, существующие ADR не изменялись.
- Живые доки: `git diff --name-only HEAD -- README.md CHANGELOG.md docs/USAGE.md docs/Home.md docs/VISION.md docs/ROADMAP.md` — пусто. `00–13` и `20` имеют исходные mtime, `99-final-report.md` отсутствует. Дефект D-09-01 делает закрытие DEBT-328 фактически необоснованным (см. ТС-06), но структура/статусы DEBT.md соответствуют контракту.

**Вывод:** **PASS** по документам и индексу ADR (с замечанием: закрытие DEBT-328 оспаривается по ТС-06). Замечание: в строке DEBT-328 сохранена старая формулировка вопроса про M49/`UserDirectory.set_language`, примечание 0.9 относится к парсеру — косметическое несоответствие описания.

---

## ТС-13. Полный pytest: 1466 + новые, 0 skipped; `[pg]`/skip

**Цель:** подтвердить 1513 (1466 + 47) passed / 0 failed / 0 skipped с тестовой БД, 7 `[pg]` passed / 0 skipped, отсутствие удалённых/пропущенных тестов, целевые блоки.

**Шаги:**
1. `TZ=UTC; .\.venv\Scripts\python.exe -m pytest -q -o addopts=` → проверить итог и skip.
2. `pytest -q -o addopts= -m pg` → 7 passed/0 skipped; отдельно с недоступной БД (`GRIGA_TEST_DATABASE_URL`/`GRIGA_DATABASE_URL` на несуществующий порт) → skip только `[pg]` без падений.
3. Проверить `tests/test_0_9_*.py`: 9 файлов, 47 тестов, все passed; `git diff HEAD -- tests` на удалённые `def test_`/добавленные `skip`/`xfail`.
4. Целевые блоки: 0.2/0.4/0.5/0.6/0.7/0.8, `test_0_3_no_direct`, `test_0_5_no_llm/russian_only/construction_nodes`.

**Ожидаемый результат:** 1513 passed, 0 failed, 0 skipped (TZ=UTC, с тестовой БД); `[pg]` 7 passed/0 skipped; без БД — только корректный skip `[pg]`; 9 новых файлов/47 тестов; существующие тесты не удалены/не пропущены; PASS.

**Факт:**
- Полный pytest (TZ=UTC): **1513 passed in 102.92s** (0 failed, 0 skipped); повторные прогоны в составе `check_all.py`: 1513 passed in 100.44s и 103.65s; `--no-db`: 1513 passed in 103.65s.
- `pytest -m pg`: **7 passed, 1506 deselected in 1.18s** (0 skipped); с недоступной БД: **7 skipped, 1506 deselected in 16.61s**, rc=0 (без падений).
- Новые файлы `tests/test_0_9_*.py`: 9 файлов, **47 passed**: `acl_default` 9, `ci_contract` 7, `create_audit_privacy` 4, `dead_code` 5, `delete_user` 2, `memory_criterion` 3, `parser_patterns` 9, `retention_sweep` 4, `slots_reconcile` 4.
- `git diff HEAD -- tests`: удалённых `def test_` — 0, добавленных `def test_` — 0 (новые файлы untracked); новых `skip`/`xfail` нет; изменено 111 существующих файлов (в основном `system_context=True`), в `test_0_5_no_llm.py` единственная правка — `system_context=True` в фикстуре.
- Целевые: 0.2 — 51 passed; 0.4 — 65 passed; 0.5 (`no_llm` 6, `russian_only` 5, `construction_nodes` 7) — 18 passed; 0.6 — 48; 0.7 — 74; 0.8 — 59; `test_0_3_no_direct.py` — 6 passed.

**Вывод:** **PASS**.

---

## ТС-14. Регрессия 25 и baseline `09b0c2a9…`

**Цель:** регрессия 25 не ухудшена, baseline не перезаписан, SHA и 25/25 записей совпадают.

**Шаги:**
1. `TZ=UTC; pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 12 passed.
2. `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → CHECK OK, total=25 allowed=25 failed=0, json_sha256 `09b0c2a9…`.
3. Проверить SHA-256 трёх baseline-файлов и структуру `14-regression-baseline.json` (25 turns, allowed 25, failed 0, fallback 0, response_sha256 непустые).

**Ожидаемый результат:** 12 passed; CHECK OK с `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; SHA `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…` совпадают; 25/25 allowed, failed 0; PASS.

**Факт:**
- `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py`: **12 passed in 5.22s**.
- `capture_regression_baseline.py --check`: **CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f**; `raw_json_sha256` меняется между запусками (содержит `created_at`) — это ожидаемо, нормализованный `json_sha256` стабилен.
- SHA-256 файлов: `14-regression-baseline.json` `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`; `.md` `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`; `30-regression-realizer.json` `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` — все совпали; файлы не перезаписаны.
- `14-regression-baseline.json`: `totals={turns:25, allowed:25, pytest_pass:9, pytest_fail:0, known_failures:0}`, 25 turns, все `allowed=True`, все `status=PASS`, `response_sha256` заполнены, `fallback` нет.

**Вывод:** **PASS**.

---

## ТС-15. CI и единая команда; критерий зелёного — сценарий

**Цель:** проверить `scripts/check_all.py`, `.github/workflows/ci.yml`, `requirements-dev.txt`, TZ=UTC, отсутствие секретов/опасных операций, критерий зелёного (сценарий, не только unit).

**Шаги:**
1. `scripts/check_all.py` (normal и `--no-db`): rc=0, вывод; проверить pytest/`-m pg`/pyflakes/baseline/migrate/`SHA`/git-статус; в `--no-db` — явный вывод пропуска `[pg]`.
2. Прочитать/проверить `.github/workflows/ci.yml`: YAML-структура, `on: [push, pull_request]`, Ubuntu + PostgreSQL 16 `griga_v01_test`, `GRIGA_TEST_DATABASE_URL`, Python 3.10, установка `requirements.txt` + `requirements-dev.txt`, шаг `python scripts/check_all.py`, отсутствие `GRIGA_DATABASE_URL`/секретов/LLM/`--apply`/`delete_user`/`sweep_retention`.
3. Проверить `requirements-dev.txt` (`pyflakes==4.0.3`), `requirements.txt` (tomli сохранён), `test_0_9_ci_contract.py`.
4. Зафиксировать в `22-dasha-report.md` критерий зелёного: полный pytest (1466+N) passed/0 skipped, `-m pg` passed/0 skipped, регрессия 25 = baseline, сценарные проверки 0.9/диалога прошли; unit-only не PASS.

**Ожидаемый результат:** check_all rc=0; CI-файл валиден по контракту; секретов/LLM/опасных `--apply` нет; `--no-db` явно сообщает пропуск `[pg]`; критерий сценария зафиксирован; PASS.

**Факт:**
- `scripts/check_all.py` (TZ=UTC): **ИТОГ: OK, rc=0**; шаги: pytest 1513 passed; `-m pg` 7 passed, 0 skipped; `pyflakes griga scripts` 0; `pyflakes tests` 38 (отчёт); regression baseline CHECK OK (`total=25 allowed=25 failed=0`, `json_sha256=09b0c2a9…`); `migrate_0_2.py --check` CHECK OK; `migrate_0_8.py --check` CHECK OK; три SHA baseline совпали; git status — только информационно.
- `scripts/check_all.py --no-db`: **ИТОГ: OK, rc=0**; явно напечатано `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped (не считается ошибкой только в этом режиме)`; полный pytest 1513 passed.
- `.github/workflows/ci.yml` (34 строки, без табов): `name: ci`; `on: [push, pull_request]`; `runs-on: ubuntu-latest`; `services.postgres` `postgres:16`, `POSTGRES_DB: griga_v01_test`; env `GRIGA_TEST_DATABASE_URL=postgresql://griga:griga@localhost:5432/griga_v01_test`; шаги checkout@v4, setup-python@v5 (3.10), `pip install -r requirements.txt -r requirements-dev.txt`, `python scripts/check_all.py`; запрещённых строк (`GRIGA_DATABASE_URL`, `--apply`, `delete_user`, `sweep_retention`, `openai`, `secret`, `.env`, `token`) нет. `PyYAML` в окружении отсутствует — YAML проверен структурно/контрактным тестом `test_0_9_ci_contract.py` (7 passed).
- `requirements-dev.txt`: `pyflakes==4.0.3`; `requirements.txt`: `tomli==2.4.1` и pytest 9.1.1 сохранены.
- Критерий зелёного: `check_all.py`/CI выполняют полный pytest, `-m pg`, regression 25 baseline и SHA; сценарный блок — регрессия 25 + 47 тестов 0.9 + полный набор (включая диалоговые/интеграционные) — подтверждён; unit-only без сценарного блока не считается зелёным. `TZ=UTC`: `check_all.py` выставляет `TZ=UTC` подпроцессам через `env.setdefault("TZ", "UTC")`; полный pytest с TZ=UTC прошёл 1513/0/0; без TZ в 00:55 MSK 3 известных date-boundary теста падают (см. замечания TZ).

**Вывод:** **PASS** (с замечанием по TZ `setdefault` и отсутствием PyYAML для библиотечной валидации).

---

## ТС-16. Мультиязычность и границы Phase 0

**Цель:** убедиться, что нет en/zh-заглушек/данных и LLM, шаблоны ru (175 конструкций/36 intent), парсер ru-паттерны, нет новых таблиц/DDL, данные азбуки/конструкций не изменены.

**Шаги:**
1. `pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_5_construction_nodes.py`; проверить grep LLM (3 whitelist/0 outside, 285 файлов).
2. Grep по `griga/scripts/interfaces/tests` на `en`/`zh`-ветки/заглушки (кроме кодов `language.py`); проверить `parser_patterns.json` (все `ru`, 126), отсутствие en/zh-данных.
3. Проверить SHA/неизменность `data/azbuka.json` и `griga/speech/constructions.json` относительно HEAD; `schema.sql` не изменён; число таблиц 8; `type='pattern'` в рабочей БД 0.

**Ожидаемый результат:** `test_0_5_russian_only`/`construction_nodes`/`no_llm` зелёные (175/36, exception `clarify_definition_unclear`); en/zh-заглушек/данных нет; LLM-модулей нет; данные азбуки/конструкций не изменены; 8 таблиц; PASS.

**Факт:**
- `test_0_5_no_llm.py` — 6 passed; критерий LLM: 285 файлов, 3 whitelist-строки / 0 вне whitelist; `test_0_5_russian_only.py` — 5 passed (175 конструкций, exception `clarify_definition_unclear`); `test_0_5_construction_nodes.py` — 7 passed (175 узлов/36 intent внутри тестов).
- Grep `en`/`zh`-веток/заглушек в `griga/scripts/interfaces/tests` — 0 совпадений (кроме параметра кодов языка в `language.py`); `parser_patterns.json` — 126 паттернов, все `language="ru"`, en/zh-данных нет.
- `git diff --name-only HEAD -- data/azbuka.json griga/speech/constructions.json griga/storage/schema.sql` — пусто; SHA `data/azbuka.json`=`0a1263bc…`, `constructions.json`=`750fac9e…`; таблиц в рабочей БД 8, `type='pattern'`=0, `construction_total=0` у рабочих профилей.

**Вывод:** **PASS**.

---

## ТС-17. Phase 0 closure, данные и git-гигиена

**Цель:** сводный критерий закрытия Phase 0 и сохранность данных/гита.

**Шаги:**
1. Свести результаты ТС-01…ТС-16 (DoD 0.9: мёртвый код, DEBT-015, D-05, retention, create-аудит, DEBT-101/014/111/107, парсер/DEBT-328, DEBT.md/ADR, тесты/CI, мультиязычность).
2. Read-only SQL: эталоны профилей/сессии/temp/NULL/таблицы/итоги/trust/сессия `d9bc30c6…`; снимок до/после.
3. Git: ветка, HEAD/`origin/foundation`/main/тег, staged, 17 удалённых `bug-reports/*.md`, личный txt, `.env`, `logs/`/`*.jsonl`, baseline-файлы, `00/01/10/11/12/13`/`20`, `99`.
4. Проверить `docs/DEBT.md` и `12-adr-input.md`; ADR 0.2–0.8 отсутствуют; `99` — за архитектором.

**Ожидаемый результат:** все ТС DoD PASS; данные/гит не повреждены; 0.9 принят; PASS.

**Факт:**
- DoD 0.9 **не выполнен**: ТС-06 FAIL (D-09-01: парсер не полностью на паттернах, DEBT-328 закрыт преждевременно) и ТС-07 FAIL (D-09-02/D-09-03/D-09-04: дефекты `delete_user`/CLI). Соответственно Phase 0 closure не достигнут (требуется 18/18 PASS).
- Данные/гит в остальном совпадают: Даша 18/6; «пользователь» 203/258 с оговоркой; третий профиль `9ed291b6-…` 5/4; сессия `d9bc30c6…` не тронута; `temp_users=0`, `temp_user_keys=0`; NULL scope/origin 0/0; 8 таблиц; итоги `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`, `answer_trace=3`, пул 1/16; снимок до/после `core_sha256=f4c2e980…` идентичен.
- Git: ветка `foundation`, HEAD `81c4436`=`origin/foundation`, `main`/`origin/main` `985463a`, тег `v0.10.1`→`518569c`; staged пуст; 17 удалённых `bug-reports/*.md` — только ` D` вне индекса; личный txt `docs/…txt` — untracked, не в индексе; `.env` не в индексе, mtime `23.11.2026 23:39:45` не изменён; `logs/` и `*.jsonl` в `.gitignore`; baseline-файлы и SHA не изменены; `13-debt-triage.*`/`15-dead-code.*` не изменены; `00–13`/`20` не перезаписаны, `99` отсутствует.
- Отдельно: закрытие DEBT-328 в `docs/DEBT.md` противоречит фактическому состоянию кода (D-09-01); после исправлений потребуется перепроверка (24) и повторный сводный прогон.

**Вывод:** **FAIL** (Phase 0 closure / DoD 0.9 не выполнен из-за ТС-06/ТС-07; данные и git-гигиена — OK).

---

## ТС-18. Формат отчётов Даши и цикл дефектов

**Цель:** проверить полноту и проверяемость артефактов приёмки.

**Шаги:**
1. Проверить `21-dasha-scenarios.md`: по каждому ТС-01…ТС-18 — цель, шаги, ожидаемый результат, факт; сырые личные тексты не цитируются.
2. Проверить `22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство`; итог `PASS 15/18, FAIL 3`; перечень дефектов D-09-01…D-09-04 с шагами воспроизведения; подтверждение, что код/тесты/конфиг/docs не правились Дашей; git-статус/артефакты.
3. Проверить, что `00–13`, `20` не перезаписаны; `99` отсутствует; `23`/`24` — следующий шаг цикла после исправлений Антона (Даша не создаёт их до фиксов; в отчёте зафиксирован открытый цикл).

**Ожидаемый результат:** отчёты полные, FAIL не скрыт, код/тесты/доки не правились Дашей, артефакты не перезаписаны; PASS.

**Факт:**
- `21-dasha-scenarios.md` и `22-dasha-report.md` созданы; 18 сценариев/строк отчёта; сырые личные тексты из БД/логов отсутствуют; все FAIL явно указаны (ТС-06, ТС-07, ТС-17), дефекты D-09-01…D-09-04 с шагами воспроизведения.
- Дашей изменены/созданы только `bug-reports/phase0-09/21-dasha-scenarios.md` и `22-dasha-report.md`; код/тесты/конфиг/`docs/` не правились; коммиты/стейджинг не выполнялись; `00–13`/`20` не перезаписаны (mtime/содержимое не менялись); `99` отсутствует; `23`/`24` ожидают фиксов Антона и повторной проверки.

**Вывод:** **PASS** (отчётность ведётся по правилам; цикл фиксов 23/24 остаётся открытым до исправлений).
