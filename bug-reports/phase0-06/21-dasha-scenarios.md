# 21-dasha-scenarios.md — Формальные тест-сценарии приёмки блока 0.6 «Трассировка причины (`answer_trace`)»

- **Дата:** 31.12.2026
- **Роль:** Даша, тестировщик Griga AGI
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`; HEAD `4164919` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` (объект `ee36c65e…`) → коммит `518569c`
- **Вход:** `13-dasha-requirements.md` (главный чек-лист, ТС-01…ТС-12), `10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`, `00-source-plan-0.6.md`, `20-anton-report.md`, код/тесты 0.6 на HEAD `4164919` + рабочие изменения 0.6
- **Результаты:** `22-dasha-report.md`

## Общие правила приёмки (применяются ко всем ТС)

1. **Изоляция графов.** Профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`) — эталон на входе/выходе: **18 узлов / 6 рёбер** (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` — 5 `user` / 1 `session`, `origin`: 4 `legacy` + 2 `user`), NULL `scope/origin` 0/0, `answer_trace`-узлов 0. «Пользователь» (`id=a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200/258** (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`), `answer_trace` 0. Три профиля (`пользователь`, `Саша`, `Даша`), `construction_nodes` 0, `answer_trace_total=0`, `sessions_total=0`, `temp_users=0`, пул `0/16`, `nodes_total/edges_total=999/1093`, `graph_events_total=2950`, 7 таблиц схемы.
2. **Запись.** Все проверки записи/трасс/сессий — на `MemoryStorage` (pytest и временные скрипты) с временными `owner_id=uuid4()`; в рабочую БД — только read-only SQL. В профиле Даши — только безопасное чтение, `/status`, `/history` без ходов (с очисткой созданных сессионных строк и повторной SQL-сверкой).
3. **Конфиг/приватность.** `.env` не читается и не цитируется; `config.toml` не изменяется; в отчётах нет сырых личных текстов из `logs/` (только пути, схема, счётчики/хэши).
4. **Baseline.** `bug-reports/phase0-01/14-regression-baseline.{json,md}` и `bug-reports/phase0-05/30-regression-realizer.json` не перезаписываются; sha256 до/после совпадают; `capture_regression_baseline.py --check` → `CHECK OK`.
5. **Гигиена.** Только `foundation`; `main`/тег не трогаются; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не индексируются; коммитов/пуша/стейджа нет; пишутся только `21-dasha-scenarios.md` и `22-dasha-report.md`.
6. **Критерий PASS.** ТС получает **PASS** только при полном воспроизводимом выполнении всех пунктов; частичное выполнение — **FAIL**; следующий пункт — **skip/непроверено** — не PASS. Пункты, вынесенные за рамки 0.6 (полный `DEBT-015`, ADR-текст пользователя, `99-final-report.md` архитектора), фиксируются как ограничения/зоны ответственности, а не FAIL. Отсутствие отдельного `[pg]`-теста для `delete_graph_events` фиксируется как ограничение (не PASS для непроверенной части).

---

## ТС-01. Конфиг `[tracing]` и чистый `AnswerTraceBuilder` (P1)

**Цель:** проверить конфигурацию трассировки, модуль признаков служебных узлов, чистый builder, `claim_hash`, лимит N/приоритет и отсутствие текста.

**Предусловия:** ветка `foundation`, рабочие изменения 0.6; тесты запускаются из корня `H:\GRISHA\griga-v01` через `.\.venv\Scripts\python.exe`.

**Данные:** `griga/config.py`, `config.toml`, `griga/tracing/marks.py`, `griga/tracing/builder.py`; синтетические `ResponsePlan`/`PlanClaim`/`VerificationResult` с временными UUID; 9-claim синтетический план (2 unsupported с низкой активацией, 7 supported с разной активацией); 3-claim/N=8, 3-unsupported/N=2, N=0/2/4/8.

