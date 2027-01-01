# 12-adr-input.md — Вход/проект ADR блока 0.7 «Рефлексия v1: гештальты, фон, сон-реплей, частная/общая»

**Дата:** 01.01.2027. **Ветка:** `foundation`, HEAD `b1059cf` (= `origin/foundation`; 0.6 закоммичен и запушен). **Блок:** 0.7. **Статус входа:** готов.

**Кто пишет ADR:** по общему правилу фазы ADR (0.2 ACL, 0.3 контракт сессии, 0.4 Тело v0, 0.5 realizer, 0.6 `answer_trace`) текст ADR пишет **пользователь**; этот файл — вход/проект, не ADR. Реализация 0.7 и приёмка Даши идут по `11-0-7-contract.md` и `13-dasha-requirements.md` и **не блокируются** отсутствием текста ADR.
**Рекомендуемый номер:** следующий свободный после `0051` (`docs/adr/0051-reflection-v0.md` — последний на HEAD; ADR 0.6 пользователем ещё не создан). Если пользователь займёт `0052` под 0.6, для 0.7 взять `0053` — **доуточнить при записи**, не конфликтовать с ADR 0.5/0.6. Формат: один ADR на блок 0.7 либо два коротких: (1) гештальты/зудит/приоритет/двухфазность + связь с answer_trace/retention; (2) фон `is_idle`, сон-реплей, частная/общая и агрегаты.

---

## 1. Контекст

- **Что было до 0.7.** Reflection v0 (M51, ADR-051, `griga/learning/reflection.py`) — только пост-сессионный пересмотр рёбер по журналу эпизода (`close_session`, `dialogue.py:1613–1662`): 5 детерминированных операций `repeat/conflict_triple/conflict_slot/reaction/is_a_closure`, узел-событие `kind="reflection"`, без генеративной модели. В 0.6 добавлены `AnswerTrace`/`TraceClaim` (`griga/tracing/builder.py`), узел `answer_trace` (`service=True`, `scope="user"`, только owner-контекст), `service`-фильтр (`marks.py`), очистка трасс в `close_session` после `Reflection.run` и `retention_days=7`. В 0.3 — `SessionMeta.is_idle_at`/`SessionRegistry.idle` и порог `[sessions] idle_threshold_seconds`; в 0.4 — заготовка `Environment`/`BackgroundLoop` (`NoopBackgroundLoop`, без цикла/потоков), JSONL-логи, `[logging]`; в 0.2 — ACL/слои (`_check_acl_write`: в пользовательском контексте `global` только `system/promoted`; узлы без `scope="session"` в БД), карантин.
- **Проблемы, которые закрывает 0.7:**
  - рефлексия есть только «после сессии по расписанию вызова», нет рефлексии, запускаемой «по-человечески» в моменте и по важности (незавершённые задачи — эффект Зейгарник);
  - нет гештальтов «открыт/закрыт» и правила «что важнее» без мышления Phase 3;
  - нет фона по `is_idle` без фонового цикла (фоновая петля — Phase 1/3);
  - нет «сна» — пересмотра весов/статусов по накопленным трассам ответа без генеративной модели и без дублирования M51;
  - нет разделения частной и общей рефлексии: общая не должна читать `user:{id}`, только агрегаты;
  - нет двухфазности (короткая в моменте + пост-сессионная) и явного решения по чтению `answer_trace` до purge и retention.
- **Состояние после 0.6:** HEAD `b1059cf` = `origin/foundation`; полный pytest `1333 passed, 0 failed, 0 skipped`; регрессия 25 — 25/25 = baseline (`09b0c2a9…`), baseline-файлы не перезаписаны; `[pg]` — 7 passed; рабочая БД: Даша 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «Пользователь» 200/258, `answer_trace_total=0`, `construction_nodes=0`, `sessions_total=0`, `temp_users=0`, 7 таблиц; `[tracing] enabled=true, max_trace_claims=8, retention_days=7`; `[sessions] idle_threshold_seconds=1800.0`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Ограничения фазы:** не сносить — надстраивать; без нового хардкода (пороги/веса — конфиг `[reflection]`, порог простоя — `[sessions]`, тексты — данные); `SessionMeta` — параметр, не глобальная; `TimeProvider` — не прямые часы (`test_0_3_no_direct.py`); логи не в граф (DEBT-104); 8 GB VRAM / 32 GB RAM; только `foundation`, русский MVP; `main`/тег/17 удалённых `bug-reports/*.md`/личный txt/`.env`/baseline не трогать; без генеративной модели; Phase 2/3, trust 0.8, хвосты/DEBT-015 0.9 — вне блока.
- **Порядок:** P1 (конфиг + `models`/`gestalt`/`moment` + встройка в `_turn_body`) → P2 (`dream` + `close_session` до purge) → P3 (`background` + `aggregates`/`general`). P5 (CLI) — урезаемо. Срок 2–3 дня.

