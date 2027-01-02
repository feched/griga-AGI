# ADR-056: Семантическая трассировка ответа answer_trace (блок 0.6)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-045, ADR-046, ADR-051, ADR-054, ADR-055, ADR-057, ADR-059; блок 0.6 — `bug-reports/phase0-06/12-adr-input.md`, `11-0-6-contract.md`, `99-final-report.md`; код — `griga/tracing/{marks,builder,service,explain}.py`, `griga/tracing/explain_templates.json`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/thinking/spreader.py`, `griga/speech/intents.py`, `griga/storage/{memory,postgres}.py`, `griga/config.py`; тесты — `tests/test_0_6_{tracing_config,answer_trace_builder,answer_trace_node,service_filter,trace_cascade,explanation}.py`

## Контекст

После блока 0.5 ответ строит символический realizer: `ResponsePlan` с `claims[]` (субъект, отношение, объект, метка, `epistemic`, `status/origin/scope/confidence`, `source_edge_id`, `source_node_ids`, `in_text`, `dropped_by_verifier`), `EpistemicStatus = know/suppose/unknown`, Verifier проверяет текст строго (`mode=None`), `partial_drop` сохранён. План ответа жил в `TurnResult.plan`/`TurnSnapshot.plan`, то есть только в памяти сессии и не сохранялся как трасса.

Этого не хватало для «понимания (а)»: Гриша не мог объяснить, почему сказал именно это (какие рёбра активировались → какие claims → какой статус), а вопрос «объясни, почему сказал X» не имел опоры. Одновременно:

- технический трейс (`TraceLogger`/JSONL в `logs/`, schema `griga.trace.v1`) — это шаги и тайминги, а не семантическая трасса ответа; смешивать их нельзя (DEBT-104: логи не в граф);
- не было механизма «служебный узел»: `Spreader`/`intents`/`working_memory` не исключали узлы по явному признаку, и узел трассы мог бы всплыть в активации, стать темой вопроса или источником Верификатора;
- новым сущностям нужен каскад удаления сразу (DEBT-015 отдельным объёмом — в 0.9);
- объяснение должно быть читаемым текстом без LLM и без дампа JSON.

## Решение

### 1. Разделение технического трейса и семантической трассировки

- Технический `TraceLogger`/JSONL остаётся в `logs/`, **не в графе** (DEBT-104). Новое событие `ANSWER_TRACE` — только счётчики, коды и `claim_hash` (без имён, лемм и текста); `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` не меняются; `logger.py` не импортирует граф/хранилище/диалог.
- Семантическая трассировка — `AnswerTrace` в сессии подробно (`Dialogue.answer_traces`, `Dialogue.last_answer_trace`, аддитивное `TurnResult.answer_trace`) и сжатый узел `answer_trace` в графе (≤ `max_trace_claims` подробных claims + хэши остальных) **только по значимым ответам** и **только в пользовательском контексте** (`owner_id is not None`).

### 2. Критерий значимого ответа

Единый чистый предикат `AnswerTraceBuilder.should_trace(plan, verification)`:

- трассируются ответы, где `claims_total > 0 or has_unsupported` (учитываются и вердикты Verifier вне `plan.claims` — граничный случай `claims_total=0, has_unsupported=True`);
- служебная болтовня `small_talk`/`dialogue_meta`/`поздороваться` и пустые `CLARIFY` не трассируются;
- `plan is None` (ingest/restore/legacy) и `config.tracing.enabled=false` не трассируются.

### 3. Узел `answer_trace`

`answer_trace` — `NodeType.EVENT`, а не новый тип: `name="answer_trace_<session_id>_<turn_id>"`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `metadata["source"]="answer_trace"`, обязательные `owner_id`, `session_id`, `scope="user"`, `turn_id`, `origin="inferred"`, `confidence=1.0`. Новый `NodeType`, таблицы и DDL не вводятся.