**Шаги:**
1. Проверить `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`, поле `Config.tracing`, наличие `"tracing"` в `_KNOWN_SECTIONS`; `load_config()` из корневого `config.toml` и из старого конфига без `[tracing]` → дефолты; кастомный конфиг (`enabled=false`, `max_trace_claims=2`, `retention_days=3`); невалидные (`max_trace_claims<0`, `retention_days<1`, bool вместо int, строка вместо bool) → `ValueError`; секция `[tracing]` с комментариями в `config.toml`.
2. Проверить `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS={"answer_trace","session_episode","reflection"}`, `is_service_node` на `service=True`, на каждом `kind`, обычном узле, `None`, объекте без metadata.
3. Проверить таблицу `AnswerTraceBuilder.should_trace`: `claims_total>0` все supported → True; с unsupported → True; `claims_total=0, has_unsupported=True` (unsupported-вердикт вне плана) → True; `claims_total=0` без unsupported → False; служебные интенты (`small_talk`, `dialogue_meta`, `поздороваться`) даже с claims → False; `plan is None` → False; unknown-claim `relation="—"` (`claims_total=1`) → True; пустой `уточнить` → False.
4. Проверить `build`: поля `TraceClaim` (`claim_hash`, `edge_ids`, `node_ids`, `relation`, `activation`, `verdict`, `source`, `sentence_index`, `epistemic`, `in_text`, `dropped`); `edge_ids` из `source_edge_id`; `node_ids` из `source_node_ids`; `activation = round(max(activation_map[node_ids]), 4)` и `0.0` без узлов; сопоставление с `VerificationResult.claims` по нормализованному триплету; дубли вердиктов → худший (`contradicted > unsupported > stale > soft > supported`), минимальный `sentence_index` при равенстве; `"—"` → `supported`/`-1`; несовпадение → `unverified`; `verification=None` → `unverified` (и `supported` для `"—"`); `source`: `symbolic` (ребро/узлы/`"—"`), исторический llm-источник без ребра/узлов (`edge_ids=[]`, `verdict="unsupported"`, литерал в тестах собирается `"l"+"lm"`), `"mixed"` принимается `AnswerTrace.from_metadata`; агрегаты `claims_total/supported/unsupported/contradicted/stale/soft/dropped/has_unsupported/epistemic_counts/answer_source`; инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`.
5. Проверить `claim_hash`: `"sha256:"` + 64 hex; без кириллицы/лемм; `!= sha256(subject|relation|object)`; детерминизм для ребровых/узловых (в т.ч. порядок `node_ids`); случайный opaque для безопорных; невозможность восстановления текста.
6. Проверить `AnswerTrace.to_metadata(max_trace_claims)`: для 9 claims при N=2 — 2 подробных unsupported; при N=4 — 2 unsupported + 2 supported с максимальной активацией; равная активация → порядок `claim_hash` ↑; `claims_total ≤ N` (3 claims, N=8) — все 3, `other_claims_count=0`, `other_claim_hashes=[]`; `N=0` — `claims=[]`, все хэши; unsupported > N (3 unsupported, N=2) — 2 подробных, `claims_unsupported=3`, `has_unsupported=True`; в JSON metadata нет ключей `subject/object/label/text` и слов реплики; `other_claim_hashes` — только `sha256:`-строки.
7. Проверить `to_log_payload()`: только счётчики/коды/хэши, без ключей `claims`/`text`/имён; `claim_hashes` — `sha256:`-строки.
8. Прогнать `tests/test_0_6_tracing_config.py`, `tests/test_0_6_answer_trace_builder.py` и `-k "limit or priority or max_trace"`.

**Ожидаемый результат:** все проверки п. 1–8 истинны; оба тестовых файла зелёные; в metadata/логе нет текста и имён.

**Способ доказательства:** `pytest tests/test_0_6_tracing_config.py tests/test_0_6_answer_trace_builder.py tests/test_0_6_answer_trace_node.py tests/test_0_6_service_filter.py tests/test_0_6_trace_cascade.py tests/test_0_6_explanation.py -q -o addopts=` (в составе 48 passed); `pytest tests/test_0_6_answer_trace_builder.py -k "limit or priority or max_trace" -q -o addopts=`; вывод сценарного скрипта (дефолты/флаги `is_service_node`/таблица `should_trace`/`claim_hash`/`to_metadata` N=2,4,8,0/ключи payload).

**Критерий PASS/FAIL:** PASS при совпадении всех пунктов и зелёных тестах; любое расхождение или непроверенный пункт — FAIL (кроме явно зафиксированных ограничений вне 0.6).

---

## ТС-02. Узел `answer_trace` в пользовательском контексте и изоляция легаси (P2)

**Цель:** проверить запись узла `answer_trace` из `Dialogue` только в пользовательском контексте, metadata/события/идемпотентность, легаси-изоляцию, выключенный флаг и ingest/restore.

**Предусловия:** `MemoryStorage`, временный `owner_id=uuid4()`, `Dialogue(..., learning=False, trace_logger=...)`; `session_id`/`session_meta` по контракту.

**Данные:** значимый ход «трава — это растение»; синтетический граф; `Config(tracing=TracingConfig(enabled=False))`; legacy `Dialogue` с `owner_id=None`; длинный ingest-текст; реплика «все те же».

**Шаги:**
1. На `MemoryStorage`/временном `owner_id`/`session_id` выполнить значимый ход. Проверить: `turn.answer_trace` — `AnswerTrace`; `dialogue.last_answer_trace is turn.answer_trace`; `dialogue.answer_traces[-1]` — он же; узел в графе: `NodeType.EVENT`, `name == f"answer_trace_{session_id}_{turn_id}"`, `owner_id`, `scope="user"`, `origin="inferred"`, `confidence=1.0`; `metadata`: `schema="griga.answer_trace.v1"`, `kind="answer_trace"`, `service is True`, `source="answer_trace"`, `owner_id` (str), `session_id`, `scope="user"`, `turn_id` (int, `== turn.plan.turn_index`), `intent`, `construction_id`, `answer_source`, `claims_total…claims_dropped`, `has_unsupported`, `epistemic_counts` с ключами `know/suppose/unknown`, `claims` (≤ `max_trace_claims`), `other_claim_hashes`, `other_claims_count`, `created_at` (ISO), `max_trace_claims`; в JSON metadata нет слов «трава»/«растение» и ключей `subject/object/label/text`; `TurnResult` имеет поле `answer_trace` с дефолтом `None`; `inspect.signature(Dialogue.turn) == (self, text)`; `TurnSnapshot` не изменён.
2. Проверить `storage.events`/`graph_events`: событие с `entity_id == node.id`, `entity_type="node"`, `action="create"`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id`.
3. Повторный `writer.write(trace)` с теми же `session_id/turn_id`: число узлов не растёт, metadata обновляется.
4. Legacy: `KnowledgeGraph(MemoryStorage())` без `owner_id`, значимый ход → узлов с `kind="answer_trace"` **0**; `turn.answer_trace` — `AnswerTrace` (scope `"session"`); событие `ANSWER_TRACE` эмитится; граф/тексты регрессии 25 не изменились.
5. `tracing.enabled=false`: нет узла, `turn.answer_trace is None`, `last_answer_trace is None`, `answer_traces == []`, события `ANSWER_TRACE` нет.
6. `ingest` (длинный текст) и restore («все те же»): `turn.answer_trace is None`; для ingest `turn.plan is None`; узлов `answer_trace` 0; для restore число узлов не растёт (как 0.5).
7. Прогнать `tests/test_0_6_answer_trace_node.py`, старые `tests/test_0_5_*`, `tests/test_0_4_logs.py`, `tests/test_0_5_logs_plan.py`.

