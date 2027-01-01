# 21-dasha-scenarios.md — Формальные сценарии приёмки блока 0.7 (Даша)

- **Дата:** 01.01.2027. **Роль:** Даша, тестировщик Griga AGI.
- **Репозиторий / ветка / HEAD:** `H:\GRISHA\griga-v01`; `foundation`, HEAD `b1059cf` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `00-source-plan-0.7.md`, `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (ТС-01…ТС-15), `20-anton-report.md`, код/тесты 0.7 на HEAD + рабочие изменения.
- **Окружение прогона:** Windows PowerShell 5.1, из корня `H:\GRISHA\griga-v01`, `.\.venv\Scripts\python.exe` (Python 3.10.11, pytest 9.1.1).
- **Изоляция и безопасность:**
  - все записывающие проверки 0.7 — только `MemoryStorage`/`pytest` (временные `owner_id=uuid4()`), плюс штатные `[pg]`-тесты с самоочисткой;
  - профиль «Даша» (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) — только read-only SQL; CLI-сессия в профиле Даши не запускается;
  - живая открытая CLI-сессия пользователя `d9bc30c6…` в рабочей БД не изменяется, не закрывается и не удаляется;
  - до/после всех проверок снимается read-only SQL-снимок рабочей БД; он должен совпасть побитово (хэш JSON-снимка);
  - сырые личные тексты из БД/логов в отчёт не копируются: только счётчики, id/хэши, схемы, длины/структуры.
- **Обозначения:** `PASS` — все шаги ТС воспроизводимо выполнены; `FAIL` — хотя бы один шаг не выполнен/расходится с ожиданием; `skip` — не проверено (не считается PASS).
- **Общие команды:**
  - полный прогон: `.\.venv\Scripts\python.exe -m pytest -q -o addopts=`;
  - новые 0.7: `.\.venv\Scripts\python.exe -m pytest -q -o addopts= tests/test_0_7_*.py` (в PowerShell список файлов передаётся через `Get-ChildItem`);
  - `[pg]`: `.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg`;
  - `pyflakes`: `.\.venv\Scripts\python.exe -m pyflakes griga scripts`;
  - миграция: `.\.venv\Scripts\python.exe scripts\migrate_0_2.py --check`;
  - baseline: `.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check`;
  - `--check` 0.1: `bug-reports\phase0-01\tools\{map_llm_traces,triage_debt,collect_dead_code}.py --check`;
  - grep 0.5: `git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml`.

---

## ТС-01. Гештальты: тип, слой, metadata, отсутствие текста, легаси

**Цель:** гештальт — `NodeType.EVENT` + `kind="gestalt"`, личный `user`-слой, `service=False`, без DDL/новых `NodeType` и без текста.

**Шаги:**
1. На `MemoryStorage`, `owner_id=uuid4()` вызвать `open_gestalt(...)`/сделать ход с неподтверждённым claim.
2. Проверить узел: `node_type is NodeType.EVENT`; `metadata["schema"]=="griga.gestalt.v1"`; `kind=="gestalt"`; `source=="gestalt"`; `service is False`; `owner_id`; `scope=="user"`; `origin=="inferred"`; `name=="gestalt_<16hex>"`; наличие всех обязательных ключей metadata §3 `11-0-7-contract.md` (`gestalt_id`, `dedup_key`, `status`, `claim_hashes`, `edge_ids`, `node_ids`, `relation`, `source_kind`, `tension`, `occurrences`, `last_seen_ref`, `turn_id`, `opened_at`, `last_seen_at`, `closed_at`, `closed_reason`, `reviews`, `last_reviewed_at`).
3. Проверить JSON metadata: нет `subject`/`object`/`label`/`text`, слов тестовой реплики/имён узлов/лемм; значение `dedup_key`/имя — opaque.
4. Проверить `owner_id=None` (легаси `Dialogue` без владельца) и `ReflectionConfig(enabled=False)`: гештальт не создаётся; в легаси нет `answer_trace`/`gestalt`/`dream_replay`-узлов, ответ как в 0.6.
5. Проверить `NodeType` (значения не расширены), `schema.sql`/таблицы (7 таблиц, без новых DDL/миграций), `griga/tracing/marks.py` не изменён.
6. `is_service_node(gestalt_node) is False`; `"gestalt" not in SERVICE_NODE_KINDS`; `tests/test_0_6_service_filter.py` зелёный.

**Ожидаемый результат:** все проверки истинны; новые kind в рабочей БД не появляются; легаси- и disabled-контуры — no-op.

**Команды/тесты:** `tests/test_0_7_gestalt_model.py` (`test_open_gestalt_node_fields_and_no_text`, `test_gestalt_metadata_roundtrip_and_validation`, `test_open_gestalt_skipped_without_owner_or_disabled`, `test_service_filter_and_marks_unchanged`), `tests/test_0_7_moment_reflection.py` (`test_legacy_without_owner_is_noop_and_no_log`, `test_disabled_reflection_is_noop`), `tests/test_0_6_service_filter.py`; статическая проверка `git diff --name-only`.

**Критерий PASS:** выполнены все п.1–6, расхождений нет.

---

## ТС-02. Гештальты: открытие/закрытие/дедупликация/лимит/«зуд»/приоритет/«не таймер»

**Цель:** жизненный цикл и приоритет детерминированы, без генеративной модели и без таймера.

**Шаги:**
1. **Открытие по трассе:** для каждого verdict из `unsupported/contradicted/unverified/dropped` (и `dropped=True`) `apply_trace_to_gestalts` открывает гештальт `source_kind="answer_trace"`; граничный `has_unsupported=True` без claims открывает один с `fallback_code=unsupported:<intent>`.
2. **Дедуп/двойной счёт:** повтор того же `dedup_key` в другом ходе/сессии → тот же узел, `len(list_gestalts)` не растёт, `occurrences`/`tension` увеличиваются; повтор с тем же `last_seen_ref="<session>:<turn>"` счётчики не меняет.
3. **Закрытие/переоткрытие:** claim `supported` и `soft` по тому же `dedup_key` → `status="closed"`, `closed_reason="resolved"`, `closed_at` ISO; закрытый узел при повторном unsupported переоткрывается (`status="open"`, `closed_at/closed_reason=None`, `occurrences += 1`, `tension += 1.0`) без создания дубля.
4. **M51:** `ReflectionReport` с `conflict_triple` открывает гештальт `source_kind="reflection"`; `modified` с `repeat`/`conflict_slot` и `after_status="confirmed"` закрывает связанный гештальт `closed_reason="confirmed"`.
5. **Лимит:** `max_open_gestalts=2`: создать A, B, затем C (новый `dedup_key`) → C не создаётся, возврат `capped`/лог-счётчик; существующий A усиливается. Дополнительно проверить сценарий переоткрытия закрытого гештальта при уже достигнутом лимите (A открыт, B открыт→закрыт, C открыт, затем переоткрытие B) — число открытых не должно превышать `max_open_gestalts`.
6. **«Зуд»/приоритет:** `itch_score` = `tension*w1 + min(occurrences,12)*w2 + min(age_hours,cap)*w3`, растёт от `occurrences` и `now - opened_at`, ограничен `itch_age_cap_hours` (168), не зависит от часов вне формулы; `decide_priority` сортирует по `(-itch, opened_at, gestalt_id)`; `should_act`/`should_run_dream` ложны без открытых/трасс/ниже `priority_threshold`; naive `now` → `ValueError("now must be timezone-aware")`.
7. **Не Spreader:** гештальт без рёбер/seed не активируется `Spreader`; `Dialogue.activation_state` (по именам узлов) и ответы не меняются от наличия гештальта; `tests/test_spreader.py`, `tests/test_m50_*.py`, `tests/test_0_6_service_filter.py` зелёные.
8. **Не таймер:** `FakeTimeProvider.advance(...)` без явного вызова не меняет граф; в `griga/reflection/*` нет потоков/`sleep`/таймеров/планировщика.

**Ожидаемый результат:** п.1–4, 6–8 — PASS; п.5 — базовый лимит и переоткрытие без дубля работают, но проверить, что лимит не обходится переоткрытием и что `capped` фиксируется счётчиком/логом.

**Команды/тесты:** `tests/test_0_7_gestalt_model.py` (`test_open_gestalt_dedup_and_double_count_guard`, `test_open_gestalt_limit_and_reopen_closed`, `test_close_gestalt_variants_and_idempotency`, `test_itch_score_formula_bounds_and_awareness`, `test_decide_priority_sorting_and_tie_break`, `test_should_act_and_should_run_dream_boundaries`, `test_spreader_does_not_activate_gestalt_without_edges`, `test_apply_trace_and_purge_gestalts_for_user`), `tests/test_0_7_moment_reflection.py` (`test_phase_a_turn_opens_gestalt_and_logs_without_text`, `test_supported_claim_closes_same_dedup_key_resolved`, `test_has_unsupported_without_claims_opens_fallback_gestalt`), `tests/test_0_7_background_idle.py::test_not_timer_clock_advance_alone_changes_nothing`; ручные MemoryStorage-проверки всех verdict, M51 и лимита/переоткрытия.

**Критерий PASS:** все пункты, включая п.5, выполнены буквально; частичное выполнение п.5 = FAIL.

---

## ТС-03. Двухфазность: фаза A в `Dialogue.turn` и неизменность контракта 0.4–0.6

**Цель:** короткая рефлексия встроена после `_record_answer_trace`, не ломая `Dialogue.turn`/`TurnResult`/0.4–0.6.

**Шаги:**
1. `inspect.signature(Dialogue.turn)` → `["self","text"]`; `TurnResult.__dataclass_fields__["answer_trace"].default is None`; набор полей `TurnResult` совпадает с 0.6 (17 полей из теста).
2. Ход с `owner_id` и неподтверждённым claim → `turn.answer_trace` есть, гештальт открыт; событие `REFLECTION_MOMENT` в логгере содержит только `opened/updated/closed/skipped/reason`, без сырого текста.
3. Ошибка внутри `MomentReflection.observe` (monkeypatch) → `Dialogue.turn` успешен, ответ/граф не сломаны, событие не эмитится, ошибка уходит в debug.
4. Легаси `owner_id=None`: `turn` как в 0.6, гештальтов/dream/`REFLECTION_MOMENT` нет; регрессия 25 — 25/25 baseline.
5. `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`Verifier`/`Realizer`/`Generator`/`intents`/`constructions` (36/175) не изменены; `test_0_5_feature_flag.py`, `test_0_5_construction_nodes.py`, `test_0_5_logs_plan.py` зелёные.
6. Пост-сессионная фаза в `close_session`: порядок M51 `Reflection.run` → 0.7-сверка/сон до purge → 0.6 purge (см. ТС-04).

**Ожидаемый результат:** всё истинно; контракт 0.4–0.6 не изменён.

**Команды/тесты:** `tests/test_0_7_moment_reflection.py` (все 8), `tests/test_0_5_feature_flag.py`, `tests/test_0_5_construction_nodes.py` (175/36), `tests/test_0_5_logs_plan.py`, регрессия 25; `git diff --name-only`.

**Критерий PASS:** все шаги выполнены, расхождений нет.

---

## ТС-04. Связь с 0.6: чтение `answer_trace` до purge, сохранение purge/каскада

**Цель:** 0.7 читает трассы до purge; purge/каскад 0.6 не сломаны; после close трасс нет, гештальты/сон живы.

**Шаги:**
1. Ход с неподтверждённым claim на `MemoryStorage`, `owner_id=uuid4()` → есть узел `answer_trace` и гештальт.
2. `close_session()`:
   - `report` (M51) не None; `dialogue.answer_traces == []`; `last_answer_trace is None`;
   - узел `answer_trace` этой сессии отсутствует в графе/памяти/сторадже; его `graph_events` удалены;
   - гештальт и событие `dream_replay` живы; трассы другой сессии того же владельца и другого владельца живы;
   - повторный `close_session()` возвращает тот же `report`, новых узлов/событий не создаёт.
3. Порядок вызовов (monkeypatch): `Reflection → list_answer_traces (видит трассу до удаления) → DreamReplay → purge_answer_traces`.
4. `test_0_6_trace_cascade.py` (6) + `test_0_6_answer_trace_node.py` (9) + `test_0_6_explanation.py` + `test_0_6_service_filter.py` + `test_0_6_tracing_config.py` + `test_0_6_answer_trace_builder.py` зелёные (всего 48 тестов 0.6).
5. `[tracing] retention_days == 7` в `config.toml`/`load_config`; `purge_expired_answer_traces` автоматически не вызывается (monkeypatch/счётчик).
6. `owner_id=None` (легаси) `close_session` — как в 0.6, без гештальтов/сна.

**Ожидаемый результат:** все проверки истинны; порядок и каскад сохранены.

**Команды/тесты:** `tests/test_0_7_two_phase_retention.py` (3), `tests/test_0_6_*.py` (6 файлов, 48 тестов).

**Критерий PASS:** все пункты выполнены.

---

## ТС-05. Фон `is_idle`: порог `[sessions]`, явная проверка, без цикла/таймера

**Цель:** фон — только триггер-условие по `SessionMeta`/`SessionRegistry`, не фоновый цикл.

**Шаги:**
1. `SessionMeta.is_idle_at`/`FakeTimeProvider`: `last_activity_at=None` → False; активность ровно/меньше порога → False; больше → True; naive `now` → `ValueError("now must be timezone-aware")`. `SessionRegistry.idle(now)` возвращает только открытые idle-сессии с порогом из `config.sessions.idle_threshold_seconds`; проверить кастомный порог 60 с и дефолт 1800.0 с.
2. `BackgroundTrigger.check(session_meta=…, now=…)`: active/not-idle → `skipped`; idle без открытых гештальтов → `skipped` (`no_gestalts`); idle + открытые гештальты, топ-itch ниже `background_min_itch` → `skipped` (`below_threshold`); idle + гештальты + порог пройден → `DreamReplay` выполнен (событие `dream_replay`), `replayed_sessions` содержит сессию; повторный `check` → `already_replayed`, новых узлов нет; путь через `registry.idle`.
3. `Dialogue.maybe_background_reflection(now=…)` с `session_meta`/`registry` и `FakeTimeProvider`; в `Dialogue.turn` фон не вызывается.
4. «Не таймер»: `clock.advance(3600)` без явного вызова не меняет граф/узлы/события; `threading.active_count` не растёт; `NoopBackgroundLoop.tick()` → нули, `run_forever` → `NotImplementedError`, `is_running=False`; `griga/environment/*` не изменён.
5. `[reflection] background_enabled=False`/`enabled=False` → `skipped`, граф не меняется; `[sessions] idle_threshold_seconds` в `config.toml` = 1800.0 (не изменён).

**Ожидаемый результат:** все проверки истинны; фонового цикла/потоков/таймеров нет.

**Команды/тесты:** `tests/test_0_7_background_idle.py` (9), `tests/test_0_7_reflection_config.py::test_config_toml_has_reflection_section_and_keeps_old_sections`, статический grep `threading/sched/asyncio/signal/sleep(/Timer(/schedule` в `griga/reflection/*.py`.

**Критерий PASS:** все шаги выполнены.

---

## ТС-06. Сон-реплей: решение, трассы, веса/статусы, идемпотентность, без дублирования M51

**Цель:** `DreamReplay` пересматривает веса/статусы по `answer_trace` без генеративной модели, по решению, не дублирует M51.

**Шаги:**
1. `supported` claim с `edge_ids`: вес меняется на `dream_supported_boost` (clamp `[MIN_WEIGHT, MAX_WEIGHT]`), статус `asserted → confirmed` при ≥ `dream_min_supported_mentions` (2) различных трассах; при 1 упоминании статус не меняется, вес меняется.
2. `contradicted` claim: вес уменьшается на `dream_contradiction_penalty`; `metadata.get("validation")` не становится `"conflict"` от сна.
3. `gestalt_review`: открытый гештальт с `supported/soft` по тому же `dedup_key` закрывается `resolved`; иначе `reviews += 1`, `last_reviewed_at` обновлён, статус остаётся `open`.
4. `exclude_edge_ids` (изменённые/созданные M51 в этой сессии) не затрагиваются; `dream_max_ops` ограничивает число изменений; исключение рёбер M51 автоматически по узлу `kind="reflection"`.
5. Идемпотентность: повторный `run(owner_id, session_id)` возвращает тот же `DreamReport`; веса/статусы не меняются второй раз; узел `dream_replay` один; metadata: `schema/kind/service is True/scope=user/owner_id/session_id/reason/replay_key/счётчики/changed_edge_ids`, без `subject/object/label/text`/имён/лемм.
6. Решение: без открытых гештальтов/без трасс/ниже порога `DreamDecision.should_run` → False, `run(reason="decision")` → None, граф не меняется; явный `Dialogue.sleep_replay()` и `BackgroundTrigger` работают по правилу; таймеров нет.
7. `owner_id=None`/`enabled=False`/`dream_enabled=False` → None, граф не меняется.
8. M51 не изменён: `griga/learning/reflection.py`/`episode.py` без диффа; операции M51 те же; `test_0_6_*`, тесты M51/эпизодов зелёные; grep 0.5 в новых `.py`/`.toml`/тестах — 0 вне белого списка.

**Ожидаемый результат:** все проверки истинны; `dream_max_ops` трактуется по контракту §5.1 (ops — изменения рёбер); при выявлении расхождения фиксируется как ограничение/дефект.

**Команды/тесты:** `tests/test_0_7_dream_replay.py` (8), ручная проверка `Dialogue.sleep_replay`, `tests/test_0_7_private_general.py::test_private_isolation_between_owners_and_scope_layers`, `tests/test_0_7_two_phase_retention.py`.

**Критерий PASS:** все пункты выполнены в трактовке `11-0-7-contract.md` §5.1; явные отклонения фиксируются.

---

## ТС-07. Частная vs общая: изоляция, общая не читает `user:{id}`, ACL/карантин

**Цель:** частная — в своём `user`-графе; общая — только агрегаты, без чтения пользовательских узлов и без обхода ACL.

**Шаги:**
1. Владельцы A и B на одном `MemoryStorage`: гештальты/сон A не видят и не меняют узлы/рёбра B; `list_gestalts(graph, owner_id=A)` — только A; `user:{id}` — только свой.
2. `self`/`quarantine`: без флагов не читаются; при включённом флаге чтение не меняет ACL/не promotes quarantine; запись 0.7 — только `scope="user"` (кроме глобальных сервисных узлов).
3. Общая: `inspect.signature(GeneralReflection.run)` — только `self, snapshot, now` (без graph/owner_id/storage); `load_aggregate_snapshot` читает только `kind="reflection_aggregate"`, `owner_id is None`, `scope="global"`; spy-узлы user/self/quarantine с падающим `metadata` не читаются.
4. Данные общей: `AggregateDelta`/бакет `reflection_aggregate`/`GeneralReport`/узел `general_reflection` не содержат персональных значений `owner_id`/`session_id`/UUID узлов/рёбер/`claim_hash`/имён/лемм/текста; `relation_counts` — только коды `RelationType`/`"—"`; зафиксировать служебные ключи metadata (в т.ч. `owner_id: None` по §7 контракта) как ограничение, если они есть.
5. Запись: `record_reflection_aggregate`/`run_general_reflection` создают узлы `scope="global"`, `owner_id=None`, `origin="inferred"`, `service=True` без `ScopeViolationError`; запись `global`+`inferred` из пользовательского графа по-прежнему `ScopeViolationError`; `quarantine` не тронут; `test_0_2_*`, `test_0_4_scope_origin.py` зелёные.
6. `is_service_node` для `reflection_aggregate`/`general_reflection` → True; они не попадают в `Spreader`/`topic_node`/`find_visible_node`/`working_memory`; обычные узлы не фильтруются.
7. Новых таблиц/DDL/миграций нет; `migrate_0_2.py --check` OK.

**Ожидаемый результат:** все проверки истинны; персональные данные/ACL не нарушены.

**Команды/тесты:** `tests/test_0_7_private_general.py` (7), `tests/test_0_2_*.py`, `tests/test_0_4_scope_origin.py`, `tests/test_0_6_service_filter.py`, `scripts/migrate_0_2.py --check`.

**Критерий PASS:** все пункты выполнены; служебные `None`-поля metadata фиксируются как ограничение, не нарушающее DoD/контракт.

---

## ТС-08. Агрегаты: счётчики/коды, накопление, детерминизм

**Цель:** агрегаты реализованы, анонимны, воспроизводимы.

**Шаги:**
1. `build_aggregate_delta` из тестовых `AnswerTrace`/`MomentReport`/`DreamReport`/закрытых гештальтов даёт ожидаемые счётчики (`claims_*`, `epistemic_*`, `gestalts_*`, `dream_*`, `verdict_counts`, `relation_counts`) без id/имён/текста/`claim_hash`.
2. `AggregateStore.record` дважды с разными дельтами → один бакет `reflection_aggregate_global`, счётчики суммируются, `updated_at` меняется через `now`/`TimeProvider`; `load_aggregate_snapshot` возвращает суммы; `GeneralReflection.run` — `totals`/`ratios` (округление 4)/`top_relation_code` (tie-break лексикографически); пустой снимок → нули/None, не падает.
3. `run_general_reflection` создаёт/обновляет ровно один глобальный сервисный узел `general_reflection_global`; повторный запуск идемпотентно обновляет; `general_enabled=False` — только отчёт без записи.
4. В `AggregateDelta`/бакете/`GeneralReport` нет значений `owner_id`/`session_id`/`user_id`/UUID/`text`/`subject`/`object`/`label`/`claim_hash`; проверить metadata-ключи и зафиксировать служебные `owner_id: None`/`scope`/`origin` как ограничение по контракту.

**Ожидаемый результат:** все проверки истинны.

**Команды/тесты:** `tests/test_0_7_private_general.py` (`test_build_aggregate_delta_counts_and_anonymity`, `test_general_reflection_signature_and_snapshot_rules`, `test_aggregate_store_record_merge_and_spy_nodes_not_read`, `test_run_general_reflection_writes_service_node_and_respects_flag`, `test_reflection_aggregate_delta_is_pure_and_contains_no_ids`).

**Критерий PASS:** все пункты выполнены.

---

## ТС-09. Не таймер: отсутствие расписаний/потоков/скрытых триггеров

**Цель:** ни фон, ни сон, ни гештальты не запускаются по времени/расписанию сами.

**Шаги:**
1. Статически: в `griga/reflection/*` нет импортов `threading`/`sched`/`asyncio`/`signal`, вызовов `sleep(`/`Timer(`/`schedule`; в `dialogue.py`/`config.py` нет новых планировщиков; `griga/environment/*` без изменений.
2. Рантайм: `FakeTimeProvider.advance(...)` без явных вызовов не меняет граф/число узлов/событий; `NoopBackgroundLoop.tick()` → нули; `threading.active_count` не растёт при работе 0.7-методов.
3. `Dialogue.__init__`/`Dialogue.turn` не вызывают фон/сон/общую/свип retention; `close_session` вызывает 0.7 только в рамках явного закрытия (M51 → 0.7 → purge) и не вызывает `run_general_reflection`/`record_reflection_aggregate`.
4. `test_0_3_no_direct.py` зелёный; allowlist не расширен; в новых модулях/`dialogue.py` нет прямых `datetime.now(`/`time.time(`.

**Ожидаемый результат:** все проверки истинны.

**Команды/тесты:** статический grep по `griga/reflection/*.py`; `tests/test_0_7_background_idle.py::test_not_timer_clock_advance_alone_changes_nothing`, `::test_no_threads_or_sleep_and_noop_loop_unchanged`; `tests/test_0_3_no_direct.py`; grep `maybe_background_reflection|sleep_replay|general_reflection|purge_expired` по `dialogue.py`; `git diff --name-only`.

**Критерий PASS:** все проверки истинны.

---

## ТС-10. Retention и 0.6: `retention_days=7`, purge/каскад, автосвип не включён

**Цель:** retention-решение зафиксировано и не ломает 0.6.

**Шаги:**
1. `config.toml` `[tracing]`: `enabled=true`, `max_trace_claims=8`, `retention_days=7` без изменений; `load_config` возвращает те же значения; `test_0_6_tracing_config.py` зелёный.
2. `purge_answer_traces`/`purge_answer_traces_for_user`/`purge_expired_answer_traces` (0.6) не изменены (`git diff` пуст); `purge_expired_answer_traces` автоматически не вызывается в `__init__`/`turn`/`close_session`.
3. `test_0_6_trace_cascade.py` (включая `test_close_session_purges_session_traces_after_reflection`) зелёный; после close трассы сессии и их `graph_events` удалены, чужие живы; повторный close идемпотентен.
4. Гештальты/`dream_replay`/глобальные сервисные узлы не удаляются purge'ом трасс (фильтр по `kind=="answer_trace"`); после close гештальты владельца остаются.
5. Выполнить read-only SQL-сверку рабочей БД: зафиксировать `answer_trace_total`, новые retention-настройки/таблицы; при наличии pre-existing открытой CLI-сессии пользователя (см. ТС-13) зафиксировать это как внешнее отклонение, а не как результат 0.7.

**Ожидаемый результат:** настройки/код 0.6 не изменены, автосвипа нет, purge/каскад работают. Буквальное `answer_trace_total=0` может не выполняться из-за pre-existing сессии — фиксируется с доказательством, что 0.7-тесты её не создавали и SQL-снимок до/после совпал.

**Команды/тесты:** `tests/test_0_7_two_phase_retention.py::test_retention_days_unchanged_and_no_automatic_sweep`, `tests/test_0_6_tracing_config.py`, `tests/test_0_6_trace_cascade.py`; `git diff -- griga/tracing config.toml`; SQL-снимок.

**Критерий PASS:** настройки/код 0.6 не изменены, автосвипа нет, purge/каскад зелёные; внешнее отклонение рабочей БД задокументировано и не связано с 0.7.

---

## ТС-11. Тесты, статический анализ, миграция

**Шаги:**
1. Новые файлы 0.7 на месте (7 файлов по §11 контракта), собрать количество test-функций/пунктов.
2. Полный `pytest -q -o addopts=` → `1333 + новые passed, 0 failed, 0 skipped`; зафиксировать точные числа.
3. `pytest -q -o addopts= -m pg` → `7 passed`; при недоступности БД — явный skip с фиксацией (не PASS).
4. `pyflakes griga scripts` → ровно 4 известных предупреждения.
5. `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations: []`.
6. `test_0_5_no_llm.py` (3 строки белого списка, вне — 0), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_6_*` (6 файлов/48), `test_0_2_*`, `test_0_4_scope_origin.py`, `test_m20_causality.py`, `test_m39_penguins.py` — зелёные.
7. `capture_regression_baseline.py --check` и все `--check` 0.1 — OK (см. ТС-12).

**Ожидаемый результат:** все команды зелёные, числа совпадают с ожидаемыми.

**Команды:** см. «Общие команды»; плюс `pytest --collect-only -q` для подсчёта.

**Критерий PASS:** все проверки выполнены без skip и без новых предупреждений/ошибок.

---

## ТС-12. Регрессия 25 и baseline (не перезаписывать)

**Шаги:**
1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → все зелёные; `capture_regression_baseline.py --check` → `total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`, `construction_id != "fallback"`, `turn.plan is not None`; в легаси 0 новых узлов (`answer_trace`/`gestalt`/`dream_replay`).
2. `capture_regression_baseline.py --check` → `CHECK OK`.
3. Хэши baseline-файлов до/после совпадают:
   - `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`;
   - `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`;
   - `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`.
   Любая перезапись — FAIL.

**Ожидаемый результат:** 25/25, `failed=0`, sha baseline, хэши файлов неизменны.

**Критерий PASS:** все проверки выполнены и хэши совпали.

---

## ТС-13. Даша 18/6 и «Пользователь» 200/258; рабочая БД не изменилась

**Шаги (read-only SQL до/после; без временных пользователей в PostgreSQL; `[pg]`-тесты с самоочисткой допускаются отдельным прогоном):**
1. Снять SQL-снимок рабочей БД до проверок (пользователи, узлы/рёбра и слои по профилям, kind-счётчики, NULL scope/origin, totals, sessions, user_quotas, resource_pool, таблицы, graph_events). Хэш снимка зафиксировать.
2. **Даша** (`d4b6fc2d-…`): 18 узлов / 6 рёбер; node layers `[('user','legacy',18)]`; edge layers `[('session','user',1),('user','legacy',4),('user','user',1)]` → 5 user / 1 session; 4 legacy + 2 user origin; `answer_trace/gestalt/dream_replay/reflection_aggregate/general_reflection=0`; construction 0.
3. **«Пользователь»** (`a4a19732-…`): проверить фактическое состояние; по брифу/20 §3.8 ожидается 203/258 из-за pre-existing CLI-сессии `d9bc30c6…` (3 `answer_trace`, 1 quarantine-ребро, 10 `graph_events` id 2973–2982, `sessions_total=1`, квота/пул 1/16), а не 200/258 из 0.6-эталона. Зафиксировать, что это не результат тестов 0.7.
4. NULL `scope`/`origin` узлов/рёбер: 0/0; три профиля (`пользователь`, `Саша`, `Даша`); construction 0/0/0; `answer_trace_total` (3 pre-existing); `sessions_total=1` (pre-existing); `temp_users=0`; `user_quotas_count=1`; пул 1/16; 7 таблиц; `graph_events_total`/nodes/edges totals.
5. Проверить, что тесты 0.7 не оставили следов: все 0.7-тесты — только `MemoryStorage`/`uuid4()`; после прогона pytest/`[pg]`/статических проверок снять SQL-снимок после и сравнить хэш с исходным (должен совпасть побитово). Живую сессию не удалять, не закрывать, не менять.
6. Если выполнялся безопасный CLI-прогон — только `/status`,`/history`,`/exit` (0 ходов) с очисткой созданных сессии/квоты; в этой приёмке CLI-прогон не требуется; `logs/session_*` в `.gitignore`, содержимое не цитируется.

**Ожидаемый результат:** Даша 18/6 неизменна; новые kind 0.7 = 0; `gestalt/dream_replay/reflection_aggregate/general_reflection = 0`; SQL-снимок до/после совпадает; живая сессия пользователя не тронута; расхождение с 0.6-эталоном 200/258 объяснено pre-existing сессией.

**Критерий PASS:** выполнены все условия выше; любое изменение счётчиков из-за 0.7/тестов — FAIL; внешняя pre-existing сессия фиксируется как ограничение с доказательством.

---

## ТС-14. SQL-гигиена и миграции

**Шаги:**
1. `schema.sql` не изменён (`git diff` пуст); новых таблиц/колонок/CHECK нет; 7 таблиц в БД; `init_schema` идемпотентна (подтверждается `[pg]`-тестом `test_pg_schema_idempotent_and_session_survives_restart`).
2. `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations: []`.
3. `test_0_4_scope_origin.py` зелёный; новые узлы тестовых сценариев имеют не-NULL `scope`/`origin` (`user/inferred`, `global/inferred`); `metadata["scope"]`/`metadata["origin"]` синхронны колонкам (где применимо).
4. Новые kind (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) используют существующие `nodes`/`graph_events`; `delete_node`/`delete_graph_events` 0.6 работают (подтверждается `test_0_6_trace_cascade.py` и ТС-04).

**Ожидаемый результат:** все проверки истинны.

**Критерий PASS:** все пункты выполнены.

---

## ТС-15. Документы и git-гигиена

**Шаги:**
1. В `bug-reports/phase0-07/` присутствуют `00-source-plan-0.7.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, создаваемые `21-dasha-scenarios.md`, `22-dasha-report.md`; `99-final-report.md` отсутствует (создаёт архитектор). Хэши `00/01/10/11/12/13/20` до/после работы Даши совпадают.
2. `foundation`; `HEAD` = `b1059cf` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
3. `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не изменялся (SQL-сверка через штатный `load_dotenv()` без вывода значений); `logs/`/`*.jsonl` в `.gitignore`; baseline/`30-regression-realizer.json` не изменены; код/тесты/конфиги/`docs/` не правились Дашей; ADR 0.2–0.7 — за пользователем (отсутствие ADR 0.7 не блокирует приёмку); коммитов/стейджа нет.
4. `git status --short` содержит только исходные изменения Антона/пользователя (17 D, `config.toml`, `griga/config.py`, `griga/dialogue.py`, untracked `griga/reflection/`, 7 `tests/test_0_7_*.py`, `bug-reports/phase0-07/`, личный txt) и не содержит следов правок Даши, кроме `21/22`.

**Ожидаемый результат:** все проверки истинны.

**Критерий PASS:** все пункты выполнены.
