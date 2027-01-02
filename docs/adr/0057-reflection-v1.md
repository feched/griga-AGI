# ADR-057: Рефлексия v1: гештальты, фон, сон-реплей, частная и общая (блок 0.7)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-003, ADR-005, ADR-050, ADR-051, ADR-052, ADR-053, ADR-054, ADR-056, ADR-058, ADR-059;
блок 0.7 — `bug-reports/phase0-07/12-adr-input.md`, `11-0-7-contract.md`, `99-final-report.md`;
pre-Phase 1 — `bug-reports/pre-phase1/99-final-report.md` (CLI `/reflect`);
код — `griga/reflection/{models,gestalt,moment,dream,background,aggregates}.py`, `griga/dialogue.py`, `griga/config.py`, `config.toml`, `griga/interfaces/{reflect_cli,cli,agent}.py`;
тесты — `tests/test_0_7_{reflection_config,gestalt_model,moment_reflection,background_idle,dream_replay,private_general,two_phase_retention}.py`, `tests/test_pre1_reflect_cli.py`

## Контекст

Рефлексия v0 (M51, ADR-051) пересматривала граф только пост-сессионно, по журналу эпизода, пятью детерминированными операциями (`repeat`, `conflict_triple`, `conflict_slot`, `reaction`, `is_a_closure`) и писала узел-событие `kind="reflection"` без генеративной модели. К блоку 0.7 уже существовали:

- `AnswerTrace`/`TraceClaim` с вердиктами, эпистемикой и хэшами (0.6), purge трасс в `close_session` и `retention_days=7`;
- `SessionMeta.is_idle_at`/`SessionRegistry.idle` и порог `[sessions] idle_threshold_seconds=1800` (0.3);
- заготовки `Environment`/`BackgroundLoop` (`ManualEnvironment`, `NoopBackgroundLoop`, без цикла/потоков) и JSONL-логи (0.4);
- ACL/слои/карантин и запрет записи в `global` из пользовательского контекста (0.2).

Не хватало рефлексии, запускаемой «по-человечески» в моменте и по важности (эффект Зейгарник — незавершённые задачи «зудят»); не было гештальтов «открыт/закрыт» и простого правила «что важнее» без мышления Phase 3; фона по `is_idle` без фонового цикла; «сна» — пересмотра весов/статусов по накопленным трассам без генеративной модели и без дублирования M51; разделения частной и общей рефлексии (общая не должна читать `user:{id}`); двухфазности и явного решения по чтению `answer_trace` до purge.

## Решение

### 1. Гештальт — обычный узел `NodeType.EVENT`

- `NodeType.EVENT`, `metadata["kind"]="gestalt"`, `metadata["schema"]="griga.gestalt.v1"`, `scope="user"`, `owner_id`, `origin="inferred"`, `service=False` (обычный узел), `confidence=1.0`; имя `gestalt_<16hex>` (opaque).
- Новый `NodeType`, таблицы, DDL и миграции не вводятся. Metadata — только id/хэши/коды/числа/ISO-время, без `subject/object/label/text`, имён и лемм.
- Пишется только при `owner_id is not None` и `reflection.enabled`; в легаси (`owner_id=None`, регрессия 25) — no-op.
- Обычный (не service) узел нужен для «зуда» и видимости; риск всплывания снят: у гештальта нет контентных рёбер и seed, имя opaque. `griga/tracing/marks.py` и service-фильтр 0.6 не изменяются: `"gestalt"` не в `SERVICE_NODE_KINDS`.
- Дедупликация — по opaque `dedup_key = sha256(...)` от `claim_hash`/id/кода отношения; лимит `max_open_gestalts=200`; защита двойного счёта по `last_seen_ref="<session>:<turn>"`.

### 2. Открытие, закрытие и переоткрытие гештальта

Правила детерминированные, не таймер и не генеративная модель:

- **Открытие:** в ходе — по `AnswerTrace` (`verdict in {"unsupported","contradicted","unverified","dropped"}` или `dropped=True`), `source_kind="answer_trace"`; граничный `has_unsupported` без подробных claims — по коду интента (`unsupported:<intent>`); пост-сессия — по `ReflectionReport` M51 (`conflict_triple`), `source_kind="reflection"`.
- **Закрытие:** `verdict in {supported, soft}` по тому же `dedup_key` → `closed_reason="resolved"`; `repeat`/`conflict_slot` с `after_status="confirmed"` (M51) → `closed_reason="confirmed"`; явный API `close_gestalt` для ручного решения; время гештальт не закрывает.
- **Переоткрытие:** закрытый узел с тем же `dedup_key` переоткрывается без создания дубля (тот же `id`, `status="open"`, `closed_at/closed_reason=None`, `occurrences += 1`, `tension += 1.0`). При достигнутом `max_open_gestalts` переоткрытие запрещено: возврат `(None, "capped")`, закрытый узел не меняется.
- При превышении лимита `MomentReport.capped` инкрементируется (unresolved/fallback/M51), в лог `REFLECTION_MOMENT` добавляется `capped`, при `capped > 0` эмитится `GESTALT_CAPPED` (`{"action":"cap","capped":int,"reason":"max_open_gestalts"}`, без текста/имён, в граф не пишется). Это исправление дефектов ТС-02 п.5 приёмки 0.7.

### 3. «Зуд» (Зейгарник) и простое правило приоритета

- `itch_score = tension*itch_tension_weight + min(occurrences,12)*itch_occurrence_weight + min(age_hours,168)*itch_age_weight`; веса и потолки — в `[reflection]`; в metadata не пишется.
- Зуд влияет **только** на приоритет и решение триггеров, не на активацию `Spreader` и не на `activation_state`; ответы и регрессия не меняются.
- «Гриша сам решает, что важнее» — простое правило, не мышление Phase 3:
  - `decide_priority` — сортировка открытых гештальтов по `(-itch, opened_at, gestalt_id)`;
  - `should_act` — топ-`itch >= priority_threshold=1.0`;
  - `should_run_dream` — `dream_enabled` + открытых ≥ `dream_min_open_gestalts` + есть трассы + `should_act`.
  Все параметры — конфиг `[reflection]` (`ReflectionConfig`), детерминированно и тестируемо.

### 4. Фон по `is_idle` без фонового цикла

- Источник — `SessionMeta.is_idle_at(now)` / `SessionRegistry.idle(now)`; порог — `[sessions] idle_threshold_seconds=1800.0` (нового хардкода нет).
- Проверка — только **явный вызов**: `Dialogue.maybe_background_reflection()` или `BackgroundTrigger.check(session_meta=..., registry=..., owner_id=..., now=...)`. `Dialogue.turn` фон не проверяет (там `_touch_session` обновляет активность). Фонового цикла, потоков, `sleep` и таймеров нет; `NoopBackgroundLoop`/`ManualEnvironment` не изменяются.
- Решение о запуске: idle-сессия владельца + открытые гештальты + топ-`itch >= max(priority_threshold, background_min_itch)` + по сессии ещё не было `dream_replay`; иначе `skipped=True` с причинами (`disabled`, `no_source`, `no_gestalts`, `below_threshold`, `already_replayed`), граф не меняется. Простое продвижение часов (`clock.advance()`) ничего не запускает.

### 5. Сон-реплей

- `DreamReplay(graph, config, *, clock=None).run(owner_id, session_id, reason, exclude_edge_ids, now)` читает `list_answer_traces`/`load_answer_trace` 0.6 **до purge** и без генеративной модели выполняет операции:
  - `gestalt_review` — сверка гештальтов;
  - `reinforce_supported` — вес ребра × `dream_supported_boost=1.05`, при ≥ `dream_min_supported_mentions=2` различных упоминаниях `asserted → confirmed`;
  - `soften_contradicted` — вес × `dream_contradiction_penalty=0.95`; `validation="conflict"` не ставится.