**Ожидаемый результат:** все пункты выполнены; узел и metadata соответствуют kanonу; легаси не пишет узлов; тесты зелёные.

**Способ доказательства:** `pytest tests/test_0_6_answer_trace_node.py -q -o addopts=` (в составе 48 passed); вывод сценарного скрипта (поля узла/metadata/события/идемпотентность/legacy/disabled/ingest/restore); `inspect.signature(Dialogue.turn)`; SQL: `answer_trace_total=0` в рабочей БД.

**Критерий PASS/FAIL:** PASS при полном совпадении; любое расхождение — FAIL.

---

## ТС-03. Критерий значимого ответа (интеграция) (P2)

**Цель:** проверить интеграционный критерий `claims_total > 0 or has_unsupported` и исключения на уровне `Dialogue`.

**Предусловия:** `MemoryStorage`, временный `owner_id`, `session_id`; для синтетических случаев — подмена `realizer.realize`/`verifier.verify` по образцу `test_0_5_verifier_realizer.py`.

**Данные:** «трава — это растение» (обычный факт); «привет» (`поздороваться`); «давай поговорим» (`small_talk`); реплика `dialogue_meta` из регрессии; вопрос о неизвестном термине (`что такое bioshock?`); синтетический план без claims + `VerificationResult` с unsupported-claim вне плана; синтетический план без claims + обычный `allowed=True` без claims.

**Шаги:**
1. Обычный факт-ответ: трасса есть (`turn.answer_trace is not None`), узел `answer_trace` есть, `claims_total > 0`.
2. Служебная болтовня: для каждой реплики `turn.answer_trace is None`, `answer_trace`-узлов 0, события `ANSWER_TRACE` нет.
3. Незнание: unknown-claim (`relation="—"`, `epistemic="unknown"`, `claims_total=1`) → трасса/узел есть, claim подробный (если ≤N), `verdict="supported"`.
4. Синтетика `claims_total=0, has_unsupported=True`: трасса есть; `has_unsupported is True`, `claims_total == 0`; узел `answer_trace` записан (owner context).
5. Синтетика `claims_total=0, has_unsupported=False`: `should_trace=False`, трассы/узла нет.
6. Регрессия 25 на `MemoryStorage` без `owner_id`: `answer_trace`-узлов нет; `response_sha256` 25/25 = baseline; `allowed=25`, `failed=0`.

**Ожидаемый результат:** таблица реплик соответствует критерию; synthetic-граничные случаи дают ожидаемое наличие/отсутствие трассы; регрессия 25 не хуже baseline.

