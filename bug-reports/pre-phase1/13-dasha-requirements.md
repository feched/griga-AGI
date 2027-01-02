# 13-dasha-requirements.md — ТС приёмки Pre-Phase 1: пункты 2, 4, 5

- **Дата:** 02.01.2027. **Роль:** Даша, приёмка (не разработчик).
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `a9ff409` = `origin/foundation` (база до изменений Антона); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `00-brief-stepa.md`, `10-stepa-plan.md` (этот блок), код/тесты на HEAD; контракты 0.6/0.7/0.9 не меняются.
- **Объём проверок:** пункт 2 (P5 CLI `/reflect`), пункт 4 (TZ-фикс 3 pre-existing тестов), пункт 5 (`[pg]`-тест `delete_graph_events`). Пункты 3 и 6 (живые доки, ADR) — за пользователем, **не проверять и не делать**.
- **Итог приёмки:** Даша создаёт только свои артефакты в `bug-reports/pre-phase1/` (сценарии/отчёт); код/тесты/конфиги/`docs/` не правит; коммитов/пуша нет.

---

## 1. Что принимается (ожидаемые изменения Антона)

- **P5:** новый `griga/interfaces/reflect_cli.py`; правки `griga/interfaces/cli.py` (help, ветка `/reflect` в `_run_chat`) и `griga/interfaces/agent.py` (help, ветка `/reflect`, сброс состояния при `/user`); новый `tests/test_pre1_reflect_cli.py`. Top-level `python -m griga reflect --session` (M51) не изменён.
- **TZ:** правки только `tests/test_m13_events.py` и `tests/test_m16_context.py`: `PerceptionParser(..., clock=lambda: FIXED_NOW)` с фиксированным aware-UTC моментом; сравнение с `FIXED_NOW.date().isoformat()` вместо `date.today()`; продакшн `griga/perception/timeutil.py`, `griga/session/{time_provider,relative_time}.py`, `griga/perception/parser.py`, `scripts/check_all.py` не изменены.
- **`[pg]`:** новый `@pytest.mark.pg` тест `PostgresStorage.delete_graph_events` в `tests/test_graph_postgres.py` (или отдельном `tests/test_pre1_pg_delete_events.py`); используется **только** `GRIGA_TEST_DATABASE_URL` (без fallback на `GRIGA_DATABASE_URL` и без `truncate_all`), с уборкой своих строк.
- **Отчёт Антона:** `bug-reports/pre-phase1/20-anton-report.md` с фактическими командами/выводами; при расхождении с планом — «доуточнить» в отчёте, решает архитектор/лид.

## 2. Границы и изоляция (обязательно для Даши)

- Все тесты/ручные сценарии — только `MemoryStorage` и временные `uuid4()`; **не запускать** `python -m griga chat/agent` и `_run_chat` без подмены storage на рабочей БД, не создавать своих пользователей/сессий/квот/узлов/событий в рабочей БД.
- Рабочая БД — только `SELECT` (read-only), `migrate_0_2/0_8 --check` — только `--check`; `--apply`, `delete_user.py`, `sweep_retention.py`, `reconcile_slots.py` на рабочей БД не запускать.
- Не трогать: `main`, тег `v0.10.1`, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `.env`, baseline-файлы (`bug-reports/phase0-01/14-regression-baseline.{json,md}`, `bug-reports/phase0-05/30-regression-realizer.json`), рабочую БД, сессию `d9bc30c63080479cac86887c267fddfa` (не закрывать/не удалять/не менять), артефакты `phase0-*`, код/тесты/конфиги/`docs/`.
- Консольные проверки CLI/agent — через pytest (`capsys`, monkeypatch `builtins.input`, `storage=MemoryStorage()`) или временный процесс без записи в рабочую БД; никакие личные тексты не должны попадать в вывод `/reflect` и в рабочую БД.
- В твоих временных сценариях не должно оставаться временных пользователей (`temp_users=0`) и новых строк в рабочей БД; снимок рабочей БД до/после твоих проверок должен совпасть.
- Пункты 3/6 и любые правки `README.md`/`CHANGELOG.md`/`docs/USAGE.md`/`docs/Home.md`/`docs/VISION.md`/`docs/ROADMAP.md`/ADR — зона пользователя; не делать.