---

## 2. Решения (что фиксировать в ADR)

1. **Гештальт — узел графа `NodeType.EVENT` + `metadata["kind"]="gestalt"`, личный слой `scope="user"`, `origin="inferred"`, `service=False` (обычный узел).**
   - Новый `NodeType`/таблицы/DDL/миграции не вводятся; metadata-схема `griga.gestalt.v1` (id/хэши/коды/числа/ISO-время; без текста/лемм/имён).
   - Пишется только при `owner_id is not None`; в легаси (`owner_id=None`, регрессия 25) — no-op. `scope="session"` у узлов в БД нет (`schema.sql`), `self` — слой самомодели, а не задач; поэтому `user`.
   - Обычный (не service) узел нужен для «зуда»/видимости; риск всплывания снят: нет контентных рёбер, нет seed, имя `gestalt_<opaque>`.
2. **Открытие/закрытие гештальта — детерминированные правила, не таймер и не генеративная модель.**
   - Открытие: в ходе по `AnswerTrace` (verdict `unsupported/contradicted/unverified/dropped`; граничный `has_unsupported` без подробных claims — по коду intent); пост-сессия по `ReflectionReport` M51 (`conflict_triple`).
   - Закрытие: `verdict in {supported, soft}` по тому же `dedup_key` → `resolved`; `repeat`/`conflict_slot` с `confirmed` (M51) → `confirmed`; явный API `close_gestalt` для ручного решения. Время не закрывает гештальт.
   - Дедупликация по opaque `dedup_key` (`sha256` от `claim_hash`/id/кода отношения), лимит `max_open_gestalts=200`, защита от двойного счёта `last_seen_ref="<session>:<turn>"`.
3. **«Зудит» (Зейгарник) — вычисляемая величина `itch_score`, влияющая только на приоритет/решение триггеров, не на активацию `Spreader`.**
   - `itch = tension*1.0 + min(occurrences,12)*0.5 + min(age_hours,168)*0.1` (веса/потолки — `[reflection]`); в metadata не пишется.
   - Гештальт не service, но не связан с контентом и не сидируется → `Dialogue.activation_state`/ответы не меняются; `service`-фильтр 0.6 и `griga/tracing/marks.py` не меняются. Служебные узлы 0.7 (`dream_replay`, `reflection_aggregate`, `general_reflection`) помечаются `service=True` и существующим фильтром исключаются.
4. **«Гриша сам решает, что важнее» — простое правило (не мышление Phase 3).**
   - `decide_priority`: сортировка открытых гештальтов по `(-itch, opened_at, gestalt_id)`; `should_act`: топ `itch >= priority_threshold=1.0`; `should_run_dream`: `dream_enabled` + открытых ≥ `dream_min_open_gestalts` + есть трассы + `should_act`. Все параметры — конфиг `[reflection]`; детерминировано и тестируемо.
5. **Фон по `is_idle` без фонового цикла.**
   - Источник — `SessionMeta.is_idle_at(now)` / `SessionRegistry.idle(now)`; порог — `[sessions] idle_threshold_seconds` (1800 с), не новый хардкод.
   - Проверка — только **явный вызов** `Dialogue.maybe_background_reflection()` / `BackgroundTrigger.check(session_meta=…, registry=…)` (точка входа/CLI `/reflect` — урезаемо). `Dialogue.turn` не проверяет (там `_touch_session` обновляет активность); фонового цикла/потоков/`sleep`/таймеров нет; `NoopBackgroundLoop`/`ManualEnvironment` не меняются.
   - Решение о запуске — правило: idle-сессия владельца + открытые гештальты + топ-itch ≥ порога + по сессии ещё не было `dream_replay`; иначе `skipped`, граф не меняется. Простое продвижение часов ничего не запускает.