Пишется через `AnswerTraceWriter` → `graph.add_node` (audit `graph_events`: `entity_type="node"`, `action="create"`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id`); идемпотентно обновляет существующий узел с тем же именем у владельца.

В легаси-контексте `owner_id=None` (регрессия 25, старые тесты/eval) узел **не пишется**: трасса остаётся в сессии и логе `ANSWER_TRACE`. Причина: у узлов нет слоя `session` (CHECK допускает только `global/user/self/quarantine`), а запись в `global` из легаси изменила бы общий мир, счётчики легаси-тестов и хеши регрессии.

### 4. Кто пишет

Пишет только `Dialogue` после финализации ответа: в `_turn_body` после `_realize` (там уже прошёл Verifier и выбран финальный план) вызывается `_record_answer_trace(plan, memory)`. `AnswerTraceBuilder` — чистый (без графа, IO, побочных эффектов и часов). `Generator`/`Realizer`/`Verifier` ничего не пишут; `_realize` лишь сохраняет `self._last_verification`; контракт возврата и `Dialogue.turn` не меняется.

### 5. Формат claim-трассы и `claim_hash`

На каждый claim хранятся: `claim_hash`, `edge_ids`, `node_ids`, `relation`, `activation`, `verdict`, `source`, `sentence_index`, `epistemic`, `in_text`, `dropped`. Никаких лемм, имён и текста.

- `verdict` — из `VerificationResult.claims` (`supported/soft/stale/unsupported/contradicted`, плюс `dropped`/`unverified` при отсутствии вердикта); сопоставление по нормализованному триплету `(subject, relation, object)`, при дублях — худший вердикт (`contradicted > unsupported > stale > soft > supported`), `sentence_index=-1` для непривязанных. `activation = max(activation_map[node_ids])` (округление 4) или `0.0` без узлов.
- `source` на claim: `symbolic` — есть ребро/узлы графа или claim-незнание `relation="—"`; исторический `"llm"` — claim без ребра и узлов (`edge_ids=[]`, принудительно `verdict="unsupported"`, новых LLM-вызовов нет; в коде собирается `"l" "lm"` из-за grep-критерия 0.5); `mixed` — валидное зарезервированное значение, 0.6 его не эмитит.
- `claim_hash = "sha256:" + sha256(material)`, где `material` — только идентификаторы/коды: `"e:<edge_id>"` или `"n:<sorted node_ids>:<relation>"`; для безопорных — случайный `uuid4().hex` (opaque). Текст и леммы в хэш не входят, восстановить текст нельзя; для ребровых/узловых claims хэш детерминирован, для безопорных — намеренно разный. Это не `sha256(subject|relation|object)`.
- Агрегаты (хранятся всегда): `claims_total`, `claims_supported`, `claims_unsupported`, `claims_contradicted`, `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`, `answer_source`, `epistemic_counts` (`know/suppose/unknown`), `turn_id`, `session_id`; инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`.

### 6. Лимит N и приоритет

`[tracing] max_trace_claims = 8` в `config.toml` (`TracingConfig`, валидация `>= 0`), не константа кода.

- Если `claims_total <= N` — все claims подробно; иначе приоритет: `unsupported`/`contradicted`/`dropped` (и исторический источник) → ключевые по `activation` ↓ → `claim_hash` ↑; остальные — только `other_claim_hashes` и `other_claims_count`.
- В сессии (`AnswerTrace.claims`) — подробно все; в узел — `to_metadata(max_trace_claims)`. При `N=0` — только хэши и агрегаты; при `unsupported > N` подробных всё равно N, счётчики полны.

### 7. `service`-признак и исключение из активации/тем/Верификатора

`griga/tracing/marks.py::is_service_node(node)` возвращает истину, если `metadata["service"]` truthy **или** `metadata["kind"]` в `{"answer_trace","session_episode","reflection"}` (дублирующая страховка для уже записанных узлов). Проверка встроена в:

- `griga/thinking/spreader.py`: `initialize`, `step` (seed/prior/аддишены/финальная карта), `_step`, `_deliver`, `_edge_allowed`, `working_memory`, `_notify_active`;
- `griga/graph/graph.py::find_visible_node` (служебный → `None`; сырой `find_node` остаётся);
- `griga/speech/intents.py`: `topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`.

`NodeType` не расширяется; существующие тесты активации и 0.5 не ломаются.

### 8. Каскад и retention

- `KnowledgeGraph.delete_node(node_id)` — удаляет узел из памяти, индексов, инцидентные рёбра и через `storage.delete_node`, без audit-события; повторный вызов — no-op.
- `storage.delete_graph_events(*, entity_ids, owner_id, source)` в `MemoryStorage` и `PostgresStorage` (без DDL; без фильтров — 0).
- `purge_answer_traces(graph, owner_id=..., session_id=...)` — удаляет узлы `EVENT`+`kind=="answer_trace"` по фильтрам и их `graph_events`; чужие трассы, обычные узлы и прочие события владельца не трогаются.
- `purge_answer_traces_for_user(graph, owner_id)` — хук для DEBT-015: порядок зафиксирован (сначала трассы и их события, затем остальные `graph_events` владельца — FK `ON DELETE SET NULL` их не удалит, — затем `DELETE FROM users` с каскадом; сессии — `SET NULL`).
- `Dialogue.close_session()` после `Reflection(self.graph).run(self.episode)` вызывает `purge_answer_traces(graph, owner_id=..., session_id=...)` — трассы живут «до конца сессии + рефлексия» (0.7 читает их до purge); `Dialogue.answer_traces`/`last_answer_trace` очищаются; повторный вызов идемпотентен.
- `[tracing] retention_days = 7` (`>= 1`) + `purge_expired_answer_traces(graph, now=..., retention_days=..., owner_id=...)` — верхняя граница для незакрытых/заброшенных сессий: удаляет узлы старше срока или без читаемого `created_at` и их события. Автосвип в `Dialogue.__init__` не вызывается (явный вызов/скрипт — 0.9, ADR-059).
- В 0.6 удаляются только `answer_trace`-узлы и их события; полный `delete_user` — 0.9.

### 9. Объяснение на естественном языке (без LLM)

- `griga/tracing/explain_templates.json` — русские шаблоны как данные, fail-fast при пропуске ключа; `griga/tracing/explain.py::format_answer_explanation(graph, trace)` собирает текст: шапка → **рёбра** (по `edge_ids` в живом графе: имена, метка/`label_ru`, вес; удалённое — «(сейчас недоступно)»; без рёбер — «опорных рёбер не было») → **claims** (имена/метка/эпистемический ярлык; пометки «не подтверждено графом»/«противоречит графу»/«вырезано проверкой»; без ребра — имя по `node_ids` или `claim_hash[:12]`; «И ещё N утверждений без подробностей») → **итог** (агрегаты, `answer_source`). Без JSON/дампа хэшей; статусы `know`/`suppose`/`unknown` — «знаю точно»/«предполагаю»/«не знаю точно».
- Триггеры: `Dialogue.explain_last_answer(turn_id=None)` (API; память → узел `latest_answer_trace_node` → `no_trace`), узкая свободная фраза в `Dialogue.turn` («Объясни, почему ты сказал X», «Почему ты так сказал?» — обязательно `ты` + глагол речи; проверяется до ingest/parse; не перехватывает «Объясни, почему небо голубое», «Почему/Из-за чего я пошел в военкомат?»), CLI `/why` (не вызывает `turn()`).
- Объяснение не пишет в граф, не создаёт `answer_trace`/событие `ANSWER_TRACE`, не вызывает realizer/Verifier/LLM/сеть/часы. Новый `Intent` не вводится: `Intent` и банк — 36 интентов / 175 конструкций, не меняются; `explain_answer` — мета-ответ из данных трассы, не речевой акт о мире.

### 10. Синхронизация с 0.5 и 0.7

`Dialogue.turn(self, text: str) -> TurnResult` не меняется; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`TurnSnapshot` не меняются. Аддитивно: `TurnResult.answer_trace: AnswerTrace | None = None`, `Dialogue.answer_trace_builder/writer/answer_traces/last_answer_trace/_last_verification`, секция `[tracing]`, событие `ANSWER_TRACE`. До 0.7 готовы `AnswerTrace`/`TraceClaim`, сессионные трассы и узлы до закрытия сессии, API чтения (`list_answer_traces`, `load_answer_trace`, `latest_answer_trace_node`), объяснение и тесты. 0.7 читает трассы в `close_session` до purge (ADR-057).

## Альтернативы и почему отклонены

- **Новый `NodeType.ANSWER_TRACE` / отдельная таблица трасс.** Расширение онтологии/DDL/миграций и лишний риск для 0.2–0.5/0.9; используется существующий паттерн `NodeType.EVENT + metadata["kind"]` (эпизод, рефлексия).
- **Писать `answer_trace` в `scope="session"`.** У узлов нет такого слоя (CHECK), ради служебных узлов DDL-миграция не нужна; выбран `scope="user"` + `owner_id` и удаление purge'ем.
- **Писать узел и в легаси-контексте (`owner_id=None`).** Пришлось бы писать в `global` или менять DDL, что меняет общий мир, счётчики легаси-тестов и регрессию 25; легаси — только сессия/лог.
- **Хранить в трассе текст/леммы claims.** PII и дублирование, риск утечки в граф/логи; хранятся только id/коды/хэши, имена резолвятся из живого графа.
- **`claim_hash = sha256(subject|relation|object)`.** Словарь быстро восстанавливает текст (низкая энтропия); выбран хэш от UUID/кодов, для безопорных — случайный токен.
- **Лимит N константой в коде.** Нарушает принцип «без нового хардкода» и мешает калибровке под 8 GB VRAM / 32 GB RAM; выбран `[tracing] max_trace_claims`.
- **Трассировать каждый ход.** Граф засоряется служебным шумом, растёт память/БД, 0.7 получает мусор; выбран критерий значимого ответа и service-исключения.
- **Новый интент/конструкции для «объясни, почему».** Меняет 36 интентов / 175 конструкций и ломает банк; объяснение — мета-ответ из данных трассы.
- **Отдавать объяснение JSON-дампом трассы.** Нечитаемо для человека; выбран текстовый формат по шаблонам.
- **Удалять трассы сразу при записи или автосвипом в `__init__`.** Ломает объяснение и 0.7-рефлексию; выбран purge в `close_session` после рефлексии + `retention_days` как верхняя граница.
- **Сделать полный `delete_user` (DEBT-015) в 0.6.** Отдельный крупный блок; в 0.6 — каскад трасс + хук/примитивы, полный механизм — 0.9.
- **`service`-фильтр только по `kind` или только по `service`.** Первый не покрывает будущие служебные узлы, второй — уже записанные `session_episode`/`reflection`; используются оба признака.
- **Отключать запись трасс в тестах флагом/окружением.** Скрывает проверяемое поведение; тесты 0.6 идут на `MemoryStorage` с временными `owner_id`, легаси не затронуты гейтом `owner_id is not None`.

## Последствия и ограничения

- Новых таблиц/DDL/миграций нет; `nodes`/`edges`/`graph_events` 0.2–0.4 не меняются; `migrate_0_2.py --check` остаётся OK. Узлы `answer_trace` — `NodeType.EVENT` в пользовательском слое; в рабочей БД на приёмке 0.6 их 0 (тесты на `MemoryStorage`).
- Профили «Даша» (18/6) и «пользователь» (200/258 на момент 0.6), `construction_nodes=0`, `answer_trace=0`, `sessions=0`, `NULL scope/origin 0/0` не меняются.
- Приватность: в трассе нет текста/лемм/имён; `claim_hash` невосстановим; `ANSWER_TRACE` в JSONL — только счётчики/коды/хэши; `logs/` в `.gitignore`, логи не в графе.
- Регрессия 25: `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline `09b0c2a9…`; baseline 0.1 не перезаписан; регрессия идёт без `owner_id` и не затронута записью узлов.
- Объяснение читаемое, детерминированное, без LLM/сети/часов; шаблоны — JSON; новые интенты/конструкции не добавлены (36/175); объяснение не пишет в граф.
- Retention/каскад: трассы живут до `close_session` + рефлексия; `retention_days=7` — для незакрытых сессий; `purge_answer_traces_for_user` — хук DEBT-015; в `graph_events` удаляются только события трасс. Полный «право на забвение» (`delete_user`) и D-05 закрыты в 0.9 (ADR-059).
- 0.7 получает `AnswerTrace`/`TraceClaim` и API чтения до purge; после закрытия сессии трассы удалены, межсессионное состояние — гештальты 0.7.
- Ограничения реализации: легаси `owner_id=None` узлов не пишет; автосвип retention не в `__init__` (явный скрипт — 0.9); `mixed` — резерв; при `unsupported > N` подробных ровно N.

## Проверка

- Новые 6 файлов / **48 test-функций**: `test_0_6_tracing_config.py` (10), `test_0_6_answer_trace_builder.py` (11), `test_0_6_answer_trace_node.py` (9), `test_0_6_service_filter.py` (5), `test_0_6_trace_cascade.py` (6), `test_0_6_explanation.py` (7) — все passed.
- Полный прогон на приёмке 0.6 — **1333 passed, 0 failed, 0 skipped** (1285 + 48); `[pg]` — **7 passed**, skip нет.
- Регрессия 25 — **12 passed**; `capture_regression_baseline.py --check` — `CHECK OK` (`09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`); три baseline-файла не перезаписаны.
- Grep 0.5 — **3 whitelist-строки / 0 вне** (`parser.py:1433`, `verifier.py:1750`, `test_0_5_generated_source.py:22`); `test_0_5_no_llm.py` зелёный; `test_0_3_no_direct.py` зелёный, allowlist не расширялся; в `griga/tracing/*` нет прямых `datetime.now`/`time.time`.
- Приёмка Даши: ТС-01…ТС-12 — **12/12 PASS**, FAIL 0; SQL-сверка: «Даша» 18/6, «пользователь» 200/258, `answer_trace_total=0`, 7 таблиц; `pyflakes griga scripts` — 4 известных предупреждения на момент 0.6.
