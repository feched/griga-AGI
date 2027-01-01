# 13-dasha-requirements.md — Требования приёмки блока 0.7 (Даша)

- **Дата:** 01.01.2027. **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `b1059cf` = `origin/foundation` (0.6 закоммичен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `11-0-7-contract.md` (канон), `10-stepa-plan.md` (решения), `00-source-plan-0.7.md`, `01-brief-stepa.md`; артефакт исполнителя `20-anton-report.md`.
- **Что делает Даша:** формальные сценарии `21-dasha-scenarios.md`, факты/команды/выводы — `22-dasha-report.md`, статус по каждому ТС (PASS/FAIL), фиксация ограничений; дефекты — без правки кода Дашей (фиксирует и передаёт Антону/Стёпе).
- **Ограничения для Даши:** не править код/тесты/конфиги/`docs/`; не коммитить/не пушить; не трогать `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, baseline 0.1 и `30-regression-realizer.json`; не перезаписывать `00/01/10/11/12/13`; писать только `bug-reports/phase0-07/21-dasha-scenarios.md` и `22-dasha-report.md`. Тестовые гештальты/трассы/сон/агрегаты — **только** `MemoryStorage` и временные `owner_id=uuid4()`; временные пользователи в рабочей PostgreSQL **не создаются**; рабочая БД — только read-only SQL-сверка. Если выполняется безопасный CLI-прогон — только команды без ходов (`/status`, `/history`, `/exit`), с последующей очисткой созданных сессии/квоты и фиксацией до/после.
- **Инварианты (не должны измениться):** 0.6 — 48 тестов/6 файлов; полный `1333 passed, 0 skipped` **до** новых тестов; после 0.7 — `1333 + новые passed, 0 failed, 0 skipped`; регрессия 25 — 25/25 `allowed=true`, `failed=0`, `response_sha256` = baseline (`09b0c2a9…`); baseline-файлы не перезаписаны; `[pg]` 7 passed (или явный skip с фиксацией, не выдавать за PASS); рабочая БД: Даша 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «Пользователь» 200/258, NULL scope/origin 0/0, новые kind = 0, `answer_trace_total=0`, `construction_nodes=0`, `sessions_total=0`, `temp_users=0`, `user_quotas=0`, пул 0/16, 7 таблиц; `pyflakes griga scripts` — 4 известных предупреждения; `scripts/migrate_0_2.py --check` OK; `test_0_5_no_llm.py`/`russian_only`/`construction_nodes` (175/36) и `test_0_3_no_direct.py` зелёные.
- **Формат сценария:** для каждого ТС — цель, шаги (команда/код/скрипт), ожидаемый результат, факт, вывод (`PASS`/`FAIL` + ограничение). Сырые личные тексты из БД/логов не цитировать; только счётчики/хэши/имена kind/структуры.

---

## ТС-01. Гештальты: тип, слой, metadata, отсутствие текста, легаси
**Цель:** гештальт хранится как `NodeType.EVENT`+`kind="gestalt"`, личный `user`-слой, не service, без DDL и без текста.
**Шаги/проверки (на `MemoryStorage`, `owner_id=uuid4()`):**
1. `open_gestalt(...)`/ход с неподтверждённым claim → узел есть; `node.node_type is NodeType.EVENT`; `metadata["schema"]=="griga.gestalt.v1"`; `metadata["kind"]=="gestalt"`; `metadata["source"]=="gestalt"`; `metadata["service"] is False`; `node.owner_id==owner`; `node.scope=="user"`; `node.origin=="inferred"`; `node.name == "gestalt_<16hex>"`; обязательные ключи metadata по §3 `11-0-7-contract.md` (`gestalt_id`, `dedup_key`, `status`, `claim_hashes`, `edge_ids`, `node_ids`, `relation`, `source_kind`, `tension`, `occurrences`, `last_seen_ref`, `turn_id`, `opened_at`, `last_seen_at`, `closed_at`, `closed_reason`, `reviews`, `last_reviewed_at`).
2. В JSON metadata нет `subject`/`object`/`label`/`text` и слов реплики/имён узлов/лемм (проверка подстрок по тестовой реплике, например «трава»/«растение»).
3. `owner_id=None` (легаси, `Dialogue` без владельца, регрессия 25) → гештальт не создаётся, `graph.nodes`/`answer_trace`-узлы как в 0.6; `enabled=False` → не создаётся.
4. `NodeType` не расширен (значения `node.py:12–22` прежние); `schema.sql`/таблицы не изменены (7 таблиц, нет новых DDL/миграций).
5. `test_0_6_service_filter.py`: `is_service_node(gestalt_node) is False`; `kind="gestalt"` отсутствует в `SERVICE_NODE_KINDS`; `griga/tracing/marks.py` не изменён.
**Ожидаемо:** PASS; любые нарушения — FAIL (кроме явно зафиксированного ограничения, не влияющего на DoD).

---

## ТС-02. Гештальты: открытие/закрытие/дедупликация/лимит/«зуд»/приоритет/«не таймер»
**Цель:** жизненный цикл гештальта и правило приоритета детерминированы, без мышления и без таймера.
**Шаги/проверки:**
1. Открытие по `AnswerTrace`: claims с verdict `unsupported/contradicted/unverified/dropped` → открыт (`source_kind="answer_trace"`); граничный `has_unsupported=True` без подробных claims → один открытый с fallback-кодом.
2. Повтор того же `dedup_key` в другом ходе/сессии → тот же узел (`len` не растёт), `occurrences`/`tension` увеличились; повторный вызов с тем же `last_seen_ref="<session>:<turn>"` не увеличивает счётчики.
3. Закрытие: последующий claim с verdict `supported/soft` по тому же `dedup_key` → `status="closed"`, `closed_reason="resolved"`, `closed_at` ISO; закрытый узел не открывается заново при повторном unsupported? (**доуточнить:** политика повторного открытия — в 0.7 новый `open_gestalt` при существующем **закрытом** с тем же `dedup_key` создаёт новый узел/или переоткрывает? Канон: если найден закрытый с тем же `dedup_key`, создаётся новый узел с тем же именем невозможно (дедуп по имени/типу у владельца вернёт существующий) → **рабочее решение:** переоткрывать существующий узел (`status="open"`, `closed_at/reason=None`, `occurrences += 1`, `tension += 1.0`), не плодить дубль; тест это фиксирует; при расхождении с реализацией — зафиксировать в отчёте, не FAIL, если нет потери открытого состояния).
4. Закрытие по M51: `ReflectionReport` с `repeat`/`conflict_slot` → `after_status=="confirmed"` для ребра гештальта → `closed_reason="confirmed"`.
5. Лимит `max_open_gestalts` (например, 2): третий открытый не создаётся, счётчик/лог `capped`; существующие усиливаются.
6. «Зуд»: `itch_score` растёт от `occurrences` и от `now - opened_at` (в пределах `itch_age_cap_hours`); не зависит от «течения времени» вне формулы; `decide_priority` сортирует по `(-itch, opened_at, gestalt_id)`; `should_act`/`should_run_dream` срабатывают по `priority_threshold` и возвращают False без открытых/трасс/ниже порога.
7. Гештальт не активируется `Spreader` без рёбер/seed; `Dialogue.activation_state`/ответы не меняются от наличия гештальта; `test_spreader.py`, `test_m50_*`, `test_0_6_service_filter.py` зелёные.
8. «Не таймер»: `FakeTimeProvider.advance(...)` без явного вызова/хода не меняет граф и не закрывает/не открывает гештальты; в `griga/reflection/*` нет потоков/`sleep`/планировщика.
**Ожидаемо:** PASS по всем пунктам (п.3 — по зафиксированному рабочему решению).

---

## ТС-03. Двухфазность: фаза A в `Dialogue.turn` и неизменность контракта 0.4–0.6
**Цель:** короткая рефлексия встроена после `_record_answer_trace` и не ломает `Dialogue.turn`/`TurnResult`/0.4–0.6.
**Шаги/проверки:**
1. `inspect.signature(Dialogue.turn)` → `["self","text"]`; `TurnResult.__dataclass_fields__["answer_trace"].default is None`; набор полей `TurnResult` не изменился (сравнить с 0.6-тестами/HEAD).
2. В ходе с `owner_id`: значимый ход → `turn.answer_trace` есть, гештальт открыт/закрыт по правилам ТС-01/02; событие `REFLECTION_MOMENT` в JSONL/логгере содержит только счётчики/коды, без сырого текста.
3. Ошибка внутри `MomentReflection.observe` (monkeypatch) → `Dialogue.turn` завершается успешно, ответ/граф не сломаны, в debug-логе ошибка.
4. Легаси `owner_id=None`: `turn` ведёт себя как в 0.6, гештальтов/`REFLECTION_MOMENT` нет; регрессия 25 — 25/25 baseline.
5. `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`Verifier`/`Realizer`/`Generator`/`intents`/`constructions` (36/175) не изменены; `test_0_5_feature_flag.py`, `test_0_5_construction_nodes.py`, `test_0_5_logs_plan.py` зелёные.
6. Пост-сессионная фаза: в `close_session` порядок — M51 `Reflection.run` → 0.7-сверка/сон до purge → 0.6 purge; см. ТС-04.
**Ожидаемо:** PASS.

---

## ТС-04. Связь с 0.6: чтение `answer_trace` до purge, сохранение purge/каскада
**Цель:** 0.7 читает трассы до purge; purge/каскад 0.6 не сломаны; после close трасс нет, гештальты/сон живы.
**Шаги/проверки (на `MemoryStorage`, `owner_id=uuid4()`):**
1. Прогон хода с неподтверждённым claim → есть узел `answer_trace` и гештальт.
2. `dialogue.close_session()`:
   - `report` (M51) не None; `dialogue.answer_traces == []`; `dialogue.last_answer_trace is None`;
   - узел `answer_trace` этой сессии отсутствует в графе/памяти/сторадже; его `graph_events` удалены;
   - гештальт (закрыт/обновлён по трассе) и событие `dream_replay` (если решение истинно) присутствуют и пережили close;
   - трасса другой сессии того же владельца и трасса другого владельца живы;
   - повторный `close_session()` возвращает тот же `report`, новых узлов/событий не добавляет.
3. Порядок: monkeypatch/хук на `Reflection.run`, `DreamReplay.run`, `purge_answer_traces` фиксирует порядок вызовов `Reflection → 0.7 (до purge) → purge`; внутри 0.7 `list_answer_traces` видит трассу до удаления.
4. `tests/test_0_6_trace_cascade.py` (6 тестов) и `tests/test_0_6_answer_trace_node.py` (9) зелёные; `test_0_6_explanation.py`/`test_0_6_service_filter.py`/`test_0_6_tracing_config.py`/`test_0_6_answer_trace_builder.py` зелёные.
5. `[tracing] retention_days == 7` в `config.toml`/`load_config`; `purge_expired_answer_traces` автоматически не вызывается (monkeypatch/счётчик; в `Dialogue.__init__`/`turn`/`close_session` нет вызова).
6. `owner_id=None` (легаси) `close_session` — поведение 0.6 без гештальтов/сна.
**Ожидаемо:** PASS.

---

## ТС-05. Фон `is_idle`: порог `[sessions]`, явная проверка, без цикла/таймера
**Цель:** фон — только триггер-условие по `SessionMeta`/`SessionRegistry`, не фоновый цикл.
**Шаги/проверки:**
1. `SessionMeta`/`FakeTimeProvider`: `last_activity_at=None` → `is_idle_at` False; активность ровно/меньше `idle_threshold_seconds` → False; больше → True; naive `now`/`last_activity_at` → `ValueError`; `SessionRegistry.idle(now)` возвращает только открытые idle-сессии с порогом из `config.sessions.idle_threshold_seconds` (проверить кастомный порог, например 60 с, и дефолт 1800).
2. `BackgroundTrigger.check(session_meta=…, now=…)`: активная/не-idle → `skipped`; idle без открытых гештальтов → `skipped` (`no_gestalts`); idle + открытые гештальты, но топ-itch ниже `background_min_itch` → `skipped`; idle + гештальты + порог пройден → `DreamReplay` выполнен (событие `dream_replay`), `replayed_sessions` содержит сессию; повторный `check` → `already_replayed`, новых узлов нет.
3. То же через `Dialogue.maybe_background_reflection(now=…)` (с `session_meta`/`registry` и `FakeTimeProvider`); в `Dialogue.turn` фон не вызывается.
4. «Не таймер»: `clock.advance(3600)` без явного `check`/`maybe_background_reflection`/хода → граф/узлы не изменились; нет фоновых потоков (`threading.active_count` не растёт), нет `sleep`/цикла; `NoopBackgroundLoop.tick()` → нули, `run_forever` → `NotImplementedError`, `is_running=False`; `griga/environment/*` не изменён.
5. `[reflection] background_enabled=False`/`enabled=False` → `skipped`, граф не меняется; `[sessions] idle_threshold_seconds` не изменён в `config.toml` (1800.0).
**Ожидаемо:** PASS.

---

## ТС-06. Сон-реплей: решение, трассы, веса/статусы, идемпотентность, без дублирования M51
**Цель:** `DreamReplay` пересматривает веса/статусы по `answer_trace` без генеративной модели, по решению, не дублирует M51.
**Шаги/проверки (на `MemoryStorage`, синтетические `AnswerTrace`/узлы трасс через `AnswerTraceWriter`, реальные рёбра графа):**
1. `supported` claim с `edge_ids`: вес ребра изменился на `dream_supported_boost` (в пределах `[MIN_WEIGHT, MAX_WEIGHT]`), статус `asserted` → `confirmed` при ≥ `dream_min_supported_mentions` (по умолчанию 2 различных трассах); при 1 упоминании статус не меняется, вес меняется.
2. `contradicted` claim: вес уменьшился на `dream_contradiction_penalty`; `metadata.get("validation")` не становится `"conflict"` от сна.
3. `gestalt_review`: открытый гештальт, по которому в трассах есть `supported/soft` по тому же `dedup_key` → закрыт `resolved`; иначе `reviews += 1`, `last_reviewed_at` обновлён, статус открыт.
4. `exclude_edge_ids` (изменённые/созданные M51 в этой сессии) — эти рёбра не тронуты сном; `dream_max_ops` ограничивает число изменений.
5. Идемпотентность: повторный `run(owner_id, session_id)` возвращает тот же `DreamReport`; веса/статусы не меняются второй раз; узел `dream_replay` один; metadata: `kind=="dream_replay"`, `service is True`, `scope=="user"`, `owner_id`, `session_id`, `reason`, `replay_key`, счётчики, `changed_edge_ids`; нет `subject/object/label/text`/имён/лемм.
6. Решение: без открытых гештальтов/без трасс/ниже порога `DreamDecision.should_run` → False, `run(reason="decision")` → `None`, граф не меняется. Явный `Dialogue.sleep_replay()`/`BackgroundTrigger` — по правилу. Никаких таймеров/расписаний.
7. `owner_id=None`/`enabled=False`/`dream_enabled=False` → `None`, граф не меняется.
8. M51 не изменён: `griga/learning/reflection.py`/`episode.py` без диффа; операции M51 те же; `test_0_6_*`, тесты M51/эпизодов зелёные; нет запрещённых токенов grep 0.5 в новых `.py`/`.toml`/тестах.
**Ожидаемо:** PASS.

---

## ТС-07. Частная vs общая: изоляция, общая не читает `user:{id}`, ACL/карантин
**Цель:** частная — в своём `user`-графе; общая — только агрегаты, без чтения пользовательских узлов и без обхода ACL.
**Шаги/проверки:**
1. Частная: владелец A и владелец B на одном `MemoryStorage`; гештальты/сон-реплей A не видят и не меняют узлы/рёбра B; `list_gestalts(graph, owner_id=A)` — только A; `user:{id}` — только свой.
2. `self`/`quarantine`: без `include_self=True`/`include_quarantine=True` гештальты/сон не читают эти слои; при включённом флаге чтение не меняет ACL/не promotes quarantine; запись 0.7 — только `scope="user"`.
3. Общая: сигнатура `GeneralReflection.run(snapshot, *, now=None)` не содержит graph/`owner_id`/storage; `load_aggregate_snapshot` возвращает только узлы `kind=="reflection_aggregate"`, `owner_id is None`, `scope=="global"`; в графе с user/self/quarantine-узлами (в т.ч. spy-узлы, у которых обращение к `metadata` должно падать/фиксироваться, если это user-узел) общая их не читает и не включает в снимок/отчёт.
4. Данные общей: `AggregateDelta`/бакет `reflection_aggregate`/`GeneralReport`/узел `general_reflection` не содержат `owner_id`/`session_id`/UUID узлов/рёбер/`claim_hash`/имён/лемм/текста; `relation_counts` — только коды `RelationType`/`"—"`; `general_reflection` metadata — только числа/коды/`updated_at`.
5. Запись: `record_reflection_aggregate`/`run_general_reflection` создают узлы `scope="global"`, `owner_id=None`, `origin="inferred"`, `service=True` без `ScopeViolationError` (системный безвладельческий контекст); попытка записать `global`+`inferred` из пользовательского графа по-прежнему даёт `ScopeViolationError` (ACL 0.2 не ослаблен); `quarantine` не тронут; `test_0_2_*`, `test_0_4_scope_origin.py` зелёные.
6. `is_service_node` для `reflection_aggregate`/`general_reflection` → True; они не попадают в `Spreader`/`topic_node`/`find_visible_node`/`working_memory`; обычные узлы не фильтруются.
7. Никаких новых таблиц/DDL/миграций; `migrate_0_2.py --check` OK.
**Ожидаемо:** PASS.

---

## ТС-08. Агрегаты: счётчики/коды, накопление, детерминизм
**Цель:** агрегаты реализованы, анонимны, воспроизводимы.
**Шаги/проверки:**
1. `build_aggregate_delta` из тестовых `AnswerTrace`/`MomentReport`/`DreamReport`/закрытых гештальтов даёт ожидаемые счётчики (`claims_*`, `epistemic_*`, `gestalts_*`, `dream_*`, `verdict_counts`, `relation_counts`), без id/имён/текста/`claim_hash`.
2. `AggregateStore.record` дважды с разными дельтами → один бакет `reflection_aggregate_global` (не плодит), счётчики суммируются, `updated_at` меняется (через `TimeProvider`/`now`), `buckets`/структура валидны; `load_aggregate_snapshot` возвращает суммы; `GeneralReflection.run` — `totals`/`ratios` (округление 4)/`top_relation_code` (tie-break лексикографически), при пустом снимке — нули/None, не падает.
3. `run_general_reflection` создаёт/обновляет ровно один глобальный сервисный узел `general_reflection_global`; повторный запуск идемпотентно обновляет; `general_enabled=False` — только отчёт, без записи.
4. В `AggregateDelta`/бакете/`GeneralReport` нет ключей `owner_id`/`session_id`/`user_id`/`text`/`subject`/`object`/`label` и значений-UUID (regex/проверка JSON).
**Ожидаемо:** PASS.

---

## ТС-09. Не таймер: отсутствие расписаний/потоков/скрытых триггеров
**Цель:** ни фон, ни сон, ни гештальты не запускаются по времени/расписанию сами.
**Шаги/проверки:**
1. Статически: в `griga/reflection/*` нет импортов `threading`/`sched`/`asyncio`/`signal`, вызовов `sleep(`/`Timer(`/`schedule`; в `dialogue.py`/`config.py` нет новых планировщиков; `griga/environment/*` без изменений.
2. Рантайм: `FakeTimeProvider.advance(...)` без явных вызовов (`turn`/`close_session`/`sleep_replay`/`maybe_background_reflection`/`check`/`run_general_reflection`) не меняет граф/число узлов/событий; `NoopBackgroundLoop.tick()` → нули; `threading.active_count` не растёт при работе 0.7-методов.
3. `Dialogue.__init__`/`Dialogue.turn` (кроме фазы A по текущей трассе) не вызывают фон/сон/общую/свип retention; `close_session` вызывает 0.7 только в рамках явного закрытия сессии (M51 → 0.7 → purge) и не вызывает `run_general_reflection`/`record_reflection_aggregate`.
4. `test_0_3_no_direct.py` зелёный; allowlist не расширен; в новых модулях/`dialogue.py` нет прямых `datetime.now(`/`time.time(` (кроме существующего allowlist).
**Ожидаемо:** PASS.

---

## ТС-10. Retention и 0.6: `retention_days=7`, purge/каскад, автосвип не включён
**Цель:** retention-решение зафиксировано и не ломает 0.6.
**Шаги/проверки:**
1. `config.toml` `[tracing]`: `enabled=true`, `max_trace_claims=8`, `retention_days=7` — без изменений; `load_config` возвращает те же значения; тесты `test_0_6_tracing_config.py` зелёные.
2. `purge_answer_traces`/`purge_answer_traces_for_user`/`purge_expired_answer_traces` (0.6) не изменены; `purge_expired_answer_traces` в 0.7 автоматически не вызывается (ни `__init__`, ни `turn`, ни `close_session`); автосвип — явный вызов/0.9 (зафиксировано в `22-dasha-report.md`).
3. `test_0_6_trace_cascade.py` (включая `test_close_session_purges_session_traces_after_reflection`) зелёный; после close трассы сессии и их `graph_events` удалены, чужие живы; повторный close идемпотентен.
4. Гештальты/`dream_replay`/глобальные сервисные узлы не удаляются purge'ом трасс (фильтр `kind=="answer_trace"`); после close гештальты владельца остаются.
5. В рабочей БД `answer_trace_total=0`; новых retention-настроек/таблиц нет.
**Ожидаемо:** PASS.

---

## ТС-11. Тесты, статический анализ, миграция
**Шаги/проверки:**
1. Новые файлы 0.7 на месте (7 файлов по §11 контракта) и их test-функции зелёные: `tests/test_0_7_reflection_config.py`, `test_0_7_gestalt_model.py`, `test_0_7_moment_reflection.py`, `test_0_7_background_idle.py`, `test_0_7_dream_replay.py`, `test_0_7_private_general.py`, `test_0_7_two_phase_retention.py`.
2. `pytest -q -o addopts=` → `1333 + новые passed, 0 failed, 0 skipped` (зафиксировать точное число новых test-функций и итог; 0 skipped).
3. `pytest -q -o addopts= -m pg` → `7 passed` (новых pg-тестов 0.7 нет; при недоступности БД — явный skip с фиксацией, не PASS).
4. `pyflakes griga scripts` → ровно 4 известных предупреждения (`griga/learning/forgetting.py:14`, `griga/speech/constructions.py:13`, `griga/speech/generator.py:39`, `scripts/demo_validation.py:14`), новых нет.
5. `scripts/migrate_0_2.py --check` → `CHECK OK` (`violations: []`; info-поля исторических событий не нарушения).
6. `test_0_5_no_llm.py` (grep белый список 3 строки, вне — 0), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_6_*` (6 файлов/48), `test_0_2_*`, `test_0_4_scope_origin.py`, `test_m20_causality.py`, `test_m39_penguins.py` — зелёные.
7. Фиксация ограничений (если есть) — в `22-dasha-report.md`, без выдачи за PASS.
**Ожидаемо:** PASS.

---

## ТС-12. Регрессия 25 и baseline (не перезаписывать)
**Шаги/проверки:**
1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; в легаси нет `answer_trace`/гештальт/dream-узлов (0).
2. `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
3. Хэши baseline-файлов до и после совпадают:
   - `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`;
   - `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`;
   - `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`.
   Любая перезапись — **FAIL**.
**Ожидаемо:** PASS.

---

## ТС-13. Даша 18/6 и «Пользователь» 200/258; рабочая БД не изменилась
**Шаги/проверки (read-only SQL до/после; без временных пользователей в PostgreSQL):**
1. **Даша** (`d4b6fc2d-…`): 18 узлов / 6 рёбер; слои узлов `[('user','legacy',18)]`; слои рёбер `[('session','user',1), ('user','legacy',4), ('user','user',1)]` → 5 `user` / 1 `session`; 4 `legacy` + 2 `user` origin; `answer_trace=0`, `gestalt=0`, `dream_replay=0`, `reflection_aggregate=0`, `general_reflection=0`.
2. **«Пользователь»** (`a4a19732-…`): 200 узлов / 258 рёбер; слои узлов `[('global','system',1), ('user','legacy',199)]`; рёбра: `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`; новые kind = 0; `answer_trace=0`.
3. NULL `scope`/`origin` узлов/рёбер: 0/0; три профиля (`пользователь`, `Саша`, `Даша`); `construction_nodes` 0/0/0; `answer_trace_total=0`; `sessions_total=0`; `temp_users=0`; `user_quotas_count=0`; пул `0/16`; 7 таблиц схемы (новых нет); `graph_events` не вырос (зафиксировать totals до/после, если выполнялся только read-only SQL — идентично).
4. Тесты 0.7 не оставили следов в рабочей БД (только `MemoryStorage`/временные `uuid4()`); при безопасном CLI-прогоне (`/status`,`/history`,`/exit`, 0 ходов) созданные сессия/квота удалены, после — снова 0/0, пул 0/16; `logs/session_*` в `.gitignore`, содержимое не цитируется.
**Ожидаемо:** PASS; любое изменение счётчиков/появление новых kind в рабочей БД — **FAIL**.

---

## ТС-14. SQL-гигиена и миграции
**Шаги/проверки:**
1. `schema.sql` не изменён; новых таблиц/колонок/CHECK нет; `init_schema` идемпотентна; 7 таблиц.
2. `scripts/migrate_0_2.py --check` → `CHECK OK`; `violations: []`.
3. `test_0_4_scope_origin.py` зелёный; все новые узлы тестовых сценариев имеют не-NULL `scope`/`origin` из допустимых множеств (`user/inferred`, `global/inferred`); `metadata["scope"]`/`metadata["origin"]` синхронны колонкам (где применимо).
4. Новые kind-узлы (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) используют существующие `nodes`/`graph_events`; `delete_node`/`delete_graph_events` 0.6 работают (проверено `test_0_6_trace_cascade.py`/TC-04).
**Ожидаемо:** PASS.

---

## ТС-15. Документы и git-гигиена
**Шаги/проверки:**
1. В `bug-reports/phase0-07/`: `00-source-plan-0.7.md`, `01-brief-stepa.md` (не перезаписаны, хэши/содержимое прежние), `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; позже `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md`.
2. `foundation`; `HEAD` — коммит 0.6 `b1059cf` (или новый коммит 0.7 только по команде лида; архитектор/Даша коммитов не делают); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
3. `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался и не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline/`30-regression-realizer.json` не изменены; код/тесты/конфиги/`docs/` не правились Дашей; ADR 0.2–0.7 — за пользователем (отсутствие текста ADR 0.7 не блокирует приёмку).
**Ожидаемо:** PASS.

---

## Сводная таблица приёмки (заполняет Даша)

| ТС | Название | Статус (PASS/FAIL) | Сценарий/команда | Факт | Ограничения |
|---|---|---|---|---|---|
| ТС-01 | Гештальты: тип/слой/metadata/легаси | | | | |
| ТС-02 | Открытие/закрытие/дедуп/лимит/зуд/приоритет/не таймер | | | | |
| ТС-03 | Двухфазность и неизменность 0.4–0.6 | | | | |
| ТС-04 | Чтение `answer_trace` до purge, purge/каскад | | | | |
| ТС-05 | Фон `is_idle` без цикла/таймера | | | | |
| ТС-06 | Сон-реплей без дублирования M51 | | | | |
| ТС-07 | Частная/общая, общая не читает `user:{id}`, ACL/карантин | | | | |
| ТС-08 | Агрегаты: счётчики/коды, накопление | | | | |
| ТС-09 | Не таймер: нет расписаний/потоков | | | | |
| ТС-10 | Retention `7`/purge 0.6/автосвип выкл | | | | |
| ТС-11 | Тесты/`pyflakes`/`migrate --check` | | | | |
| ТС-12 | Регрессия 25/baseline не перезаписан | | | | |
| ТС-13 | Даша 18/6, «Пользователь» 200/258, БД 0 | | | | |
| ТС-14 | SQL-гигиена/миграции | | | | |
| ТС-15 | Документы/git-гигиена | | | | |

**Критерий приёмки:** ТС-01…ТС-15 — **PASS (15 из 15), FAIL — 0**; ограничения (если есть) зафиксированы в `22-dasha-report.md` и не являются FAIL, если не нарушают DoD `10-stepa-plan.md`/`11-0-7-contract.md`. При FAIL — описание воспроизведения, шаг, ожидание/факт, передача Антону/Стёпе; без правки кода Дашей.