6. **Сон-реплей — пересмотр весов/статусов по `answer_trace` без генеративной модели, по решению, идемпотентно, без дублирования M51.**
   - `DreamReplay.run(owner_id, session_id, reason, exclude_edge_ids, now)`: читает `list_answer_traces`/`load_answer_trace` 0.6 **до purge**; операции `gestalt_review`, `reinforce_supported` (вес × `dream_supported_boost=1.05`, при ≥2 упоминаниях `asserted→confirmed`), `soften_contradicted` (вес × `dream_contradiction_penalty=0.95`); `dream_max_ops=50`; рёбра, затронутые M51 в этой сессии, исключаются; `validation="conflict"` не ставится.
   - Событие `NodeType.EVENT`, `kind="dream_replay"`, `service=True`, `scope="user"`, `owner_id`, metadata без текста; идемпотентность по `(owner_id, session_id)` (как `_existing_report` M51).
   - Триггер — решение-правило (в `close_session` после M51 и до purge, при `is_idle` или явно `Dialogue.sleep_replay()`), не таймер/расписание. M51 (`reflection.py`) и `episode.py` не меняются.
7. **Частная vs общая рефлексия и агрегаты.**
   - Частная работает в владельческом графе: читает `user:{id}` и (по флагам) `self`/`quarantine`, пишет только `scope="user"`; ACL/карантин не обходятся, чужой владелец не виден.
   - Общая — чистая `GeneralReflection.run(AggregateSnapshot)`: не принимает граф/`owner_id`, читает только глобальные бакеты (`scope="global"`, `owner_id=None`, `kind="reflection_aggregate"`, `service=True`) с анонимными счётчиками/кодами (verdict/epistemic/relation-коды/гештальты/сон), **без** UUID/имён/текста/`claim_hash`/`owner_id`/`session_id`.
   - Запись глобальных бакетов/итога (`general_reflection`, `service=True`, только производные числа/коды) — через безвладельческий системный контекст (`KnowledgeGraph(storage, owner_id=None)`, `_is_user_context()` ложно); пользовательская запись в `global` с `origin="inferred"` по-прежнему запрещена ACL. «Обобщённые факты» в 0.7 — только числовые/кодовые производные, без контентных узлов/рёбер.
   - Кто запускает: `record_reflection_aggregate` и `run_general_reflection` — явные вызовы (CLI `/reflect general` — урезаемо); в `close_session` глобальные бакеты автоматически не пишутся (чтобы не менять побочные эффекты 0.6-тестов).
8. **Двухфазность.**
   - Фаза A (в моменте, короткая): `MomentReflection.observe(trace)` в `Dialogue._turn_body` сразу после `_record_answer_trace` (`dialogue.py:887`), до learning; открывает/закрывает гештальты по claims трассы; ошибки глушатся в debug; `Dialogue.turn(self, text)`/`TurnResult`/контракт 0.4–0.6 не меняются; легаси — no-op.
   - Фаза B (после): M51 `Reflection.run` + 0.7-сверка гештальтов и сон-реплей по решению в `close_session` **до** purge 0.6.
9. **Связь с 0.6 и retention — purge в `close_session` сохраняется, межсессионных чтений старых трасс нет.**
   - Порядок `close_session`: эпизод → registry.close → M51 `Reflection.run` → 0.7 (чтение `answer_trace` до purge: сверка + сон-реплей) → `purge_answer_traces` (0.6 без изменений) → очистка сессии. `test_0_6_trace_cascade.py:240–274` остаётся зелёным.
   - `[tracing] retention_days=7` **не пересматривается**; автосвип `purge_expired_answer_traces` в 0.7 не включается (явный вызов/0.9). После закрытия сессии носитель межсессионного состояния — гештальты (`user`) и событие `dream_replay`, а не `answer_trace` (трассы удалены). Это осознанный отказ от «отмены purge в close_session» и от чтения старых трасс после закрытия.
10. **Границы и инварианты блока.**
    - Не делаем: Phase 2/3, trust 0.8, хвосты/DEBT-015 0.9, генеративную модель, en/zh, потоки/диск/гормоны, новые `NodeType`/таблицы/DDL/миграции, новые интенты/конструкции (36/175), изменение `marks.py`/service-фильтра 0.6, рефлексию по таймеру/расписанию.
    - Тесты только `MemoryStorage`/временные `owner_id`; рабочая БД Даша 18/6 и «Пользователь» 200/258 не меняются (новые kind = 0); baseline 0.1 не перезаписывается; регрессия 25 = `09b0c2a9…`; `1333+new passed, 0 skipped`; `[pg]` 7; `pyflakes` 4 известных; `migrate_0_2.py --check` OK.
    - ADR 0.2–0.6 и живые доки — за пользователем/0.9; 0.7 их не блокирует.

---

## 3. Альтернативы и почему отклонены