**Способ доказательства:** `pytest tests/test_0_6_answer_trace_node.py tests/test_0_6_answer_trace_builder.py -q -o addopts=`; вывод сценарного скрипта (реплика → intent → трасса/узлы/событие); `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 12 passed; `capture_regression_baseline.py --check` → CHECK OK.

**Критерий PASS/FAIL:** PASS при совпадении всех пунктов; частичное — FAIL.

---

## ТС-04. Лимит N и приоритет (P1–P2)

**Цель:** проверить лимит `max_trace_claims`, приоритет `unsupported/contradicted/dropped`/исторический источник → активация ↓ → `claim_hash` ↑, `N=0`, полные агрегаты и интеграцию лимита в узле.

**Предусловия:** `MemoryStorage`, временный `owner_id`; `Config(tracing=TracingConfig(max_trace_claims=2))`; синтетический план из 9 claims.

**Данные:** 9 claims: 2 `unsupported` с низкой активацией, 7 `supported` с разной активацией; 3 claims/N=8; 3 unsupported/N=2; 5 claims интеграционно с `max_trace_claims=2`; равная активация у 3 claims.

**Шаги:**
1. Интеграция: `max_trace_claims=2` → в узле `metadata["claims"]` ≤ 2 подробных, `other_claims_count == claims_total - len(claims)`, `other_claim_hashes` — только `sha256:`-строки; агрегаты полны.
2. Синтетика 9 claims: `to_metadata(2)` → 2 подробных unsupported (приоритет выше активации); `to_metadata(4)` → 2 unsupported + 2 supported с наибольшей активацией (0.7, 0.6); при равной активации порядок по `claim_hash` ↑; `to_metadata(8)` → 8 подробных, 1 в `other_claim_hashes`.
3. `claims_total ≤ N` (3 claims, N=8): все 3 подробно, `other_claims_count=0`, `other_claim_hashes=[]`.
4. `N=0`: `claims=[]`, все хэши в `other_claim_hashes`/`other_claims_count`, агрегаты на месте.
5. Unsupported > N (3 unsupported, N=2): подробных 2, `claims_unsupported=3`, `has_unsupported=True`.
6. `claim_hash` из `other_claim_hashes` сопоставляется с claim'ами/повторной сборкой ребровых claims (детерминизм); текста нет.
7. Прогнать `pytest tests/test_0_6_answer_trace_builder.py -k "limit or priority or max_trace"`.

**Ожидаемый результат:** все пункты выполнены; `claims`/`other_*` и агрегаты соответствуют контракту; текста в metadata нет.

**Способ доказательства:** `pytest tests/test_0_6_answer_trace_builder.py -q -o addopts=`; `-k "limit or priority or max_trace"` → 2 passed, 9 deselected; вывод сценарного скрипта (`to_metadata` N=2/4/8/0; tie-break; интеграционный узел max=2: `claims_total=5, detailed=2, other=3, max=2`).

**Критерий PASS/FAIL:** PASS при полном совпадении; любое расхождение — FAIL.

---

## ТС-05. `service`-фильтр в `Spreader`/`intents`/`find_visible_node` (P2)

**Цель:** проверить, что служебные узлы (`answer_trace`, `session_episode`, `reflection`, `service=True`) не активируются, не становятся темой/источником и не видны как видимые, при обратной совместимости.

**Предусловия:** `MemoryStorage`, временный `owner_id`; граф с обычными узлами «трава»/«растение», рёбрами и служебным узлом `answer_trace_s_0` с рёбрами к обычным; `Spreader` с `on_activate`-хуком.

**Данные:** `is_service_node`; служебные узлы `answer_trace` (с `service=True`), `session_episode`/`reflection` без `service`; произвольный `kind` с `service=True`; обычные узлы без `service`/`kind`; `ParseResult` с упоминанием имени служебного узла.

**Шаги:**
1. Проверить `is_service_node` (все варианты — из ТС-01 п.2).
2. `Spreader.initialize([service_node])` → `{}`; `step([service_node])` → `{}`, служебного нет в `last_activation`/`working_memory`; `step([grass], prior_state={service_id: 0.9, grass_id: 0.5})` → служебный выброшен из `last_activation`/`working_memory`, обычная активация идёт; `_edge_allowed(edge_to_service)` → False; `_spreading_edges(grass)` не содержит ребро к service; `working_memory({service_id: 1.0, normal_id: 0.9})` → только обычный; `on_activate` не вызван для service-узла.
3. Дублирующая проверка `kind`: узлы `session_episode`/`reflection` без `service` ведут себя так же; узел с `service=True` и произвольным `kind` — так же.
4. `graph.find_visible_node("answer_trace_s_0", None, user)` → `None`; для `session_episode`/`reflection` → `None`; `find_node` (сырой) видит узел; `intents.topic_node(parse, graph, memory, owner)` при памяти только из служебного узла → `None`; `intents.personal_subgraph_targets(...)` не включает служебный; `intents.visible_edges` не возвращает рёбра к service; упоминание имени `answer_trace_...` в реплике не даёт тему/ответ из трассы; `answer_topic(service, ...)` → `None`.
5. Обратная совместимость: обычные узлы не фильтруются; тесты `test_spreader.py`, `test_m50_activation.py`, `test_m50_weighted_spread.py`, `test_m50_context_edges.py`, `test_m50_personal_subgraph.py`, `test_m50_shared_scope.py`, `test_m48_service_words.py` зелёные.
6. `tests/test_0_6_service_filter.py` зелёный.

**Ожидаемый результат:** служебные узлы исключены во всех точках; обычные узлы и существующие тесты не сломаны.

**Способ доказательства:** `pytest tests/test_0_6_service_filter.py tests/test_spreader.py tests/test_m50_activation.py -q -o addopts=` (в составе полного прогона 1333 passed); вывод сценарного скрипта (init/step/prior/edge/working_memory/on_activate/visible/topic).

**Критерий PASS/FAIL:** PASS при полном совпадении; любое расхождение — FAIL.

---

## ТС-06. Логи, приватность и отсутствие текста в трассе (P2)

**Цель:** проверить событие `ANSWER_TRACE` в JSONL, отсутствие текста/имён в трассе и логах, неизменность `RESPONSE_PLAN`/`VERIFIER_*`, отсутствие импортов графа в `logger.py` и запись логов не в граф.

**Предусловия:** `MemoryStorage`, временный `owner_id`; `SessionLogger(tmp_path, include_text=False/True)`; `Config(logging=LoggingConfig(include_text=...))`; синтетический значимый ход; временный каталог логов.

**Данные:** «трава — это растение»; `small_talk` («привет»); `include_text=false` и `include_text=true`; `logs/`/`*.jsonl` в `.gitignore`.

**Шаги:**
1. При `include_text=false`: в JSONL schema `griga.trace.v1` есть событие `ANSWER_TRACE`; `data` содержит только `schema/intent/construction_id/turn_id/answer_source/claims_total/claims_supported/claims_unsupported/claims_contradicted/claims_stale/claims_soft/claims_dropped/has_unsupported/epistemic_counts/claim_hashes/stored_claims/other_claims_count/fallback`; ключей `text/claims/subject/object/label` нет; имена/леммы/ответ в JSONL отсутствуют; `claim_hashes` — строки `sha256:`; все записи `schema=griga.trace.v1`; `seq/ts/dt_ms/turn` на месте.
2. При `include_text=true`: `ANSWER_TRACE` тоже без текста/имён; `RESPONSE_PLAN` как в 0.5 (полный план с текстом/claims).
3. `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` для 0.6-хода не изменены; новых LLM-событий нет.
4. `logger.py` не импортирует `griga.graph`/`griga.storage`/`griga.dialogue`; логи не пишут в граф: при `trace_logger` и `small_talk` число узлов графа не меняется; при значимом ходе число `answer_trace`-узлов растёт только на 1 (и граф с логгером и без него совпадает по дельте).
5. `logs/` и `*.jsonl` в `.gitignore`; в артефакты не копируются сырые личные тексты (только пути/схемы/счётчики/хэши).
6. В `AnswerTrace`/metadata нет текста/лемм; `claim_hash` не восстанавливает текст; `to_log_payload` без имён.
7. `tests/test_0_4_logs.py`, `tests/test_0_5_logs_plan.py`, `tests/test_m30_2_trace_logger.py`, `tests/test_0_5_no_llm.py` зелёные.

**Ожидаемый результат:** все пункты выполнены; JSONL-событие содержит только счётчики/коды/хэши; тесты зелёные.

**Способ доказательства:** `pytest tests/test_0_6_answer_trace_node.py tests/test_0_4_logs.py tests/test_0_5_logs_plan.py tests/test_m30_2_trace_logger.py tests/test_0_5_no_llm.py -q -o addopts=`; фрагмент JSONL `ANSWER_TRACE` (ключи/счётчики/хэши, без имён); AST-импорты `logger.py`; `.gitignore`; вывод сценарного скрипта (records=13, schema, keys, privacy, delta графа).

**Критерий PASS/FAIL:** PASS при полном совпадении; утечка текста/имён или расхождение — FAIL.

---

## ТС-07. Каскад, retention и `graph_events` (P3)

**Цель:** проверить удаление трасс по владельцу/сессии, `graph_events`, `close_session` после рефлексии, retention, `graph.delete_node` и `storage.delete_graph_events`, а также зафиксировать границы 0.6/0.9.

**Предусловия:** только `MemoryStorage`, временные `owner_id`/сессии; `AnswerTraceWriter` с `FakeTimeProvider`/`SystemTimeProvider` по контракту; рабочая БД — только read-only SQL.

**Данные:** два владельца A/B, по 1–2 трассы (writer/Dialogue); `Dialogue` с `session_meta` и `close_session()`; retention: `now=2026-01-20T12:00:00+00:00`, `retention_days=7`, узлы `now-8 дней`, `now-6 дней`, без `created_at`, с нечитаемым `created_at`; обычные узлы/рёбра и события владельца.

**Шаги:**
1. Создать трассы/события у A и B (Dialogue или `writer.write`) → узлы `answer_trace` и `graph_events` есть у обоих.
2. `purge_answer_traces(graph, owner_id=A)`: удалены только `answer_trace`-узлы A и их события; узлы/рёбра B, обычные узлы/рёбра A не тронуты; счётчик > 0; повторный вызов → 0.
3. `purge_answer_traces_for_user(graph, A)` эквивалентен п.2; после purge нет событий с `entity_id` удалённых узлов и событий `owner_id=A, source="answer_trace"`; прочие события A (обычный `create`) живы.
4. `purge_answer_traces(graph, session_id=...)` удаляет только трассы указанной сессии; у B/другой сессии живы.
5. `close_session`: `Dialogue` с `owner_id=A`, `session_id=s1`, валидным `session_meta`; значимый ход → узел `answer_trace`; `close_session()` → `ReflectionReport` получен (рефлексия выполнена до purge), узлы сессии и их события удалены, `answer_traces == []`, `last_answer_trace is None`; узел другой сессии/владельца жив; повторный `close_session()` не падает и идемпотентен.
6. Retention: `purge_expired_answer_traces(graph, now=fixed, retention_days=7, owner_id=A)` → узел `now-8д` удалён, `now-6д` жив, без `created_at`/нечитаемый — удалён; события удалённых удалены.
7. `graph.delete_node(node_id)`: узел удалён из `graph.nodes`/индексов/`storage`, инцидентные рёбра удалены; повторный вызов — no-op; обычные узлы/рёбра не затронуты (негативный тест на не-`answer_trace` узле).
8. `storage.delete_graph_events(entity_ids=..., owner_id=..., source=...)`: на `MemoryStorage` фильтрует по всем заданным условиям, возвращает счётчик; без фильтров/пустой `entity_ids` → 0; события с `before/after/source/session_id/owner_id/scope` не ломаются (несовпавшие остаются целыми).
9. Вне 0.6: полный `delete_user`/DEBT-015 не реализован — зафиксировать «в 0.9» (не FAIL); SQL read-only: `answer_trace`-узлов 0, `graph_events` не изменились (2950).
10. `tests/test_0_6_trace_cascade.py` зелёный; проверить наличие/отсутствие отдельного `[pg]`-теста на `delete_graph_events` и зафиксировать ограничение (не PASS для непроверенного).

**Ожидаемый результат:** пункты 1–8, 10 выполнены на `MemoryStorage`; п.9 зафиксирован; ограничение по `[pg]`/`delete_graph_events` отмечено явно.

**Способ доказательства:** `pytest tests/test_0_6_trace_cascade.py -q -o addopts=` (6 passed в составе 48); вывод сценарного скрипта (purge/счётчики/события/close_session/retention); `grep` по тестам: `delete_graph_events` встречается только в `tests/test_0_6_trace_cascade.py`, `@pytest.mark.pg` среди них нет; SQL: `answer_trace_total=0`, `graph_events_total=2950`.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов контракта 0.6 (MemoryStorage) и корректной фиксации ограничения по Postgres-ветке; непроверенная Postgres-ветка `delete_graph_events` — ограничение (не PASS для этой части); частичное выполнение — FAIL.

---

## ТС-08. Формат объяснения на естественном языке (P3)

**Цель:** проверить читаемое объяснение из трассы без LLM/JSON, различение эпистемических статусов/вердиктов, отсутствие записи в граф, шаблоны-данные, триггерные фразы и `/why`.

**Предусловия:** `MemoryStorage`, временный `owner_id`; граф с подтверждённым ребром «трава — это → растение» (как в `test_0_6_explanation.py`) для сценария `know`; синтетические `AnswerTrace`/`TraceClaim` для статусов и вердиктов; `Dialogue` без значимых ходов для `no_trace`.

**Данные:** ход «что такое трава?» → «Объясни, почему ты сказал X» / «Почему ты так сказал?»; синтетические claims `know/suppose/unknown`, вердикты `supported/unsupported/contradicted/dropped`; удалённое ребро; claim без имён; trace с `claims_total > len(claims)`; негативные фразы «Объясни, почему небо голубое», «Почему я пошел в военкомат?», «Из-за чего я пошел в военкомат?», «Почему трава зелёная?»; `/why`.

**Шаги:**
1. После хода с фактом (подтверждённое ребро) выполнить `turn2 = dialogue.turn("Объясни, почему ты сказал X")`: ответ непустой, читаемый русский текст, не JSON (нет `{`, `"claim_hash"`, `"schema"`); содержит имена из графа, метку/отношение ребра, «знаю точно»; `turn2.intent="explain_answer"`, `construction_id="explain_answer_trace"`, `plan is None`, `answer_trace is None`; граф не изменён (узлы/рёбра), `last_answer_trace` — от прошлого хода; `ANSWER_TRACE` для объяснения не эмитится.
2. `dialogue.explain_last_answer()` возвращает эквивалентный текст; `explain_last_answer(turn_id=0)` объясняет указанный ход из `answer_traces`.
3. Синтетика: `know` → «знаю точно», `suppose` → «предполагаю», `unknown` → «не знаю точно»; `unsupported` → «не подтверждено графом», `contradicted` → «противоречит графу», `dropped` → «вырезано проверкой».
4. Claims сверх N/только хэши: в узле с `other_claims_count > 0` объяснение содержит «И ещё N утверждений без подробностей.» и не содержит текста/лемм; удалённое ребро → «ребро … (сейчас недоступно)»; claim без имён → `claim_hash_only` без падения.
5. Нет трассы: новый `Dialogue` → `explain_last_answer()` возвращает шаблон `no_trace`; `turn("Почему ты так сказал?")` возвращает его же, `intent="explain_answer"`, граф не меняется.
6. Негативные фразы не перехватываются: «Объясни, почему небо голубое» → обычный ход (не `explain_answer`); «Из-за чего я пошел в военкомат?»/«Почему я пошел в военкомат?» → обычный ход (`answer_why`, M20 зелёный); «Почему трава зелёная?» → обычный ход.
7. `/why` реализован: в CLI печатает объяснение, не вызывает `turn()`, не пишет в граф (в `griga/interfaces/cli.py` ветка `/why`; тест `test_cli_why_prints_explanation_without_turn`).
8. Шаблоны — данные `griga/tracing/explain_templates.json`: `load_explain_templates` без обязательного ключа → `ValueError`; в `explain.py` нет захардкоженных русских фраз-шаблонов (только триггерный regex и нормализация `ё→е`); `constructions.json` 175/36 и `Intent` 36 не изменены; `explain.py` не вызывает `Generator`/`Verifier`/LLM/сеть/часы.
9. `tests/test_0_6_explanation.py` зелёный; `tests/test_m20_causality.py`, `tests/test_m39_penguins.py` зелёные.

**Ожидаемый результат:** все пункты выполнены; объяснение читаемо, граф не меняется, статусы различаются, `/why` работает.

**Способ доказательства:** `pytest tests/test_0_6_explanation.py tests/test_m20_causality.py tests/test_m39_penguins.py -q -o addopts=`; фрагмент ответа на «Объясни, почему ты сказал X»; вывод по статусам/вердиктам/`no_trace`/негативным фразам; AST-проверка строк `explain.py`; проверка 175/36 и `Intent` 36.

**Критерий PASS/FAIL:** PASS при полном совпадении; любое расхождение или запись в граф — FAIL. Наблюдение о `quarantine`/`unknown` (см. `20` §4.4) фиксируется в `22` как особенность существующей семантики 0.2/0.5, а не дефект 0.6.

---

## ТС-09. Регрессия 25, baseline, no-LLM/russian-only, pyflakes (P4)

**Цель:** проверить регрессию 25/ baseline 0.1, полный pytest, `[pg]`, grep-критерий 0.5, `construction_nodes`, pyflakes и `migrate --check`.

**Предусловия:** рабочая БД доступна для `[pg]`; baseline-файлы и `30-regression-realizer.json` не изменяются; `.env` не читается/не цитируется.

**Данные:** `tests/test_0_5_realizer_regression.py`, `tests/test_m45_dialog_regression.py`, `bug-reports/phase0-01/tools/capture_regression_baseline.py`, baseline 0.1, `30-regression-realizer.json`, `griga/`, `scripts/`, `config.toml`, тесты 0.3/0.5, `scripts/migrate_0_2.py`, инструменты `--check` 0.1.

**Шаги:**
1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 12 passed; 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; `turn.answer_trace` не ломает проверки.
2. `capture_regression_baseline.py --check` → `CHECK OK`, `json_sha256=09b0c2a9…`; sha256 `14-regression-baseline.json`/`.md` до/после = `2a0e43ea…`/`aae9b2bc…`; `30-regression-realizer.json` не изменён.
3. Полный `pytest -q -o addopts=` → `0 failed`, `0 skipped`; арифметика: база 1285 + новые 48 = 1333 passed.
4. `pytest -q -o addopts= -m pg` → 7 passed, skip нет (если нет — фиксировать как непроверенное, не PASS).
5. `pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_5_construction_nodes.py tests/test_0_3_no_direct.py` зелёные; `git grep`-критерий 0.5: вне белого списка 0; `constructions.json` 175/36, `Intent` 36.
6. `pyflakes griga scripts` — только 4 известных предупреждения (`forgetting.py:14`, `constructions.py:13`, `generator.py:39`, `demo_validation.py:14`).
7. `scripts/migrate_0_2.py --check` → `ok=true`, `violations=[]`, `dasha 18/6`, `CHECK OK`; все `--check` 0.1 (`map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check`) → `CHECK OK`.

**Ожидаемый результат:** все выводы соответствуют контракту; baseline не перезаписан; полный pytest 1333/0/0; `[pg]` 7 passed без skip.

**Способ доказательства:** выводы команд (§3.9 отчёта `22`), sha256 baseline-файлов до/после, вывод grep/pyflakes/migrate/`--check`.

**Критерий PASS/FAIL:** PASS при точном совпадении всех пунктов; skip/недоступная БД/перезаписанный baseline — не PASS (FAIL или непроверено).

---

## ТС-10. Изоляция Даши/«пользователя» и SQL-сверка (P4)

**Цель:** подтвердить неизменность рабочих графов, отсутствие `answer_trace`/construction/сессий/временных пользователей и корректность профилей после всех проверок.

**Предусловия:** SQL read-only к рабочей БД; в профиле Даши — только чтение/`/status`/`/history` без ходов; временные записи (если были) очищены.

**Данные:** рабочая PostgreSQL (7 таблиц схемы), профиль Даша `d4b6fc2d-…`, «пользователь» `a4a19732-…`, «Саша» `9ed291b6-…`, `resource_pool`, `user_quotas`, `sessions`, `graph_events`.

**Шаги:**
1. SQL: Даша 18 узлов / 6 рёбер; `node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` (5 user / 1 session; 4 legacy + 2 user origin); `answer_trace` у Даши 0.
2. SQL: «пользователь» 200/258; слои как в 0.5 (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`); `answer_trace` 0.
3. SQL: NULL `scope/origin` узлов/рёбер 0/0; три профиля; `construction_nodes` всего/Даша/пользователь 0/0/0; `answer_trace_total=0`; `sessions_total=0`; `temp_users=0`; пул `slots_used=0/16`; `user_quotas_count=0`; новых таблиц/колонок нет (7 таблиц); `nodes_total/edges_total=999/1093`; `graph_events_total=2950` (не вырос).
4. `python -m griga users` → три профиля; чтение профиля Даши не создаёт узлов/сессий/квитанций; если выполнялся безопасный `/status`/`/history` — созданные строки сессии/квоты удалены, SQL повторно совпадает.
5. Временные `owner_id` в тестах 0.6 — `uuid4()` на `MemoryStorage`; в рабочую БД не попадают; в 21/22 только счётчики/хэши, без личных текстов.