---

## 3. Требования (ТС)

### ТС-01 — P5 `/reflect`: сводка и справка (CLI chat + agent)
**Проверка:** в коде `griga/interfaces/cli.py` (`CHAT_HELP_LINES`, разбор `_run_chat`) и `griga/interfaces/agent.py` (`HELP_LINES`, разбор `main`) есть команда `/reflect`; `/help` в обоих интерфейсах показывает `/reflect`; `/reflect` без аргумента выводит сводку только из счётчиков/кодов (`AggregateDelta`: ходы, claims/вердикты, гештальты, сон-реплеи, рёбра, `verdict_counts`/`relation_counts`), **не пишет** в граф (число узлов/рёбер/`graph_events` до/после равно) и не вызывает `close_session`. В выводе нет текста реплик, имён фактов/узлов/лемм, `owner_id`, полного UUID, сырых метаданных.
**Ожидаемо:** in-memory сценарий `Dialogue` с `SessionMeta`/`SessionRegistry` + ход с фактом → `/reflect` печатает ненулевые счётчики; `tests/test_pre1_reflect_cli.py::test_reflect_summary_*` PASS.

### ТС-02 — P5 `/reflect sleep`: явный сон-реплей, идемпотентность, легаси no-op
**Проверка:** `/reflect sleep` вызывает `Dialogue.sleep_replay` (`griga/dialogue.py:1177–1207`); при наличии трасс/открытых гештальтов печатает счётчики `DreamReport` (`трасс`, `claims`, гештальты открыто/закрыто, рёбра усилено/ослаблено, пропущено, `reason`); повторный вызов в той же сессии не создаёт второе событие `dream_replay` и не дублирует `DreamReport` в `dialogue.dream_reports` (guard состояния); `turn` сам `sleep_replay` не вызывает. При `owner_id=None` или легаси без `SessionMeta`/`SessionRegistry` (`Channel.TEST`, `registry is None`) — сообщение и **no-op** (узлы/рёбра/события не изменились, исключений нет). При `reflection.enabled=False` — no-op.
**Ожидаемо:** `test_reflect_sleep_*`, `test_reflect_legacy_*`, `test_reflect_disabled_*` PASS; событие `dream_replay` (`service=True`, `scope="user"`, без текста) не более одного на сессию.

### ТС-03 — P5 `/reflect background`: явная проверка простоя, без таймера
**Проверка:** `/reflect background` вызывает `Dialogue.maybe_background_reflection` (`dialogue.py:1209–1232`) → `BackgroundTrigger.check` (`griga/reflection/background.py:48–140`); печатает только счётчики (`проверено`, `простаивает`, `переиграно`, `пропущено`) и коды причин (`disabled/no_source/no_owner/no_gestalts/below_threshold/already_replayed/not_run`), без id сессий. С `SessionMeta` older `last_activity_at` (порог `[sessions] idle_threshold_seconds`) и открытым гештальтом — попытка запуска по правилу; без idle/без реестра (`registry is None`) — `skipped`, граф не меняется. Нет потоков/цикла/таймеров: между вызовами граф сам не меняется.
**Ожидаемо:** `test_reflect_background_*` PASS; легаси без `SessionMeta`/`SessionRegistry` → `no_source` и никаких записей в граф.

