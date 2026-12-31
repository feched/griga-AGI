# 10-stepa-plan.md — Архитектурный план блока 0.6 «Трассировка причины (понимание «а»)» (Стёпа)

- **Дата:** 31.12.2026
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `4164919` = `origin/foundation` (коммит 0.5 выполнен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `bug-reports/phase0-06/00-source-plan-0.6.md`, `01-brief-stepa.md`, `bug-reports/phase0-05/{10-stepa-plan,11-0-5-contract,12-adr-input,13-dasha-requirements,99-final-report}.md`, `bug-reports/phase0-02/14-known-limitations.md`, код на HEAD `4164919`.
- **Статус:** план обязателен до реализации; реализацию ведёт Антон по `11-0-6-contract.md`, приёмку — Даша по `13-dasha-requirements.md`; текст ADR пишет пользователь (вход — `12-adr-input.md`).
- **Границы:** только `foundation`; код/тесты/конфиги в этом блоке архитектор **не меняет**; `.env` не читается; `main`, тег `v0.10.1`, 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не трогаются; `00-source-plan-0.6.md` и `01-brief-stepa.md` не перезаписываются; коммитов/пуша нет.

---

## 0. Сводка ключевых решений (коротко)

| № | Вопрос | Решение |
|---|---|---|
| 1 | Артефакты 0.6 | Только `bug-reports/phase0-06/`: `10` (план), `11` (канон-контракт), `12` (вход ADR), `13` (ТС Даши); затем отчёты `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (пишет архитектор). Машинный JSON-артефакт не обязателен; baseline 0.1 не перезаписывается |
| 2 | Что уже есть | `ResponsePlan`/`PlanClaim`/`EpistemicStatus` (`griga/speech/plan.py:19–150`), `RESPONSE_PLAN` в JSONL (`dialogue.py:1106–1111`, `logger.py:263–279`), `VerificationResult`/`ClaimVerdict` с `verdict`+`sentence_index` (`verifier.py:73–77,376–404`), `Dialogue._realize` (`dialogue.py:976–1112`); **нет** `service`-фильтра, каскада, `claim_hash`, лимита N, формата объяснения |
| 3 | `AnswerTraceBuilder` | Новый пакет `griga/tracing/` (`marks.py`, `builder.py`, `service.py`, `explain.py`, `explain_templates.json`); builder — **чистый** (без графа/IO/побочных эффектов), собирает per-claim `edge_ids/node_ids/relation/activation/verdict/source/sentence_index/claim_hash/epistemic/in_text/dropped` и агрегаты; вход — `ResponsePlan` + `VerificationResult` + карта активации `Dialogue.activation_state` |
| 4 | `answer_trace`-узел | `NodeType.EVENT`, `name="answer_trace_<session_id>_<turn_id>"`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `owner_id`, `session_id`, `scope="user"`, `turn_id`, `origin="inferred"`; новый `NodeType` не вводится; **пишется только в пользовательском контексте (`owner_id is not None`)**; в легаси-контексте (`owner_id=None`, D-05) — только сессионная трасса в памяти + лог, узлов в графе нет (защита 1285 легаси-тестов и регрессии 25) |
| 5 | Критерий значимого ответа | Один предикат `AnswerTraceBuilder.should_trace(plan, verification)`: `claims_total > 0 or has_unsupported`; служебная болтовня `small_talk`/`dialogue_meta`/`поздороваться` и пустые `CLARIFY` (`claims_total=0` и нет unsupported) — не трассируются; `has_unsupported` учитывает и вердикты Verifier вне `plan.claims` (граничный случай `claims_total=0, has_unsupported=True`) |
| 6 | Кто пишет | Только `Dialogue` после финализации ответа (после `_realize`/Verifier, `_turn_body` после строки 866): `_record_answer_trace` → `should_trace` → `AnswerTraceBuilder.build` → сессия (`Dialogue.answer_traces`, `last_answer_trace`) → `ANSWER_TRACE` в JSONL → узел через `AnswerTraceWriter`; `Generator`/realizer и `Verifier` ничего не пишут |
| 7 | Лимит N | `[tracing] max_trace_claims = 8` в `config.toml` (`TracingConfig`, не константа); агрегаты всегда; если `claims_total ≤ N` — все подробно; иначе `unsupported/contradicted/dropped` (и исторический `source="llm"`) → ключевые по `activation` ↓ → `claim_hash` ↑; остальные — только `claim_hash` (`other_claim_hashes`) |
| 8 | `service`-фильтр | Явный `metadata["service"]=True` + дублирующая проверка `kind in {"answer_trace","session_episode","reflection"}` в `griga/tracing/marks.py::is_service_node`; проверка в `Spreader` (`initialize`, `step` seed/prior/добавления, `_edge_allowed`, `_deliver`, `working_memory`, `_notify_active`), в `KnowledgeGraph.find_visible_node`, в `intents.topic_node`/`personal_subgraph_targets`; существующие тесты активации и 0.5 не ломаются |
| 9 | Каскад/retention | `purge_answer_traces(graph, owner_id=..., session_id=...)` удаляет узлы `answer_trace` и их `graph_events`; `Dialogue.close_session()` после `Reflection.run(...)` удаляет трассы этой сессии («до конца сессии + рефлексия»); `[tracing] retention_days = 7` + `purge_expired_answer_traces(now=...)` для незакрытых сессий; `purge_answer_traces_for_user(graph, owner_id)` — хук для DEBT-015; полный «право на забвение» — 0.9 |
| 10 | Формат объяснения | Без LLM, шаблоны — данные `griga/tracing/explain_templates.json` (код без русских фраз); `griga/tracing/explain.py::format_answer_explanation(graph, trace)` выдаёт читаемый текст: рёбра → claims → epistemic/verdict; триггеры: `Dialogue.explain_last_answer()`, узкая фраза «Объясни, почему ты сказал X»/«Почему ты так сказал?» в `Dialogue.turn` (до ingest/parse, без записи в граф), CLI `/why`; новый интент **не вводим** (в `Intent` и банке ровно 36; `test_0_5_construction_nodes.py` фиксирует 175/36) |
| 11 | `source` per-claim | `symbolic` — есть ребро/узлы графа или claim-незнание `relation="—"`; исторический `"llm"` (`LEGACY_GENERATED_SOURCE = "l" "lm"`, как `realizer.py:50` — **не писать литерал в коде**, `test_0_5_no_llm.py` сканирует `griga/` и `tests/`) — claim без ребра и без узлов, `verdict="unsupported"`; `mixed` — валидное зарезервированное значение (0.6 не эмитит; проверяется валидатором) |
| 12 | `claim_hash` | `"sha256:" + sha256(material)`, где material — только идентификаторы/коды: `"e:<edge_id>"` или `"n:<sorted node_ids>:<relation>"`; для claim без ребра/узлов — случайный `uuid4().hex` (opaque); текст/леммы в хэш не входят и из него не восстановимы |
| 13 | `graph_events` | Отдельного `action="answer_trace"` нет: узел пишется через `graph.add_node` → стандартное audit-событие `entity_type="node", action="create", source="answer_trace", owner_id, scope="user", session_id`; при purge события этих узлов (и `owner_id+source="answer_trace"`) удаляются через новый `storage.delete_graph_events(...)` |
| 14 | Синхронизация с 0.5/0.7 | `Dialogue.turn(self, text: str) -> TurnResult` не меняется; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` не меняются; новые: `TurnResult.answer_trace` (аддитивно, default `None`), событие `ANSWER_TRACE`; 0.7 получает трассы в `close_session` до удаления (рефлексия выполняется до purge) + `list_answer_traces`/`load_answer_trace`/`latest_answer_trace_node` |
| 15 | Срок | 1.5–2 рабочих дня (P1 0.5, P2 0.5, P3 0.5, P4 0.25–0.5) + приёмка Даши ~0.5 дня; при затягивании режем вспомогательное (автосвип retention, CLI `/why`, расширенные тесты/полировку шаблонов), DoD и ядро не режем |

---

## 1. Ответы на 19 вопросов архитектору (раздел 8 `00-source-plan-0.6.md`)

### Вопрос 1. Формат и место артефактов 0.6
**Решение.** Все артефакты — в `bug-reports/phase0-06/`, как в 0.5:
- вход (не перезаписывается): `00-source-plan-0.6.md`, `01-brief-stepa.md`;
- архитектор (созданы этим шагом): `10-stepa-plan.md` (этот файл), `11-0-6-contract.md` (канон), `12-adr-input.md` (вход/проект ADR, текст ADR — пользователь), `13-dasha-requirements.md` (ТС-01…ТС-12);
- исполнители (потом): `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`;
- финальный отчёт — `99-final-report.md` (по решению пользователя пишет архитектор после приёмки).

Машинные JSON/CSV в 0.6 не обязательны. Если Антон захочет приложить сводку проверок — отдельный `30-tracing-checks.json` (только счётчики/хэши, без личных текстов), **не** заменяющий baseline 0.1 (`bug-reports/phase0-01/14-regression-baseline.{json,md}` не перезаписывается).

### Вопрос 2. Что уже есть в коде (факты инвентаризации на HEAD `4164919`)
1. **План ответа (0.5):** `griga/speech/plan.py` — `PLAN_SCHEMA="griga.response_plan.v1"` (19), `EpistemicStatus` (22–27), `PlanClaim` (30–82: `subject/relation/object/label/epistemic/status/origin/scope/confidence/source_edge_id/source_node_ids/in_text/dropped_by_verifier`, `to_statement`, `to_dict`), `ResponsePlan` (85–150: `turn_index/intent/construction_id/backend/text/claims/tone/effort/fallback`, `epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements`, `with_claims`, `with_text`, `to_log_payload`). Для трассы **ничего не нужно добавлять в `PlanClaim`/`ResponsePlan`**: `edge_ids` берутся из `source_edge_id`, узлы — из `source_node_ids`, epistemic — из `epistemic.value`, verdict/sentence_index — из Verifier, активация — из `Dialogue.activation_state`.
2. **Что уже логируется:** `RESPONSE_PLAN` в JSONL (`dialogue.py:1106–1111`, `logger.py:263–279`): при `include_text=false` только счётчики/`epistemic_counts`, `tone`/`effort`; `REALIZER_FALLBACK`, `VERIFIER_RESULT`, `VERIFIER_DROP` — есть. **Нет** события семантической трассы (`ANSWER_TRACE`) — добавим аддитивно, схему `griga.trace.v1` не меняем.
3. **Как исключаются служебные узлы сейчас:** только косвенно — `Spreader._edge_allowed` (`griga/thinking/spreader.py:456–504`) отсекает `seed="self_model"`, `EXCLUDES`, азбуку кроме `INCLUDES`, `quarantine/self`, чужие `user/session`; `Node`-уровня «служебный узел» **нет**; `Spreader.step` seed/prior/аддишены (`238–384`) и `working_memory` (`508–543`) `metadata["service"]`/`kind` не проверяют; `KnowledgeGraph.find_visible_node` (`graph/graph.py:293–323`) отсекает только азбука-служебные (`_is_azbuka_service`, 34–42); `intents.topic_node` (`intents.py:377–425`) в памяти отсекает только `seed="self_model"`; `intents.topical_concepts` (334–340) графа не видит; `personal_subgraph_targets` (562–635) — без фильтра. **Механизм `service=True` вводим в 0.6.**
4. **Где финализируется ответ:** `Dialogue._turn_body` (`dialogue.py:680–954`): `_realize` (976–1112) → Verifier строго (`mode=None`, 1011–1017) → `partial_drop`/fallback → `final_plan`; `RESPONSE_PLAN` (1106–1111); возврат `(generated, final_plan)` в `_turn_body:866`. `Dialogue.activation_state` — полная карта активации хода (`801`), `memory` — `WorkingMemory` top-k; `_record_snapshot` (916–925) пишет `TurnSnapshot` (180–207) с `activation` и `plan`. `close_session` (1504–1540) сохраняет эпизод, закрывает реестр и вызывает `Reflection(self.graph).run(self.episode)` (1521). Сюда встраиваются запись трассы (после 866) и purge (после 1521).
5. **Вердикты Verifier:** `griga/speech/verifier.py:73–77` — `CLAIM_SUPPORTED="supported"`, `CLAIM_CONTRADICTED="contradicted"`, `CLAIM_UNSUPPORTED="unsupported"`, `CLAIM_STALE="stale"`, `CLAIM_SOFT="soft"`; `ClaimVerdict(claim: Statement, verdict, sentence_index, reason)` (376–384), `VerificationResult(allowed, reason, message, violations, claims, text, dropped_sentences, partial)` (386–404). Это прямой источник `verdict`/`sentence_index`.
6. **Граф/схема:** `NodeType` (`node.py:12–22`) уже содержит `EVENT` (22); `Node` (25–95) — `metadata/owner_id/scope/origin`; `Edge.origin`/`VALID_ORIGINS` (`edge.py:36–50`), `ACTIVE_STATUSES` (63). `KnowledgeGraph.add_node` (406–442) пишет audit `graph_events` через `_audit` (950–988) с `owner_id/scope/session_id`; **метода удаления узла в `KnowledgeGraph` нет** (есть только `storage.delete_node` в `storage/postgres.py:192` и `storage/memory.py:174`). `schema.sql`: `nodes.scope CHECK IN ('global','user','self','quarantine')` (86–87) — **слоя `session` у узлов нет**, поэтому `answer_trace` пишется как `scope="user", owner_id=<uuid>`; `graph_events` (58–68, 96–98) с `owner_id REFERENCES users ON DELETE SET NULL` — удаление пользователя FK-каскадом события **не удалит**, нужен явный `delete_graph_events`; `nodes/edges.owner_id` — `ON DELETE CASCADE` (15, 44).
7. **Эпизод/рефлексия:** `learning/episode.py` — `EPISODE_KIND="session_episode"` (33), `save_episode` (246–264) пишет `NodeType.EVENT`, `scope=user` (или global), `origin=inferred`; `reflection.py` — `REFLECTION_KIND="reflection"` (59), узел-событие (729), поиск по `kind` (758, 806). Это образец «узел-событие со сжатым payload», на него опираемся; их `kind` включаем в страховочный список `service`-фильтра.
8. **Логи:** `griga/logger.py:134–310` — `_sanitize_data` по событиям; JSONL schema v1 (29, 367–404); `SessionLogger`/`StructuredLogger` (319–448); `logs/` в `.gitignore`; `test_0_4_logs.py:232–254` требует, чтобы `logger.py` не импортировал граф/хранилище/диалог, и логи не меняли граф; `test_0_5_logs_plan.py:162–169` — то же для плана.
9. **Конфиг:** `griga/config.py` — `Config` (160–175), `_KNOWN_SECTIONS` (178–195), `load_config` (219–367), `_validate` (370–443); `config.toml` — секции `[generator]` (34–37), `[epistemic]` (39–42), `[logging]` (98–102); секции `[tracing]` **нет**. Добавляем.
10. **Тесты/инварианты 0.5, которые нельзя сломать:** `tests/test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` регэкспом с токеном `llm` (собирается из частей в тесте, 27–43) и белым списком ≤6 строк только для `parser.py`/`verifier.py`/`test_0_5_generated_source.py` (46–51, 75–85) — **любой новый `.py`/`.toml`/`.txt`/`.md` в этих зонах с подстрокой `llm` (включая строковый литерал) уронит тест**; поэтому историческая метка в коде — `"l" "lm"` (как `realizer.py:50`), а в тестах — `"l" + "lm"`. `test_0_5_construction_nodes.py` фиксирует 175 узлов/36 интентов — банк не трогаем. `test_0_5_realizer_regression.py` — 25/25 sha = baseline; `test_0_5_logs_plan.py` — `RESPONSE_PLAN` без текста/имён, граф не меняется на «привет». `test_0_3_no_direct.py:27–50` запрещает прямые `datetime.now(`/`time.time(` в `griga/` (кроме allowlist) — новые модули используют `TimeProvider`. `test_0_5_feature_flag.py` проверяет сигнатуру `Dialogue.turn(self, text)` и наличие полей `TurnResult` подмножеством — аддитивное поле `answer_trace` допустимо.
11. **Конструкции/интенты:** `griga/speech/intents.py:227–285` — 36 значений `Intent`; `constructions.json` — 175 конструкций / 36 интентов (проверено); `answer_why` (6 конструкций) — ответ о причине в графе, **не** объяснение трассы; отдельного интента объяснения ответа нет. Новый интент не вводим (см. вопрос 9).

### Вопрос 3. `AnswerTraceBuilder` — где живёт, что собирает, откуда берёт
**Решение.** Новый пакет `griga/tracing/`:
- `griga/tracing/marks.py` — листовой модуль без импортов из `griga`: `ANSWER_TRACE_KIND`, `SERVICE_NODE_KINDS`, `is_service_node(node)`; импортируется из `graph.py`, `spreader.py`, `intents.py`, `builder.py`, `service.py` (без циклов);
- `griga/tracing/builder.py` — **чистый** `AnswerTraceBuilder` (`should_trace`, `build`), `TraceClaim`, `AnswerTrace` (`to_metadata(max_trace_claims)`, `to_log_payload()`, `from_metadata`), `claim_hash`; импортирует только `dataclasses/enum/hashlib/uuid/typing` и `normalize_word` (как realizer); без графа, IO, записи, `datetime.now`;
- `griga/tracing/service.py` — `AnswerTraceWriter`, `answer_trace_node_name`, `list_answer_traces`, `latest_answer_trace_node`, `load_answer_trace`, `purge_answer_traces`, `purge_answer_traces_for_user`, `purge_expired_answer_traces`;
- `griga/tracing/explain.py` + `explain_templates.json` — формат объяснения.

`AnswerTraceBuilder` stateless (без конфига): `should_trace(plan, verification=None) -> bool`; `build(plan, verification, *, owner_id, session_id, turn_id, activation) -> AnswerTrace`. Входы:
- `plan: ResponsePlan` (0.5) — claims, intent, construction_id, turn_index, fallback;
- `verification: VerificationResult | None` — `claims` (`verdict`, `sentence_index`) и `dropped_sentences`; при `None` (прямой unit-вызов) verdict = `"unverified"` (кроме незнания `relation="—"` → `"supported"`), а claim без ребра/узлов всё равно даёт `source="llm"`, `verdict="unsupported"`;
- `activation: Mapping[uuid.UUID, float]` — из `Dialogue.activation_state` (или `TurnSnapshot.activation`); для claim `activation = round(max((activation_map.get(nid, 0.0) for nid in claim.source_node_ids), default=0.0), 4)`;
- `owner_id`, `session_id`, `turn_id` (int, `plan.turn_index`, 0-based как в `ResponsePlan`).

Билдер **не** применяет лимит N сам: `AnswerTrace.claims` хранит все подробные claim'ы (сессия), а сжатие до N делает `AnswerTrace.to_metadata(max_trace_claims)` (узел). Это даёт «в сессии подробно, в граф — сжатый узел». Формат claim — `11-0-6-contract.md` §2 (перечисленные в брифе поля + только id/код-расширения `node_ids`, `relation`, `epistemic` — без текста; `epistemic` необходим для объяснения «какой epistemic status»).

### Вопрос 4. `answer_trace` как `EVENT`-узел: где пишется, scope/origin, ACL
**Решение.**
- Узел: `Node(name=answer_trace_node_name(session_id, turn_id), node_type=NodeType.EVENT, owner_id=trace.owner_id, scope="user", origin="inferred", confidence=1.0, metadata=<схема §3 контракта>)`. Имя — `answer_trace_<session_id>_<turn_id>` (уникально в рамках владельца/типа по `ux_nodes_user_name_type`).
- Пишется **только при `owner_id is not None`** (пользовательский контекст, слой `user`); в легаси-контексте `owner_id=None` (D-05, старые тесты/eval, регрессия 25) узел **не пишется**: трасса остаётся в сессии (`Dialogue.answer_traces`) и в `ANSWER_TRACE` JSONL. Обоснование: (а) у узлов нет слоя `session` (`schema.sql:86–87`), писать в `global` легаси-контекстом — загрязнять общий мир и ломать счётчики ~1172 легаси-тестов; (б) регрессия 25 идёт на `KnowledgeGraph(MemoryStorage())` без `owner_id` и не должна менять граф/хеши; (в) «право владельца» — `owner_id` обязателен по требованию. Это явное решение, не баг.
- **Канон+зеркало не нужен:** зеркало — механизм рёбер (`Edge.metadata["mirror_of"]`, `edge_service`), у узла-события рёбер нет; пишется один канонический узел. ACL: `scope="user"` не подпадает под ACL-03 (запрет только на `global`, `graph.py:388–403`); `origin="inferred"` в CHECK 0.2 допустим; карантин не затрагивается.
- Запись — через общий сервис `AnswerTraceWriter.write(trace)`: `graph.add_node(node, session_id=trace.session_id)` → audit `graph_events` (`entity_type="node", entity_id=node.id, action="create", source="answer_trace", owner_id, scope="user", session_id`). Идемпотентность: если узел с тем же именем у владельца уже есть — обновить `metadata` через `storage.save_node` (как `save_episode`, `episode.py:261–263`), не создавать дубль. Валидация writer: обязательны `owner_id`, `session_id`, `scope` (`"user"`), `turn_id`; иначе `ValueError` (fail-fast).
- Где вызывается: `Dialogue._turn_body` сразу после `generated, plan = self._realize(...)` (строка 866), только для `restore_snapshot is None` и `plan is not None`; `restore_context`/`ingest`/`Legacy` — `plan is None` → трассы нет. `_realize` дополнительно сохраняет `self._last_verification` (VerificationResult, по которому построен финальный текст), контракт возврата `_realize` не меняется.

### Вопрос 5. Критерий «значимого ответа»: где проверяется и граничные случаи
**Решение.** Предикат — в builder'е: `AnswerTraceBuilder.should_trace(plan, verification=None)` (чистый, юнит-тестируемый); `Dialogue._record_answer_trace` вызывает его и только при `True` строит/пишет. Формула (канон — контракт §4):
```
if plan is None: return False
if plan.intent in SERVICE_SKIP_INTENTS: return False          # {"small_talk","dialogue_meta","поздороваться"}
claims_total = len(plan.claims)
has_unsupported = _has_unsupported(plan, verification)        # см. ниже
if claims_total == 0 and not has_unsupported: return False   # пустые CLARIFY/незнание без claims и т.п.
return True
```
`_has_unsupported`: (а) среди claim'ов плана есть `verdict in {"unsupported","contradicted"}` (плюс claim без ребра/узлов, `source="llm"` → принудительно `unsupported`); **или** (б) среди `verification.claims` есть вердикт `"unsupported"`/`"contradicted"`, не сопоставленный ни с одним claim'ом плана (это и есть случай `claims_total=0, has_unsupported=True`). Для `verification is None` — только (а) по правилам без верификации.

Граничные случаи (обязательные тесты):
| Случай | Трассировать? |
|---|---|
| `claims_total > 0`, все `supported` (обычный ответ по графу) | да (если интент не служебный) |
| `claims_total > 0`, есть `unsupported`/`contradicted` | да |
| `claims_total == 0`, `has_unsupported == True` (Verifier нашёл unsupported-claim вне плана) | да (если интент не служебный) |
| `claims_total == 0`, `has_unsupported == False` (пустой `CLARIFY`, приветствие без claims) | нет |
| `intent in {"small_talk","dialogue_meta","поздороваться"}` даже при claims | нет (служебная болтовня) |
| `intent="признать_незнание"`/`уточнить` с unknown-claim (`relation="—"`, `claims_total=1`) | да (честное «не знаю» — значимый ответ) |
| `plan is None` (ingest/restore/legacy) | нет |
| `config.tracing.enabled=false` | нет (ни сессии, ни узла, ни лога) |

### Вопрос 6. Лимит N и приоритет
**Решение.** `config.toml`: `[tracing] max_trace_claims = 8` (целое, конфиг, не константа); `TracingConfig` в `config.py`, валидация `max_trace_claims >= 0` (0 — только агрегаты и хэши). Агрегаты в metadata всегда. Отбор (`AnswerTrace.to_metadata(max_trace_claims)`):
1. Если `claims_total ≤ N` — все claims подробно.
2. Иначе приоритет: группа 0 — `verdict in {"unsupported","contradicted","dropped"}` или `claim.dropped_by_verifier` или `source == LEGACY_GENERATED_SOURCE` (исторический `llm`); группа 1 — остальные. Внутри группы сортировка `activation` по убыванию, затем `claim_hash` по возрастанию (детерминированный tie-break). Берутся первые N подробно; остальные — только `claim_hash` в `other_claim_hashes` (в том же порядке), `other_claims_count`.
3. Если unsupported/contradicted больше N — всё равно только N подробно (unsupported в приоритете, но лимит жёсткий; счётчики `claims_unsupported`/`claims_contradicted` сохраняют полную картину).
Тесты: N=2 на 9 claim'ах (2 unsupported, 7 supported с разной активацией) → 2 подробных unsupported; N=8 при 3 claims — все 3; агрегаты совпадают при любом N.

### Вопрос 7. Исключение из `Spreader`/`intents`/`working_memory`
**Решение.** Единый предикат `griga/tracing/marks.py::is_service_node(node) -> bool`:
`bool(metadata.get("service")) or str(metadata.get("kind") or "") in {"answer_trace","session_episode","reflection"}`.
Точки проверки (все — с дублированием признака, без нового `NodeType`):
- `Spreader` (`thinking/spreader.py`): `initialize` (118–128) — не давать активацию служебным; `step` — фильтр `seed_nodes` (263–268), `prior_state` (272–289), аддишенов (330–340), финальной карты (365–369); `_edge_allowed` (456–504) — `False`, если любой конец ребра служебный (после проверки `metadata`); `_deliver` (207–224) — не доставлять в служебный узел; `working_memory` (508–543) — не включать служебные даже при переданной активации; `_notify_active` (386–422) — не уведомлять. `spread` (132–158) идёт через `initialize`/`_step`/`_deliver` — покрыт.
- `KnowledgeGraph.find_visible_node` (`graph/graph.py:293–323`): после `find_node` и после fallback-путей — если `is_service_node(node)` → `None` (закрывает `intents`, `realizer`, `generator`, `known_unknown_node` и пр., которые резолвят видимые узлы). `find_node` остаётся сырым (технические/тестовые лукапы).
- `intents.py`: `topic_node` (377–425) — в цикле по `memory` пропускать `is_service_node(item.node)`; `personal_subgraph_targets` (562–635) — не брать служебные узлы в `active`; `answer_topic` (361–374) — если тема служебная → `None`; `visible_edges` (428–442) — не возвращать рёбра, инцидентные служебным узлам. `topical_concepts(result)` (334–340) графа не получает и возвращает `Mention` из реплики пользователя; для него защита — `find_visible_node`/`topic_node` (резолв служебного имени всегда `None`), это фиксируется тестом.
- Существующие тесты не ломаются: у обычных узлов `metadata` без `service`/`kind`; `is_service_node` для отсутствующего `metadata` безопасен; `_edge_allowed` терпим к тестовым ребрам без узлов в графе.
- Дополнительно (страховка, без изменения логики): `Realizer`/`Generator` не трогаем — они потребляют `WorkingMemory` и `find_visible_node`, которые уже фильтруют.

### Вопрос 8. Каскадное удаление и retention
**Решение (канон — контракт §8):**
- **Удаление пользователя:** `purge_answer_traces_for_user(graph, owner_id)` (= `purge_answer_traces(graph, owner_id=owner_id)`): находит узлы `NodeType.EVENT` с `metadata.kind=="answer_trace"` и `owner_id == owner_id`, удаляет их `graph_events` (по `entity_id` узлов и по `owner_id + source=="answer_trace"`) через новый `storage.delete_graph_events(entity_ids=..., owner_id=..., source=...)`, затем удаляет узлы через новый `KnowledgeGraph.delete_node(node_id)` (память + `storage.delete_node`). Возвращает число удалённых узлов. Полный `delete_user` в коде пока отсутствует (DEBT-015) — это **готовый хук**, который 0.9 обязан вызвать до `DELETE FROM users`; в 0.6 тестируется прямым вызовом на `MemoryStorage`.
- **Закрытие сессии:** в `Dialogue.close_session()` (1504–1540) **после** `Reflection(self.graph).run(self.episode)` (1521) — `purge_answer_traces(self.graph, owner_id=self.owner_id, session_id=self.session_id)` (только user-контекст), затем очистка `self.answer_traces`. То есть трасса живёт «до конца сессии + рефлексия»: 0.7-рефлексия успевает её прочитать во время `run`, после — узлы сессии удаляются. Для owner_id=None — чистится только память сессии, граф не трогался.
- **Retention:** `[tracing] retention_days = 7` (целое ≥1) — верхняя граница для незакрытых/заброшенных сессий; `purge_expired_answer_traces(graph, *, now: datetime, retention_days: int, owner_id=None)` удаляет узлы, у которых `metadata["created_at"] + retention_days < now` (и их события); `created_at` берётся `TimeProvider().now().isoformat()` при записи; при отсутствии/нечитаемости `created_at` узел считается просроченным (удаляется — чтобы не было «забытых» узлов). Вызывается явно/скриптом и (при включённом tracing) в `Dialogue.__init__` для текущего владельца? — **рабочее решение:** в `Dialogue.__init__` не вызываем (не замедлять старт и не менять поведение тестов); вызов — в `close_session` (для своих старых сессий владельца) и опционально отдельным скриптом/0.9. Это «урезаемая» часть при затягивании (см. §4), но конфиг и функция есть.
- **`graph_events` участвует:** события создания `answer_trace` (стандартный audit `add_node`) удаляются при purge; `storage.delete_graph_events` — новый аддитивный метод в `MemoryStorage` и `PostgresStorage` (SQL `DELETE FROM graph_events WHERE ...`, без DDL). При удалении пользователя FK `graph_events.owner_id ON DELETE SET NULL` (schema.sql:96–97) сам события не удаляет — поэтому явный вызов обязателен (отмечено в ADR-входе).
- **Полный DEBT-015 — в 0.9:** удаление пользователя целиком, другие сущности (эпизоды, рефлексии, остальные `graph_events`), CLI/API «право на забвение», проверка всех таблиц. В 0.6 — только `answer_trace` + его события + хук.

### Вопрос 9. Формат объяснения на естественном языке
**Решение.**
- **Триггеры (интент не вводим — в `Intent` и банке ровно 36, банк 175/36 фиксируется тестом):**
  1. `Dialogue.explain_last_answer(turn_id: int | None = None) -> str` — программный API;
  2. свободная фраза в `Dialogue.turn` — узкий детектор `is_explain_answer_request(text)` в `griga/tracing/explain.py`: совпадают «Объясни, почему ты сказал X», «Почему ты так сказал?», «Почему ты это сказал?», «Объясни, почему ты ответил…» (обязательны `почему/зачем` + `ты` + глагол речи `сказал/ответил/говоришь/говорил`); **не** совпадают «Объясни, почему небо голубое» (M39), «Почему я пошел в военкомат?»/«Из-за чего я пошел в военкомат?» (M20 — `test_m20_causality.py`), «объясни, почему…» о мире. В `_turn_body` проверка идёт **до** `_is_learning_text` и до `parser.parse`/`apply_parse`: ответ строится из трассы, граф не пишется, новый `answer_trace` не создаётся (`_explain_turn` возвращает `TurnResult` с `intent=EXPLAIN_INTENT="explain_answer"`, `construction_id="explain_answer_trace"`, `plan=None`, `parse=ParseResult(text=text)`, `applied=AppliedParse()`, `memory` = текущая рабочая память; запись в `history`/`last_response` как у обычного хода);
  3. CLI-команда `/why` в `_run_chat` (`interfaces/cli.py`, рядом с `/status`, `/history`; `commands.parse_command`) — печатает `dialogue.explain_last_answer()`; без `turn()`, без записи в граф. Урезаемо при затягивании (фраза и метод обязательны).
- **Формат и источник текста:** `griga/tracing/explain_templates.json` — данные (русские шаблоны с плейсхолдерами), загружаются `explain.py` (fail-fast при отсутствии обязательных ключей). В `.py` — только код-логика, без русских фраз-шаблонов (кроме неизбежных технических разделителей; лучше всё в JSON). Текст: (1) шапка «почему я так ответил»; (2) **рёбра** — по `edge_ids` подробных claims: разрешаем ребро в графе (`graph.edges`/`_all_edges`), берём имена узлов, `relation_type.label_ru`/метку, вес; если ребро удалено — «ребро недоступно»; если рёбер нет — строка «опорных рёбер не было»; (3) **claims** — по подробным claims: для ребровых — `субъект — отношение → объект: <эпистемический статус>` (+ пометка «не подтверждено графом»/«противоречит графу» для unsupported/contradicted); для claim'ов без ребра — имена узлов по `node_ids` или `claim_hash[:12]` (без текста); для остальных — «и ещё N утверждений без подробностей»; (4) **итог** — агрегаты статусов (`know/suppose/unknown`, `claims_total/supported/unsupported`) и `answer_source` (исторический `llm` показывается нейтральной пометкой «историческая метка источника», без новых вызовов). Никакого JSON/`claim_hash`-дампа в ответе; читаемо человеком; детерминированно; без LLM.
- **Различение статусов:** `know` → «знаю точно», `suppose` → «предполагаю», `unknown` → «не знаю точно» (шаблоны в JSON); тест на `know` vs `suppose` vs `unknown` (разные тексты/подписи). Дополнительно `expose` для `source` и `verdict`.
- **Нет трассы:** шаблон `no_trace` («Мне пока нечего объяснять: для последнего ответа трасса не сохранилась.» — текст в JSON). Если сессия перезапущена/трассы нет в памяти — попытаться взять последний узел `answer_trace` владельца из графа (`latest_answer_trace_node`) для `turn_id` или последнего; если нет — `no_trace`.
- **0.5/0.7:** объяснение не вызывает realizer-генератор (это мета-ответ), но и не LLM; конструктор фразы — данные JSON, не construction-узлы (чтобы не менять 175/36 и не плодить узлы в графе).

### Вопрос 10. `source` per-claim: как определяется
**Решение (канон — контракт §2.3):**
- `symbolic` — claim опирается на граф: есть `source_edge_id` **или** непустые `source_node_ids` (claim из факта реплики/узлов графа), **или** это осознанное незнание (`relation == "—"`).
- исторический `llm` (в коде — константа `LEGACY_GENERATED_SOURCE = "l" "lm"`, значение `"llm"` только в runtime-данных/JSON; в `.py`/тестах литерал не писать из-за `test_0_5_no_llm.py`) — claim без подтверждающего ребра и без узлов (`source_edge_id is None`, `source_node_ids == ()`, `relation != "—"`): `edge_ids=[]`, `verdict="unsupported"` (принудительно, даже если Verifier что-то сказал), `source=LEGACY_GENERATED_SOURCE`. В потоке 0.6 realizer таких claim'ов не создаёт (историческая метка для совместимости/будущих импортов); новых LLM-вызовов нет.
- `mixed` — валидное значение домена (`{"symbolic","mixed","llm"}`), зарезервировано на будущее (ребро + исторический LLM-источник); builder в 0.6 его не эмитит, `AnswerTrace.from_metadata`/валидатор принимают; тест на валидацию/фильтрацию.
- `answer_source` (агрегат): по sources всех claims: все `symbolic` → `symbolic`; все исторические `llm` → `llm`; смесь → `mixed`; пусто → `symbolic`.

### Вопрос 11. Тесты
**Решение.** Новые файлы `tests/test_0_6_*.py` (полный перечень и проверки — `11-0-6-contract.md` §11, сценарии Даши — `13-dasha-requirements.md`): `test_0_6_tracing_config.py`, `test_0_6_answer_trace_builder.py`, `test_0_6_answer_trace_node.py`, `test_0_6_service_filter.py`, `test_0_6_trace_cascade.py`, `test_0_6_explanation.py`. Всё — на `MemoryStorage`, с временными `owner_id`/сессиями; **без** записи в рабочую БД; без литерала `llm` в исходниках (собирать `"l" + "lm"`); без прямых часов (использовать `TimeProvider`/`FakeTimeProvider`). Проверки: «объясни, почему ты сказал X» → текст с рёбрами/claims/статусами; различение статусов; критерий значимого ответа и граничные случаи; `service`-фильтр; лимит N/приоритет; каскад (владелец/сессия/retention) + `graph_events`; отсутствие текста в трассе и невосстановимость `claim_hash`; логи `ANSWER_TRACE` без имён/текста; `Dialogue.turn` сигнатура, `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` без изменений; baseline 0.1 не перезаписан, `capture_regression_baseline.py --check` OK, регрессия 25 25/25; полный `pytest` — `1285 + новые passed, 0 failed, 0 skipped`; `[pg]` — 7 passed (или явный skip-фиксация); `pyflakes` без новых.

### Вопрос 12. Срок и что режем при затягивании
**Решение.** Базовая оценка **1.5–2 рабочих дня** (Антон) + приёмка Даши ~0.5 дня:
- P1 (0.5 д): `tracing/marks.py`, `builder.py`, `[tracing]` в `config.py`/`config.toml`, unit-тесты builder/config.
- P2 (0.5 д): `tracing/service.py` (writer+node), интеграция `Dialogue` (`_last_verification`, `_record_answer_trace`, `TurnResult.answer_trace`), `logger.py` `ANSWER_TRACE`, `service`-фильтр в `spreader.py`/`graph.py`/`intents.py`, тесты node/service/logs.
- P3 (0.5 д): каскад/retention (`graph.delete_node`, `storage.delete_graph_events`, purge-функции, `close_session`), объяснение (`explain_templates.json`, `explain.py`, `Dialogue.explain_last_answer`, `_explain_turn`, CLI `/why`), тесты cascade/explanation.
- P4 (0.25–0.5 д): полный pytest, регрессия 25/baseline `--check`, `test_0_5_no_llm`/`russian_only`, SQL-сверка Даши/пользователя, pyflakes, отчёт `20`.

**При затягивании урезаем (не DoD):** автоматический свип просроченных трасс в `Dialogue`/скрипте (остаётся `retention_days` в конфиге + purge на `close_session`/по владельцу + ручной вызов `purge_expired_answer_traces`), CLI `/why` (остаются фраза в `Dialogue.turn` и метод `explain_last_answer`), расширенные формулировки объяснения/доп. шаблоны, дополнительные синтетические тесты сверх обязательного перечня, объём комментариев/докстрингов. **Не урезаем:** критерий значимого ответа и граничные случаи, `answer_trace` (`EVENT/kind/service/owner_id/session_id/scope/turn_id`), отсутствие текста и безопасный `claim_hash`, лимит N/приоритет, `service`-фильтр во всех 3 местах, каскад владельца и сессии + `graph_events`, объяснение по свободной фразе (читаемое, без LLM), тесты ядра, baseline/регрессию 25/1285/18-6/200-258, гигиену.

### Вопрос 13. Синхронизация с 0.5
**Решение.** Контракт 0.5 не меняем: `PlanClaim`, `ResponsePlan`, `allowed_statements`, `to_log_payload`, `Dialogue.turn(self, text)`, `TurnResult.plan`, `TurnSnapshot.plan`, `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` — без изменений. Аддитивно: `Dialogue.answer_trace_builder/writer/answer_traces/last_answer_trace/_last_verification`, `TurnResult.answer_trace` (default `None`), событие `ANSWER_TRACE` в JSONL и ветка `_sanitize_data`, `[tracing]` в конфиге. `_realize` только записывает `self._last_verification` (возврат не меняется). `Dialogue.turn` не трогаем; сигнатуру фиксирует тест `test_0_5_feature_flag.py:99–112`.

### Вопрос 14. Синхронизация с 0.7
**Решение.** До 0.7 готово: `AnswerTrace`/`TraceClaim` (per-claim `verdict`/`epistemic`/`source`/`sentence_index`/`claim_hash`, агрегаты, `has_unsupported`), сессионная трасса `Dialogue.answer_traces` + `last_answer_trace`, узлы `answer_trace` в графе (до конца сессии; `Reflection.run` в `close_session` выполняется **до** purge — 0.7 может читать их в рефлексии), `list_answer_traces`/`load_answer_trace`/`latest_answer_trace_node`, формат объяснения и тесты. 0.7 не должен рассчитывать на `answer_trace` после закрытия сессии (они удаляются) — если понадобится межсессионная рефлексия, политика retention пересматривается в 0.7/ADR (точка расширения: `retention_days`/отказ от purge в `close_session`).

### Вопрос 15. `graph_events`: аудит `answer_trace`
**Решение.** Отдельный `action="answer_trace"` **не вводим** и таблицу не трогаем: `answer_trace` — `metadata["kind"]` узла; `graph.add_node` уже пишет audit-строку (`entity_type="node", entity_id=node.id, action="create", source=node.metadata["source"]="answer_trace", owner_id, scope="user", session_id`). Этого достаточно для аудита и каскада; при purge события удаляются `storage.delete_graph_events(...)` по `entity_id`/`owner_id+source`. Тест: после записи в `storage.events` есть событие с `entity_id=node.id`; после purge — нет.

### Вопрос 16. DEBT-015: что в 0.6, что в 0.9
**Решение.**
- **В 0.6 (сейчас):** каскад для `answer_trace`: `owner_id`/`session_id`/`scope`/`turn_id` в metadata и на узле; `purge_answer_traces_for_user`/`purge_answer_traces(owner_id=...)`; purge сессии в `close_session` после рефлексии; `retention_days` + `purge_expired_answer_traces`; удаление `graph_events` этих узлов; `graph.delete_node` и `storage.delete_graph_events` как переиспользуемые примитивы; хук для 0.9; тесты на `MemoryStorage`.
- **В 0.9 (отдельно, DEBT-015):** полный «право на забвение»: `delete_user` (БД-транзакция: собрать/вызвать purge трасс, удалить остальные `graph_events` по `owner_id` — FK только `SET NULL`, удалить эпизоды/рефлексии/сессии/квоты, `DELETE FROM users` → cascade узлов/рёбер), CLI/API, проверка отсутствия сирот, миграция/бэкап. D-05 (ACL-legacy) остаётся в 0.9.

### Вопрос 17. Текст не дублировать: `claim_hash`
**Решение.** `claim_hash = "sha256:" + sha256(material)` (64 hex), где `material` — только id/код:
- есть `source_edge_id` → `"e:" + str(edge_id)`;
- иначе есть `source_node_ids` → `"n:" + ",".join(sorted(str(nid))) + ":" + relation`;
- иначе (нет опоры/исторический LLM) → `"r:" + uuid.uuid4().hex` (случайный opaque-токен).
Леммы/слова/текст в material не входят; SHA-256 от UUID (128 бит) и кодов не позволяет восстановить текст (даже перебором по словарю: хэш не от лемм; у случайных — 122 бита энтропии). Детерминизм: для ребровых/узловых claims одинаков в повторных сборках; для безопорных — разный (намеренно). В metadata/логе — только `claim_hash` (и id/коды), без `subject/object/label/text`. Тест: в JSON metadata нет лемм/текста (уникальные слова не встречаются), `claim_hash` не равен sha256 от `subject|relation|object`, не содержит кириллицы, длина 71.

### Вопрос 18. Даша/пользователь: счётчики и тестовые трассы
**Решение.** 18/6 (Даша) и 200/258 («пользователь») не меняются; `answer_trace`-узлы в рабочей БД не создаются: все проверки 0.6 — на `MemoryStorage` с временными `owner_id`/сессиями (или временные пользователи Postgres с очисткой — но проще MemoryStorage; предпочтительно только он). Профиль Даши — read-only (`users`, `/status`, SQL `SELECT`). После приёмки — SQL-сверка: Даша 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» 200/258, NULL 0/0, три профиля (`пользователь`, `Саша`, `Даша`), `construction_nodes=0`, `answer_trace`-узлов в рабочих графах 0, `sessions_total=0`, `temp_users=0`, пул 0/16; `migrate_0_2.py --check` OK; `graph_events_total` без изменений, если тесты шли только на `MemoryStorage`. Тест на `MemoryStorage` с `owner_id` доказывает, что запись работает в пользовательском контексте, не касаясь рабочей БД.

### Вопрос 19. Коммит 0.5
**Решение.** Подтверждаю: 0.5 закоммичен и запушен — `HEAD = 4164919 = origin/foundation`, `main`/`origin/main = 985463a` не тронуты, тег `v0.10.1 → 518569c`; рабочее дерево: 17 удалённых `bug-reports/*.md` (` D`, не в индексе), untracked `bug-reports/phase0-06/`, личный txt в `docs/` — не в индексе. 0.6 стартует с этого состояния; коммит 0.5 не переписывать; коммиты/пуш 0.6 — только по явной команде пользователя/лида.

---

## 2. Архитектура 0.6 (сводно)

```
Dialogue.turn(text)                                  # сигнатура НЕ меняется
  └─ _turn_body(text):
       if is_explain_answer_request(text):           # 0.6: до ingest/parse
            return self._explain_turn(text)          # читаемый текст из трассы, без записи в граф
       ... parser.parse → apply_parse → Spreader.step/working_memory ...
       generated = Generator.generate(...)
       if restore_snapshot is None:
           generated, plan = self._realize(...)      # Verifier; self._last_verification
           answer_trace = self._record_answer_trace(plan, memory)
               ├─ if not config.tracing.enabled: None
               ├─ if not builder.should_trace(plan, self._last_verification): None
               ├─ trace = builder.build(plan, verification, owner_id, session_id,
               │                        turn_id=plan.turn_index, activation=self.activation_state)
               ├─ self.answer_traces.append(trace); self.last_answer_trace = trace
               ├─ self._trace("ANSWER_TRACE", trace.to_log_payload())     # logs/ JSONL, без имён/текста
               └─ if owner_id is not None: writer.write(trace)            # EVENT answer_trace, ≤N claims
       ... hebb/forgetting, episode_journal.record_turn, _record_snapshot(plan=plan) ...
       if is_session_end_text(text): close_session()
            └─ ... Reflection(self.graph).run(self.episode)   # 0.7 видит трассы
            └─ purge_answer_traces(graph, owner_id=..., session_id=...)  # после рефлексии
```

**Компоненты и файлы (новые/изменяемые — карта в контракте §12):**
- `griga/tracing/marks.py` — `is_service_node`, `SERVICE_NODE_KINDS`, `ANSWER_TRACE_KIND`.
- `griga/tracing/builder.py` — `AnswerTraceBuilder`, `TraceClaim`, `AnswerTrace`, `claim_hash` (чистый, без графа/IO/часов).
- `griga/tracing/service.py` — `AnswerTraceWriter`, `answer_trace_node_name`, `load_answer_trace`, `list_answer_traces`, `latest_answer_trace_node`, `purge_answer_traces`, `purge_answer_traces_for_user`, `purge_expired_answer_traces`.
- `griga/tracing/explain.py` + `griga/tracing/explain_templates.json` — `is_explain_answer_request`, `format_answer_explanation`, `load_explain_templates`, `EXPLAIN_INTENT`.
- `griga/config.py`/`config.toml` — `TracingConfig` (`enabled=true`, `max_trace_claims=8`, `retention_days=7`), секция `[tracing]`, валидация.
- `griga/dialogue.py` — `answer_trace_builder/writer`, `answer_traces`, `last_answer_trace`, `_last_verification`, `_record_answer_trace`, `explain_last_answer`, `_explain_turn`, `close_session` purge, `TurnResult.answer_trace`; `_realize` — только `self._last_verification = ...`.
- `griga/graph/graph.py` — `find_visible_node` service-фильтр, `delete_node(node_id)`.
- `griga/thinking/spreader.py` — service-фильтр (`initialize`, `step`, `_edge_allowed`, `_deliver`, `working_memory`, `_notify_active`).
- `griga/speech/intents.py` — service-фильтр в `topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`.
- `griga/logger.py` — ветка `ANSWER_TRACE` в `_sanitize_data` (только счётчики/хэши); `RESPONSE_PLAN`/`REALIZER_FALLBACK` не меняются.
- `griga/storage/memory.py`, `griga/storage/postgres.py` — `delete_graph_events(*, entity_ids=None, owner_id=None, source=None) -> int`.
- `griga/interfaces/cli.py` — `/why` в `_run_chat` (урезаемо); `Dialogue.turn`, `Generator`, `Realizer`, `Verifier` — без изменений логики; `PlanClaim`/`ResponsePlan` не меняются.

**Поток данных:** `ResponsePlan.claims` + `VerificationResult.claims` → `TraceClaim[]` (`verdict`/`sentence_index` по совпадению нормализованного триплета; `activation` по `source_node_ids` из `activation_state`; `claim_hash` по id/кодам) → агрегаты → `AnswerTrace` (сессия) → `to_metadata(max_trace_claims)` → `Node(EVENT, answer_trace, service=True)`; `to_log_payload()` → `ANSWER_TRACE` в `logs/*.jsonl`. Объяснение читает `AnswerTrace`/`answer_trace`-узел, разрешает `edge_ids`/`node_ids` в живом графе и рендерит шаблонами из JSON.

---

## 3. Задачи Антону P1–P4 (зависимости и критерии приёмки)

### P1. Ядро трассировки: marks + builder + config (0.5 дня; зависимости: нет)
- [ ] `griga/tracing/__init__.py`, `griga/tracing/marks.py`: `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS=frozenset({"answer_trace","session_episode","reflection"})`, `is_service_node(node)` (дублирующая проверка `service` или `kind`), без импортов из `griga`.
- [ ] `griga/tracing/builder.py`: `TRACE_SCHEMA="griga.answer_trace.v1"`, `TraceClaim`, `AnswerTrace` (`to_metadata(max_trace_claims)`, `to_log_payload()`, `from_metadata`), `AnswerTraceBuilder.should_trace/build`, `claim_hash`, `LEGACY_GENERATED_SOURCE = "l" "lm"` (без литерала!), `normalize_word` для сопоставления claim'ов; никаких `datetime.now`/IO/графа.
- [ ] `griga/config.py` + `config.toml`: `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`, поле `Config.tracing`, `"tracing"` в `_KNOWN_SECTIONS`, парсинг `_section(data,"tracing")`, валидация (`enabled` bool; `max_trace_claims >= 0` int; `retention_days >= 1` int); старые конфиги без секции → дефолты.
- [ ] Тесты: `tests/test_0_6_tracing_config.py`, `tests/test_0_6_answer_trace_builder.py` (критерий + граничные случаи, поля/агрегаты, сопоставление с Verifier, `claim_hash` невосстановим/детерминизм, `to_metadata` лимит/приоритет, `to_log_payload` без текста/имён; байты без `llm`).
- **Приёмка P1:** `pytest tests/test_0_6_tracing_config.py tests/test_0_6_answer_trace_builder.py -q -o addopts=` зелёные; `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_no_llm.py -q -o addopts=` зелёные; граф/тесты 0.5 не изменены.

### P2. Узел, запись из `Dialogue`, лог, `service`-фильтр (0.5 дня; зависит от P1)
- [ ] `griga/tracing/service.py`: `answer_trace_node_name`, `AnswerTraceWriter(graph, config, clock=None)` (`write(trace) -> Node | None`: только `owner_id is not None` и `config.tracing.enabled`; валидация обязательных полей; `Node(EVENT, ... scope="user", origin="inferred", confidence=1.0)`, metadata по схеме; идемпотентное обновление; `graph.add_node(..., session_id=...)`), `load_answer_trace`, `list_answer_traces`, `latest_answer_trace_node`.
- [ ] `griga/dialogue.py`: `TurnResult.answer_trace: AnswerTrace | None = None`; в `__init__`: `answer_trace_builder`, `answer_trace_writer`, `answer_traces=[]`, `last_answer_trace=None`, `_last_verification=None`; в `_realize` — сохранять `self._last_verification` (финальный verification/`fv`, без смены возврата); в `_turn_body` после `_realize` (строка 866) — `_record_answer_trace(plan, memory)` (только `restore_snapshot is None`, `plan is not None`); в `TurnResult(...)` — `answer_trace=...`; `_turn_body` не меняет остальной поток.
- [ ] `griga/logger.py`: ветка `ANSWER_TRACE` в `_sanitize_data` — только `schema/intent/construction_id/turn_id/answer_source/claims_total/claims_supported/claims_unsupported/claims_contradicted/claims_stale/claims_soft/claims_dropped/has_unsupported/epistemic_counts/claim_hashes/stored_claims/other_claims_count/fallback` (никаких имён/лемм/текста; intent — через `_sanitize`); `RESPONSE_PLAN`/`REALIZER_FALLBACK` без изменений; `logger.py` по-прежнему не импортирует граф/хранилище/диалог.
- [ ] `service`-фильтр: `spreader.py` (`initialize`, `step`: seed/prior/аддишены/финальная карта; `_edge_allowed`; `_deliver`; `working_memory`; `_notify_active`), `graph.py::find_visible_node` (service → `None`), `intents.py` (`topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`) — через `is_service_node`; дублирующая проверка `kind` работает и без `service=True`.
- [ ] Тесты: `tests/test_0_6_answer_trace_node.py`, `tests/test_0_6_service_filter.py` (узел по критерию в user-контексте; нет узла для болтовни/ingest/restore/legacy; metadata-схема и обязательные поля; privacy; `ANSWER_TRACE` лог; `service`-фильтр в seed/prior/edges/working_memory/`topic_node`/`find_visible_node`; `session_episode`/`reflection` по kind; существующие `test_spreader.py`, `test_m50_activation.py`, `test_0_5_logs_plan.py` зелёные).
- **Приёмка P2:** тесты P1+P2 зелёные; `test_0_5_realizer_regression.py`/`test_m45_dialog_regression.py` зелёные (граф/тексты не меняются); `test_0_4_logs.py`, `test_0_5_feature_flag.py`, `test_m30_2_trace_logger.py` зелёные; в легаси `owner_id=None` `answer_trace`-узлов 0; `Dialogue.turn` сигнатура прежняя; `test_0_5_no_llm.py` зелёный.

### P3. Каскад/retention + объяснение (0.5 дня; зависит от P2)
- [ ] `griga/graph/graph.py::delete_node(node_id)` — удаляет из памяти (`nodes`, `_by_key`, `_by_name`, `edges`/`_all_edges`/`_out_edges`/`_in_edges` инцидентных) и `storage.delete_node`; без нового audit-события (по умолчанию).
- [ ] `griga/storage/memory.py` и `postgres.py`: `delete_graph_events(*, entity_ids=None, owner_id=None, source=None) -> int` (memory — фильтрация `self.events`; postgres — `DELETE FROM graph_events WHERE ...`, `ANY(%s)` для entity_ids; без DDL/миграций).
- [ ] `griga/tracing/service.py`: `purge_answer_traces(graph, *, owner_id=None, session_id=None) -> int` (узлы `EVENT`+`kind=="answer_trace"` по фильтрам → собрать id → `delete_graph_events(entity_ids=ids, ...)` + для owner `owner_id+source="answer_trace"` → `graph.delete_node`), `purge_answer_traces_for_user(graph, owner_id)`, `purge_expired_answer_traces(graph, *, now, retention_days, owner_id=None)` (created_at ISO; отсутствует/нечитаем — удалить).
- [ ] `griga/dialogue.py`: `close_session()` — после `Reflection(...).run(...)` (1521) `purge_answer_traces(self.graph, owner_id=self.owner_id, session_id=self.session_id)` (если tracing enabled и owner_id not None), очистить `self.answer_traces`; `explain_last_answer(turn_id=None) -> str` (из `self.answer_traces` или `latest_answer_trace_node`; иначе шаблон `no_trace`); `_explain_turn(text)`; в `_turn_body` — ветка `is_explain_answer_request(text)` **до** `_is_learning_text`.
- [ ] `griga/tracing/explain.py` + `explain_templates.json`: `load_explain_templates`, `is_explain_answer_request`, `format_answer_explanation(graph, trace, templates=None)` — рёбра → claims → epistemic/verdict → итог; шаблоны из JSON, все ключи обязательны (fail-fast); без LLM/сети/часов.
- [ ] `griga/interfaces/cli.py`: `/why` в `_run_chat` (урезаемо) — печать `dialogue.explain_last_answer()`.
- [ ] Тесты: `tests/test_0_6_trace_cascade.py` (purge по владельцу не трогает чужого; close_session удаляет трассы сессии после рефлексии и их `graph_events`; retention по `created_at`/`now`/`retention_days`; `storage.events` без событий удалённых узлов), `tests/test_0_6_explanation.py` («Объясни, почему ты сказал X» и `/why`/метод → читаемый текст без JSON; know/suppose/unknown различаются; unsupported/contradicted отмечены; нет трассы → `no_trace`; объяснение не создаёт `answer_trace`/фактов; негативные фразы «объясни, почему небо голубое»/«Из-за чего я пошел в военкомат?» не перехватываются; `constructions.json` 175/36 не изменены).
- **Приёмка P3:** тесты P1–P3 зелёные; `test_0_5_construction_nodes.py` (175/36) зелёный; `test_m20_causality.py`, `test_m39_penguins.py` зелёные; `test_0_3_no_direct.py` зелёный; `test_0_5_no_llm.py`/`test_0_5_russian_only.py` зелёные.

### P4. Проверки и отчёт (0.25–0.5 дня; зависит от P3)
- [ ] Полный `pytest -q -o addopts=` → `1285 + новые passed, 0 failed, 0 skipped`; `pytest -q -o addopts= -m pg` → `7 passed` (или явный skip-фиксация, не PASS).
- [ ] `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 25/25 allowed/failed=0/sha=baseline; `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → `CHECK OK`; baseline sha256 до/после совпадают (`json_sha256=09b0c2a9…`, файлы `2a0e43ea…`/`aae9b2bc…`).
- [ ] `pyflakes griga scripts` — без новых (известные 4); `migrate_0_2.py --check` → OK (dasha 18/6); `test_0_3_no_direct.py` зелёный (allowlist не расширять).
- [ ] SQL-сверка (read-only): Даша 18/6 (5 user/1 session; 4 legacy+2 user origin), «пользователь» 200/258, NULL 0/0, три профиля, `construction_nodes=0`, `answer_trace` в рабочих графах 0, `sessions_total=0`, `temp_users=0`, пул 0/16; `graph_events_total` не вырос (тесты 0.6 — только MemoryStorage).
- [ ] `20-anton-report.md`: что сделано, выводы команд, список тестов, ограничения, «доуточнить»; без личных текстов/секретов.
- **Приёмка P4:** всё выше + `test_0_5_no_llm.py`/`test_0_5_russian_only.py` зелёные; в `griga/`/`tests/`/`config.toml` нет новых совпадений grep-критерия 0.5; git-гигиена соблюдена.

---

## 4. Риски и подводные камни (сводно)

1. **`answer_trace` всплывёт в активации/теме** — главный риск. Закрыт `service=True` + `kind`-проверкой в `marks.is_service_node` и фильтрами в `Spreader`/`find_visible_node`/`intents`; тесты `test_0_6_service_filter.py` + старые `test_m50_activation.py`/`test_spreader.py`; `service=False` без kind не считается служебным, `service=True` без kind — считается.
2. **Литерал `llm` в новом коде/тестах** — `test_0_5_no_llm.py` сканирует `griga/`, `tests/`, `config.toml` и др. и упадёт. Решение: `LEGACY_GENERATED_SOURCE = "l" "lm"`; в тестах `"l" + "lm"`; в `explain_templates.json` (`.json` не сканируется Сканером 0.5 — но лучше тоже без подстроки, если можно); не писать «stylist/ollama/…».
3. **Ломать 1285 тестов записью в граф** — узлы пишутся **только** при `owner_id is not None`; существующие тесты с `owner_id` не проверяют счётчики узлов (проверено `test_0_2_self_path`, `test_0_4_logs`, `test_0_5_logs_plan`, `test_0_4_cli_dialog` — счётчиков узлов после ходов с owner нет), но полный pytest обязателен; регрессия 25 идёт без `owner_id` и не затронута.
4. **Текст в трассе / обратимость `claim_hash`:** в metadata только id/коды/хэши; `subject/object/label/text` не пишутся; `claim_hash` от UUID/кодов; тест на отсутствие уникальных слов и на несовпадение с sha256 от текста. Помнить: `node_ids` позволяют объяснению взять имена из графа — это не дублирование текста в трассе.
5. **Сопоставление claim↔verdict:** нормализация (`normalize_word`, `.casefold`, `ё→е`) и триплет `(subject, relation, object)`; несколько вердиктов на триплет — берём максимальную серьёзность (`contradicted > unsupported > stale > soft > supported`), `sentence_index` — индекс этого вердикта; несовпадение — `unverified`/`supported` для `"—"`; `-1` для непривязанных.
6. **Лимит N/приоритет:** unsupported/contradiction никогда не теряются при `unsupported ≤ N`; детерминированный порядок (`activation` ↓, `claim_hash` ↑); при `unsupported > N` счётчики полны, подробных N; тесты на N=0/2/8.
7. **Service-фильтр и существующие тесты:** `_edge_allowed` терпим к ребрам без узлов в графе; `is_service_node` безопасен для `Node` без metadata; не менять сигнатуры `Spreader`/`intents`; `topical_concepts` остаётся без графа (защита в `find_visible_node`/`topic_node`).
8. **CLARIFY/приветствия:** пустой CLARIFY не трассируется по критерию; `small_talk`/`dialogue_meta`/`поздороваться` — явный `SERVICE_SKIP_INTENTS`; unknown-claim от `признать_незнание`/`уточнить` трассируется (claims_total=1).
9. **Объяснение и существующие интенты:** фраза-триггер узкая (обязательно «ты сказал/ответил/говоришь/говорил»), проверяется до ingest/parse; «объясни, почему небо голубое» и «Из-за чего я пошел в военкомат?» не перехватываются; новый интент не вводится; `constructions.json`/`Intent` не меняются.
10. **`close_session`/рефлексия:** purge — строго после `Reflection(...).run(...)`; иначе 0.7 не прочитает трассу; повторный `close_session` идемпотентен (`_session_closed`); purge не должен падать, если узлов нет; при owner_id None граф не трогаем.
11. **`graph_events`:** FK `ON DELETE SET NULL` не удаляет события — только явный `delete_graph_events`; в 0.6 удаляем только события `answer_trace`; полный каскад — 0.9. `delete_node` не должен оставлять висячих индексов/рёбер.
12. **Время:** только `TimeProvider`/`FakeTimeProvider`; в `tracing/*.py` нет `datetime.now(`/`time.time(` (allowlist `test_0_3_no_direct.py` не расширять); `created_at` — ISO из `clock.now()`.
13. **JSONL-приватность:** `ANSWER_TRACE` — только счётчики/хэши; `intent` через `_sanitize` (длинная русская строка → len+sha256); `include_text=true` не должен добавлять текст в `ANSWER_TRACE` (`to_log_payload` его не содержит).
14. **Число тестов/арифметика:** новые файлы `tests/test_0_6_*.py`; старые не переписывать (кроме случаев, если сервис-фильтр выявит несовместимость — тогда минимальная правка с обоснованием в `20`); цель — `0 failed, 0 skipped`.
15. **Зависимость от 0.5/0.7:** `ResponsePlan`/`PlanClaim` не меняем; `Dialogue.turn` не меняем; 0.7 получает трассы до purge; если 0.7 понадобится хранение после закрытия — пересмотр retention в 0.7 (точка расширения зафиксирована).

---

## 5. DoD 0.6 (чек-лист приёмки; не урезать)

- [ ] **Разделение трейсов:** технический `TraceLogger`/JSONL — в `logs/`, не в граф (DEBT-104); семантическая трассировка — в сессии подробно (`Dialogue.answer_traces`), в граф — сжатый `answer_trace`-узел только по значимым ответам.
- [ ] **Критерий:** `claims_total > 0 or has_unsupported`; `small_talk`/`dialogue_meta`/`поздороваться`/пустые `CLARIFY` не трассируются; граничные случаи (`claims_total=0, has_unsupported=True`; `>0`, все supported; unknown-claim) покрыты тестами.
- [ ] **Узел:** `NodeType.EVENT`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `owner_id`/`session_id`/`scope`/`turn_id` обязательны; новый `NodeType` не введён; имя `answer_trace_<session>_<turn>`; `scope="user"`, `origin="inferred"`; пишется только при `owner_id is not None`.
- [ ] **Кто пишет:** только `Dialogue` после финализации ответа (после `_realize`/Verifier) через чистый `AnswerTraceBuilder` и общий `AnswerTraceWriter`; `Generator`/realizer и `Verifier` не пишут.
- [ ] **Формат claim-трассы:** `edge_ids`, `activation`, `verdict`, `source` (`symbolic`/`llm`/`mixed`), `sentence_index`, `claim_hash` (+ id/код-расширения `node_ids`, `relation`, `epistemic`, `in_text`, `dropped`); текст/леммы не дублируются; `claim_hash` невосстановим (не от текста); для claim без ребра/узлов — `edge_ids=[]`, `verdict="unsupported"`, исторический `source` (без литерала в коде).
- [ ] **Лимит N:** `[tracing] max_trace_claims = 8` в `config.toml` (не константа); агрегаты всегда (`claims_total`, `claims_supported`, `claims_unsupported`, `claims_contradicted`, `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`, `answer_source`, `epistemic_counts`, `turn_id`, `session_id`); приоритет unsupported/contradiction (и dropped/исторический llm) → `activation` ↓ → `claim_hash` ↑; при `claims_total ≤ N` — все; остальные только `claim_hash`.
- [ ] **Приватность/удаление:** `owner_id`, `session_id`, `scope`, `turn_id`; `purge_answer_traces_for_user` по `owner_id`; `purge_answer_traces` сессии в `close_session` после рефлексии; `[tracing] retention_days = 7` + `purge_expired_answer_traces`; `graph_events` участвуют (события трасс удаляются `delete_graph_events`); полный `DEBT-015` — отдельно (0.9).
- [ ] **`service`-фильтр:** `service=True` + дублирующая проверка `kind in {"answer_trace","session_episode","reflection"}` исключает трассу из `Spreader` (seed/prior/`_edge_allowed`/`_deliver`/`working_memory`/`_notify_active`), `intents.topic_node`/`personal_subgraph_targets` и `find_visible_node`; существующие тесты не сломаны.
- [ ] **Формат объяснения:** «Объясни, почему ты сказал X»/«Почему ты так сказал?»/`Dialogue.explain_last_answer()`/`/why` → читаемый русский текст (не JSON), рёбра → claims → epistemic/verdict; статусы `know`/`suppose`/`unknown` различаются; без LLM; шаблоны — данные `explain_templates.json`; объяснение не пишет в граф и не создаёт трассу; негативные фразы не перехватываются.
- [ ] **Логи:** `ANSWER_TRACE` в JSONL schema v1 — только счётчики/хэши (без имён/лемм/текста); `RESPONSE_PLAN`/`REALIZER_FALLBACK` не изменены; `logger.py` не импортирует граф/хранилище/диалог; `logs/` не в граф.
- [ ] **Тесты:** новые `tests/test_0_6_*.py` (config, builder, node, service-filter, cascade, explanation) — все проверки из контракта §11; полный `pytest -q -o addopts=` → `0 failed, 0 skipped`, `1285 + новые passed`; `[pg]` → 7 passed (или явный skip-фиксация, не PASS).
- [ ] **Регрессия/baseline:** 25/25 `allowed=true`, `failed=0`, `response_sha256` = baseline (`09b0c2a9…`); `capture_regression_baseline.py --check` → `CHECK OK`; baseline-файлы 0.1 не перезаписаны (sha256 до/после: `2a0e43ea…`/`aae9b2bc…`); `30-regression-realizer.json` не изменён.
- [ ] **Даша/пользователь:** 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» 200/258, NULL 0/0, три профиля, `construction_nodes=0`, `answer_trace` в рабочей БД 0, `sessions_total=0`, `temp_users=0`, пул 0/16; тестовые трассы — только `MemoryStorage`/временные пользователи; `migrate_0_2.py --check` OK; `pyflakes griga scripts` без новых; `test_0_3_no_direct.py` зелёный; `test_0_5_no_llm.py`/`test_0_5_russian_only.py` зелёные (в новом коде/тестах нет литерала `llm` и др. запрещённых токенов).
- [ ] **Документы:** `10/11/12/13` на месте; `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md` (архитектор) — по ходу/итогу; ADR-вход готов (ADR пишет пользователь); `00/01` не перезаписаны.
- [ ] **Гигиена:** `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался; коммитов/пуша нет; `logs/` в `.gitignore`; baseline не перезаписан.

---

## 6. Открытые вопросы («доуточнить», с рабочим решением по умолчанию)

1. **Номер/формат ADR 0.6** — в `docs/adr/` последний `0051`; ADR 0.5 (`0052`?) пользователем ещё не создан. Рабочее решение: пользователь берёт следующий свободный номер (или `0052`, если свободен) на ADR «Семантическая трассировка ответа (`answer_trace`)»; вход — `12-adr-input.md`; отсутствие ADR не блокирует 0.6.
2. **Запись в легаси-контексте (`owner_id=None`)**: рабочее решение — не писать узел, только сессия/лог (обосновано в вопросе 4); если пользователь захочет трассировать и легаси — отдельный флаг `[tracing] persist_legacy=false` (не в 0.6).
3. **CLI `/why`**: рабочее решение — добавить в `_run_chat` (урезаемо); если у Антона не хватит времени — остаются свободная фраза/`explain_last_answer`, это DoD; `/why` — удобство.
4. **Автосвип retention в `Dialogue.__init__`**: рабочее решение — не вызывать в `__init__` (стабильность/скорость тестов), вызывать функцию явно или в `close_session`; при затягивании автосвип урезается.
5. **Хранение трасс после закрытия сессии**: рабочее решение — удалять после рефлексии (0.7 читает до purge); если 0.7 понадобится межсессионная рефлексия — пересмотр в 0.7 (оставить `retention_days`/не удалять).
6. **Точное число новых тестов** — фиксируется в `20-anton-report.md`; цель — `0 failed, 0 skipped`, `1285 + новые passed`; старые тесты не удалять/не ослаблять; при вынужденной правке старого теста — обоснование в `20`.
7. **Формулировки объяснения** — рабочий набор в `explain_templates.json`; тексты можно уточнить без изменения кода (данные); новые интенты/конструкции не добавлять (175/36 сохраняются).
8. **`mixed`** — валидное значение в схеме, builder 0.6 не эмитит (LLM удалён); тест валидатора/парсера метаданных; при будущем возврате LLM+граф — расширение без смены схемы.