**Ожидаемый результат:** все значения совпадают с эталоном; рабочая БД не изменилась.

**Способ доказательства:** SQL-запросы и вывод (§3.10 `22`); `python -m griga users`; `migrate_0_2.py --check`; повторная SQL-сверка после безопасного прогона Даши/очистки.

**Критерий PASS/FAIL:** PASS при совпадении всех значений до/после; любое отклонение — FAIL.

---

## ТС-11. Артефакты, ADR-вход и git-гигиена (P4)

**Цель:** проверить состав артефактов 0.6, готовность `12-adr-input.md`, неизменность кода/доков/конфигов и git-гигиену.

**Предусловия:** только чтение; создаются только `21-dasha-scenarios.md` и `22-dasha-report.md`; коммитов/пуша/стейджа нет.

**Данные:** каталог `bug-reports/phase0-06/`, `bug-reports/phase0-01/14-regression-baseline.*`, `bug-reports/phase0-05/30-regression-realizer.json`, git-состояние, `.gitignore`, `docs/adr/`, `docs/`.

**Шаги:**
1. В `bug-reports/phase0-06/` есть `00-source-plan-0.6.md`, `01-brief-stepa.md` (не изменены; размеры/sha256 совпадают с листингом до начала работ), `10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, созданы `21-dasha-scenarios.md`, `22-dasha-report.md`; `99-final-report.md` — зона архитектора (по мере готовности).
2. `12-adr-input.md` готов (контекст, решения 1–10, таблица «кто заполняет/читает», альтернативы, последствия, каркас); ADR в `docs/adr/` пишет пользователь — его отсутствие не блокирует приёмку (отметить в `22`).
3. `docs/`, код, тесты, конфиги Дашей не менялись (только чтение/запуск тестов); 21/22 — единственные создаваемые файлы.
4. Git: ветка `foundation`; HEAD `4164919` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` (объект `ee36c65e…`) → `518569c`; `git diff --cached --name-only` пуст; коммитов/пуша Дашей нет; 17 удалённых `bug-reports/*.md` — ` D` не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не изменялся и не в индексе; `logs/`/`*.jsonl` в `.gitignore`; baseline-файлы и `30-regression-realizer.json` не изменены (sha256).
5. В 21/22 нет сырых личных текстов из `logs/`, секретов, значений `.env`.