### ТС-04 — P5 `/reflect aggregate` и `/reflect general`: только анонимные агрегаты/общие коды
**Проверка:**
- `/reflect aggregate` берёт `dialogue.reflection_aggregate_delta()` и пишет/сливает глобальный бакет через `record_reflection_aggregate` (`griga/reflection/aggregates.py:232–240`): узел `reflection_aggregate_global`, `NodeType.EVENT`, `owner_id=None`, `scope="global"`, `service=True`, `metadata.kind="reflection_aggregate"`; в metadata нет значений `owner_id`/`session_id`/UUID/имён/лемм/текста/`claim_hash`/`claim_hashes`; повторный вызов в той же сессии возвращает «уже записан» и не удваивает счётчики.
- `/reflect general` вызывает `run_general_reflection(dialogue.graph.storage, config)` (`aggregates.py:250–301`): выводит `бакетов`, `totals`/`ratios`/`top_relation_code` и короткий `event_id`; создаёт/обновляет `general_reflection_global` (`scope="global"`, `owner_id=None`, `service=True`, только числа/коды); при `general_enabled=False` — отчёт без записи (`event_id=None`). Общая рефлексия не читает `user:{id}`/`self`/`quarantine` (только `AggregateSnapshot`/глобальные бакеты).
- В выводе нет личных текстов/`owner_id`/полных UUID; пользовательские `user`-узлы/рёбра не изменяются (кроме явного `record_reflection_aggregate` в глобальный узел).
**Ожидаемо:** `test_reflect_aggregate_*`, `test_reflect_general_*` PASS; существующие `tests/test_0_7_private_general.py` и `tests/test_0_9_delete_user.py` зелёные.

### ТС-05 — P5: интеграция CLI/agent, ошибки, обратная совместимость M51
**Проверка:**
- Интерактивный `cli._run_chat(..., storage=MemoryStorage())` с последовательностью ввода `"/reflect"`, `"/reflect help"`, `"/reflect unknown"`, `"/reflect sleep"`, `"/exit"` (monkeypatch `builtins.input`): `/reflect` не даёт «Неизвестная команда: /reflect»; `unknown` печатает `Использование: /reflect [sleep|background|aggregate|general]`; чат завершается штатно. Аналогично в `agent.py` (подменить `PostgresStorage`/`input` или вызвать обработчик) — ветка `/reflect` работает, `/user` сбрасывает состояние.
- Ошибка внутри подкоманды (monkeypatch на исключение с «секретным» текстом) не роняет чат/граф; в выводе нет текста исключения/сырых данных (только класс/нейтральное сообщение).
- M51 не сломан: `tests/integration/test_reflection_flow.py::test_cli_reflect_command` PASS без правок; `tests/test_0_4_cli_dialog.py` (включая `/foo` → «Неизвестная команда: /foo»), `tests/test_m49_language_profile.py`, `tests/test_agent_cli.py` зелёные.
- `tests/test_0_3_no_direct.py` PASS (в `reflect_cli.py` нет `datetime.now(`/`date.today(`/`time.time(`/`time.monotonic(`/`shutil.disk_usage(`); `tests/test_0_5_no_llm.py` PASS (0 совпадений вне whitelist; в новом коде/тестах нет запрещённых токенов даже в комментариях); `tests/test_0_5_russian_only.py`, `tests/test_0_5_construction_nodes.py` (175/36) PASS; `pyflakes griga scripts` → 0 предупреждений.

