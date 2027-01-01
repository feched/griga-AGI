# 10-stepa-plan.md — Архитектурный план блока 0.7 «Рефлексия v1 (гештальты)» (Стёпа)

- **Дата:** 01.01.2027
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `b1059cf` = `origin/foundation` (0.6 закоммичен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `bug-reports/phase0-07/00-source-plan-0.7.md`, `01-brief-stepa.md`; `bug-reports/phase0-06/99-final-report.md`, `11-0-6-contract.md`; `bug-reports/phase0-03/11-session-contract.md`; `bug-reports/phase0-04/11-0-4-contract.md`; код на HEAD `b1059cf`.
- **Статус:** план обязателен до реализации; Антон реализует по `11-0-7-contract.md`, Даша принимает по `13-dasha-requirements.md`; текст ADR пишет пользователь (вход — `12-adr-input.md`).
- **Границы:** только `foundation`; архитектор не меняет код/тесты/конфиги/`docs/`; `.env` не читается; `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/` не трогаются; `00-source-plan-0.7.md` и `01-brief-stepa.md` не перезаписываются; коммитов/пуша нет; создаются только `10/11/12/13` в `bug-reports/phase0-07/`.
- **Срок:** 2–3 рабочих дня (реализация 1.5–2 дня + приёмка ~0.5–1 день).

---

## 0. Сводка ключевых решений (коротко)

| № | Вопрос | Решение |
|---|---|---|
| 1 | Артефакты 0.7 | Только `bug-reports/phase0-07/{10-stepa-plan,11-0-7-contract,12-adr-input,13-dasha-requirements}.md`; позже `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (финальный — архитектор). Baseline 0.1 не перезаписывается |
| 2 | Что уже есть | Reflection v0 M51 (`griga/learning/reflection.py:135`, `close_session` `dialogue.py:1613–1662`), `SessionMeta.is_idle_at` (`session/models.py:137–149`), `SessionRegistry.idle` (`session/registry.py:84–97`), `ManualEnvironment`/`NoopBackgroundLoop` (`environment/stubs.py:19,54`), `AnswerTrace`/`TraceClaim`/`AnswerTraceWriter`/`list_answer_traces`/`load_answer_trace` (`griga/tracing/*`), ACL/слои 0.2 (`graph.py:399–415`), JSONL 0.4, `[sessions]`/`[tracing]` в конфиге |
| 3 | Гештальты: хранение и тип | `NodeType.EVENT` + `metadata["kind"]="gestalt"`, `scope="user"`, `owner_id`, `origin="inferred"`, `service=False` (обычный узел, **не** service); `session`-слоя узлов в БД нет (`schema.sql`), `self` — не про задачи сессии. Пишется только при `owner_id is not None`; легаси/регрессия 25 не затронуты; новый `NodeType`/DDL не вводится |
| 4 | Открытие/закрытие | Открытие: (A) в ходе — по `AnswerTrace` с verdict `unsupported/contradicted/unverified/dropped`; (B) пост-сессия — по `ReflectionReport` (`conflict_triple`) и при `has_unsupported` без подробных claims. Закрытие: `supported/soft` по тому же `dedup_key` (`resolved`) или `repeat`/`conflict_slot` с `confirmed` (M51) (`confirmed`). Правило детерминированное, без LLM и без таймера; ручной API `close_gestalt` для явного закрытия. Лимит `max_open_gestalts` |
| 5 | «Зудит» (Зейгарник) | Вычисляемый `itch_score(tension, occurrences, age)` — только для приоритета/выбора триггера (какой гештальт важнее, запускать ли сон/фон). **Не** активация `Spreader`: гештальт не service, но и не связан рёбрами с контентом и не сидируется; `service`-фильтр 0.6 не меняется (`marks.py` без правок) |
| 6 | «Гриша сам решает» | Простое правило в конфиге `[reflection]`: `itch = tension*1.0 + min(occurrences,12)*0.5 + min(age_hours,168)*0.1`, порог `priority_threshold=1.0`, сортировка `(-itch, opened_at, gestalt_id)`; `DreamDecision.should_run` = есть открытые гештальты + есть трассы + топ-itch ≥ порога. Не мышление Phase 3 |
| 7 | Фон | `SessionMeta.is_idle_at(now)` / `SessionRegistry.idle(now)`, порог `[sessions] idle_threshold_seconds` (1800 по умолчанию). Проверяет **явный вызов** `Dialogue.maybe_background_reflection()` / `BackgroundTrigger.check(session_meta=…, registry=…)` (точка входа/CLI `/reflect` — урезаемо). Без фонового цикла/потоков/таймеров; `NoopBackgroundLoop` не меняется; `Dialogue.turn` не проверяет (там `_touch_session` обновляет активность) |
| 8 | Сон-реплей | `DreamReplay.run(owner_id, session_id, …)`: читает `list_answer_traces`/`load_answer_trace` **до purge**, без LLM; операции: `gestalt_review`, `reinforce_supported` (вес/`confirmed`), `soften_contradicted`; рёбра, уже изменённые M51 в этой сессии, исключаются; идемпотентен по `(owner_id, session_id)`; пишет сервисное событие `kind="dream_replay"` (`service=True`); запуск — по решению-правилу (close_session/фон/явно), не таймер |
| 9 | Частная vs общая и агрегаты | Частная — владельческий граф (ACL как есть; `self`/`quarantine` по флагам; пишет только `scope="user"`). Общая — чистая `GeneralReflection.run(AggregateSnapshot)` **только по глобальным бакетам** `kind="reflection_aggregate"` (`scope="global"`, `owner_id=None`, `service=True`): счётчики verdict/epistemic/relation-кодов, без id/имён/текста/claim_hash. Запись бакетов — через безвладельческий системный контекст (ACL не обходится: там `owner_id=None`, `_is_user_context()` ложно). Общая не читает `user:{id}`/`self`/`quarantine`; запись `general_reflection` — `global`+`service=True`, только агрегаты |
| 10 | Двухфазность | В моменте: `MomentReflection.observe(trace)` в `Dialogue._turn_body` сразу после `_record_answer_trace` (`dialogue.py:887`), до learning; открывает/закрывает гештальты по claims трассы; ошибки глушатся в debug; `TurnResult` и `Dialogue.turn(self, text)` не меняются. После: M51 в `close_session` + 0.7-сверка/сон-реплей до purge |
| 11 | Связь с 0.6 | Берём из `AnswerTrace`/`TraceClaim`: `verdict` (`supported/soft/unsupported/contradicted/stale/dropped/unverified`), `epistemic`, `edge_ids`, `node_ids`, `relation`, `claim_hash`, `has_unsupported`, агрегаты, `session_id`, `turn_id`, `created_at`. Порядок `close_session`: эпизод → registry.close → `Reflection.run` (M51) → 0.7 (сверка + решение о сне) → `purge_answer_traces` (0.6 без изменений) → очистка сессии |
| 12 | Retention | `[tracing] retention_days=7` **не меняем**; purge в `close_session` **оставляем** (иначе ломаются `tests/test_0_6_trace_cascade.py:240–274`); межсессионная рефлексия читает трассы внутри `close_session` **до purge**; после закрытия носитель состояния — гештальты (`user` scope). Автосвип `purge_expired_answer_traces` в 0.7 не включаем (0.9/явный вызов) |
| 13 | Тесты | Новые `tests/test_0_7_*.py`: config, gestalt model/itch/priority, moment, background/idle, dream replay, private/general aggregates, two-phase/retention; полный `pytest -q -o addopts=` = `1333 + новые passed, 0 skipped`; регрессия 25 = baseline (`09b0c2a9…`), baseline не перезаписан; `[pg]` 7 passed (без новых pg-тестов 0.7); `pyflakes griga scripts` — 4 известных; `migrate_0_2.py --check` OK |
| 14 | Срок 2–3 дня | День 1: config+гештальты+moment (P1) и dream+close_session (P2). День 2: фон+агрегаты/общая (P3), проверки/отчёт (P4), приёмка Даши. При затягивании режем CLI `/reflect`, «обобщённые факты» сверх счётчиков, дополнительные/рандомизированные тесты, необязательный хук purge; DoD-ядро не режем |
| 15 | Синхронизация с 0.8 | 0.7 не трогает trust/promotion/ACL; 0.8 идёт после 0.2 параллельно; 0.7 даёт 0.8 стабильные метаданные гештальтов/агрегатов; взаимных блокировок нет |
| 16 | Синхронизация с 0.9 | 0.7 даёт 0.9 схемы узлов (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) и заметку о DEBT-015 (purge гештальтов/событий владельца) и свипе retention; 0.7 от 0.9 ничего не ждёт; 0.7 не меняет baseline/`delete_user` |
| 17 | service-фильтр 0.6 | Гештальт — **обычный** узел (`service=False`, `kind="gestalt"` не в `SERVICE_NODE_KINDS`, `marks.py` не меняется); иначе он бы не активировался/не был видим. Служебные узлы 0.7 (`dream_replay`, `reflection_aggregate`, `general_reflection`) — `service=True`, поэтому существующий `is_service_node` их исключает. Тест: `is_service_node(gestalt) is False`, `is_service_node(dream) is True`, 0.6-тесты `test_0_6_service_filter.py` зелёные |
| 18 | Даша/пользователь | Тесты 0.7 — только `MemoryStorage` + временные `uuid4()`; рабочая БД не меняется: Даша 18/6 (5 user/1 session; 4 legacy + 2 user origin), «Пользователь» 200/258, `answer_trace/gestalt/dream_replay/reflection_aggregate/general_reflection` = 0, NULL 0/0, 7 таблиц, `construction_nodes=0`, `temp_users=0`, `sessions_total=0`, пул 0/16; baseline не перезаписывать |
| 19 | Коммит 0.6 | Подтверждаю: 0.6 закоммичен и запушен (`b1059cf` = `origin/foundation`), 0.7 стартует с него и не меняет семантику 0.6; `main`/тег не трогаем; коммиты — только по команде лида после приёмки |
| 20 | ADR 0.6 | Текст ADR пишет пользователь (0.2–0.6); 0.7 не блокируется; `12-adr-input.md` готов; рекомендуемый номер — следующий свободный после `0051` (если 0.6 займёт `0052`, взять `0053`; доуточнить при записи) |

---

## 1. Ответы на 20 вопросов архитектору (раздел 8 `00-source-plan-0.7.md`)

### Вопрос 1. Артефакты 0.7: где и что писать?
**Решение.** Только `bug-reports/phase0-07/`:
- вход (не перезаписывается): `00-source-plan-0.7.md`, `01-brief-stepa.md`;
- архитектор (созданы этим шагом): `10-stepa-plan.md` (этот файл), `11-0-7-contract.md` (канон), `12-adr-input.md` (вход/проект ADR), `13-dasha-requirements.md` (ТС-01…ТС-15);
- позже: `20-anton-report.md` (Антон), `21-dasha-scenarios.md`, `22-dasha-report.md` (Даша), `99-final-report.md` (архитектор после приёмки).
Машинные JSON-артефакты не обязательны. Baseline 0.1 (`bug-reports/phase0-01/14-regression-baseline.{json,md}`) и `bug-reports/phase0-05/30-regression-realizer.json` не перезаписываются.

### Вопрос 2. Что уже есть на HEAD `b1059cf`?
**Факты (строки по HEAD):**
- **M51 Reflection v0:** `griga/learning/reflection.py` — `REFLECTION_KIND="reflection"` (59), `Reflection.run(episode)` (135), 5 операций `repeat/conflict_triple/conflict_slot/reaction/is_a_closure` (63–69, 151–154), узел-событие `NodeType.EVENT` c `kind="reflection"` (`_write_event`, 707–748; `timestamp` через `datetime.now()` — allowlist 0.3), идемпотентность `_existing_report` (750–794), `latest_reflection_event` (800), `reflection_seed_nodes` (848); эпизод — `griga/learning/episode.py` (`EPISODE_KIND="session_episode"` 33, `SessionEpisode` 79, `EpisodeJournal` 181, `save_episode` 246).
- **`close_session`:** `griga/dialogue.py:1613–1662`: `episode_journal.close/persist` (1619–1620) → `registry.close` (1621–1629) → `Reflection(self.graph).run(self.episode)` (1630) → при `tracing.enabled and owner_id` `purge_answer_traces(owner_id, session_id)` (1631–1641) → `answer_traces.clear()`/`last_answer_trace=None` (1642–1643) → `_session_closed=True` (1645) → `REFLECTION` лог (1650–1661). Повторный вызов возвращает `self.reflection` (1617–1618).
- **Сессия/фон:** `SessionMeta.is_idle` (свойство) и `is_idle_at(now)` (`session/models.py:137–149`), `idle_threshold_seconds` (116, 134–135), `legacy_session_meta` (171–198); `SessionRegistry.idle(now)` (`session/registry.py:84–97`, читает `load_sessions(None, status="open", limit=10000)` и фильтрует `meta.is_idle_at(moment)`), `_normalize` подставляет порог из `config.sessions.idle_threshold_seconds` (28–34); `SessionConfig` (`config.py:133–142`; `config.toml:83–92`).
- **Environment/BackgroundLoop:** `griga/environment/protocols.py` — `Environment`, `BackgroundLoop`; `stubs.py` — `ManualEnvironment` (19), `NoopBackgroundLoop` (54, `tick()` → нули, `run_forever` → `NotImplementedError`, `is_running=False`). Потоков/таймеров нет.
- **`answer_trace` 0.6:** `griga/tracing/marks.py` (`SERVICE_NODE_KINDS={"answer_trace","session_episode","reflection"}`, `is_service_node` 15–22); `builder.py` (`TRACE_SCHEMA="griga.answer_trace.v1"`, `TraceClaim` 72, `AnswerTrace` 178, `should_trace` 382, `build` 394, `to_metadata` 213); `service.py` (`AnswerTraceWriter` 56, `load_answer_trace` 119, `list_answer_traces` 137, `latest_answer_trace_node` 168, `purge_answer_traces` 234, `purge_expired_answer_traces` 264); `explain.py`/`explain_templates.json`. `Dialogue`: `answer_trace_builder/writer`, `answer_traces`, `last_answer_trace` (348–352), `_record_answer_trace` (978–1002), вызов в `_turn_body` (887), `TurnResult.answer_trace` (183, default `None`), `close_session` purge (1631–1641).
- **ACL/слои 0.2:** `KnowledgeGraph._check_acl_write` (`graph.py:399–415`: в пользовательском контексте `scope==global` разрешён только `origin in {system, promoted}`, иначе `ScopeViolationError`), `add_node` (417–453), `add_edge` (455–553), `delete_node` (959–986); `NodeType` (`node.py:12–22`, `EVENT` уже есть); `schema.sql:81–94` — `CHECK scope` узлов (`global/user/self/quarantine`, без `session`) и `origin` (`system/legacy/user/promoted/inferred`).
- **Логи 0.4:** `griga/logger.py` (`StructuredLogger`/`SessionLogger`, JSONL `griga.trace.v1`), `logs/` в `.gitignore`; `test_0_3_no_direct.py` запрещает прямые часы вне allowlist; `test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml` (нельзя литерал `llm` и токены списка в новом коде/тестах/конфиге).
- **Тесты/инварианты:** 0.6 — 48 тестов в 6 файлах `tests/test_0_6_*.py`; полный pytest `1333 passed, 0 skipped`; регрессия 25 (`test_0_5_realizer_regression.py`, `test_m45_dialog_regression.py`) 25/25 = baseline `09b0c2a9…`; `[pg]` 7 passed; `test_0_5_construction_nodes.py` фиксирует 175/36; рабочая БД Даша 18/6, «пользователь» 200/258, `answer_trace_total=0`.
- **Конфиг:** `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)` (`config.py:160–166`), `[tracing]` (`config.toml:104–112`), `[sessions]` (`config.toml:83–92`), `_KNOWN_SECTIONS` (188–206), `load_config` (230–388), `_validate` (391–468).
- **Чего нет:** гештальтов/зуда/приоритета, `MomentReflection`, `DreamReplay`, фонового триггера, агрегатов/общей рефлексии, `[reflection]` в конфиге, новых тестов 0.7.

### Вопрос 3. Гештальты: где хранить, `EVENT`+`kind` или отдельный тип, service или обычный, ACL?
**Решение.**
- **Хранение:** узел графа `NodeType.EVENT`, `metadata["kind"]="gestalt"`, `metadata["schema"]="griga.gestalt.v1"`, `metadata["source"]="gestalt"`, `metadata["service"]=False` (обычный узел), `name="gestalt_<dedup_key[7:23]>"` (opaque-префикс sha256, без текста), `owner_id=<uuid>`, `scope="user"`, `origin="inferred"`, `confidence=1.0`.
- **Почему `user`, не `session`/`self`:** узлы в схеме не имеют `scope="session"` (`schema.sql:81–94`; `session` есть только у рёбер), а `session`-гештальт не пережил бы `close_session`; `self` — слой самомодели Гриши, а не незавершённых задач пользователя. Личный `user`-слой переживает закрытие сессии и изолирован ACL 0.2. Гештальт пишется **только при `owner_id is not None`**; в легаси (`owner_id=None`, регрессия 25, старые тесты) не создаётся.
- **Почему не отдельный `NodeType`:** новый тип потребовал бы правок `spreader`/`intents`/`realizer`/валидаторов/потенциально DDL и рискует сломать 0.5/0.6; `EVENT` уже используется для `answer_trace`, `session_episode`, `reflection` — образец устоявшийся.
- **`service`:** **False** (не служебный). Причина: `is_service_node` (`marks.py:15–22`) исключает узел из `Spreader.initialize/step/_edge_allowed/working_memory/_notify_active`, `find_visible_node`, `intents.topic_node/personal_subgraph_targets/visible_edges`; служебный гештальт не смог бы «зудеть» и участвовать в приоритете. При этом гештальт — обычный EVENT-узел, но в 0.7 **не связывается рёбрами с контентными узлами** (ссылки на `edge_ids`/`node_ids`/`claim_hashes` только в metadata) и не подаётся в `seeds`; поэтому он не всплывает в ответах и не ломает service-фильтр 0.6 (см. вопрос 5/17).
- **ACL/канон/зеркало:** запись идёт в пользовательский граф (`owner_id` задан), `scope="user"` ACL-проверку проходит; канон+зеркало (`EdgeService`) не задействованы, рёбра не создаются; `quarantine` не трогается; `self` не читается/не пишется. Никаких новых таблиц/DDL/миграций.
- **Metadata (канон, без текста/лемм/имён):**
```json
{
  "schema": "griga.gestalt.v1",
  "kind": "gestalt",
  "source": "gestalt",
  "service": false,
  "owner_id": "<uuid>",
  "session_id": "<session_id>",
  "scope": "user",
  "gestalt_id": "sha256:...",
  "dedup_key": "sha256:...",
  "status": "open",
  "claim_hashes": ["sha256:..."],
  "edge_ids": ["<uuid>"],
  "node_ids": ["<uuid>"],
  "relation": "is_a",
  "source_kind": "answer_trace",
  "tension": 1.0,
  "occurrences": 1,
  "last_seen_ref": "<session_id>:<turn_id>",
  "turn_id": 0,
  "opened_at": "2026-01-01T12:00:00+00:00",
  "last_seen_at": "2026-01-01T12:00:00+00:00",
  "closed_at": null,
  "closed_reason": null,
  "reviews": 0,
  "last_reviewed_at": null
}
```
`dedup_key` = `sha256` от `claim_hashes` (или `edge_ids`, или `sorted(node_ids)+relation`, или `intent`-кода для граничного `has_unsupported` без подробных claims); никаких имён/лемм/сырого текста.

### Вопрос 4. Открытие/закрытие: когда, кто решает, критерий?
**Открытие.**
- **В ходе (фаза A, `MomentReflection.observe`):** по `AnswerTrace.claims` (полный список в памяти сессии, `builder.py:144, 481`) для claim'ов с `verdict in {"unsupported","contradicted","unverified","dropped"}` (или `dropped=True`) — открыть гештальт с `dedup_key` от `claim_hash`/`node_ids`+`relation`, `source_kind="answer_trace"`, `occurrences=1`, `tension=1.0`; при существующем открытом с тем же `dedup_key` — инкремент `occurrences`, `tension += 1.0`, обновить `last_seen_at`, если `last_seen_ref != f"{session_id}:{turn_id}"` (защита от двойного счёта).
- **Граничный случай:** `trace.has_unsupported=True` и нет подробных claims (например, `claims_total=0`, unsupported вне плана) — открыть один гештальт с `dedup_key` от `sha256("unsupported:"+trace.intent)` (код интента, не текст).
- **Пост-сессия (эпизод/рефлексия):** по `ReflectionReport` M51: для операций `conflict_triple` (ребро помечено `validation="conflict"`/поштрафовано) — открыть/усилить гештальт `source_kind="reflection"` с `dedup_key` от `edge_ids`+`relation`; для `conflict_slot`/`repeat` с подтверждением — закрыть соответствующий гештальт `confirmed`.
- **Кто решает:** детерминированное правило, не LLM/не мышление Phase 3: открывает наличие неразрешённого claim/конфликта; закрывает появление `supported/soft` по тому же `dedup_key` либо подтверждение ребра M51. Лимит `reflection.max_open_gestalts=200` (при превышении новый не создаётся, пишется счётчик/лог `GESTALT_CAPPED`, существующие можно усиливать).
**Закрытие.**
- **Автоматически в ходе:** claim с `verdict in {"supported","soft"}` в новой трассе, чей `dedup_key` совпадает с открытым гештальтом → `status="closed"`, `closed_reason="resolved"`, `closed_at=now`.
- **Автоматически в `close_session` (после M51, до purge):** если гештальт ссылается на `edge_ids`, а в `ReflectionReport` ребро получило `after_status=="confirmed"` (операции `repeat`/`conflict_slot`) → закрыть `closed_reason="confirmed"`.
- **Явно:** `close_gestalt(node, reason, now)` (API для агента/теста; без парсинга фраз, без таймера). Закрытие «по выполнении» = ответ/ребро стали подтверждёнными; время/истечение срока **не** закрывает гештальт (иначе это был бы таймер).
- **Не закрывается** при простом обновлении веса или повторном упоминании без подтверждения.

### Вопрос 5. «Зудит» (Зейгарник): как влияет на приоритет/активацию и не ломает service-фильтр 0.6?
**Решение.** «Зуд» — **вычисляемая** величина `itch_score` над metadata открытого гештальта:
```
itch = tension * itch_tension_weight
     + min(occurrences, 12) * itch_occurrence_weight
     + min(age_hours, itch_age_cap_hours) * itch_age_weight
```
(веса/потолки из `[reflection]`, по умолчанию `1.0 / 0.5 / 0.1 / 168.0`; `age_hours` от `opened_at`/`last_seen_at` до `now`, расчёт через `TimeProvider`/`now`). Зуд **не пишется в metadata** (чтобы не зависеть от часов при записи) и **не влияет на `Spreader`**: гештальт — обычный узел (не service), но не имеет контентных рёбер и не попадает в `seeds`; `Dialogue.activation_state` от него не меняется. Влияние зуда — только на:
- сортировку/выбор важнейшего гештальта (`decide_priority`: `sorted(open, key=(-itch, opened_at, gestalt_id))`);
- булево решение триггеров (`DreamDecision.should_run`, `BackgroundTrigger.check`: топ-itch ≥ `priority_threshold`/`background_min_itch`).
`service`-фильтр 0.6 **не меняется**: `griga/tracing/marks.py` не трогается; `kind="gestalt"` не добавляется в `SERVICE_NODE_KINDS`. Тесты: `is_service_node(gestalt_node) is False`; «зуд» меняется от `occurrences`/`now` при том же `tension`; `Spreader` на графе с гештальтом без рёбер не активирует его; все тесты `tests/test_0_6_service_filter.py` зелёные.

### Вопрос 6. «Гриша сам решает»: простое правило (время/вес/количество), не мышление; зафиксировать.
**Решение.** Простое, детерминированное, тестируемое правило (без LLM/планировщика/перебора вариантов действий):
1. Кандидаты — только `status="open"` гештальты владельца; `itch` как в вопросе 5.
2. `priority_threshold = 1.0` (`[reflection]`): открытый гештальт после первого же открытия имеет `tension=1.0` → проходит порог; `background_min_itch=1.0`.
3. `decide_priority(...)` возвращает отсортированный список; «важнее» = больший `itch`, при равенстве — раньше открытый, затем `gestalt_id`.
4. `should_act(top, config)` = `top is not None and top.itch >= priority_threshold`; `DreamDecision.should_run` = `dream_enabled and open_count >= dream_min_open_gestalts and traces_count > 0 and should_act(top)`.
5. Время входит только в `itch` (возраст) и в `is_idle` (простой сессии), но **не запускает** ничего само по себе; нет `sleep`/таймеров/расписаний. Слова «решает Гриша» = это правило в коде (`griga/reflection/models.py`), а не мышление Phase 3. Все веса/пороги — в `config.toml` `[reflection]`, не хардкод.

### Вопрос 7. Фон: кто проверяет `is_idle`, без цикла, решение Гриши?
**Решение.**
- **Источник истины:** `SessionMeta.is_idle_at(now)` (`session/models.py:142–149`; `last_activity_at is None` → False; порог `idle_threshold_seconds`) и `SessionRegistry.idle(now)` (`session/registry.py:84–97`; подставляет порог из `config.sessions.idle_threshold_seconds`, `config.toml:83–92`, по умолчанию 1800 с). `SessionMeta` — параметр, не глобальная переменная; время — через `TimeProvider`/`FakeTimeProvider`.
- **Кто проверяет:** **явный вызов** — `Dialogue.maybe_background_reflection(now: datetime | None = None)` (использует `self.session_meta` и/или `self.registry.idle(now)`, фильтрует по `self.owner_id`) → `griga/reflection/background.py::BackgroundTrigger.check(session_meta=…, registry=…, owner_id=…, now=…)`. Точка входа (CLI/agent) может вызвать до создания/после закрытия сессии; CLI `/reflect` — опционально/урезаемо. В `Dialogue.turn` проверка **не** делается (там `_touch_session()` сразу обновляет активность, `turn()` 690–695). `NoopBackgroundLoop`/`ManualEnvironment` не меняются и для запуска не используются (`tick()` остаётся пустым, `run_forever` — `NotImplementedError`); фонового потока/цикла/таймера нет.
- **Решение Гриши:** `BackgroundTrigger.check` возвращает `BackgroundReport(skipped, reasons, sessions_checked, replayed_sessions)` и запускает `DreamReplay.run(...)` только если: сессия `is_idle_at(now)`; у владельца есть открытые гештальты; `should_act(top)`; по этой сессии сон-реплей ещё не выполнялся после её `last_activity_at` (проверка по событию `dream_replay`/`replay_key`). Иначе — `skipped` без записи в граф. Простое продвижение часов само по себе ничего не запускает (тест «не таймер»).

### Вопрос 8. Сон-реплей: что пересматривается, триггер, что берёт из `answer_trace`?
**Решение.** Новый модуль `griga/reflection/dream.py::DreamReplay(graph, config, *, clock=None)`:
- **Вход:** `run(*, owner_id, session_id=None, reason="decision", exclude_edge_ids=(), now=None) -> DreamReport`.
- **Что берёт из `answer_trace` 0.6:** `list_answer_traces(graph, owner_id=owner_id, session_id=session_id)` + `load_answer_trace(node)` (`tracing/service.py:137–165, 119–125`): `claims` (`verdict`, `epistemic`, `edge_ids`, `node_ids`, `relation`, `claim_hash`, `activation`), агрегаты (`claims_total/supported/unsupported/contradicted/stale/soft/dropped`, `has_unsupported`, `epistemic_counts`), `session_id`, `turn_id`, `created_at`. Только до `purge_answer_traces` в `close_session` (или пока сессия открыта и узлы трасс живы до retention).
- **Операции (без LLM, детерминированно, через `EdgeService`/`KnowledgeGraph.set_status`):**
  1. `gestalt_review` — открытые гештальты владельца: если в трассах есть `supported/soft` по тому же `dedup_key` → закрыть `resolved`; иначе `reviews += 1`, `last_reviewed_at=now` (статус не меняется от времени).
  2. `reinforce_supported` — для рёбер из `edge_ids` claims с `verdict in {"supported","soft"}` и `source=="symbolic"`: `weight = clamp(weight * dream_supported_boost)` один раз за прогон; если ребро `asserted` и упомянуто в ≥ `dream_min_supported_mentions` (по умолчанию 2) различных трассах — `set_status(confirmed, source="reflection:dream")`.
  3. `soften_contradicted` — для рёбер из claims с `verdict=="contradicted"`: `weight = clamp(weight * dream_contradiction_penalty)` один раз за прогон (без установки `validation="conflict"` — это делает M51).
  - Ограничения: `dream_max_ops=50` изменений за прогон; рёбра, уже затронутые/созданные M51 в этой сессии (`exclude_edge_ids` из `ReflectionReport.modified/created` либо из узла рефлексии), **пропускаются** — M51 не дублируется; новые рёбра не создаются; текст не читается/не пишется.
- **Идемпотентность:** событие `NodeType.EVENT`, `metadata.kind="dream_replay"`, `schema="griga.dream_replay.v1"`, `service=True`, `owner_id`, `session_id`, `scope="user"`, `origin="inferred"`, `name="dream_replay_<session_id>"` (или `dream_replay_<owner>_<session_id>`), `replay_key=sha256(owner|session)`, счётчики/ops без текста. Повторный вызов при существующем событии возвращает `DreamReport` из metadata (как `_existing_report` M51, `reflection.py:750`).
- **Триггер:** не таймер/не расписание — решение-правило `DreamDecision.should_run` (вопрос 6) вызывается из `Dialogue.close_session` **после `Reflection.run` и до purge** (если решение истинно) и/или явно `Dialogue.sleep_replay()`/`BackgroundTrigger.check` при `is_idle`. `dream_enabled` в `[reflection]`. В легаси (`owner_id=None`) не запускается.
- **Не дублировать M51:** `griga/learning/reflection.py` и `episode.py` не меняются; M51 по-прежнему делает `repeat/conflict_triple/conflict_slot/reaction/is_a_closure`; сон-реплей использует только вердикты `answer_trace` и исключает рёбра, изменённые M51 в этой же сессии.

### Вопрос 9. Частная vs общая: агрегаты, кто запускает, ACL/карантин?
**Решение.**
- **Частная:** работает в пользовательском графе (`Dialogue.graph`, `owner_id` задан): читает `user:{id}` и (если `include_self`) `self`, `quarantine` — только если граф явно `include_quarantine=True`; пишет только `scope="user"` (гештальты, `dream_replay`). Чужие `user`-узлы не видны (фильтр storage по owner). ACL/карантин не меняются; промоушен не выполняется.
- **Агрегаты (что именно):** `AggregateDelta`/`AggregateSnapshot` — **только анонимные счётчики и коды**: `claims_total/supported/unsupported/contradicted/stale/soft/dropped/unverified`, `epistemic_counts{know,suppose,unknown}`, `gestalts_opened/closed/resolved/confirmed`, `dream_runs/edges_reinforced/edges_softened`, `turn_count`, `relation_counts` по кодам `RelationType` (схемные коды, не имена/леммы), `verdict_counts`. **Нет** `owner_id`/`session_id`/UUID узлов/рёбер/`claim_hash`/имён/текста/лемм. Агрегат хранится в глобальном сервисном узле: `NodeType.EVENT`, `metadata.kind="reflection_aggregate"`, `schema="griga.reflection_aggregate.v1"`, `service=True`, `source="reflection"`, `scope="global"`, `owner_id=None`, `origin="inferred"`, `name="reflection_aggregate_global"` (один накопительный бакет; обновление — `storage.save_node` после merge counters).
- **Общая:** `griga/reflection/aggregates.py::GeneralReflection.run(snapshot: AggregateSnapshot, *, now=None) -> GeneralReport` — **чистая**, не принимает граф/`owner_id` и не читает `user:{id}`/`self`/`quarantine`. Снимок строится `load_aggregate_snapshot(graph_or_storage)` только по узлам с `owner_id is None and scope=="global" and metadata.kind=="reflection_aggregate"` (проверка owner/scope до чтения metadata); `GeneralReflection` пишет (если передан writer) один глобальный сервисный узел `kind="general_reflection"`, `schema="griga.general_reflection.v1"`, `service=True`, `scope="global"`, `owner_id=None`, `origin="inferred"`, metadata — только производные числа/коды (доли, счётчики, топ-код отношения), без фактов-имён и без ссылок на пользователей. «Обобщённые факты» в 0.7 — только числовые/кодовые производные (без новых контентных узлов/рёбер); расширение — 0.9/Phase 2.
- **ACL/запись:** глобальный узел с `origin="inferred"` нельзя писать из пользовательского графа (`_check_acl_write`, `graph.py:399–415`). Запись выполняется через безвладельческий системный контекст (`KnowledgeGraph(storage, owner_id=None)` — `_is_user_context()` возвращает False, ACL разрешает `global`); либо через явный системный writer. Существующий ACL не ослабляется, `enforce_acl` не выключается в пользовательских путях, `quarantine` не трогается. Запись бакета — явный вызов `record_reflection_aggregate(...)` (не автоматически в `close_session`, чтобы не менять побочные эффекты 0.6-тестов); общая — явный `run_general_reflection(...)` (CLI `/reflect general` — урезаемо). Тесты доказывают: общая не читает `user:{id}` (в т.ч. spy-узлы/маркеры), в бакетах/итогах нет `owner_id`/UUID/имён/текста, ACL/карантин/`test_0_2_*` зелёные.

### Вопрос 10. Двухфазность в моменте: что делает и где в `Dialogue.turn`, контракт 0.4–0.6?
**Решение.**
- **Фаза A (в моменте, короткая):** `MomentReflection.observe(trace: AnswerTrace | None, *, owner_id, session_id, turn_id, now=None) -> MomentReport` — чистый по графу/часам (граф + clock/now), без LLM/сети, сложность O(claims + открытые гештальты владельца) с лимитом. Делает: открытие/усиление гештальтов по неподтверждённым claims и закрытие по `supported/soft` (вопрос 4); обновляет `last_seen_ref`; ничего не делает при `owner_id is None`, `trace is None`, `config.reflection.enabled=False`, `scope!="user"` (легаси-трасса `scope="session"` пропускается).
- **Где в `Dialogue._turn_body`:** сразу после `answer_trace = self._record_answer_trace(plan, memory)` (`dialogue.py:887`), до `learning_enabled`/Hebb/`episode_journal.record_turn`:
```python
if answer_trace is not None:
    self._moment_reflection(answer_trace)
```
`Dialogue._moment_reflection` вызывает `MomentReflection.observe(...)` в `try/except Exception: logging.debug(...)`, пишет событие `REFLECTION_MOMENT` (только счётчики/коды, без текста) через `self._trace`. Поле `self.moment_reflection` создаётся в `__init__` (аддитивно) без новых параметров конструктора; `TimeProvider` — `SystemTimeProvider` по умолчанию или передаваемый в `MomentReflection`.
- **Контракт 0.4–0.6 не меняется:** сигнатура `Dialogue.turn(self, text: str) -> TurnResult` и поля `TurnResult` (включая `answer_trace` default `None`) не меняются; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`Verifier`/`Realizer`/`Generator` не меняются; `explain_*`/`/why` не меняются; `Dialogue._turn_body` только получает один дополнительный вызов после трассы. Исключение внутри фазы A не должно ронять ход (debug-лог). В легаси-контексте (`owner_id=None`) и регрессии 25 фаза A — no-op (узлы не пишутся, граф/хеши не меняются).
- **Фаза B (после):** пост-сессионная M51 (`Reflection.run`) + 0.7-сверка гештальтов/сон-реплей в `close_session` до purge (вопрос 11).

### Вопрос 11. Связь с 0.6: что берёт из `answer_trace`, межсессионная рефлексия/retention?
**Решение.**
- **Порядок `close_session` (канон):**
  1. `episode_journal.close(now)` + `persist` (как сейчас, `dialogue.py:1619–1620`);
  2. `registry.close` (как сейчас, 1621–1629);
  3. `report = Reflection(self.graph).run(self.episode)` (M51, 1630);
  4. **0.7 post-session** (новое, только `owner_id is not None and config.reflection.enabled`, в `try/except` debug): чтение трасс `list_answer_traces(self.graph, owner_id=self.owner_id, session_id=self.session_id)` + `load_answer_trace` **до purge**; сверка гештальтов с трассами и `report` (закрытие `resolved`/`confirmed`, открытие по `conflict_triple`); если `DreamDecision.should_run` → `DreamReplay.run(..., exclude_edge_ids=<изменённые/созданные M51 ребра>)`;
  5. **0.6 purge без изменений:** `purge_answer_traces(self.graph, owner_id=self.owner_id, session_id=self.session_id)` (`dialogue.py:1631–1641`);
  6. `self.answer_traces.clear()`/`last_answer_trace=None` (1642–1643), `self.reflection=report`, `_session_closed=True`, `REFLECTION`-лог (1644–1661).
  Ошибки шага 4 глушатся в debug и не мешают ни M51, ни purge; повторный `close_session` возвращает `self.reflection` (1617–1618) и шаг 4 не повторяет.
- **Что берём из `answer_trace`:** вердикты (`supported/soft/unsupported/contradicted/stale/dropped/unverified`), `epistemic`, `edge_ids`/`node_ids`/`relation`/`claim_hash`, `has_unsupported`, агрегаты, `session_id`, `turn_id`, `created_at`, `activation` (для порядка/приоритета). Текст/леммы не берём (их в трассе и нет — `builder.py`).
- **Межсессионная рефлексия и retention (главный риск):**
  - **Purge в `close_session` оставляем** — это контракт 0.6 и проверяется `tests/test_0_6_trace_cascade.py:240–274` (после close узел трассы и его события удалены, трассы других сессий/владельцев живы, повторный close идемпотентен). Отмена purge сломала бы 0.6-тесты и увеличила бы поверхность риска.
  - **0.7 читает трассы до purge** (шаг 4) — этого достаточно для пост-сессионной и «сонной» рефлексии по трассам.
  - **После закрытия сессии `answer_trace` в графе нет.** Носитель межсессионного состояния — **гештальты** (`scope="user"`, переживают закрытие) и событие `dream_replay`; они не удаляются purge'ом трасс. Межсессионной рефлексии, читающей старые `answer_trace` после close, в 0.7 **нет** — и не требуется.
  - `retention_days=7` остаётся для незакрытых сессий (страховка от зависших); `purge_expired_answer_traces` остаётся явной функцией; автосвип не включаем (вопрос 12). Каскад/удаление 0.6 не изменяются; новые узлы 0.7 purge трасс не затрагивает (фильтр по `kind=="answer_trace"`).

### Вопрос 12. Retention: `retention_days=7` оставить/пересмотреть; автосвип — 0.7 или 0.9?
**Решение.** `[tracing] retention_days=7` **оставить без изменений**; `purge_expired_answer_traces` не менять; автосвип в `Dialogue.__init__`/`Dialogue.turn` **не включать** (0.6 его не вызывает; 0.7 тоже — никаких новых побочных эффектов и фоновых действий). Свип просроченных трасс незакрытых сессий — явный вызов в 0.9 (или CLI-команда позже); в 0.7 фиксируем это в ADR-входе. Purge трасс закрытой сессии в `close_session` сохраняется (см. вопрос 11). Инвариант: после `close_session` в графе 0 трасс этой сессии; `test_0_6_trace_cascade.py` и `test_0_6_answer_trace_node.py` зелёные; SQL `answer_trace_total=0` в рабочей БД.

### Вопрос 13. Тесты: какие новые и как проверить?
**Обязательные новые файлы (Антон; Даша дублирует сценариями ТС):**
1. `tests/test_0_7_reflection_config.py` — дефолты `ReflectionConfig`; чтение `config.toml`; отсутствие секции → дефолты; валидация (`enabled` bool, `max_open_gestalts>=1`, веса `>=0`, `priority_threshold>0`, `dream_*`, `background_*`, `general_enabled`); `"reflection"` в `_KNOWN_SECTIONS`; старые тесты конфига зелёные.
2. `tests/test_0_7_gestalt_model.py` — `gestalt_dedup_key` без текста/лемм; metadata schema/kind/service False/scope user/origin inferred; `open_gestalt` создаёт `NodeType.EVENT` у владельца, не в легаси/`owner_id=None`; повтор того же `dedup_key` не плодит узел, растит `occurrences/tension`; один `last_seen_ref` не считается дважды; `close_gestalt` (`resolved`/`confirmed`) идемпотентен; лимит `max_open_gestalts`; `itch_score` формула + границы; `decide_priority` порядок/tie-break; `should_act`; `is_service_node(gestalt) is False`; `kind` не в `SERVICE_NODE_KINDS`; `Spreader` не активирует гештальт без рёбер; `marks.py` не изменён.
3. `tests/test_0_7_moment_reflection.py` — ход с неподтверждённым claim → гештальт открыт (`source_kind="answer_trace"`); последующий `supported/soft` ход по тому же `dedup_key` → закрыт (`resolved`); `has_unsupported` без подробных claims → открыт; `owner_id=None` (легаси) → гештальтов нет, граф/хеши как раньше; сигнатура `Dialogue.turn(self, text)` и `TurnResult.answer_trace.default is None`; ошибка внутри `MomentReflection` не роняет ход; лог `REFLECTION_MOMENT` без текста.
4. `tests/test_0_7_background_idle.py` — `SessionMeta.is_idle_at`/`SessionRegistry.idle` c `FakeTimeProvider` (порог из `[sessions]`), `last_activity_at=None` → не idle; `BackgroundTrigger.check` без простого часов ничего не делает; idle + открытые гештальты → запускает `DreamReplay` (или возвращает решение); без гештальтов/ниже порога → `skipped`; без потоков/таймеров (`threading.active_count` не растёт; `NoopBackgroundLoop.tick()` — нули, `run_forever` — `NotImplementedError`); «не таймер»: `clock.advance(...)` без явного вызова граф не меняет.
5. `tests/test_0_7_dream_replay.py` — `DreamReplay.run` читает `answer_trace` (`list_answer_traces`/`load_answer_trace`): `supported` → вес вверх/`confirmed` при ≥2 упоминаниях; `contradicted` → вес вниз; `gestalt_review` закрывает `resolved`; рёбра из `exclude_edge_ids` (M51) не меняются; идемпотентность по `(owner_id, session_id)`; событие `kind="dream_replay"`, `service=True`, metadata без текста/имён; нет LLM-токенов; в легаси — no-op; нет дубля операций M51 (`reflection.py` не менялся, `test_0_6_*` зелёные).
6. `tests/test_0_7_private_general.py` — частная: владелец A не видит/не меняет B; `self`/`quarantine` не читаются без флагов; запись только `user`; общая: `GeneralReflection.run` принимает только `AggregateSnapshot`, не граф/`owner_id`; `load_aggregate_snapshot` читает только `kind="reflection_aggregate"` с `owner_id=None/scope=global`; в отчёте/бакетах нет UUID/имён/текста/`claim_hash`; `general_reflection` — `global`+`service=True`; запись через системный контекст не вызывает `ScopeViolationError`; пользовательская запись в `global` по-прежнему запрещена (ACL тест); карантин/`test_0_2_*` зелёные; агрегаты считаются из ответов/репортов (только счётчики/коды).
7. `tests/test_0_7_two_phase_retention.py` — интеграция: в ходе открыт гештальт (фаза A); `close_session` вызывает M51 (`report`), затем 0.7 читает трассу до purge, затем 0.6 purge удаляет трассы этой сессии и их события; гештальт/`dream_replay` живы после close; трасса другой сессии/владельца жива; повторный close идемпотентен; `retention_days=7` в конфиге не изменён, автосвипа нет (`purge_expired_answer_traces` явно); после close `answer_traces == []`; легаси `owner_id=None` — как 0.6.
**Существующие:** не ослаблять; `pytest -q -o addopts=` = `1333 + новые passed, 0 failed, 0 skipped`; `test_0_5_realizer_regression.py`/`test_m45_dialog_regression.py` — 25/25 sha = baseline; `capture_regression_baseline.py --check` → `CHECK OK`; `test_0_6_*` (6 файлов, 48) зелёные; `test_0_3_no_direct.py` зелёный (новые модули — только `TimeProvider`/`now`, без `datetime.now`/`time.time`, allowlist не расширять); `test_0_5_no_llm.py`/`russian_only`/`construction_nodes` (175/36) зелёные; `test_0_4_logs.py`/`test_0_5_logs_plan.py` зелёные; `pyflakes griga scripts` — 4 известных предупреждения; `scripts/migrate_0_2.py --check` OK; `[pg]` `pytest -q -o addopts= -m pg` → 7 passed (без БД — явный skip с фиксацией, не выдавать за PASS).

### Вопрос 14. Срок 2–3 дня: что урезаем, что не урезаем?
**План по дням:** День 1 (P1: `[reflection]` + `models.py` + `gestalt.py` + `MomentReflection`, ~0.75 дн; P2: `dream.py` + встройка в `close_session`, ~0.75 дн). День 2 (P3: `background.py` + `aggregates.py`/частная-общая, ~0.75 дн; P4: проверки, полный pytest/регрессия/baseline/док, ~0.25–0.5 дн; приёмка Даши ~0.5 дн). Буфер 0.5–1 день.
**При затягивании урезаем (в порядке):**
- CLI `/reflect` (и любые изменения `cli.py`/`agent.py`) — API-методов достаточно;
- «обобщённые факты» сверх счётчиков/кодов в `GeneralReflection` (оставить чистые счётчики/доли и один сервисный узел);
- расширенные/рандомизированные/свойства-тесты, дополнительные негативные кейсы сверх обязательного списка (вопрос 13);
- необязательный хук `purge_gestalts_for_user` (перенести в 0.9);
- сон-реплей можно сузить до `gestalt_review + reinforce_supported` (убрать `soften_contradicted`, если не успеваем; обе операции по весам входят в DoD «веса/статусы», поэтому лучше оставить хотя бы одну коррекцию веса и один статус).
**DoD не урезаем:** гештальты (открыт/закрыт/зуд/приоритет/закрытие по выполнению), триггеры гештальт/фон/сон и «не таймер», фон `is_idle` без цикла, сон-реплей без LLM по решению, частная/общая (общая не читает `user:{id}`, агрегаты реализованы), двухфазность, чтение `answer_trace` до purge + зафиксированный retention, тесты, ADR-вход, регрессия 25/baseline, 1333+new passed/0 skipped, Даша 18/6 и 200/258, git-гигиена.

### Вопрос 15. Синхронизация с 0.8 (trust): что до 0.8?
**Решение.** 0.8 идёт после 0.2 и может параллельно; 0.7 **не** меняет `trust`/`promotion`/ACL/`_check_acl_write` и не вводит промоушен. 0.7 не блокирует 0.8 и не ждёт её: гештальты/агрегаты — `user`/`global`+`service`, не претендуют на `promoted`/`global`-контент. Что 0.7 фиксирует для 0.8: стабильные схемы `griga.gestalt.v1`, `griga.dream_replay.v1`, `griga.reflection_aggregate.v1`, `griga.general_reflection.v1` и правило «личное — `user`, общее — только агрегаты/`global`+`service`». 0.8 может использовать эти метаданные, но не обязана.

### Вопрос 16. Синхронизация с 0.9 (хвосты/DEBT-015): что 0.7 даёт и ждёт?
**Решение.** 0.7 даёт 0.9: (а) схемы и имена новых узлов (`gestalt_*`, `dream_replay_*`, `reflection_aggregate_global`, `general_reflection_global`) для DEBT-015/«права на забвение»; (б) заметку, что `purge_gestalts_for_user`/удаление `dream_replay`-событий владельца и свип `purge_expired_answer_traces` для незакрытых сессий — зона 0.9 (или явного вызова); (в) неизменённые `delete_graph_events`/`delete_node` 0.6, которые 0.9 переиспользует; (г) опциональный хук `purge_gestalts_for_user` можно добавить в 0.7, если останется время (не блокер). 0.7 от 0.9 ничего не ждёт (зависимости только 0.2→0.3→0.4→0.5→0.6). 0.7 не трогает baseline/`delete_user`/живые доки.

### Вопрос 17. `service`-фильтр 0.6: гештальт служебный или обычный?
**Решение.** **Обычный** (`service=False`, `kind="gestalt"` не входит в `SERVICE_NODE_KINDS`; `griga/tracing/marks.py` не меняется). Если сделать service — `is_service_node` исключит узел из `Spreader`/`find_visible_node`/`intents`, и «зуд»/приоритет/видимость работать не смогут. Риск «всплывания» гештальта снят архитектурой: нет контентных рёбер, нет seed, имя `gestalt_<opaque>`, metadata без текста. Для служебных артефактов 0.7 (`dream_replay`, `reflection_aggregate`, `general_reflection`) используется `service=True` — существующий `is_service_node` (`marks.py:20`) их исключает без правок модуля. Тесты: `is_service_node(gestalt) is False`; `is_service_node(dream/replay/aggregate/general) is True`; `test_0_6_service_filter.py` и тесты активации зелёные.

### Вопрос 18. Даша/пользователь: EVENT-гештальт может увеличить счётчики; тестовые — на временных?
**Решение.** Рабочая БД (профили `Даша`, `Пользователь`, `Саша`) в 0.7 **не должна** измениться: тесты/проверки Антона и Даши — только `MemoryStorage` и временные `owner_id=uuid4()`; временные пользователи в Postgres не создаются. Гештальты/сон/агрегаты в тестах — только на `MemoryStorage`/временном владельце. После приёмки SQL-сверка: Даша 18/6 (5 user/1 session; 4 legacy + 2 user origin), «Пользователь» 200/258, NULL 0/0, `answer_trace/gestalt/dream_replay/reflection_aggregate/general_reflection = 0`, `construction_nodes=0`, `sessions_total=0`, `temp_users=0`, `user_quotas=0`, пул 0/16, 7 таблиц, `graph_events` без новых событий; baseline и `30-regression-realizer.json` не перезаписаны. Если выполняется безопасный CLI-прогон — только команды без ходов (`/status`,`/history`,`/exit`) с последующей очисткой созданных сессии/квоты (как в 0.6).

### Вопрос 19. Коммит 0.6: подтверждаешь, что до старта 0.7?
**Подтверждаю.** `b1059cf` = `origin/foundation`, 0.6 закоммичен и запушен; `main`/`origin/main` = `985463a`, тег `v0.10.1` → `518569c`. 0.7 стартует с `b1059cf`, не меняет поведение/контракты 0.6 (кроме аддитивной встройки 0.7 в `Dialogue` и нового `[reflection]` в конфиге), не трогает `main`/тег/17 удалённых `bug-reports/*.md`/личный txt/`.env`/`docs/`. Коммиты/пуш 0.7 — только по явной команде лида после приёмки; архитектор в этом шаге ничего не коммитит.

### Вопрос 20. ADR 0.6 — за пользователем; 0.7 не блокирует?
**Да.** Текст ADR 0.2–0.6 пишет пользователь; отсутствие ADR 0.6 не блокирует 0.7. `12-adr-input.md` — вход/проект для ADR 0.7 (решения, альтернативы, ограничения, каркас); рекомендуемый номер — следующий свободный после `0051` (если пользователь займёт `0052` под 0.6, для 0.7 взять `0053`; доуточнить при записи). Реализация 0.7 и приёмка Даши идут по `11-0-7-contract.md` и не блокируются отсутствием текста ADR.

---

## 2. Архитектура (сводно)

### 2.1. Новый пакет `griga/reflection/` (M51 не трогаем)
- `griga/reflection/__init__.py` — реэкспорт публичных имён (без тяжёлых импортов в духе `griga/tracing/__init__.py`).
- `griga/reflection/models.py` — константы (`GESTALT_SCHEMA="griga.gestalt.v1"`, `GESTALT_KIND="gestalt"`, `DREAM_SCHEMA`, `DREAM_KIND="dream_replay"`, `AGGREGATE_SCHEMA`, `AGGREGATE_KIND="reflection_aggregate"`, `GENERAL_SCHEMA`, `GENERAL_KIND="general_reflection"`), frozen-датаклассы `Gestalt`, `MomentReport`, `BackgroundReport`, `DreamReport`, `AggregateDelta`, `AggregateSnapshot`, `GeneralReport`; чистые функции `gestalt_dedup_key`, `itch_score`, `decide_priority`, `should_act`, `should_run_dream`, `build_aggregate_delta` (никаких импортов graph/dialogue/storage, часов/IO).
- `griga/reflection/gestalt.py` — `gestalt_node_name`, `open_gestalt`, `close_gestalt`, `load_gestalt`, `list_gestalts`, `find_open_gestalts`, `apply_trace_to_gestalts` (используется фазой A и пост-сессией), `apply_reflection_report_to_gestalts`, (опционально) `purge_gestalts_for_user`. Использует `TimeProvider`/`now` (без `datetime.now`), `NodeType.EVENT`, `scope="user"`, `origin="inferred"`, `graph.add_node` для создания, `graph.storage.save_node` для обновления metadata (как `AnswerTraceWriter.write`, `tracing/service.py:101–106`). В легаси/`owner_id=None` — no-op.
- `griga/reflection/moment.py` — `MomentReflection.observe(trace, *, owner_id, session_id, turn_id, now=None)` (фаза A); no LLM/IO/сети; ошибки не выходят наружу (вызывает `Dialogue._moment_reflection`).
- `griga/reflection/dream.py` — `DreamReplay.run(...)`, `DreamDecision.should_run(...)`, `has_dream_replay(graph, owner_id, session_id)`; читает `list_answer_traces`/`load_answer_trace` 0.6; `EdgeService.update_weight`/`kg.set_status`; пишет сервисное событие `kind="dream_replay"` (`service=True`); идемпотентность по `(owner_id, session_id)`.
- `griga/reflection/background.py` — `is_session_idle(meta, now)`, `BackgroundTrigger(graph, config, *, clock=None).check(*, session_meta=None, registry=None, owner_id=None, now=None) -> BackgroundReport`; только `is_idle_at`/`registry.idle`; без потоков/таймеров/`sleep`; `NoopBackgroundLoop` не меняется.
- `griga/reflection/aggregates.py` — `record_reflection_aggregate(storage_or_graph, delta, *, now=None)` (глобальный бакет `reflection_aggregate_global`, `scope="global"`, `owner_id=None`, `service=True`, `origin="inferred"`, через безвладельческий системный граф), `load_aggregate_snapshot(storage_or_graph) -> AggregateSnapshot` (фильтр `owner_id is None and scope=="global" and kind=="reflection_aggregate"` до чтения metadata), `GeneralReflection.run(snapshot, *, now=None) -> GeneralReport`, `run_general_reflection(storage_or_graph, config, *, now=None) -> GeneralReport` (пишет `general_reflection_global`, `service=True`, только производные числа/коды).

### 2.2. Изменения существующих файлов (минимальны)
- `griga/config.py`: `ReflectionConfig` (frozen dataclass) + `Config.reflection` + `"reflection"` в `_KNOWN_SECTIONS` + парсинг `[reflection]` в `load_config` + валидация в `_validate`. Старые конфиги без секции → дефолты. `[sessions]`/`[tracing]` не меняются.
- `config.toml`: новая секция `[reflection]` с комментариями и дефолтами. Без литерала `llm` и запрещённых токенов grep 0.5.
- `griga/dialogue.py`: в `__init__` (аддитивно) `self.moment_reflection = MomentReflection(self.graph, self.config)` и `self.dream_replay = DreamReplay(self.graph, self.config)` (или создание по месту; параметры `__init__` не меняются); в `_turn_body` после `answer_trace = self._record_answer_trace(...)` (887) — `if answer_trace is not None: self._moment_reflection(answer_trace)`; новые методы `_moment_reflection`, `_post_session_reflection(report)` (встройка в `close_session` между 1630 и 1631, в try/except debug), `sleep_replay(*, now=None) -> DreamReport | None` (явный запуск по решению), `maybe_background_reflection(*, now=None) -> BackgroundReport` (явная проверка `is_idle`), `reflection_aggregate_delta() -> AggregateDelta | None` (чистый расчёт счётчиков сессии для публикации). `Dialogue.turn(self, text: str) -> TurnResult`, `TurnResult`, `close_session(self, now=None) -> ReflectionReport` — сигнатуры/семантика 0.4–0.6 сохраняются.
- **Не меняются:** `griga/learning/reflection.py`, `griga/learning/episode.py`, `griga/tracing/*` (включая `marks.py`), `griga/graph/*`, `griga/thinking/spreader.py`, `griga/speech/*`, `griga/storage/*`, `griga/storage/schema.sql`, `griga/logger.py` (новые события проходят общий санитайзер), `griga/session/*`, `griga/environment/*`, `griga/body/*`, baseline 0.1.
- **Опционально (урезаемо):** `griga/interfaces/cli.py` — `/reflect [status|dream|general|background]` в `_run_chat` без вызова `turn()`; `agent.py` — только если успеваем. В DoD-ядро не входит.

### 2.3. Конфиг `[reflection]` (черновик; канон — в `11-0-7-contract.md`)
```toml
[reflection]
# Блок 0.7: рефлексия v1 (гештальты, фон по is_idle, сон-реплей, агрегаты).
enabled = true
max_open_gestalts = 200
itch_tension_weight = 1.0
itch_occurrence_weight = 0.5
itch_age_weight = 0.1
itch_age_cap_hours = 168.0
priority_threshold = 1.0
dream_enabled = true
dream_min_open_gestalts = 1
dream_supported_boost = 1.05
dream_contradiction_penalty = 0.95
dream_min_supported_mentions = 2
dream_max_ops = 50
background_enabled = true
background_min_itch = 1.0
general_enabled = true
```

### 2.4. Приватность и границы
- Гештальты — личные (`user`), без текста/лемм/имён, только id/хэши/коды/числа/ISO-время (`TimeProvider`).
- Сон-реплей — только в владельческом контексте; в легаси (`owner_id=None`) no-op.
- Общая рефлексия — только `AggregateSnapshot` (счётчики/коды), без `user:{id}`; глобальные узлы — `service=True` и `owner_id=None`; ACL/карантин не меняются; запись `global` — только системным контекстом (`owner_id=None`), пользовательская запись в `global` по-прежнему запрещена.
- Логи — только счётчики/коды/короткие строки; без сырых текстов; логи в граф не пишутся (DEBT-104).

---

## 3. Задачи Антону (P1–P5)

| № | Задача | Зависимости | Оценка |
|---|---|---|---|
| **P1** | `[reflection]` в `config.py`/`config.toml` + `ReflectionConfig` + валидация; `griga/reflection/{__init__,models,gestalt,moment}.py`: константы, `Gestalt`, `gestalt_dedup_key`, `itch_score`, `decide_priority`, `should_act`, `open/close/list/load_gestalt`, `apply_trace_to_gestalts`, `MomentReflection.observe`; встройка `_moment_reflection` в `Dialogue._turn_body` (после 887) и поле в `__init__`; тесты `test_0_7_reflection_config.py`, `test_0_7_gestalt_model.py`, `test_0_7_moment_reflection.py` | 0.6/0.3/0.4 готовы | 0.75 дн |
| **P2** | `griga/reflection/dream.py`: `DreamDecision`, `DreamReplay.run`, `has_dream_replay`, событие `dream_replay`; `_post_session_reflection` в `Dialogue.close_session` (между M51 `Reflection.run` 1630 и purge 1631, try/except debug); `Dialogue.sleep_replay`; применение к гештальтам `apply_reflection_report_to_gestalts`; тесты `test_0_7_dream_replay.py`, `test_0_7_two_phase_retention.py` | P1 | 0.75 дн |
| **P3** | `griga/reflection/background.py` (`is_session_idle`, `BackgroundTrigger.check`, `BackgroundReport`), `Dialogue.maybe_background_reflection`; `griga/reflection/aggregates.py` (`AggregateDelta`, `AggregateSnapshot`, `build_aggregate_delta`, `record_reflection_aggregate`, `load_aggregate_snapshot`, `GeneralReflection.run`, `run_general_reflection`), `Dialogue.reflection_aggregate_delta`; тесты `test_0_7_background_idle.py`, `test_0_7_private_general.py`; (опционально) `purge_gestalts_for_user` | P1, P2 | 0.75 дн |
| **P4** | Прогоны: полный `pytest -q -o addopts=` (1333+новые, 0 skipped), `[pg]` 7, регрессия 25 + `capture_regression_baseline.py --check`, `pyflakes griga scripts`, `scripts/migrate_0_2.py --check`, `test_0_3_no_direct.py`, `test_0_5_no_llm.py`/`russian_only`/`construction_nodes` (175/36), `test_0_6_*`; SQL-сверка рабочей БД read-only (Даша 18/6, «Пользователь» 200/258, новые kind = 0); отчёт `20-anton-report.md` | P1–P3 | 0.25–0.5 дн |
| **P5** | (опционально/урезаемо) CLI `/reflect` в `cli.py`; тест CLI; расширенные тесты; `purge_gestalts_for_user` | P3 | 0–0.25 дн |

**Порядок обязателен:** P1 → P2 → P3; P4 после P3. P5 можно урезать без влияния на DoD.

---

## 4. Риски и урезание при затягивании

1. **Retention/межсессионная (главный риск).** Снят решением: purge 0.6 остаётся; 0.7 читает `answer_trace` до purge в `close_session`; состояние переносится гештальтами. Проверка: `test_0_6_trace_cascade.py:240–274` зелёный; `test_0_7_two_phase_retention.py`.
2. **Гештальт vs service-фильтр 0.6.** Снят: гештальт обычный узел без контентных рёбер; `marks.py` не трогаем; служебные узлы 0.7 — `service=True`. Проверка: `test_0_6_service_filter.py`, `test_0_7_gestalt_model.py`.
3. **«Гриша решает» без мышления.** Простая формула `itch` + порог + сортировка; всё в конфиге; тесты детерминизма/tie-break.
4. **Фон без цикла.** Только явный вызов `BackgroundTrigger.check`/`maybe_background_reflection`; никаких потоков/таймеров; тест «часы идут — ничего не происходит».
5. **Общая рефлексия и ACL.** Общая не принимает граф/`owner_id`; читает только глобальные агрегат-бакеты; запись глобальных узлов — системным `owner_id=None` контекстом; пользовательская запись в `global` по-прежнему запрещена; карантин не трогаем.
6. **Двухфазность и `Dialogue.turn`.** Только один вызов после `_record_answer_trace`; ошибки глушатся; сигнатура/`TurnResult`/0.4–0.6 не меняются; легаси no-op.
7. **Дублирование M51.** M51 не меняется; сон-реплей исключает рёбра из `ReflectionReport` этой сессии; разные источники (эпизод vs `answer_trace`).
8. **Закрытие гештальта.** Критерий детерминированный (`supported/soft` по `dedup_key`; `confirmed` из M51); не таймер; лимит открытых.
9. **Даша/пользователь.** Только `MemoryStorage`/временные `uuid4()`; SQL-сверка до/после; никаких изменений в рабочей БД.
10. **Срок.** При затягивании режем P5, «обобщённые факты» сверх счётчиков, расширенные тесты; DoD-ядро не режем (вопрос 14).

---

## 5. DoD 0.7 (чек-лист)

- [ ] Гештальты: `NodeType.EVENT`+`kind="gestalt"`, `scope="user"`, `owner_id`, `origin="inferred"`, `service=False`; открыт/закрыт; `itch` (Зейгарник) вычисляется; правило приоритета (простое, не мышление); закрытие по выполнению (`resolved`/`confirmed`); лимит; без таймера; в легаси no-op.
- [ ] Триггеры: гештальт (в ходе/пост-сессия), фон (`is_idle` из `SessionMeta`/`SessionRegistry`), сон-реплей (по решению); **не таймер** (часы сами ничего не запускают).
- [ ] Фон: порог `idle_threshold_seconds` из `[sessions]`; проверка явным вызовом; без фонового цикла/потоков; `NoopBackgroundLoop` не изменён; решение — правило Гриши.
- [ ] Сон-реплей: читает `answer_trace` до purge; веса/статусы без LLM; идемпотентен; не дублирует M51; событие `dream_replay` (`service=True`).
- [ ] Частная/общая: частная читает `user/self` по ACL, пишет `user`; общая — только агрегаты (счётчики/коды), не читает `user:{id}`, не принимает граф/`owner_id`; глобальные узлы `service=True`; ACL/карантин не сломаны.
- [ ] Агрегаты реализованы: `AggregateDelta`/`AggregateSnapshot`, бакет `reflection_aggregate`, `GeneralReflection` → `general_reflection`; без id/имён/текста.
- [ ] Двухфазность: в моменте (`MomentReflection` после `_record_answer_trace`) + после (`close_session`: M51 → 0.7 до purge); `Dialogue.turn`/`TurnResult`/контракт 0.4–0.6 не изменены.
- [ ] Связь с 0.6: `close_session` вызывает `Reflection.run` до purge; 0.7 читает `answer_trace` до purge; purge/каскад 0.6 не сломаны; `retention_days=7` не изменён, автосвипа нет; решение зафиксировано в ADR-входе.
- [ ] Тесты: новые файлы 0.7 (7 файлов); полный `pytest -q -o addopts=` → `1333+new passed, 0 failed, 0 skipped`; `[pg]` 7 passed (или явный skip с фиксацией); `pyflakes griga scripts` — 4 известных; `scripts/migrate_0_2.py --check` OK; `test_0_3_no_direct.py`, `test_0_5_no_llm.py`/`russian_only`/`construction_nodes` (175/36), `test_0_6_*` зелёные.
- [ ] Регрессия 25: 25/25 allowed, failed=0, `response_sha256` = baseline (`09b0c2a9…`), `capture_regression_baseline.py --check` OK; baseline-файлы 0.1 и `30-regression-realizer.json` не перезаписаны.
- [ ] Даша/пользователь: тесты только `MemoryStorage`/временные `uuid4()`; SQL: Даша 18/6 (5 user/1 session; 4 legacy + 2 user origin), «Пользователь» 200/258, NULL 0/0, новые kind=0, `answer_trace=0`, `construction_nodes=0`, `sessions_total=0`, `temp_users=0`, `user_quotas=0`, пул 0/16, 7 таблиц.
- [ ] Документы: `10/11/12/13` на месте; `00/01` не перезаписаны; `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (архитектор) позже; текст ADR — за пользователем.
- [ ] Гигиена: `foundation`; `main`/тег не тронуты; 17 удалённых `bug-reports/*.md` и личный txt не в индексе; `.env` не читался; `logs/` в `.gitignore`; коммитов/пуша нет (до команды лида).
- [ ] Приёмка Даши: ТС-01…ТС-15 PASS (0 FAIL) по `13-dasha-requirements.md`; дефектов кода нет или цикл исправлений закрыт.

---

## 6. Синхронизация с 0.8/0.9 (сводно)
- **0.8:** независима; 0.7 не трогает trust/promotion/ACL; 0.8 может параллельно после 0.2; метаданные 0.7 стабильны.
- **0.9:** забирает DEBT-015 (purge гештальтов/`dream_replay`-событий владельца, `answer_trace`-свип), живые доки, мёртвый код; 0.7 не ждёт 0.9; 0.6 `delete_node`/`delete_graph_events` переиспользуются.

## 7. Границы «НЕ делаем»
Phase 2/3 (полная self-модель, воспитание/отношения, математическое доказательство гештальта, мышление/выбор действия, фоновый цикл); trust (0.8); хвосты/DEBT-015 (0.9); LLM/генеративная модель (удалён в 0.5; в новом коде/тестах/конфиге — без запрещённых токенов); en/zh; потоки/диск/гормоны; новые `NodeType`/таблицы/DDL/миграции; новые интенты/конструкции (36/175 не менять); изменение `Dialogue.turn`/`TurnResult`/`close_session`-контракта 0.4–0.6; перезапись baseline; рефлексия по расписанию/таймеру; запись в рабочую БД; ADR 0.2–0.6 (за пользователем).