- `dream_max_ops=50` ограничивает число изменений рёбер (обзор гештальтов выполняется всегда). Рёбра, затронутые M51 в этой сессии, и `exclude_edge_ids` не трогаются.
- Событие `NodeType.EVENT`, `name="dream_replay_<session|all>"`, `kind="dream_replay"`, `service=True`, `scope="user"`, `owner_id`, metadata без текста (счётчики, `replay_key`, `reason`, `changed_edge_ids`, `closed_gestalt_ids`, `created_at`). Идемпотентность по `(owner_id, session_id)`.
- Триггер — решение-правило (`DreamDecision`/явный `reason`) в `close_session` после M51 и до purge (`reason="close_session"`) либо явный `Dialogue.sleep_replay()`, не таймер/расписание. M51 (`griga/learning/reflection.py`, `episode.py`) не изменяется и не дублируется.

### 6. Частная и общая рефлексия, агрегаты

- **Частная** работает во владельческом графе: читает `user:{id}` и (по флагам) `self`/`quarantine`, пишет только `scope="user"`; ACL/карантин не обходятся, чужой владелец не виден.
- **Общая** — чистая `GeneralReflection.run(AggregateSnapshot)` без графа и `owner_id`: читает только глобальные бакеты (`scope="global"`, `owner_id=None`, `kind="reflection_aggregate"`, `service=True`) с анонимными счётчиками/кодами (вердикты, эпистемика, коды отношений, гештальты, сон), **без** UUID/имён/текста/`claim_hash`/`owner_id`/`session_id` в данных. Считает `totals`/`ratios` (округление 4)/`top_relation_code`; пустой снимок → нули/`None`.
- Запись глобальных бакетов/итога (`reflection_aggregate_global`, `general_reflection_global`; `service=True`, `scope="global"`, `owner_id=None`, `origin="inferred"`) идёт через безвладельческий системный контекст (`KnowledgeGraph(storage, owner_id=None)`; в 0.9 — явный `system_context=True`). Пользовательская запись `global`+`inferred` по-прежнему даёт `ScopeViolationError`. «Обобщённые факты» в 0.7 — только числовые/кодовые производные, без контентных узлов/рёбер.
- Кто запускает: `record_reflection_aggregate` и `run_general_reflection` — явные вызовы (CLI `/reflect general` урезан по контракту); в `close_session` глобальные бакеты автоматически не пишутся.

### 7. Двухфазность и интеграция с `Dialogue`

- **Фаза A (в моменте):** `MomentReflection.observe(trace, *, owner_id, session_id, turn_id, now=None)` вызывается в `Dialogue._turn_body` сразу после `_record_answer_trace`, до learning. Открывает/закрывает гештальты по claims трассы; ошибки глушатся в debug; легаси `owner_id=None` — no-op. `Dialogue.turn(self, text)` и `TurnResult` (17 полей, `answer_trace` по умолчанию `None`) не меняются.
- **Фаза B (после сессии), порядок `close_session`:** эпизод → `registry.close` → M51 `Reflection.run` → 0.7 `_post_session_reflection` (чтение трасс сессии до purge, `apply_trace_to_gestalts`, `apply_reflection_report_to_gestalts`, `DreamReplay(reason="close_session", exclude_edge_ids=modified+created M51)`) → штатный `purge_answer_traces` 0.6 → очистка `answer_traces`/`last_answer_trace` → возврат `ReflectionReport`. Повторный `close_session` возвращает тот же отчёт без новых узлов/событий; ошибка 0.7 ловится в `try/except` (не ломает M51/purge и не ретраится).
- Явные API: `Dialogue.sleep_replay(*, now=None) -> DreamReport | None`, `Dialogue.maybe_background_reflection(*, now=None) -> BackgroundReport`, `Dialogue.reflection_aggregate_delta(*, now=None) -> AggregateDelta | None`.
- CLI: в 0.7 P5 `/reflect` был урезан по контракту; в pre-Phase 1 реализованы `griga/interfaces/reflect_cli.py` и команда `/reflect` в `cli.py`/`agent.py` (11 новых тестов, приёмка 11/11 PASS), M51 не изменён.