### ТС-06 — Пункт 4: TZ-фикс трёх тестов без ослабления проверок
**Проверка:**
- В `tests/test_m13_events.py` и `tests/test_m16_context.py` нет `date.today(`; `parser`-фикстуры используют `PerceptionParser(..., clock=lambda: FIXED_NOW)` с aware-UTC `FIXED_NOW`; `test_event_turn_is_acknowledged_as_story` передаёт этот `parser` в `Dialogue`; проверки `date`, `date_label`, `time`, отсутствие узла-времени, metadata в `snapshot` сохранены (сравнение с `FIXED_NOW.date().isoformat()`).
- Продакшн не изменён: `griga/perception/timeutil.py` (`_today`/`event_date`), `griga/session/time_provider.py` (`SystemTimeProvider` → UTC), `griga/session/relative_time.py` (`resolve_relative`), `griga/perception/parser.py` (`self.clock = clock or SystemTimeProvider().now`), `scripts/check_all.py` (`run_env["TZ"]="UTC"` / `env["TZ"]="UTC"`) — как на HEAD.
- Запуск 3 тестов напрямую (без `check_all.py`) → `3 passed` при каждом `TZ`: `UTC`, `Europe/Moscow`, `Pacific/Kiritimati`, `America/Adak`.
- Полный `pytest -q -o addopts=` при `TZ=Europe/Moscow` (без обёртки) → `1518+ passed / 0 failed / 0 skipped` (при тестовой БД); `tests/test_0_9_ci_contract.py::test_check_all_forces_utc_even_with_non_utc_parent_env` PASS.
- Нет «хака» с локальной датой в продакшне и нет удаления/`skip` проверок; `test_0_3_no_direct.py` зелёный.

### ТС-07 — Пункт 5: `[pg]`-тест `delete_graph_events` и изоляция БД
**Проверка:**
- Новый `@pytest.mark.pg` тест (в `tests/test_graph_postgres.py` или `tests/test_pre1_pg_delete_events.py`) вызывает `PostgresStorage.delete_graph_events` (`griga/storage/postgres.py:348–379`) и проверяет: без фильтров → `0` и события целы; `entity_ids=[]` → `0`; `owner_id=A` удаляет только события A; `entity_ids=[n1]` + `session_id=s1` — AND-семантику (чужие owner/session живы); отдельные фильтры `entity_ids`, `session_id`, `source`; возвращаемый `rowcount`; повторный вызов → `0`.
- Тест использует **только** `GRIGA_TEST_DATABASE_URL` (без fallback на `GRIGA_DATABASE_URL`); не вызывает `truncate_all()`; в `finally` удаляет только свои события по уникальному `source` и временных пользователей по id; после прогона нет остатка по `tag`/временным id; новых DDL/таблиц нет.
- `pytest -q -o addopts= -m pg` с заданным `GRIGA_TEST_DATABASE_URL` → **`8+ passed, 0 skipped, 0 failed`** (было 7 + новый). Без DSN — только корректный `skip`, без падений.
- Существующие 7 `[pg]`-тестов и `tests/test_0_9_delete_user.py` / `tests/test_graph_postgres.py::test_audit_log_keeps_source_text` (ожидание `redacted`) зелёные; 0.8/0.9 поведение не сломано.

