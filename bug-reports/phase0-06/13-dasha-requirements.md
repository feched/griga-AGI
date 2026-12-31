# 13-dasha-requirements.md — 0.6 «Трассировка причины (`answer_trace`)»: требования к сценариям Даши (ТС-01…ТС-12)

Источник: Стёпа, архитектор (`10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`). Даша оформляет формальные тест-кейсы в `bug-reports/phase0-06/21-dasha-scenarios.md` и фактические результаты в `bug-reports/phase0-06/22-dasha-report.md` (при расхождении действуют этот файл, `10-stepa-plan.md` и `11-0-6-contract.md`).

## Правила приёмки (общие, обязательны)

- **Даша работает только в своём графе/консоли.** Профиль «Даша»: `id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`, личный подграф `owner_id = d4b6fc2d-…`. Эталон на входе и выходе: **18 узлов / 6 рёбер**; фактическое состояние после 0.3/0.4/0.5: узлы — 18 `scope=user`, `origin=legacy`; рёбра — `scope`: 5 `user` / 1 `session`, `origin`: 4 `legacy` + 2 `user`; все узлы/рёбра с непустыми `scope`/`origin` — NULL 0/0. Числа и состав подграфа не менять. Граф основного пользователя «пользователь» (`id = a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200 узлов / 258 рёбер** (узлы: `global/system` 1 + `user/legacy` 199; рёбра: `global/legacy` 15, `global/system` 10, `self/legacy` 7, `session/legacy` 1, `user/legacy` 225), не трогать. `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`).
- **Никаких записей `answer_trace` в рабочую БД/графы Даши и «пользователя».** Все проверки 0.6, требующие записи/ходов/трасс, выполняются на **`MemoryStorage`** (pytest/скрипты) или на **временных пользователях** Postgres с последующей очисткой (если без Postgres не обойтись; для 0.6 достаточно `MemoryStorage`). В профиле Даши — только безопасное чтение (`users`, `/status`, `/history` без хода, SQL `SELECT`), без ходов и без записи фактов. После любых проверок — SQL-сверка: **Даша = 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» = 200/258, NULL scope/origin = 0/0, три профиля, `construction_nodes=0`, `answer_trace` в рабочих графах 0, `sessions_total=0`, `temp_users=0`, пул `slots_used=0/16`**.
- **Construction-узлы — только в системном in-memory графе конструкций (175/36).** `NodeType.CONSTRUCTION` не должны появляться в PostgreSQL/пользовательских графах; `constructions.json` (175 конструкций, 36 интентов) и `Intent` (36) не изменены; `answer_trace` не использует новые интенты/конструкции.
- **Baseline 0.1 не перезаписывать.** Файлы `bug-reports/phase0-01/14-regression-baseline.{json,md}` не изменяются; их sha256 до/после совпадают (`json_sha256=2a0e43ea…`, `md_sha256=aae9b2bc…`, нормализованный `json_sha256_normalized=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`); `capture_regression_baseline.py --check` → `CHECK OK`; `bug-reports/phase0-05/30-regression-realizer.json` не изменён; регрессия 25 (`tests/test_0_5_realizer_regression.py`, `tests/test_m45_dialog_regression.py`) — 25/25 `allowed=True`, `failed=0`, `response_sha256` = baseline.
- **`.env` не читать и не цитировать** (секреты); `.env.example` не трогать.
- **Запуск:** PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`; ветка `foundation`; `main`/`origin/main` = `985463a` не трогаются; тег `v0.10.1` → `518569c` не трогается; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются; `00-source-plan-0.6.md` и `01-brief-stepa.md` не перезаписываются; коммитов/тегов/веток Даша не создаёт, не стейджит.
- **`[pg]`/skip:** PostgreSQL-тесты — `pytest -q -o addopts= -m pg`; ожидается `7 passed`, skip нет (если БД доступна). Если БД недоступна или `[pg]`-тест skipped — фиксируется как **непроверенное**, не PASS. Новые 0.6-тесты `[pg]` не требуют (только `MemoryStorage`); DDL/таблицы не меняются (`migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`).
- **Логи/приватность:** в отчёты не копировать сырые личные тексты из `logs/`; в `21/22` — путь, факт наличия, схема, счётчики/хэши; `logs/` и `*.jsonl` в `.gitignore`; новые логи не пишут LLM-события; в `ANSWER_TRACE` — только счётчики/коды/хэши, без имён/лемм/текста.
- **grep-критерий 0.5:** в новом коде/тестах/конфиге нет литерала `llm` и др. запрещённых токенов (историческая метка в коде — `"l" "lm"`, в тестах — `"l" + "lm"`); `tests/test_0_5_no_llm.py`, `tests/test_0_5_russian_only.py`, `tests/test_0_3_no_direct.py`, `tests/test_0_5_construction_nodes.py` зелёные.
- **Формат `21-dasha-scenarios.md`:** на каждый ТС — цель, предусловия, данные, шаги, ожидаемый результат, способ доказательства (команда + вывод/файл/фрагмент), критерий PASS/FAIL. **`22-dasha-report.md`:** таблица `ТС | PASS/FAIL | факт | доказательство`, ссылки на артефакты, дефекты с шагами воспроизведения (Антону; сама не чинить).

---

## ТС-01. Конфиг `[tracing]` и чистый `AnswerTraceBuilder` (P1)

**Проверить:**
1. `griga/config.py`: `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`; поле `Config.tracing`; `"tracing"` в `_KNOWN_SECTIONS`; `load_config()` из корневого `config.toml` даёт дефолты; старый конфиг без `[tracing]` — дефолты; кастомный конфиг (`enabled=false`, `max_trace_claims=2`, `retention_days=3`) читается; невалидные (`max_trace_claims<0`, `retention_days<1`, bool вместо int) → `ValueError`; `config.toml` содержит секцию `[tracing]` с комментариями.
2. `griga/tracing/marks.py`: `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS={"answer_trace","session_episode","reflection"}`; `is_service_node`: `service=True` → True, `kind` из списка без `service` → True, обычный узел → False, `None`/без metadata → False.
3. `griga/tracing/builder.py`: `AnswerTraceBuilder.should_trace` — таблица критерия: `claims_total>0` все supported → True; `claims_total>0` с unsupported → True; `claims_total=0, has_unsupported=True` (синтетический `VerificationResult` с claim вне плана) → True; `claims_total=0` без unsupported → False; `small_talk`/`dialogue_meta`/`поздороваться` даже с claims → False; `plan is None` → False; unknown-claim `relation="—"` (`claims_total=1`) → True.
4. `build`: поля `TraceClaim` (`claim_hash`, `edge_ids`, `node_ids`, `relation`, `activation`, `verdict`, `source`, `sentence_index`, `epistemic`, `in_text`, `dropped`); `edge_ids` из `source_edge_id`; `node_ids` из `source_node_ids`; `activation = max(activation_map[source_node_ids])`, `round(4)`, `0.0` без узлов; сопоставление с `VerificationResult.claims` по нормализованному триплету; дубли вердиктов → худший (`contradicted > unsupported > stale > soft > supported`); `"—"` → `supported`/`sentence_index=-1`; несовпадение → `unverified`; `verification=None` — `unverified`/`supported` для `"—"`; `source`: `symbolic` (ребро/узлы/`"—"`), исторический llm-без-ребра/узлов (`edge_ids=[]`, `verdict="unsupported"`, литерал в тесте собирать `"l"+"lm"`), `"mixed"` валидируется `AnswerTrace.from_metadata`; агрегаты: `claims_total`, `claims_supported`, `claims_unsupported`, `claims_contradicted`, `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`, `epistemic_counts`, `answer_source`; инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`.
5. `claim_hash`: `"sha256:"` + 64 hex; не содержит кириллицы/лемм; `!= sha256(subject|relation|object)`; для ребрового/узлового claim детерминирован (два `build` — одинаковый); для безопорного — разный (opaque); `claim_hash` не восстанавливает текст (словарь/подстановка не совпадает).
6. `AnswerTrace.to_metadata(max_trace_claims)`: `claims_total ≤ N` — все подробно; `> N` — приоритет `unsupported/contradicted/dropped`/исторический llm → `activation` ↓ → `claim_hash` ↑; остальные только `claim_hash` (`other_claim_hashes`, `other_claims_count`); `N=0` — `claims=[]`, все хэши; агрегаты всегда; в metadata нет `subject/object/label/text` и уникальных слов реплики (проверка по строке JSON).
7. `to_log_payload()` — только счётчики/коды/хэши (ключа `claims`/`text`/имён нет); `tests/test_0_6_tracing_config.py`, `tests/test_0_6_answer_trace_builder.py` зелёные.

**Доказательство:** `pytest tests/test_0_6_tracing_config.py tests/test_0_6_answer_trace_builder.py -q -o addopts=`; фрагменты `TracingConfig`, таблицы `should_trace`, `TraceClaim`/агрегатов, `claim_hash` (без текста), `to_metadata` при N=2 на 9 claim'ах; проверка отсутствия слов реплики в JSON metadata.

---

## ТС-02. Узел `answer_trace` в пользовательском контексте и изоляция легаси (P2)

**Проверить:**
1. На `MemoryStorage`, `Dialogue` с временным `owner_id=uuid4()`, `session_id`/`session_meta` (или `session_id="s-0-6"`): значимый ход (например, «трава — это растение») → в графе появился узел:
   - `node.node_type is NodeType.EVENT`, `node.name == f"answer_trace_{session_id}_{turn_id}"`, `node.owner_id == owner_id`, `node.scope == "user"`, `node.origin == "inferred"`, `confidence == 1.0`;
   - `metadata["schema"] == "griga.answer_trace.v1"`, `metadata["kind"] == "answer_trace"`, `metadata["service"] is True`, `metadata["source"] == "answer_trace"`, `metadata["owner_id"] == str(owner_id)`, `metadata["session_id"] == session_id`, `metadata["scope"] == "user"`, `metadata["turn_id"] == turn.plan.turn_index` (int), `metadata["intent"]`, `metadata["construction_id"]`, `metadata["answer_source"]`, `metadata["claims_total"]..metadata["claims_dropped"]`, `metadata["has_unsupported"]`, `metadata["epistemic_counts"]` (ключи `know/suppose/unknown`), `metadata["claims"]` (≤ `max_trace_claims`), `metadata["other_claim_hashes"]`, `metadata["other_claims_count"]`, `metadata["created_at"]` (ISO), `metadata["max_trace_claims"]`;
   - в JSON metadata нет текста/лемм/имён («трава», «растение» отсутствуют; `subject`/`object`/`label`/`text` ключей нет);
   - `turn.answer_trace` — `AnswerTrace`; `dialogue.last_answer_trace` is `turn.answer_trace`; `dialogue.answer_traces[-1]` — он же; `TurnResult` содержит поле `answer_trace` с дефолтом `None`; `Dialogue.turn` сигнатура `(self, text: str)`.
2. `graph_events` (`storage.events`): есть событие с `entity_id == node.id`, `entity_type == "node"`, `action == "create"`, `source == "answer_trace"`, `owner_id == owner_id`, `scope == "user"`, `session_id == session_id`.
3. Идемпотентность: повторный `writer.write(trace)` с той же `session_id`/`turn_id` не создаёт второй узел (число узлов не растёт), metadata обновляется.
4. **Легаси (`owner_id=None`)**: значимый ход на `KnowledgeGraph(MemoryStorage())` без `owner_id` → узлов `kind=="answer_trace"` в графе **0**; `turn.answer_trace` — `AnswerTrace` (сессия/лог); `ANSWER_TRACE` в JSONL есть; граф/тексты регрессии 25 не изменились.
5. `tracing.enabled=false` (`Config(tracing=TracingConfig(enabled=False))`): ни узла, ни `turn.answer_trace` (или `None`), ни события `ANSWER_TRACE`.
6. `ingest` (длинный текст) и `restore_context` («все те же»): `turn.answer_trace is None`, `turn.plan is None` (ingest) / как 0.5 (restore), узлов `answer_trace` нет.
7. `tests/test_0_6_answer_trace_node.py` зелёный; старые `tests/test_0_5_*`, `tests/test_0_4_logs.py`, `tests/test_0_5_logs_plan.py` зелёные.

**Доказательство:** `pytest tests/test_0_6_answer_trace_node.py -q -o addopts=`; фрагмент metadata узла (без личных данных, на синтетическом графе); вывод по легаси-ходу (0 узлов, но есть `ANSWER_TRACE`); `storage.events` фрагмент; `inspect.signature(Dialogue.turn)`.

---

## ТС-03. Критерий значимого ответа (интеграция) (P2)

**Проверить (на `MemoryStorage`, временный `owner_id`):**
1. Обычный факт-ответ («трава — это растение»): трасса есть (`turn.answer_trace is not None`, узел `answer_trace` есть), `claims_total > 0`.
2. Служебная болтовня — узлов и трасс нет (`turn.answer_trace is None`, `answer_trace`-узлов 0, события `ANSWER_TRACE` нет): «привет» (`поздороваться`), «давай поговорим» (`small_talk`), реплика `dialogue_meta` (например, из регрессии «а чего это ты на вы перешел? ты давай без таких приколов»), пустой `CLARIFY` (если получается на синтетике/реплике без claims).
3. Незнание: вопрос о неизвестном термине (`признать_незнание`/`объяснить_непонимание`) → unknown-claim (`relation="—"`, `epistemic="unknown"`, `claims_total=1`) → трасса/узел есть, claim подробный (если ≤N), `verdict="supported"`.
4. `claims_total=0, has_unsupported=True`: синтетический тест builder'а (из ТС-01) + по возможности интеграция с подменой `realizer.realize` на план без claims и текстом с unsupported-claim (по аналогии с `test_0_5_verifier_realizer.py`) → трасса есть; проверить, что `has_unsupported=True` и `claims_total=0`.
5. `claims_total=0, has_unsupported=False`: план с пустыми claims и обычным текстом без нарушений (например, подмена `realizer.realize` на `ResponsePlan(text=..., claims=())` для не-служебного интента) → `should_trace=False`, трассы/узла нет.
6. Регрессия 25 (на `MemoryStorage` без `owner_id`): ходы не создают `answer_trace`-узлов; `response_sha256` 25/25 = baseline; `allowed=25`, `failed=0`.

**Доказательство:** `pytest tests/test_0_6_answer_trace_node.py tests/test_0_6_answer_trace_builder.py -q -o addopts=`; таблица реплик (интент → трасса/узел/причина); фрагмент unknown-трассы; фрагмент synthetic `claims_total=0`; вывод регрессии 25.

---

## ТС-04. Лимит N и приоритет (P1–P2)

**Проверить:**
1. Конфиг: изменить `max_trace_claims` (например, `Config(tracing=TracingConfig(max_trace_claims=2))`) → в узле `metadata["claims"]` не больше 2 подробных, `other_claims_count == claims_total - len(claims)`, `other_claim_hashes` — только `sha256:`-строки; агрегаты полны.
2. Синтетический план из 9 claims (2 `unsupported`/`contradicted` с низкой активацией, 7 `supported` с разной активацией): `to_metadata(max_trace_claims=2)` → подробные — 2 unsupported (приоритет выше активации); `max_trace_claims=4` → 2 unsupported + 2 supported с наибольшей активацией; при равной активации порядок по `claim_hash` ↑.
3. `claims_total ≤ N` (например, 3 claims, N=8) → все 3 подробно, `other_claims_count == 0`, `other_claim_hashes == []`.
4. `N=0` → `claims == []`, все хэши в `other_claim_hashes`/`other_claims_count`, агрегаты на месте.
5. Unsupported > N (например, 3 unsupported, N=2): подробных 2, `claims_unsupported == 3` (счётчик полный), `has_unsupported is True`.
6. `claim_hash` в `other_claim_hashes` может использоваться для сопоставления с `claims`/повторной сборкой ребровых claims (детерминизм); текст не присутствует.
7. `tests/test_0_6_answer_trace_builder.py -k "limit or priority or max_trace"` зелёный.

**Доказательство:** `pytest tests/test_0_6_answer_trace_builder.py -q -o addopts=`; фрагменты `to_metadata` для N=2/4/8/0 и 9 claims; фрагмент metadata узла из интеграции с изменённым `max_trace_claims`.

---

## ТС-05. `service`-фильтр в `Spreader`/`intents`/`find_visible_node` (P2)

**Проверить:**
1. `griga/tracing/marks.py::is_service_node` (см. ТС-01 п.2).
2. На `MemoryStorage` построить граф: обычные узлы `трава`/`растение` + рёбра; служебный узел `Node("answer_trace_s_0", NodeType.EVENT, metadata={"kind":"answer_trace","service":True,...}, owner_id=user, scope="user")` с рёбрами к обычным (для проверки фильтра):
   - `Spreader.initialize([service_node])` → `{}` (активации нет);
   - `Spreader.step([service_node], ...)` → в `last_activation`/`working_memory` нет служебного узла (и активация не распространяется по его рёбрам);
   - `Spreader.step([обычный_узел], prior_state={service_id: 0.9, ...})` → служебный узел выброшен из `last_activation`/`working_memory`;
   - `Spreader._edge_allowed(edge_к_service)` → False; `_spreading_edges(обычный_узел)` не возвращает ребро к service;
   - `Spreader.working_memory({service_id: 1.0, normal_id: 0.9})` → только обычный;
   - `on_activate`-хук не вызывается для service-узла.
3. Дублирующая проверка `kind`: узел без `service`, но с `kind in {"answer_trace","session_episode","reflection"}` ведёт себя так же (не активируется, не виден); узел с `service=True` и произвольным `kind` — тоже.
4. `intents`/`graph`: `graph.find_visible_node("answer_trace_s_0", None, user)` → `None`; `find_visible_node` для `session_episode`/`reflection`-узлов → `None`; `intents.topic_node(parse, graph, memory, owner)` при памяти только из служебного узла → `None`; `intents.personal_subgraph_targets(...)` не включает служебный узел; `intents.visible_edges` не возвращает рёбра к service; упоминание имени `answer_trace_...` в реплике не даёт тему/ответ из трассы.
5. **Обратная совместимость:** обычные узлы без `service`/`kind` не фильтруются; `tests/test_spreader.py`, `tests/test_m50_activation.py`, `tests/test_m50_weighted_spread.py`, `tests/test_m50_context_edges.py`, `tests/test_m50_personal_subgraph.py`, `tests/test_m50_shared_scope.py` зелёные; `test_0_5_service`/`test_m48_service_words.py` (если есть) зелёные; `service=True` не влияет на `find_node` (сырой лукап).
6. `tests/test_0_6_service_filter.py` зелёный.

**Доказательство:** `pytest tests/test_0_6_service_filter.py tests/test_spreader.py tests/test_m50_activation.py -q -o addopts=`; фрагменты активации/`working_memory` до/после (служебный узел отсутствует), `_edge_allowed`, `find_visible_node` (None), `topic_node` (None).

---

## ТС-06. Логи, приватность и отсутствие текста в трассе (P2)

**Проверить:**
1. `Dialogue(trace=True или trace_logger=SessionLogger(tmp_path, include_text=False), owner_id=временный)` на `MemoryStorage`: значимый ход → в JSONL schema `griga.trace.v1` есть событие `ANSWER_TRACE`; `data` — только `schema/intent/construction_id/turn_id/answer_source/claims_total/claims_supported/claims_unsupported/claims_contradicted/claims_stale/claims_soft/claims_dropped/has_unsupported/epistemic_counts/claim_hashes/stored_claims/other_claims_count/fallback`; ключей `text`/`claims`/`subject`/`object`/`label` нет; имена/леммы реплики/ответа и сам ответ не встречаются в JSONL; `claim_hashes` — строки `sha256:`; `schema` всех записей `griga.trace.v1`; `seq`/`ts`/`dt_ms`/`turn` на месте.
2. При `include_text=true`: событие `ANSWER_TRACE` тоже без текста/имён (в `to_log_payload` их нет), `RESPONSE_PLAN` при этом как в 0.5 (полный план с текстом/claims — не меняется).
3. `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` для 0.6-хода — поля/поведение как в 0.5 (не изменены); новых LLM-событий нет.
4. `logger.py` не импортирует `griga.graph`/`griga.storage`/`griga.dialogue` (как в `test_0_4_logs.py:245–254`); логи не пишут в граф: в `test_0_6_answer_trace_node.py` / отдельной проверке число узлов графа при `trace_logger` без `answer_trace`-записи (например, `small_talk`) не меняется, а при значимом ходе меняется только на 1 `answer_trace`-узел.
5. `logs/` и `*.jsonl` в `.gitignore`; в артефакты 21/22 не копируются сырые личные тексты (только пути/счётчики/хэши).
6. В metadata узла и в `AnswerTrace` нет текста/лемм (см. ТС-02); `claim_hash` не восстанавливает текст (ТС-01 п.5); `to_log_payload` не содержит имён.
7. `tests/test_0_4_logs.py`, `tests/test_0_5_logs_plan.py`, `tests/test_m30_2_trace_logger.py` зелёные; `tests/test_0_5_no_llm.py` зелёный.

**Доказательство:** `pytest tests/test_0_6_answer_trace_node.py tests/test_0_4_logs.py tests/test_0_5_logs_plan.py tests/test_m30_2_trace_logger.py tests/test_0_5_no_llm.py -q -o addopts=`; фрагмент JSONL `ANSWER_TRACE` (счётчики/хэши, без имён); проверка `grep` по `logger.py` на импорты; проверка `.gitignore`.

---

## ТС-07. Каскад, retention и `graph_events` (P3)

**Проверить (только `MemoryStorage`, временные `owner_id`/сессии):**
1. Два владельца A и B, по 1–2 значимых хода у каждого (с `Dialogue`/`owner_id`/`session_id`/`session_meta` или прямым `writer.write`) → узлы `answer_trace` и их `graph_events` есть у обоих.
2. `purge_answer_traces(graph, owner_id=A)`: удалены только `answer_trace`-узлы A и их `graph_events`; узлы/рёбра B, обычные узлы/рёбра A не тронуты; возвращён счётчик > 0; повторный вызов → 0.
3. `purge_answer_traces_for_user(graph, A)` — эквивалентно п.2 (хук DEBT-015); после purge в `storage.events` нет событий с `entity_id` удалённых узлов и нет событий `owner_id=A, source="answer_trace"`; прочие события A (например, `create` обычного узла) НЕ удалены (граница 0.6).
4. `purge_answer_traces(graph, session_id=...)` — удаляет только узлы указанной сессии (у B/другой сессии живы).
5. **`close_session`:** `Dialogue` с `owner_id=A`, `session_id=s1`, `session_meta` (валидная мета); значимый ход → узел `answer_trace` есть; `close_session()` (или реплика «пока») → `ReflectionReport` получен (рефлексия выполнена), `answer_trace`-узлы сессии s1 и их `graph_events` удалены, `dialogue.answer_traces == []`, `last_answer_trace is None`; узел другой сессии/другого владельца жив; повторный `close_session()` не падает и идемпотентен.
6. **Retention:** `purge_expired_answer_traces(graph, now=fixed_aware_datetime, retention_days=7, owner_id=A)`: узел с `created_at = now - 8 дней` удалён; с `created_at = now - 6 дней` жив; узел без `created_at`/с нечитаемым — удалён (по контракту); события удалённых удалены.
7. `graph.delete_node(node_id)`: узел удалён из `graph.nodes`, индексов и `storage`; инцидентные рёбра удалены; повторный вызов — no-op; обычные узлы/рёбра не затронуты (негативный тест на не-`answer_trace` узел).
8. `storage.delete_graph_events(entity_ids=..., owner_id=..., source=...)`: на `MemoryStorage` фильтрует по всем заданным условиям, возвращает счётчик; без фильтров → 0; `After`/`before`/`source`/`session_id`/`owner_id`/`scope` события не ломаются.
9. **Вне 0.6:** полный `delete_user`/DEBT-015 не реализован — зафиксировать в `22` как «в 0.9» (не FAIL); в рабочей БД (SQL read-only): `answer_trace`-узлов 0, `graph_events` не изменились (тесты только MemoryStorage).
10. `tests/test_0_6_trace_cascade.py` зелёный.

**Доказательство:** `pytest tests/test_0_6_trace_cascade.py -q -o addopts=`; фрагменты `storage.events` до/после purge; вывод `close_session` (report есть, узлов `answer_trace` 0); фрагмент retention (старый/свежий/без created_at); SQL-`SELECT` по рабочей БД (0 `answer_trace`, счётчики Даши/пользователя без изменений).

---

## ТС-08. Формат объяснения на естественном языке (P3)

**Проверить (на `MemoryStorage`, временный `owner_id`):**
1. Ход с фактом (например, «трава — это растение»; ребро/claim `know`) → `turn2 = dialogue.turn("Объясни, почему ты сказал X")`:
   - `turn2.response` — непустой читаемый русский текст; не JSON (нет `{`, `"claim_hash"`, `"schema"`, `claim_hash:`-дампа); содержит имена из графа («трава», «растение»), метку/отношение ребра (`label_ru`/метка) и эпистемический ярлык для `know` («знаю точно»);
   - `turn2.intent == "explain_answer"`, `turn2.construction_id == "explain_answer_trace"`, `turn2.plan is None`, `turn2.answer_trace is None`;
   - объяснение не изменило граф: число узлов/рёбер то же (новых `answer_trace`/фактов нет), `dialogue.last_answer_trace` остался от прошлого значимого хода; `ANSWER_TRACE` для объяснения не эмитится.
2. `dialogue.explain_last_answer()` возвращает тот же/эквивалентный текст; при `turn_id` — объяснение указанного хода (если в `answer_traces`).
3. Различение эпистемических статусов: на синтетических `AnswerTrace`/`ResponsePlan` с `epistemic="know"`, `"suppose"`, `"unknown"` (и/или граф с рёбрами разной уверенности: `confirmed` vs `inferred`/низкий вес vs fallback «не знаю») — в тексте разные ярлыки («знаю точно»/«предполагаю»/«не знаю точно»); `verdict="unsupported"`/`"contradicted"`/`"dropped"` помечаются («не подтверждено графом»/«противоречит графу»/«вырезано проверкой»).
4. Claims сверх N / только хэши: в metadata узла с `other_claims_count > 0` объяснение содержит строку «И ещё N утверждений без подробностей» и не содержит текста/лемм; при удалённом ребре — «ребро … (сейчас недоступно)», при отсутствии имён — `claim_hash_only` (без падения).
5. Нет трассы: новый `Dialogue` без значимых ходов → `explain_last_answer()` возвращает шаблон `no_trace` (не падает); `turn("Почему ты так сказал?")` возвращает его же.
6. Негативные фразы **не** перехватываются: «Объясни, почему небо голубое» → обычный ход (не `explain_answer`, не путать с M39); «Из-за чего я пошел в военкомат?» / «Почему я пошел в военкомат?» → обычный ход (M20; `test_m20_causality.py` зелёный); «Почему трава зелёная?» — обычный ход.
7. `/why` (если реализовано): в CLI печатает объяснение, не вызывает `turn()`, не пишет в граф; если урезано — зафиксировать в `22` как «не реализовано в 0.6 (урезано)» с отметкой, что свободная фраза/метод работают (не FAIL DoD).
8. Шаблоны — данные `griga/tracing/explain_templates.json`: `load_explain_templates` без обязательного ключа → `ValueError`; в `explain.py` нет захардкоженных русских фраз-шаблонов; `constructions.json` 175/36 и `Intent` 36 не изменены; `explain.py` не вызывает `Generator`/`Verifier`/LLM/сеть/часы.
9. `tests/test_0_6_explanation.py` зелёный.

**Доказательство:** `pytest tests/test_0_6_explanation.py tests/test_m20_causality.py tests/test_m39_penguins.py -q -o addopts=`; фрагмент ответа на «Объясни, почему ты сказал X» (читаемый текст с рёбрами/claims/статусами); фрагменты для know/suppose/unknown и unsupported; вывод `no_trace`; проверка негативных фраз; проверка неизменности `constructions.json`/`Intent`.

---

## ТС-09. Регрессия 25, baseline, no-LLM/russian-only, pyflakes (P4)

**Проверить:**
1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed` (или как в 0.5); 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; `turn.answer_trace` не ломает проверки (или `None`/трасса — по контракту для owner_id=None: `AnswerTrace` есть, узлов в графе нет).
2. `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → `CHECK OK`, `json_sha256=09b0c2a9…`; sha256 файлов `14-regression-baseline.json`/`.md` до/после совпадают (`2a0e43ea…`/`aae9b2bc…`); `bug-reports/phase0-05/30-regression-realizer.json` не изменён.
3. Полный `pytest -q -o addopts=` → `1285 + новые passed`, `0 failed`, `0 skipped`; арифметика новых тестов — в `20` (Антон) и сверена в `22`.
4. `pytest -q -o addopts= -m pg` → `7 passed` (skip нет) или явный skip-фиксация (не PASS).
5. `pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_5_construction_nodes.py tests/test_0_3_no_direct.py -q -o addopts=` зелёные; `git grep`-критерий 0.5 — вне белого списка 0 (в новом коде/тестах/конфиге нет литерала `llm` и др.); `constructions.json` 175/36, `Intent` 36.
6. `pyflakes griga scripts` — без новых ошибок (известные 4: `forgetting.py:14`, `constructions.py:13`, `generator.py:39`, `demo_validation.py:14`).
7. `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`.

**Доказательство:** выводы `pytest` (регрессия/полный/pg/целевые файлы), `capture_regression_baseline.py --check` (`CHECK OK`, sha), sha256 baseline-файлов до/после, `pyflakes`, `migrate_0_2.py --check`, grep-вывод.

---

## ТС-10. Изоляция Даши/«пользователя» и SQL-сверка (P4)

**Проверить (SQL read-only по рабочей БД; ходов в профилях Даши/«пользователя» нет):**
1. Даша: **18 узлов / 6 рёбер**; `node_layers = [('user','legacy',18)]`; `edge_layers = [('session','user',1), ('user','legacy',4), ('user','user',1)]` — 5 user / 1 session; origin 4 legacy + 2 user; `answer_trace`-узлов у Даши 0.
2. «Пользователь»: **200 узлов / 258 рёбер**; слои как в 0.5 (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`); `answer_trace`-узлов 0.
3. `NULL scope/origin` у узлов/рёбер: 0/0; три профиля (`пользователь`, `Саша`, `Даша`); `construction_nodes` (type='construction') всего/у Даши/у пользователя: 0/0/0; `answer_trace`-узлов всего в рабочей БД: 0 (тесты 0.6 — только `MemoryStorage`); `sessions_total=0`; `temp_users=0`; пул 0/16; новых таблиц/колонок нет (7 таблиц схемы); `nodes_total`/`edges_total` не изменились (999/1093 по снимку 0.5); `graph_events_total` не вырос (если тесты шли только на `MemoryStorage`; если временный пользователь PG использовался — зафиксировать дельту и очистку, temp_users=0).
4. `python -m griga users` — три профиля; чтение профиля Даши не создаёт узлов/сессий/квитанций.
5. Временные `owner_id` в тестах 0.6 — `uuid4()` на `MemoryStorage`; в рабочую БД не попадают; в `21/22` — только счётчики/хэши, без личных текстов.

**Доказательство:** SQL-запросы и выводы (слои/счётчики/`answer_trace`=0/`construction`=0/NULL 0/0/`sessions_total`/`temp_users`/пул), `python -m griga users`, `migrate_0_2.py --check`.

---

## ТС-11. Артефакты, ADR-вход и git-гигиена (P4)

**Проверить:**
1. В `bug-reports/phase0-06/` есть: `00-source-plan-0.6.md`, `01-brief-stepa.md` (не изменены — сверить sha256/размер с входом), `10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (по мере готовности; 99 — архитектор).
2. `12-adr-input.md` готов (контекст, решения 1–10, «кто заполняет/читает», альтернативы, последствия, каркас); ADR в `docs/adr/` — пишет пользователь, Даша не требует его наличия для приёмки (отметить в `22`).
3. `docs/`/код/тесты/конфиги Дашей не меняются (только чтение/запуск тестов); `21/22` — единственные создаваемые Дашей файлы (в `bug-reports/phase0-06/`).
4. Git: ветка `foundation`, HEAD `4164919` (= `origin/foundation`, если Антон/лид не коммитил 0.6 по команде пользователя — зафиксировать фактический HEAD); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; `git diff --cached --name-only` пуст; коммитов/пуша Даша не делает; 17 удалённых `bug-reports/*.md` — ` D` не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline `14-regression-baseline.*` и `30-regression-realizer.json` не изменены (sha256).
5. В `20/21/22` нет сырых личных текстов из `logs/`, секретов, значений `.env`.

**Доказательство:** `Get-ChildItem bug-reports/phase0-06`; sha256 `00/01`/baseline/`30`; `git status --short`; `git rev-parse HEAD origin/foundation main origin/main`; `git show-ref --tags v0.10.1`; `git diff --cached --name-only` (пусто); фрагмент `.gitignore`.

---

## ТС-12. Совместимость контракта 0.5 и 0.6 (P4)

**Проверить:**
1. `Dialogue.turn` сигнатура `(self, text: str) -> TurnResult` (без новых параметров) — как в `tests/test_0_5_feature_flag.py:99–112`; `TurnResult` содержит все прежние поля + аддитивное `answer_trace` с дефолтом `None`; `TurnSnapshot` не изменён (поля/`plan`); `TurnResult.plan` семантика 0.5 сохранена.
2. `griga/speech/plan.py`: `PlanClaim`/`ResponsePlan`/`EpistemicStatus`/`PLAN_SCHEMA`/`to_dict`/`to_log_payload`/`allowed_statements` без изменений (0.5-тесты `test_0_5_plan_epistemic.py` зелёные); `RESPONSE_PLAN` в JSONL — прежние поля/поведение (`test_0_5_logs_plan.py` зелёный); `REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` — без изменений.
3. `Dialogue.turn` для `owner_id=None`/legacy (`Dialogue(graph, cfg)`, `--text`, `Channel.TEST`, нулевой бюджет) не изменён; `test_0_4_cli_dialog.py`, `test_cli.py`, `test_agent_cli.py` зелёные; `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m50_history.py` зелёные.
4. `griga/tracing/builder.py`/`service.py`/`explain.py` не импортируют `dialogue`/`realizer`/`generator`/`verifier` (проверка импортов/grep); `marks.py` не импортирует `griga.*`; `graph.py` импортирует только `marks` (без циклов); `import griga.tracing` не тянет сеть/LLM/тяжёлые модули (проверить `sys.modules` или grep).
5. `test_0_3_no_direct.py` зелёный (allowlist не расширен; в `griga/tracing/*.py` нет `datetime.now(`/`time.time(`); `SessionMeta`/`TimeProvider` используются по контракту 0.4 (writer/`purge_expired` принимают `now`, не читают системные часы напрямую, кроме `SystemTimeProvider`).
6. `tests/test_0_5_feature_flag.py`, `tests/test_0_5_verifier_realizer.py`, `tests/test_0_5_realizer.py`, `tests/test_0_5_construction_nodes.py`, `tests/test_0_5_generated_source.py` зелёные; `pytest -q -o addopts=` — `0 failed`, `0 skipped`.

**Доказательство:** выводы целевых `pytest`-наборов и полного прогона; `inspect.signature(Dialogue.turn)`; фрагменты `plan.py`/`RESPONSE_PLAN` (не изменены); проверка импортов `griga/tracing/*`.

---

## Итог для Даши

- **Обязательные новые проверки:** ТС-01…ТС-08, ТС-10, ТС-12 — PASS/FAIL по доказательствам; ТС-09 — регрессия/baseline/no-LLM; ТС-11 — артефакты/гигиена.
- **Не PASS без выполнения:** `[pg]` skipped/недоступная БД (фиксировать «непроверено»); отсутствие доказательства SQL-сверки; отсутствие baseline sha до/после.
- **Что не является FAIL 0.6:** отсутствие ADR-текста (пишет пользователь; вход `12-adr-input.md` готов); отсутствие/урезание CLI `/why` или автосвипа retention (при работающих свободной фразе/методе и purge на `close_session`/по владельцу — зафиксировать в `22`); полный DEBT-015/`delete_user` и D-05 (0.9); `source="mixed"` не эмитится (резерв).
- **Дефекты:** воспроизведение, ожидаемое/фактическое, ссылка на файл/строку или тест; Антону; сама не чинить.
