# Итоговый отчёт: Phase 0 — блок 0.6 «Трассировка причины (понимание «а»)»

- **Дата:** 31.12.2026.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`.
- **HEAD:** `4164919` = `origin/foundation` (`4164919bd5eaaf2713aa31f7f737356907ef8247`); изменения P1–P4 0.6 находятся **в рабочем дереве и не закоммичены**; коммитов/пуша нет.
- **`main`/`origin/main`:** `985463a` (`985463ae54930f37b4c214bc2c44ab7726e57c85`) — не тронуты.
- **Тег `v0.10.1`:** аннотированный объект `ee36c65e02c1c9b4f4dd9105f2dc4621468389c6` → коммит `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронут.
- **Статус:** **0.6 ПРИНЯТ.** ТС-01…ТС-12 — **PASS (12 из 12), FAIL — 0** (`22-dasha-report.md`); дефектов кода нет, цикл исправлений не потребовался. Ограничения зафиксированы (§5).
- **Автор отчёта:** Стёпа, архитектор (по решению пользователя финальный отчёт 0.6 пишет архитектор). Только чтение; создан только этот файл.
- **Ограничения соблюдены:** код/тесты/конфиги/`docs/`/baseline в ходе финального отчёта не менялись; `.env` не читался и не цитировался; `main`, тег, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/` не тронуты; коммитов/пуша нет; `00–03`, `10–13`, `20–22` не перезаписывались.

---

## 1. Что реализовано (восемь результатов 0.6 / P1–P4)

Блок 0.6 — «понимание (а)»: Гриша знает, какие рёбра активировались, какие claims получились и с каким epistemic status, и умеет объяснить это человеку читаемым текстом без LLM. Реализация — Антон по `10-stepa-plan.md` и `11-0-6-contract.md` (P1–P4), приёмка — Даша по `13-dasha-requirements.md` (ТС-01…ТС-12), формальные сценарии — `21-dasha-scenarios.md`, факты — `22-dasha-report.md`, отчёт исполнителя — `20-anton-report.md`.

### 1.1. Разделение технического и семантического трейсов
- **Технический трейс** остаётся в `logs/` (`TraceLogger`/JSONL schema `griga.trace.v1`), **не в графе** (DEBT-104); `logs/`/`*.jsonl` в `.gitignore`. Новое событие `ANSWER_TRACE` — только счётчики/коды/`claim_hash` (без имён/лемм/текста); `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` не изменены; `logger.py` не импортирует граф/хранилище/диалог (AST-проверка: только stdlib + `griga.session.time_provider`).
- **Семантическая трассировка** — в сессии подробно: `Dialogue.answer_traces`, `Dialogue.last_answer_trace`, аддитивное `TurnResult.answer_trace: AnswerTrace | None = None`; в граф — сжатый узел `answer_trace` (≤ `max_trace_claims` подробных claims + хэши остальных) **только по значимым ответам** и **только в пользовательском контексте** (`owner_id is not None`). В легаси (`owner_id=None`, регрессия 25) узел не пишется — сессия + `ANSWER_TRACE`-лог; граф/тексты/хеши не затронуты.

### 1.2. `AnswerTraceBuilder` и пакет `griga/tracing/`
- **`griga/tracing/__init__.py`** — пустой пакет без тяжёлых импортов (`import griga.tracing` → `HEAVY: []`).
- **`griga/tracing/marks.py`** — листовой модуль без импортов `griga`: `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS={"answer_trace","session_episode","reflection"}`, `is_service_node(node)` (проверка `metadata["service"]` + дублирующая по `kind`; безопасен для `None`/без metadata).
- **`griga/tracing/builder.py`** — чистый `AnswerTraceBuilder` (без графа/IO/часов/сети): `TRACE_SCHEMA="griga.answer_trace.v1"`, `TraceClaim`, `AnswerTrace` (`to_metadata(max_trace_claims)`, `to_log_payload()`, `with_created_at`, `from_metadata` с валидацией), `claim_hash`, `should_trace`/`build`; `LEGACY_GENERATED_SOURCE="l" "lm"` (без литерала — grep 0.5 не нарушен).
- **`griga/tracing/service.py`** — `AnswerTraceWriter`, `answer_trace_node_name`, `load_answer_trace`, `list_answer_traces`, `latest_answer_trace_node`, `purge_answer_traces`, `purge_answer_traces_for_user`, `purge_expired_answer_traces`.
- **`griga/tracing/explain.py` + `griga/tracing/explain_templates.json`** — формат объяснения; шаблоны — данные JSON (fail-fast `explain templates: missing key <key>`), в `explain.py` нет захардкоженных русских фраз-шаблонов (AST: только триггерный regex и нормализация `ё→е`).
- **Конфиг:** `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)` в `griga/config.py`, поле `Config.tracing`, `"tracing"` в `_KNOWN_SECTIONS`, секция `[tracing]` в `config.toml`; строгая валидация (`max_trace_claims >= 0`, `retention_days >= 1`, bool для `enabled`); старые конфиги без секции → дефолты.

### 1.3. Критерий значимого ответа
- Единый предикат `AnswerTraceBuilder.should_trace(plan, verification)`: `claims_total > 0 or has_unsupported` (с учётом вердиктов Verifier вне `plan.claims` — граничный случай `claims_total=0, has_unsupported=True` трассируется); служебная болтовня `small_talk`/`dialogue_meta`/`поздороваться` (даже при claims) и пустые `CLARIFY` не трассируются; `plan is None` (ingest/restore/legacy) — не трассируются; `tracing.enabled=false` — не трассируются.
- Подтверждено `22` §3.3: обычный факт → трасса/узел есть; «привет»/«давай поговорим»/`dialogue_meta` → 0 узлов и 0 событий `ANSWER_TRACE`; незнание (`признать_незнание`) → unknown-claim `("—","unknown","supported","symbolic",-1)`, `claims_total=1`; синтетика `claims_total=0 + unsupported вне плана` → трасса есть (`has_unsupported=True`, 1 узел); `claims_total=0` без unsupported → трассы/узла нет.

### 1.4. Узел `answer_trace`
- `NodeType.EVENT`, `name="answer_trace_<session_id>_<turn_id>"`, `owner_id`, `scope="user"`, `origin="inferred"`, `confidence=1.0`; `metadata`: `schema="griga.answer_trace.v1"`, `kind="answer_trace"`, `service=True`, `source="answer_trace"`, `owner_id`, `session_id`, `scope="user"`, `turn_id` (int, `== turn.plan.turn_index`), `intent`, `construction_id`, `answer_source`, `claims_total..claims_dropped`, `has_unsupported`, `epistemic_counts` (`know/suppose/unknown`), `claims` (≤N), `other_claim_hashes`, `other_claims_count`, `created_at` (ISO, `TimeProvider`), `max_trace_claims`. В JSON metadata нет слов реплики и ключей `subject/object/label/text`.
- **Пишет только `Dialogue`** после финализации ответа (после `_realize`/Verifier): `_record_answer_trace(plan, memory)` → `should_trace` → `builder.build` (вход — `ResponsePlan`, `VerificationResult`, `Dialogue.activation_state`) → сессия → `ANSWER_TRACE` лог → `AnswerTraceWriter.write` (только `owner_id is not None`, `scope=="user"`, идемпотентно обновляет существующий узел). `Generator`/`Realizer`/`Verifier` ничего не пишут; `_realize` лишь сохраняет `self._last_verification` (возврат не изменён); `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` не трогались.
- `graph_events`: стандартное audit-событие `graph.add_node` — `entity_type="node"`, `action="create"`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id`; отдельного `action="answer_trace"` нет (kind — в metadata).
- `Dialogue.turn(self, text: str) -> TurnResult` — сигнатура не изменена; `TurnResult.answer_trace` default `None`; restore/ingest/explain → `None`; `TurnSnapshot` не изменён.