**Ожидаемый результат:** состав артефактов и git-состояние соответствуют контракту; входные файлы/код/доки не изменены Дашей.

**Способ доказательства:** листинг и sha256 `bug-reports/phase0-06/`; `git status --short`; `git rev-parse HEAD origin/foundation main origin/main`; `git show-ref --tags v0.10.1` и `git rev-parse 'v0.10.1^{}'`; `git diff --cached --name-only`; фрагмент `.gitignore`; sha256 baseline/`30`.

**Критерий PASS/FAIL:** PASS при совпадении состава/git-состояния; любое изменение входов/кода/доков/индекса Дашей — FAIL.

---

## ТС-12. Совместимость контракта 0.5 и 0.6 (P4)

**Цель:** проверить неизменность контракта 0.5 (`Dialogue.turn`, `TurnResult`, `TurnSnapshot`, `plan.py`, `RESPONSE_PLAN`/`VERIFIER_*`), независимость `tracing`-модулей от тяжёлых импортов и зелёные тесты 0.5.

**Предусловия:** ветка `foundation`, рабочие изменения 0.6; чтение исходников и запуск тестов.

**Данные:** `griga/dialogue.py`, `griga/speech/plan.py`, `griga/tracing/*.py`, `griga/graph/graph.py`, `griga/logger.py`, тесты 0.3/0.4/0.5/0.6.