| Альтернатива | Почему отклонена |
|---|---|
| Отдельный `NodeType.GESTALT` / новая таблица | Правки `spreader`/`intents`/realizer/валидаторов/DDL/миграций; риск сломать 0.5/0.6 и 1333 теста; `EVENT`+`kind` — существующий образец (`answer_trace`, `session_episode`, `reflection`) |
| Гештальт как service-узел | `is_service_node` исключит его из активации/видимости/тем — «зуд» и приоритет теряют смысл; service-фильтр 0.6 менять нельзя |
| Гештальт как `scope="session"`/`self` | `scope="session"` у узлов нет в схеме БД; `session` не переживёт `close_session`; `self` — слой самомодели, а не задач пользователя |
| Активировать гештальт через `Spreader`/рёбра к контенту | Может влиять на ответы/Верификатор/регрессию; «зуд» в 0.7 — приоритет для триггеров, а не мышление/активация Phase 3 |
| Таймер/расписание/фоновый поток для фона и сна | Прямо запрещено планом (фоновая петля — Phase 1/3); «не таймер»; `NoopBackgroundLoop` остаётся заглушкой; проверка только явная/по решению |
| Отменить `purge_answer_traces` в `close_session`, чтобы хранить трассы для межсессионной рефлексии | Ломает контракт 0.6 и `test_0_6_trace_cascade.py:240–274`; растит утечку трасс; носителем межсессионного состояния выбраны гештальты `user` scope |
| Читать `user:{id}` в общей рефлексии/обезличивать постфактум | Нарушает требование «общая не читает `user:{id}`» и риск утечки; общая получает только `AggregateSnapshot` (счётчики/коды) |
| Писать глобальные агрегаты из пользовательского графа | ACL 0.2 запрещает `global`+`inferred` в пользовательском контексте (`ScopeViolationError`, `graph.py:399–415`); обход ACL недопустим; используется системный безвладельческий контекст |
| Дублировать M51 (повтор/конфликты/замыкание) в сон-реплее | Двойное применение весов/статусов; M51 остаётся единственным владельцем операций по эпизоду; сон-реплей работает по вердиктам `answer_trace` и исключает рёбра M51 |
| Автосвип `purge_expired_answer_traces` в 0.7 | Меняет поведение 0.6/побочные эффекты; явный вызов/0.9; `retention_days=7` не меняем |
| «Гриша решает» через выбор/планирование (Phase 3) | Вне 0.7; простое правило `itch`+порог+сортировка, детерминированное и тестируемое |

---

## 4. Последствия и ограничения (честно)

- **Ограничения 0.7:**
  - «Зуд» не является мышлением/выбором действия и не вызывает активацию контента; это только приоритет для триггеров.
  - Фон не работает сам: без явного вызова (`maybe_background_reflection`/`BackgroundTrigger.check`/CLI `/reflect`) решение `is_idle` не проверяется; фоновый цикл — Phase 1/3.
  - Сон-реплей видит только трассы живых/незакрытых сессий (до purge/retention); после закрытия сессии — только гештальты/`dream_replay`-событие.
  - Общая рефлексия даёт только анонимные счётчики/доли/коды; «обобщённые факты» в виде контентных узлов/рёбер — не в 0.7.
  - Гештальты не удаляются при удалении пользователя в 0.7 (DEBT-015/0.9); есть опциональный хук `purge_gestalts_for_user` (можно урезать).
  - Новые узлы (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) живут в существующих таблицах без DDL; SQL-сверка должна видеть их 0 в рабочей БД.
  - `dialogue.py` получает аддитивные методы/встройку; `close_session` вызывает 0.7-блок в `try/except` (ошибка 0.7 не ломает M51/purge, но и не ретраится).
  - Тестовые `[pg]`-проверки 0.7 не добавляются (Postgres-ветка не нужна: те же `nodes`/`graph_events`/`delete_node` 0.6); 7 `[pg]`-тестов остаются, при недоступности БД — явный skip, не PASS.
- **Последствия для 0.8/0.9:**
  - 0.8 (trust) не зависит от 0.7; 0.7 не меняет ACL/промоушен; схемы метаданных стабильны.
  - 0.9/DEBT-015: удалять гештальты/`dream_replay`-события владельца, учитывать глобальные агрегаты (анонимные, без owner), добавить свип `purge_expired_answer_traces`, живые доки/мёртвый код.
- **Риски:**
  - retention/межсессионная — снят сохранением purge и чтением до purge;
  - service-фильтр — снят обычным узлом без контентных рёбер и нетронутым `marks.py`;
  - ACL/карантин — снят системным контекстом записи `global` и отсутствием чтения `user:{id}` в общей;
  - срок 2–3 дня — при затягивании режем CLI `/reflect`, «обобщённые факты» сверх счётчиков, расширенные тесты и опциональный хук; DoD-ядро не режем.

---