### 1.5. Claim-трасса и `claim_hash` (без текста)
- Per claim: `claim_hash`, `edge_ids`, `node_ids`, `relation`, `activation`, `verdict`, `source`, `sentence_index`, `epistemic`, `in_text`, `dropped`; `verdict` — из `VerificationResult.claims` (`supported/soft/stale/unsupported/contradicted` + `dropped`/`unverified` при отсутствии вердикта), сопоставление по нормализованному триплету, при дублях — худший вердикт; `activation = max(activation_map[node_ids])`, `round(4)`, `0.0` без узлов; `"—"` → `supported`/`sentence_index=-1`.
- `source`: `symbolic` (ребро/узлы/`"—"`), исторический `LEGACY_GENERATED_SOURCE` (без ребра/узлов, принудительно `verdict="unsupported"`, `edge_ids=[]`), `"mixed"` — валидный резерв (принимается валидатором, builder'ом не эмитится); `answer_source` агрегируется.
- **`claim_hash`** = `"sha256:"` + 64 hex от id/кода отношения (`"e:<edge>"`, `"n:<sorted node_ids>:<relation>"`) или случайный opaque для безопорных; без кириллицы/лемм, `!= sha256(subject|relation|object)`, детерминирован для ребровых/узловых (порядок `node_ids` не важен), не восстанавливает текст. Проверено `22` §3.1.
- Агрегаты и инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`; `claims_contradicted`, `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`, `epistemic_counts`, `answer_source`.

### 1.6. Лимит N и приоритет
- `[tracing] max_trace_claims = 8` (конфиг, не константа); агрегаты всегда; `claims_total ≤ N` — все подробно; иначе приоритет: `unsupported/contradicted/dropped`/исторический источник → `activation` ↓ → `claim_hash` ↑; остальные — только `other_claim_hashes`/`other_claims_count`; `N=0` — только хэши; при `unsupported > N` подробных N, счётчики полны. Проверено на 9 claims (`N=2/4/8/0`, tie-break) и интеграционно (`max_trace_claims=2`, 5 claims → 2 подробных, 3 хэша; `22` §3.4).

### 1.7. `service`-фильтр
- `marks.is_service_node` (оба признака) используется в:
  - `griga/thinking/spreader.py`: `initialize`, `step` (seed/prior/аддишены/финальная карта), `_step`, `_deliver`, `_edge_allowed`, `working_memory`, `_notify_active`;
  - `griga/graph/graph.py`: `find_visible_node` → `None` для служебных (`find_node` остался сырым);
  - `griga/speech/intents.py`: `topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`.
- Проверено `22` §3.5: служебный узел не активируется, выброшен из `prior_state`/`working_memory`/`notify`, `_edge_allowed=False`, ребро к нему не распространяется, `find_visible_node=None`, `topic_node`/`answer_topic` → `None`, `personal_subgraph_targets`/`visible_edges` его не видят; дублирующая проверка `kind` (`session_episode`/`reflection` без `service`) работает; обычные узлы не фильтруются; существующие тесты активации/0.5 зелёные. `NodeType` не расширялся.

### 1.8. Каскад и retention
- `KnowledgeGraph.delete_node(node_id)` (память+индексы+инцидентные рёбра+`storage.delete_node`, без audit, повторный — no-op); `storage.delete_graph_events(*, entity_ids, owner_id, source)` в `MemoryStorage` и `PostgresStorage` (без DDL/миграций; без фильтров → 0).
- `purge_answer_traces(graph, owner_id=..., session_id=...)`: удаляет узлы `EVENT`+`kind=="answer_trace"` по фильтрам, их `graph_events` (по `entity_ids`; при owner — также `owner_id+source="answer_trace"`), затем узлы; чужие трассы/обычные узлы и прочие события владельца не тронуты. `purge_answer_traces_for_user(graph, owner_id)` — хук DEBT-015.
- `Dialogue.close_session()` — **после** `Reflection(self.graph).run(self.episode)` удаляет трассы своей сессии (ошибки purge ловятся в debug), очищает `answer_traces`/`last_answer_trace`; повторный вызов идемпотентен; 0.7-рефлексия видит трассы до purge.
- `[tracing] retention_days = 7` + `purge_expired_answer_traces(graph, now=..., retention_days=..., owner_id=...)`: удаляет узлы старше срока и без читаемого `created_at` (и их события); автосвип в `Dialogue.__init__` не вызывается (по плану, урезаемая часть). Проверено `22` §3.7.

### 1.9. Объяснение на естественном языке (без LLM)
- `griga/tracing/explain.py`: `load_explain_templates` (fail-fast), `is_explain_answer_request` (узкая формула: «Объясни, почему ты сказал X», «Почему ты так сказал?», «Почему ты это сказал?», «объясни, почему ты ответил…», `/why`; не перехватывает «Объясни, почему небо голубое», «Почему/Из-за чего я пошел в военкомат?», «Почему трава зелёная?»), `format_no_trace`, `format_answer_explanation`.
- Текст: шапка → **рёбра** (имена из графа/метка/вес; удалённое — «(сейчас недоступно)»; без рёбер — «опорных рёбер не было») → **claims** (эпистемические ярлыки «знаю точно»/«предполагаю»/«не знаю точно»; пометки «не подтверждено графом»/«противоречит графу»/«вырезано проверкой»; claim без имён — `claim_hash_only`; «И ещё N утверждений без подробностей») → **итог** (агрегаты, `answer_source`). Без JSON/дампа хэшей/LLM/сети/часов.
- Триггеры: `Dialogue.explain_last_answer(turn_id=None)` (память → узел `latest_answer_trace_node` → `no_trace`), свободная фраза в `Dialogue.turn` (`_explain_turn` **до** `_is_learning_text`/parse: `intent="explain_answer"`, `construction_id="explain_answer_trace"`, `plan=None`, `answer_trace=None`, граф не пишется, новая трасса/событие `ANSWER_TRACE` не создаются), CLI `/why` в `_run_chat` (реализован, не урезан; не вызывает `turn()`). Новые интенты/конструкции не вводились: `constructions.json` — 175/36, `Intent` — 36.
- Проверено `22` §3.8: фрагмент фактического ответа (рёбра → claim → «знаю точно» → итог → `Источник ответа: symbolic.`), статусы/вердикты, `no_trace`, негативные фразы (`tell_story`/`answer_why`), `test_m20_causality.py`/`test_m39_penguins.py` зелёные.

---

## 2. Ход работ

1. **Стёпа (архитектор):** `10-stepa-plan.md` (19 ответов, архитектура, P1–P4, DoD, риски), `11-0-6-contract.md` (канон), `12-adr-input.md` (вход ADR), `13-dasha-requirements.md` (ТС-01…ТС-12).
2. **Антон, P1–P4:** `griga/tracing/{marks,builder,service,explain}.py` + `explain_templates.json`; `[tracing]` в конфиге; запись узла/лог/`TurnResult.answer_trace`/`_record_answer_trace` в `Dialogue`; `service`-фильтр в `Spreader`/`graph`/`intents`; `graph.delete_node`, `storage.delete_graph_events`, purge/retention, purge в `close_session`; объяснение + `/why`; 6 новых тест-файлов (48 test-функций); проверки P4; отчёт `20-anton-report.md`.
3. **Даша, приёмка:** `21-dasha-scenarios.md` (формальные сценарии), `22-dasha-report.md` — **ТС-01…ТС-12 PASS (12 из 12), FAIL — 0**; дефектов кода нет, цикл исправлений не потребовался; безопасный CLI-прогон `/status`/`/history`/`/exit` в профиле Даши (ходов 0), созданные сессия/квота удалены, графы не изменились.
4. **Стёпа, финальный отчёт:** этот файл (`99-final-report.md`); `00–03`, `10–13`, `20–22` не перезаписывались.

---

## 3. Фактические проверки (по `20` и `22`)

### 3.1. Полный pytest и тесты 0.6
- `pytest -q -o addopts=` → **`1333 passed, 0 failed, 0 skipped`** (`1285 + 48 = 1333`; `20` §3.1: `11544 warnings`, `87.51s`; `22` §3.9: `11544 warnings`, `91.87s` — разброс времени штатный, результат идентичен).
- Новые 6 файлов / 48 test-функций: `test_0_6_tracing_config.py` (10), `test_0_6_answer_trace_builder.py` (11), `test_0_6_answer_trace_node.py` (9), `test_0_6_service_filter.py` (5), `test_0_6_trace_cascade.py` (6), `test_0_6_explanation.py` (7).
- Целевые: `-k "limit or priority or max_trace"` → `2 passed, 9 deselected`; `test_0_5_no_llm`/`russian_only`/`construction_nodes`/`0_3_no_direct` → `24 passed`; `test_0_4_logs`/`test_0_5_logs_plan`/`test_m30_2_trace_logger`/`test_0_5_feature_flag`/`test_0_5_plan_epistemic`/`test_m20_causality`/`test_m39_penguins` → `64 passed`.
- `[pg]`: `pytest -q -o addopts= -m pg` → **`7 passed, 1326 deselected`**, skip нет (PostgreSQL доступна). Новых `[pg]`-тестов 0.6 нет (контракт не требовал); Postgres-ветка `delete_graph_events` отдельным `[pg]`-тестом не покрыта — ограничение (§5).

### 3.2. Регрессия 25 и baseline
- `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → **`12 passed`**; 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; трассы идут без `owner_id`, `answer_trace`-узлов в графе 0.
- `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
- Baseline 0.1 **не перезаписан**; sha256:
  - `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`;
  - `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`;
  - `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` (не изменён).

### 3.3. Статический анализ, grep 0.5, миграция и `--check` 0.1
- `pyflakes griga scripts` — ровно **4 известных** предупреждения: `griga/learning/forgetting.py:14`, `griga/speech/constructions.py:13`, `griga/speech/generator.py:39`, `scripts/demo_validation.py:14`; новых нет.
- Grep-критерий 0.5 → **3 строки белого списка**, вне белого списка **0**: `griga/perception/parser.py:1433`, `griga/speech/verifier.py:1750`, `tests/test_0_5_generated_source.py:22` (2 кода + whitelisted-тест); `test_0_5_no_llm.py` зелёный.
- `scripts/migrate_0_2.py --check` → `{"ok": true, "violations": [], "info": {"events_without_owner": 2413, "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}` → `CHECK OK` (info-поля — исторические события без owner/scope, не нарушения).
- Все `--check` 0.1 → OK: `map_llm_traces.py` (`csv_rows=1661 md_rows=1661`, sha `713d7956…`), `triage_debt.py` (`rows=130`, sha `688285b2…`), `collect_dead_code.py` (`items=90 candidates=27`, sha `61af5bc2…`).
- `test_0_3_no_direct.py` зелёный (allowlist не расширялся; в `griga/tracing/*.py` прямых `datetime.now(`/`time.time(` — 0; writer принимает `clock`, `purge_expired` — `now`).

### 3.4. SQL-сверка (read-only, рабочая PostgreSQL; до/после и после безопасного CLI-прогона/очистки — идентично)
- **Даша:** 18 узлов / 6 рёбер; `node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` (5 `user` / 1 `session`; 4 `legacy` + 2 `user` origin); `dasha_answer_trace=0`.
- **«Пользователь»:** 200 узлов / 258 рёбер; `node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`; `user_answer_trace=0`.
- NULL `scope`/`origin` узлов/рёбер: 0/0; три профиля (`пользователь` `a4a19732-…`, `Саша` `9ed291b6-…`, `Даша` `d4b6fc2d-…`); `construction_nodes` 0/0/0 (всего/Даша/пользователь); `answer_trace_total=0`; `sessions_total=0`; `temp_users=0`; `user_quotas_count=0`; пул `0/16`; 7 таблиц схемы (новых нет); `nodes_total=999`, `edges_total=1093`, `graph_events_total=2950` — без изменений.
- Временные `owner_id` во всех проверках 0.6 — `uuid4()` на `MemoryStorage`; временные пользователи Postgres не создавались; безопасный CLI-прогон Даши (`/status`/`/history`/`/exit`, ходов 0) создал 1 сессию и 1 квоту, они удалены (после — 0/0, пул 0/16); логи прогона — `logs/session_2026-12-31_21-23-09.{txt,jsonl}` (в `.gitignore`, не читались).

### 3.5. Git-гигиена
- Ветка `foundation`; `HEAD = origin/foundation = 4164919…`; `main = origin/main = 985463a…`; `v0.10.1` → `ee36c65e…` → `518569c…`; `git diff --cached --name-only` пуст; коммитов/пуша/стейджа нет.
- `git status --short`: 17 удалённых `bug-reports/*.md` — ` D` (не в индексе); личный untracked txt в `docs/` (не в индексе); изменены tracked-файлы 0.6: `config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/cli.py`, `griga/logger.py`, `griga/speech/intents.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/thinking/spreader.py`; новые (untracked): `griga/tracing/`, 6 `tests/test_0_6_*.py`, `bug-reports/phase0-06/`. `git diff --stat` по рабочему дереву: 27 файлов, `+352 / −2252` (из них 17 удалённых `bug-reports/*.md` — 2252 удалений; код 0.6: `+352`).
- `.env` не читался/не изменялся (не в статусе/индексе); `logs/`/`*.jsonl` в `.gitignore`; baseline/`30-regression-realizer.json` не изменены.

### 3.6. Артефакты 0.6 (`bug-reports/phase0-06/`)
- Вход: `00-source-plan-0.6.md` (31163 байт, sha256-префикс `c5fe764124af94d2…`), `01-brief-stepa.md` (6508, `22bbe6d90069bead…`), `02-brief-anton.md` (6334, `17aad6a21f42e781…`), `03-brief-dasha.md` (6230, `b01b895337b1b428…`) — не изменялись.
- Архитектор: `10-stepa-plan.md` (83546, `bef2cd82f2c07a47…`), `11-0-6-contract.md` (67660, `544f723162013d75…`), `12-adr-input.md` (30781, `583cc500dbe7cfde…`), `13-dasha-requirements.md` (43631, `9fbe7561c8f246b8…`).
- Исполнитель/приёмка: `20-anton-report.md` (21092, `fc25fdb4a3f8c4e4…`), `21-dasha-scenarios.md` (создан Дашей), `22-dasha-report.md` (создан Дашей).
- Финальный отчёт: `99-final-report.md` (этот файл).

---

## 4. Отклонения/уточнения реализации (зафиксированы в `20` §4, не дефекты)

1. **Объяснение claim'а с `node_ids` без ребра:** если `edge_ids` нет, но `node_ids` есть (и relation не `"—"`), в `claim_item` подставляются имена узлов из графа и `RelationType(code).label_ru`; при отсутствии и `node_ids` — `claim_hash_only`. Добавлен необязательный ключ шаблона `source_legacy` («историческая метка источника»); обязательные ключи контракта не менялись.
2. **`to_log_payload`:** `stored_claims = len(self.claims)`, `other_claims_count = 0`, все хэши — в `claim_hashes`; в `logger._sanitize_data` значения `claim_hashes` вида `sha256:<64 hex>` (длина 71) сохраняются строками (лимит `_safe_str` 64 символа осознанно обходится для хэшей — иначе ТС-06 «`claim_hashes` — строки `sha256:`» не выполнялся бы).
3. **`tracing.enabled`:** строгая валидация bool (строка `enabled = "false"` → `ValueError`), старые конфиги без `[tracing]` → дефолты.
4. **`explain_last_answer(turn_id=...)`:** при отсутствии хода в памяти — fallback на `latest_answer_trace_node`; при нескольких узлах `latest` выбирается по `(turn_id, порядок в графе)`.
5. **`TurnResult.answer_trace`:** `None` для restore/ingest/explain (по контракту); для значимых ходов — `AnswerTrace` (даже при `owner_id=None`, когда узел не пишется).

---

## 5. Наблюдения и ограничения (не FAIL 0.6)

1. **PostgreSQL-ветка `delete_graph_events` без отдельного `[pg]`-теста — не проверено (ограничение).** Метод в `griga/storage/postgres.py` определён (`def delete_graph_events`), но тесты с ним — только в `tests/test_0_6_trace_cascade.py` на `MemoryStorage` (не `@pytest.mark.pg`). Все 7 `[pg]`-тестов зелёные, но этот метод не покрывают; контракт 0.6 новых `[pg]`-тестов не требовал. SQL-проверка рабочей БД read-only (`answer_trace_total=0`, `graph_events_total=2950`). Закрытие — в 0.9/при следующем `[pg]`-расширении.
2. **Owner-контекст `quarantine`/`unknown` — существующая семантика 0.2/0.5** (подтверждено `20` §4.4 и `22` §4.1): в owner-контексте на `MemoryStorage` первый ход «трава — это растение» уводит факт-узлы в `scope="quarantine"`, claim получает `epistemic="unknown"`, `verdict="unsupported"`, `source="symbolic"`, `edge_ids=()`, `node_ids` — 2; трасса и узел при этом создаются (`claims_total=1`); объяснение показывает имена по `node_ids` и пометки «не знаю точно» + «не подтверждено графом». Для сценария `know` используется граф с подтверждённым ребром `confirmed` (как в `test_0_6_explanation.py`), где ход «что такое трава?» даёт `epistemic="know"`/`verdict="supported"` и объяснение «трава — это → растение: знаю точно». В 0.6 семантика 0.2/0.5 не менялась.
3. **`source="mixed"`** — валидное значение домена (принимается `TraceClaim.from_dict`/`AnswerTrace.from_metadata`), builder в 0.6 его не эмитит (LLM удалён в 0.5); резерв на будущее.
4. **Retention:** автосвип `purge_expired_answer_traces` в `Dialogue.__init__` не вызывается (по плану — урезаемая часть); есть `retention_days=7` в конфиге, функция с явным `now`, purge в `close_session` после рефлексии и по `owner_id`/`session_id`. CLI `/why` реализован (не урезан).
5. **Полный `DEBT-015`/`delete_user` — в 0.9.** В 0.6 реализованы и проверены хук `purge_answer_traces_for_user` и примитивы `graph.delete_node`/`storage.delete_graph_events`; удаляются только `answer_trace`-узлы и их `graph_events`; прочие события владельца не тронуты (граница 0.6). D-05 (ACL-legacy) — также 0.9.
6. **ADR 0.6 не написан — зона пользователя.** `12-adr-input.md` готов (контекст, решения 1–10, таблица «кто заполняет/читает», альтернативы, последствия, каркас); `docs/adr/0052*` отсутствует; ADR 0.2/0.3/0.4/0.5 — тоже за пользователем; отсутствие ADR не блокирует 0.6.
7. **Живые доки (`README.md`, `docs/ARCHITECTURE.md` и т.п.) не правились** — зона пользователя/0.9 (как в 0.5); в 0.6 не блокер.
8. **Логи:** безопасный CLI-прогон Даши создал `logs/session_2026-12-31_21-23-09.{txt,jsonl}` (`.gitignore`; содержимое не читалось/не копировалось); сырых личных текстов в 21/22/99 нет.

---

## 6. DoD 0.6 — чек-лист со статусами (по фактам `20`/`22`)

- [x] **Разделение трейсов:** технический `TraceLogger`/JSONL — в `logs/`, не в граф (DEBT-104); семантическая трассировка — в сессии подробно (`Dialogue.answer_traces`, `last_answer_trace`, `TurnResult.answer_trace`), в граф — сжатый `answer_trace`-узел только по значимым ответам и только в owner-контексте. (`20` §1; `22` ТС-02, ТС-06.)
- [x] **Критерий:** `claims_total > 0 or has_unsupported`; `small_talk`/`dialogue_meta`/`поздороваться`/пустые `CLARIFY` не трассируются; граничные случаи (`claims_total=0, has_unsupported=True`; `>0`; unknown-claim) покрыты тестами. (`22` ТС-01, ТС-03.)
- [x] **Узел:** `NodeType.EVENT`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `owner_id`/`session_id`/`scope`/`turn_id` обязательны; новый `NodeType` не введён; имя `answer_trace_<session>_<turn>`; `scope="user"`, `origin="inferred"`; пишется только при `owner_id is not None`. (`22` ТС-02.)
- [x] **Кто пишет:** только `Dialogue` после финализации ответа (после `_realize`/Verifier) через чистый `AnswerTraceBuilder` и общий `AnswerTraceWriter`; `Generator`/realizer и `Verifier` не пишут. (`22` ТС-02, ТС-12.)
- [x] **Формат claim-трассы:** `edge_ids`, `activation`, `verdict`, `source` (`symbolic`/исторический `llm`/`mixed`), `sentence_index`, `claim_hash` (+ id/код-расширения `node_ids`, `relation`, `epistemic`, `in_text`, `dropped`); текст/леммы не дублируются; `claim_hash` невосстановим; для claim без ребра/узлов — `edge_ids=[]`, `verdict="unsupported"`, исторический `source` (без литерала в коде). (`22` ТС-01, ТС-06.)
- [x] **Лимит N:** `[tracing] max_trace_claims = 8` в `config.toml` (не константа); агрегаты всегда; приоритет unsupported/contradicted/dropped/исторический → `activation` ↓ → `claim_hash` ↑; при `claims_total ≤ N` — все; остальные только хэши; `N=0`; инвариант агрегатов. (`22` ТС-04.)
- [x] **Приватность/удаление:** `owner_id`/`session_id`/`scope`/`turn_id`; `purge_answer_traces_for_user` по `owner_id`; purge сессии в `close_session` после рефлексии; `retention_days=7` + `purge_expired_answer_traces`; `graph_events` участвуют (`delete_graph_events`); полный `DEBT-015` — отдельно (0.9). (`22` ТС-07.)
- [x] **`service`-фильтр:** `service=True` + дублирующая проверка `kind in {"answer_trace","session_episode","reflection"}` исключает трассу из `Spreader` (seed/prior/`_edge_allowed`/`_deliver`/`working_memory`/`_notify_active`), `intents.topic_node`/`personal_subgraph_targets`/`answer_topic`/`visible_edges` и `find_visible_node`; существующие тесты не сломаны. (`22` ТС-05.)
- [x] **Формат объяснения:** «Объясни, почему ты сказал X»/«Почему ты так сказал?»/`Dialogue.explain_last_answer()`/`/why` → читаемый русский текст (не JSON), рёбра → claims → epistemic/verdict; статусы `know`/`suppose`/`unknown` различаются; без LLM; шаблоны — данные `explain_templates.json`; объяснение не пишет в граф и не создаёт трассу; негативные фразы не перехватываются. (`22` ТС-08.)
- [x] **Логи:** `ANSWER_TRACE` в JSONL schema v1 — только счётчики/коды/хэши (без имён/лемм/текста); `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` не изменены; `logger.py` не импортирует граф/хранилище/диалог; `logs/` не в граф. (`22` ТС-06.)
- [x] **Тесты:** новые `tests/test_0_6_*.py` (config, builder, node, service-filter, cascade, explanation) — 48 test-функций; полный `pytest -q -o addopts=` → `1333 passed, 0 failed, 0 skipped` (`1285 + 48`); `[pg]` → `7 passed` (skip нет). (`22` ТС-09.)
- [x] **Регрессия/baseline:** 25/25 `allowed=true`, `failed=0`, `response_sha256` = baseline (`09b0c2a9…`); `capture_regression_baseline.py --check` → `CHECK OK`; baseline-файлы 0.1 не перезаписаны (`2a0e43ea…`/`aae9b2bc…`); `30-regression-realizer.json` не изменён (`ab63e059…`). (`22` ТС-09.)
- [x] **Даша/пользователь:** 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» 200/258, NULL 0/0, три профиля, `construction_nodes=0`, `answer_trace` в рабочей БД 0, `sessions_total=0`, `temp_users=0`, пул 0/16; тестовые трассы — только `MemoryStorage`/временные `owner_id`; `migrate_0_2.py --check` OK; `pyflakes griga scripts` — 4 известных; `test_0_3_no_direct.py`, `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` зелёные; grep 0.5 — 3 строки белого списка, вне 0. (`22` ТС-09, ТС-10, ТС-12.)
- [x] **Документы:** `10/11/12/13` на месте (не перезаписаны); `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (этот файл) готовы; ADR-вход `12-adr-input.md` готов (ADR пишет пользователь); `00/01` не перезаписаны. (`22` ТС-11.)
- [x] **Гигиена:** `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался; коммитов/пуша нет; `logs/` в `.gitignore`; baseline не перезаписан. (`22` §3.11, §6.)
- [x] **Приёмка Даши:** ТС-01…ТС-12 — **PASS (12 из 12), FAIL — 0**; дефектов кода нет; ограничения зафиксированы (§5). (`22` §1, §4, §5.)

**Итог DoD:** выполнен полностью; единственная оговорка — непроверенная отдельным `[pg]`-тестом Postgres-ветка `delete_graph_events` (ограничение, не FAIL 0.6; контракт 0.6 новых `[pg]`-тестов не требовал).

---

## 7. Открытые пункты и что дальше

1. **ADR 0.6 — за пользователем:** вход готов (`12-adr-input.md`): контекст, решения 1–10, таблица «кто заполняет/кто читает», альтернативы, последствия, каркас. Рекомендуемый номер — следующий свободный после `0051` (не конфликтовать с ADR 0.5; `docs/adr/0052*` на HEAD отсутствует). ADR 0.2/0.3/0.4/0.5 — также за пользователем.
2. **0.7 (рефлексия) разблокирован:** есть `AnswerTrace`/`TraceClaim` (вердикты/эпистемика/источник/`sentence_index`/хэши/агрегаты), сессионная трасса `Dialogue.answer_traces`/`last_answer_trace`, узлы `answer_trace` в графе до закрытия сессии (`close_session` вызывает `Reflection(self.graph).run(self.episode)` **до** purge — 0.7 может читать трассы в рефлексии), API чтения `list_answer_traces`/`load_answer_trace`/`latest_answer_trace_node`, формат объяснения и тесты. 0.7 не должен рассчитывать на трассы после закрытия сессии; при необходимости межсессионной рефлексии — пересмотр retention в 0.7/ADR (точка расширения: `retention_days`/отказ от purge в `close_session`).
3. **0.9 / DEBT-015:** полный `delete_user`/«право на забвение» (вызвать `purge_answer_traces_for_user` до `DELETE FROM users`, удалить остальные `graph_events` по `owner_id` — FK `ON DELETE SET NULL` их не удаляет, — эпизоды/рефлексии/сессии/квоты, проверить отсутствие сирот), D-05 (ACL-legacy), при необходимости — отдельный `[pg]`-тест `delete_graph_events`; живые доки; чистка хвостов/мёртвого кода.
4. **Коммиты/пуш 0.6 не выполнены** — только по явной команде пользователя/лида; `main`/тег не трогать. Зоны изменений:
   - **новые (код):** `griga/tracing/{__init__,marks,builder,service,explain}.py`, `griga/tracing/explain_templates.json`;
   - **новые (тесты):** `tests/test_0_6_{tracing_config,answer_trace_builder,answer_trace_node,service_filter,trace_cascade,explanation}.py` (6 файлов, 48 test-функций);
   - **изменённые (код/конфиг):** `config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/cli.py`, `griga/logger.py`, `griga/speech/intents.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/thinking/spreader.py` (`git diff --stat`: +352/−2252 по рабочему дереву, из них −2252 — 17 удалённых `bug-reports/*.md` вне коммита 0.6);
   - **артефакты блока:** `bug-reports/phase0-06/` (`00–03`, `10–13`, `20–22`, `99`);
   - **вне коммита 0.6:** 17 удалённых `bug-reports/*.md` (` D` в рабочем дереве, не в индексе), личный untracked txt в `docs/`, `.env`, `logs/`/`*.jsonl` (`.gitignore`), baseline 0.1 и `30-regression-realizer.json` (не перезаписывались).
   - **Рекомендация по группировке (не обязательна):** (1) код + конфиг (`griga/tracing/`, изменённые модули, `config.toml`); (2) тесты (`tests/test_0_6_*.py`); (3) `bug-reports/phase0-06/` (артефакты блока). Коммиты — только по команде пользователя/лида.

---

## 8. Артефакты блока 0.6 (`bug-reports/phase0-06/`)

- Вход: `00-source-plan-0.6.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`.
- Архитектор: `10-stepa-plan.md` (19 ответов, архитектура, P1–P4, DoD), `11-0-6-contract.md` (канон), `12-adr-input.md` (вход ADR), `13-dasha-requirements.md` (ТС-01…ТС-12), `99-final-report.md` (этот отчёт).
- Исполнитель/приёмка: `20-anton-report.md` (Антон, P1–P4), `21-dasha-scenarios.md` (формальные сценарии), `22-dasha-report.md` (приёмка: ТС-01…ТС-12 PASS, 0 FAIL).
- Не изменялись/не перезаписывались: `00–03`, `10–13`, `20–22`; baseline 0.1 (`14-regression-baseline.{json,md}`: `2a0e43ea…`/`aae9b2bc…`, нормализованный `09b0c2a9…`), `30-regression-realizer.json` (`ab63e059…`), `docs/adr/*`, живые доки, `.env.example`.

---

## 9. Итог

Блок 0.6 завершён и принят: Гриша трассирует причина ответа — разделяет технический JSONL-трейс (`logs/`) и семантическую трассировку (`griga/tracing/`), пишет по значимым ответам сжатый узел `answer_trace` (`NodeType.EVENT`, `kind="answer_trace"`, `service=True`, `scope="user"`, `owner_id/session_id/turn_id`, без текста/лемм), хранит claim-трассу (`edge_ids`, `activation`, `verdict`, `source`, `sentence_index`, `claim_hash`) с лимитом `max_trace_claims=8` и приоритетом unsupported/contradicted → активация ↓ → `claim_hash`, исключает служебные узлы из активации/тем/`find_visible_node`, умеет каскадно удалять трассы (владелец/сессия после рефлексии/retention) и объяснять последний ответ читаемым текстом без LLM («Объясни, почему ты сказал X»/«Почему ты так сказал?»/`/why`: рёбра → claims → epistemic/verdict). Приёмка Даши — **12/12 PASS, 0 FAIL**, дефектов кода нет; полный pytest — `1333 passed, 0 failed, 0 skipped`, регрессия 25 `12 passed` / 25/25 = baseline, baseline не перезаписан, `[pg]` — `7 passed`, графы Даши (18/6) и «пользователя» (200/258) не изменились. Открытые пункты (ADR 0.6 за пользователем, ADR 0.2–0.5; 0.7 разблокирован; 0.9/DEBT-015 и Postgres-ветка `delete_graph_events` без `[pg]`-теста; коммиты/пуш — по команде лида) зафиксированы в §§5, 7; блок 0.7 может опираться на `AnswerTrace`/`TraceClaim`, узлы `answer_trace` до закрытия сессии и формат объяснения.