### 8. Retention и связь с 0.6

- Порядок `close_session` с purge 0.6 сохраняется; `[tracing] retention_days=7` не пересматривается; автосвип `purge_expired_answer_traces` в 0.7 не включается (spy count 0; явный скрипт — 0.9, ADR-059).
- После закрытия сессии носитель межсессионного состояния — гештальты (`scope="user"`) и событие `dream_replay`, а не `answer_trace` (трассы удалены). Это осознанный отказ от отмены purge и от чтения старых трасс после закрытия. `test_0_6_trace_cascade.py` остаётся зелёным.

### 9. Конфиг `[reflection]`

Секция `[reflection]` в `config.toml`, `ReflectionConfig` в `griga/config.py`: `enabled=True`, `max_open_gestalts=200`, `itch_tension_weight=1.0`, `itch_occurrence_weight=0.5`, `itch_age_weight=0.1`, `itch_age_cap_hours=168.0`, `priority_threshold=1.0`, `dream_enabled=True`, `dream_min_open_gestalts=1`, `dream_supported_boost=1.05`, `dream_contradiction_penalty=0.95`, `dream_min_supported_mentions=2`, `dream_max_ops=50`, `background_enabled=True`, `background_min_itch=1.0`, `general_enabled=True`. Строгая валидация, старые конфиги без секции → дефолты; `[sessions]`/`[tracing]` не изменены.

## Альтернативы и почему отклонены

- **Отдельный `NodeType.GESTALT` / новая таблица.** Правки `spreader`/`intents`/realizer/валидаторов/DDL/миграций и риск для 0.5/0.6; используется `EVENT + kind` (образец — `answer_trace`, `session_episode`, `reflection`).
- **Гештальт как service-узел.** `is_service_node` исключит его из активации/видимости/тем — «зуд» и приоритет потеряют смысл; service-фильтр 0.6 менять нельзя.
- **`scope="session"` или `self` для гештальта.** У узлов нет слоя `session` (CHECK); `session` не переживёт `close_session`; `self` — слой самомодели, а не задач пользователя.
- **Активировать гештальт через `Spreader`/рёбра к контенту.** Повлияет на ответы/Верификатор/регрессию; в 0.7 зуд — приоритет триггеров, а не мышление Phase 3.
- **Таймер/расписание/фоновый поток для фона и сна.** Прямо запрещено границами (фоновая петля — Phase 1/3); `NoopBackgroundLoop` остаётся заглушкой, проверка только явная.
- **Отменить `purge_answer_traces` в `close_session`, чтобы хранить трассы для межсессионной рефлексии.** Ломает контракт 0.6 и его тесты, растит утечку трасс; носителем межсессионного состояния выбраны гештальты.
- **Читать `user:{id}` в общей рефлексии или обезличивать постфактум.** Нарушает требование приватности; общая получает только `AggregateSnapshot` (счётчики/коды).
- **Писать глобальные агрегаты из пользовательского графа.** ACL 0.2 запрещает `global`+`inferred` в пользовательском контексте; используется системный безвладельческий контекст.
- **Дублировать M51 в сон-реплее.** Двойное применение весов/статусов; M51 остаётся единственным владельцем операций по эпизоду, сон-реплей исключает затронутые им рёбра.
- **Автосвип `purge_expired_answer_traces` в 0.7.** Меняет побочные эффекты 0.6; свип только явный (0.9).
- **«Гриша решает» через выбор/планирование (Phase 3).** Вне 0.7; простое правило `itch` + порог + сортировка.