**Шаги:**
1. `inspect.signature(Dialogue.turn)` — `(self, text: str) -> TurnResult` (без новых параметров); `TurnResult` содержит все прежние поля + аддитивное `answer_trace` с дефолтом `None`; `TurnSnapshot` не изменён; семантика `TurnResult.plan` сохранена.
2. `griga/speech/plan.py` (`PlanClaim`/`ResponsePlan`/`EpistemicStatus`/`PLAN_SCHEMA`/`to_dict`/`to_log_payload`/`allowed_statements`) не изменён (`git diff` пуст); `test_0_5_plan_epistemic.py`, `test_0_5_logs_plan.py` зелёные; `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` без изменений.
3. `Dialogue.turn` для `owner_id=None`/legacy (`Dialogue(graph, cfg)`, `--text`, `Channel.TEST`, нулевой бюджет) не изменён; `test_0_4_cli_dialog.py`, `test_cli.py`, `test_agent_cli.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m50_history.py` зелёные.
4. `builder.py`/`service.py`/`explain.py` не импортируют `dialogue`/`realizer`/`generator`/`verifier`; `marks.py` не импортирует `griga.*`; `graph.py` импортирует из `tracing` только `marks`; `import griga.tracing` не тянет сеть/LLM/тяжёлые модули (`sys.modules`/AST).
5. `test_0_3_no_direct.py` зелёный (allowlist не расширен); в `griga/tracing/*.py` нет `datetime.now(`/`time.time(`; `SessionMeta`/`TimeProvider` используются по контракту 0.4 (writer принимает `clock`, `purge_expired` — `now`).
6. `tests/test_0_5_feature_flag.py`, `tests/test_0_5_verifier_realizer.py`, `tests/test_0_5_realizer.py`, `tests/test_0_5_construction_nodes.py`, `tests/test_0_5_generated_source.py` зелёные; полный `pytest -q -o addopts=` → `0 failed`, `0 skipped`.