## 5. Каркас ADR (заполняет пользователь)

```markdown
# ADR-00XX: Рефлексия v1 — гештальты, фон по is_idle, сон-реплей, частная/общая и агрегаты

- Статус: proposed / accepted
- Дата: ...
- Контекст: Phase 0, блок 0.7; M51 Reflection v0; answer_trace 0.6; SessionMeta.is_idle 0.3; Environment/BackgroundLoop 0.4; ACL/слои 0.2.
- Решение:
  1) гештальты: EVENT+kind="gestalt", scope="user", origin="inferred", service=False; схема griga.gestalt.v1; открытие/закрытие/дедуп/лимит;
  2) зуд и приоритет: itch_score, decide_priority, should_act, should_run_dream; конфиг [reflection]; не мышление;
  3) фон: is_idle из SessionMeta/Registry, порог [sessions]; только явный вызов; без цикла/потоков/таймеров;
  4) сон-реплей: DreamReplay по answer_trace до purge; gestalt_review/reinforce_supported/soften_contradicted; exclude M51; идемпотентность; kind="dream_replay" service=True;
  5) частная/общая: общая = GeneralReflection(AggregateSnapshot), только глобальные бакеты reflection_aggregate; без user:{id}/id/имён/текста; запись global через owner_id=None; general_reflection service=True;
  6) двухфазность: MomentReflection в _turn_body после _record_answer_trace + пост-сессия в close_session (M51 → 0.7 → purge);
  7) retention: [tracing] retention_days=7 и purge в close_session сохраняются; 0.7 читает трассы до purge; автосвип — 0.9/явно; межсессионное состояние — гештальты;
  8) тесты/инварианты: 1333+new/0 skipped, регрессия 25 baseline, [pg] 7, Даша 18/6 и «Пользователь» 200/258, baseline не перезаписан.
- Альтернативы: см. §3 12-adr-input.md (отдельный NodeType, service-гештальт, session/self, активация через Spreader, таймер/цикл, отмена purge, чтение user в общей, дублирование M51, автосвип).
- Последствия/ограничения: см. §4 12-adr-input.md.
- Ссылки: 00-source-plan-0.7.md, 10-stepa-plan.md, 11-0-7-contract.md, 13-dasha-requirements.md; код: griga/learning/reflection.py (M51), griga/tracing/* (0.6), griga/session/* (0.3), griga/environment/* (0.4), griga/graph/graph.py (ACL 0.2).
```

**Таблица «кто заполняет / кто читает»:**

| Объект | Кто пишет | Кто читает |
|---|---|---|
| Узел `gestalt` (`kind="gestalt"`, `service=False`) | `griga/reflection/gestalt.py` (MomentReflection / post-session) | приоритет/триггеры 0.7, тесты, SQL-сверка, 0.9 |
| `dream_replay` (`service=True`) | `DreamReplay.run` | идемпотентность/фон, тесты, 0.9/DEBT-015 |
| `reflection_aggregate` (`service=True`, `scope="global"`, `owner_id=None`) | `AggregateStore.record` (явно) | `load_aggregate_snapshot`/`GeneralReflection`, тесты |
| `general_reflection` (`service=True`, `scope="global"`, `owner_id=None`) | `run_general_reflection` (явно) | тесты/будущие блоки (0.9/Phase 2) |
| `[reflection]` в `config.toml` | пользователь/лид | `ReflectionConfig`, `Dialogue`, `griga/reflection/*`, тесты |
| `answer_trace` (0.6) | `Dialogue._record_answer_trace` (0.6) | 0.7 читает **до purge** в `close_session`; после — удалены |
| `ReflectionReport` (M51) | `Reflection.run` | `_post_session_reflection` (0.7) для закрытия `confirmed`/открытия конфликтов, exclude для сна |

---

## 6. Итог для пользователя (кратко)
0.7 — это рефлексия, запускаемая по-человечески: **гештальты** (личные EVENT-узлы с `kind="gestalt"`, открыт/закрыт, вычисляемый «зуд» и простое правило приоритета без мышления), **фон** по `is_idle` только явным вызовом (без цикла/таймера), **сон-реплей** по решению-правилу по `answer_trace` до purge без генеративной модели и без дублирования M51, **частная/общая** (общая видит только анонимные агрегаты, не `user:{id}`), **двухфазность** (в моменте + после), **retention** без изменения `retention_days=7` и purge в `close_session`. Вне 0.7: Phase 2/3, trust 0.8, хвосты 0.9, генеративная модель, en/zh, потоки/диск/гормоны. ADR 0.7 — за пользователем; этот файл — готовый вход.