## Последствия и ограничения

- «Зуд» не является мышлением/выбором действия и не вызывает активацию контента; это приоритет для триггеров.
- Фон не работает сам: без явного вызова `maybe_background_reflection`/`BackgroundTrigger.check`/CLI `/reflect` решение `is_idle` не проверяется; фоновый цикл — Phase 1/3.
- Сон-реплей видит только трассы живых/незакрытых сессий (до purge/retention); после закрытия — только гештальты и событие `dream_replay`.
- Общая рефлексия даёт только анонимные счётчики/доли/коды; «обобщённые факты» как контентные узлы/рёбра — не в 0.7.
- Гештальты не удаляются при удалении пользователя в 0.7 (хук `purge_gestalts_for_user` предусмотрен; полный `delete_user` — 0.9, ADR-059).
- Новые узлы (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) живут в существующих таблицах без DDL; в рабочей БД их 0.
- `dialogue.py` получил аддитивные методы/встройку; `close_session` вызывает 0.7-блок в `try/except` (ошибка 0.7 не ломает M51/purge, но и не ретраится).
- Новых `[pg]`-тестов 0.7 нет (те же `nodes`/`graph_events`/`delete_node`); 7 существующих `[pg]`-тестов зелёные.
- Pre-existing живая CLI-сессия `d9bc30c6…` в рабочей БД (3 `answer_trace`, 1 quarantine-ребро, 10 событий, сессия/квота/пул 1/16) не трогалась; «пользователь» — 203/258 с этой оговоркой, «Даша» — 18/6; рабочая БД не менялась (снимок до/после совпал).
- Вне 0.7: Phase 2/3, trust 0.8, хвосты/DEBT-015 0.9, генеративная модель, en/zh, потоки/диск/гормоны, новые `NodeType`/таблицы/DDL/миграции, новые интенты/конструкции (36/175), изменение `marks.py`/service-фильтра 0.6, рефлексия по таймеру.

## Проверка

- Новые 7 файлов `tests/test_0_7_*.py` — **57 test-функций / 74 pytest-пункта** (после фиксов ТС-02); полный прогон на приёмке 0.7 — **1407 passed, 0 failed, 0 skipped** (1333 + 74).
- Приёмка Даши: первый прогон 14 PASS / 1 FAIL (ТС-02 п.5: превышение `max_open_gestalts` при переоткрытии и отсутствие счётчика/лога `capped`/`GESTALT_CAPPED`), после исправлений — **ТС-01…ТС-15 — 15/15 PASS, FAIL 0**.
- Регрессия 25 — **12 passed**; `capture_regression_baseline.py --check` — `CHECK OK` (`09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`); baseline-файлы `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…` не перезаписаны.
- `[pg]` — **7 passed**, skip нет; `pyflakes griga scripts` — 4 известных предупреждения; `migrate_0_2.py --check` — `CHECK OK`; grep 0.5 — 3 whitelist / 0 вне; `test_0_3_no_direct.py` зелёный, allowlist не расширялся; в `griga/reflection/*` и добавленных строках `dialogue.py` нет прямых часов и потоков/таймеров/`sleep`.
- SQL-сверка: «Даша» 18/6; «пользователь» 203/258 (200 базовых + 3 `answer_trace` pre-existing сессии); третий профиль 5/4; `gestalt`/`dream_replay`/`reflection_aggregate`/`general_reflection` = 0; `temp_users=0`; `NULL scope/origin` 0/0; 7 таблиц.
- Pre-Phase 1: CLI `/reflect` (`reflect_cli.py`, `/reflect` в `cli.py`/`agent.py`) — 11 новых тестов, приёмка 11/11 PASS; общий прогон после pre-Phase 1 — **1530 passed, 0 failed, 0 skipped**, `[pg]` — **8 passed**; baseline `09b0c2a9…` не перезаписан.