**Ожидаемый результат:** контракт 0.5 не изменён; новые модули изолированы; все перечисленные тесты и полный прогон зелёные.

**Способ доказательства:** `inspect.signature(Dialogue.turn)`; `git diff --stat -- griga/speech/plan.py griga/speech/constructions.json` (пусто); AST-импорты `griga/tracing/*` и `logger.py`; подпроцесс `import griga.tracing` → `HEAVY: []`; grep прямых часов (`0`); выводы целевых pytest и полного прогона 1333 passed.

**Критерий PASS/FAIL:** PASS при полном совпадении; любое изменение контракта/импортов/расхождение тестов — FAIL.

---

## Карта доказательств

| ТС | Основные доказательства |
|---|---|
| ТС-01 | pytest 48 passed (6 файлов 0.6); `-k "limit or priority or max_trace"` 2 passed/9 deselected; сценарный вывод config/marks/should_trace/claim_hash/to_metadata N=2/4/8/0/payload |
| ТС-02 | pytest `test_0_6_answer_trace_node.py` (в 48); сценарный вывод узла/metadata/события/идемпотентности/legacy/disabled/ingest/restore; signature `Dialogue.turn`; SQL `answer_trace_total=0` |
| ТС-03 | сценарный вывод реплик/unknown/synthetic zero±unsupported; регрессия 12 passed; `capture_regression_baseline.py --check` CHECK OK |
| ТС-04 | pytest `test_0_6_answer_trace_builder.py`; `-k` 2 passed; сценарный вывод N=2/4/8/0, tie-break, узел max=2 (5/2/3/2/3) |
| ТС-05 | pytest `test_0_6_service_filter.py` + полный 1333 passed; сценарный вывод Spreader/visible/topic |
| ТС-06 | сценарный вывод JSONL (records=13, schema set, ANSWER_TRACE=1, keys, privacy), include_text=true (`RESPONSE_PLAN` text/claims, `ANSWER_TRACE` без текста); AST logger imports; `.gitignore`; pytest 24/64 passed |
| ТС-07 | pytest `test_0_6_trace_cascade.py` (6 в 48); сценарный вывод purge/close_session/retention; grep отсутствия `[pg]`-теста `delete_graph_events`; SQL `answer_trace_total=0`, `graph_events_total=2950` |
| ТС-08 | pytest `test_0_6_explanation.py` (7 в 48) + `test_m20_causality.py`/`test_m39_penguins.py` в 64 passed; фрагмент читаемого объяснения; статусы/вердикты/`no_trace`/негативы; AST шаблонов; 175/36 и Intent 36 |
| ТС-09 | pytest 1333/0/0; регрессия 12 passed; `--check` CHECK OK; sha256 baseline/30; `[pg]` 7 passed; 24 passed no_llm/russian/construction/0_3; grep 3 строки; pyflakes 4; migrate/all `--check` OK |
| ТС-10 | SQL-вывод до/после (Даша 18/6, пользователь 200/258, NULL 0/0, 3 профиля, construction 0, answer_trace 0, sessions 0, temp_users 0, pool 0/16, nodes/edges 999/1093, graph_events 2950); `python -m griga users`; очистка сессии/квоты после безопасного `/status`/`/history` |
| ТС-11 | листинг/sha256 phase0-06; `12-adr-input.md`; ADR 0052 отсутствует (зона пользователя); git status/refs/tag/cached; `.gitignore`; sha256 baseline/30 |
| ТС-12 | signature; `git diff` plan.py/constructions.json пуст; AST-импорты tracing/logger; `import griga.tracing` HEAVY `[]`; grep часов `0`; полный pytest 1333 passed |