### ТС-08 — Тесты, регрессия 25, baseline и `check_all.py`
**Проверка:**
- Полный `pytest -q -o addopts=` → `1518+ passed / 0 failed / 0 skipped` (новая база 1518 + новые тесты P5; при тестовой БД).
- Регрессия: `pytest -q -o addopts= tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py` → `12 passed`; 25/25 `allowed=True`, `failed=0`, `response_sha256` = baseline; `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → `CHECK OK`, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
- Baseline **не перезаписан**: SHA-256 `bug-reports/phase0-01/14-regression-baseline.json` = `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`; `.md` = `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`; `bug-reports/phase0-05/30-regression-realizer.json` = `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`.
- Целевые блоки зелёные: 0.2 (51), 0.4 (65), 0.5 (`no_llm`/`russian_only`/`construction_nodes` = 6/5/7), 0.6 (48), 0.7 (74), 0.8 (59), 0.9 (`tests/test_0_9_*.py` 52), `test_0_3_no_direct.py` (6).
- `python scripts/check_all.py` (с тестовой БД и `TZ=Europe/Moscow`) → `ИТОГ: OK`, rc=0; `python scripts/check_all.py --no-db` → `ИТОГ: OK`, rc=0, `[pg]` пропущен допустимо только в этом режиме; `scripts/migrate_0_2.py --check` и `scripts/migrate_0_8.py --check` → `CHECK OK` (только read-only); `pyflakes griga scripts` = 0.

### ТС-09 — Рабочая БД и эталоны (read-only, до/после совпадают)
**Проверка (только `SELECT`/read-only снимок до и после приёмки):**
- Таблиц **8**: `edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`; новых DDL/таблиц нет.
- Всего: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`.
- **Даша** (`d4b6fc2d-…`): **18 узлов / 6 рёбер** (`user/legacy` 18; рёбра `session/user` 1, `user/legacy` 4, `user/user` 1; `answer_trace=0`).
- **«Пользователь»** (`a4a19732-…`): **203/258 с обязательной оговоркой**: 200 базовых + 3 pre-existing `answer_trace` (`user/inferred`); `sessions=1`, `user_quotas=1` (1/4, disk 0/512), пул 1/16, 10 событий id 2973–2982, quarantine 1 ребро/0 узлов. Причина — pre-existing открытая CLI-сессия **`d9bc30c63080479cac86887c267fddfa`** (`status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`, `closed_at=NULL`); **не удалять/не закрывать/не менять**; эталон 200/258/`answer_trace=0` в этой задаче не достигается и не должен.
- Третий профиль (Саша, `9ed291b6-…`): 5/4.
- `trust_sources=8`: 5 `origin:*` (`system 1.0`, `user 0.5`, `legacy 0.5`, `promoted 0.8`, `inferred 0.5`) + 3 `user:<uuid>` 0.5; `temp_users=0`, `temp_user_keys=0`; `NULL scope/origin` узлов/рёбер = **0/0**; `gestalt/dream_replay/reflection_aggregate/general_reflection/construction/pattern` в рабочей БД = 0.
- Сессия `d9bc30c6…` не тронута (значения выше); снимок рабочей БД до/после проверок Даши совпадает.

### ТС-10 — Изоляция графа/консоли Даши
**Проверка:** все твои тесты/сценарии выполнены на `MemoryStorage`/временных `uuid4()`/тестовой БД `GRIGA_TEST_DATABASE_URL`; в рабочей БД после приёмки не появилось новых пользователей/сессий/квот/узлов/рёбер/событий/trust-строк; твои консольные прогоны не писали в рабочую БД и не логировали личные тексты в отслеживаемые файлы (`logs/` в `.gitignore`); `temp_users=0`; эталоны ТС-09 совпали до/после. Ничего из запрещённого (§2) не изменено; твои файлы — только в `bug-reports/pre-phase1/`; код/тесты/конфиги/`docs/` не правились.

### ТС-11 — Итоговый отчёт приёмки
**Проверка:** отчёт Даши в `bug-reports/pre-phase1/` содержит: таблицу ТС-01…ТС-11 PASS/FAIL с командами/выводами; фактические числа (`1518+ passed`, `[pg] 8+ passed/0 skipped`, регрессия 25/baseline, `check_all.py`), SQL-снимок рабочей БД до/после (read-only), SHA baseline-файлов, подтверждение неизменности `main`/тега/17 удалённых/личного txt/`.env`/сессии `d9bc30c6…`/baseline; список замечаний/ограничений (если есть) с привязкой к файлам/строкам; вывод: принято/не принято. Коммитов/пуша нет.

---

## 4. Итог приёмки

- **Критерий PASS:** ТС-01…ТС-11 — PASS (FAIL 0); эталоны Даша 18/6 и «пользователь» 203/258 (с оговоркой про pre-existing сессию `d9bc30c6…`, не тронута), 8 таблиц, `trust_sources=8`, `temp_users=0`, NULL 0/0; `1518+ passed`, `[pg] 8+ passed / 0 skipped`, регрессия 25 / baseline `09b0c2a9…` не перезаписан; рабочая БД не менялась; пункты 3/6 не трогались.
- При FAIL — Антон фиксит, Даша перепроверяет только затронутые ТС + регрессию; архитектор обновляет финальный отчёт.
