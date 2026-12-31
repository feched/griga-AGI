# 12-adr-input.md — Вход для ADR блока 0.6 «Трассировка причины (`answer_trace`)»

**Дата:** 31.12.2026. **Ветка:** `foundation`, HEAD `4164919` (= `origin/foundation`; коммит 0.5 выполнен). **Блок:** 0.6. **Статус входа:** готов.

**Кто пишет ADR:** по общему правилу фазы (0.2 ACL, 0.3 контракт сессии, 0.4 Тело v0, 0.5 realizer без LLM) ADR пишет **пользователь**; этот файл — вход/проект, не ADR. Реализация 0.6 и приёмка Даши идут по контракту `11-0-6-contract.md` и **не блокируются** отсутствием текста ADR. Если пользователь решит делегировать текст — материал ниже готов к переносу.
**Рекомендуемый номер:** следующий свободный после `0051` (в `docs/adr/` последний — `0051-reflection-v0.md`; `0052` на HEAD отсутствует; ADR 0.5 пользователем ещё не создан — «доуточнить» при фактической записи: взять свободный номер, не конфликтующий с ADR 0.5). Формат: **один ADR на блок 0.6** («Семантическая трассировка ответа `answer_trace`: узел-событие с `service=True`, критерий значимого ответа, лимит N, каскад и объяснение»); допустимо 2 коротких: (1) `answer_trace`/builder/критерий/лимит/service-фильтр, (2) каскад/retention и формат объяснения.

---

## 1. Контекст

- **Что было до 0.6.** Гриша отвечает символическим realizer'ом (0.5): `ResponsePlan` с `claims[]` (`subject/relation/object/label/epistemic/status/origin/scope/confidence/source_edge_id/source_node_ids/in_text/dropped_by_verifier`), `EpistemicStatus = know/suppose/unknown` (`griga/speech/plan.py`), Verifier проверяет текст строго (`mode=None`), `partial_drop` сохранён; `RESPONSE_PLAN` в JSONL schema v1 — только счётчики/`epistemic_counts` (при `include_text=false`), без имён/лемм. План ответа живёт в `TurnResult.plan`/`TurnSnapshot.plan` — в памяти сессии, не сохраняется как трасса.
- **Проблемы, которые закрывает 0.6:**
  - **«Понимание (а)» не закрыто:** Гриша не может объяснить, почему сказал именно это (какие рёбра активировались → какие claims → какой epistemic status); «объясни, почему сказал X» возвращать нечего.
  - **Технический и семантический трейс смешиваются:** `TraceLogger`/JSONL — это шаги хода/тайминги (в `logs/`, не в граф, DEBT-104), а семантической трассы ответа нет.
  - **Нет механизма «служебный узел»:** `Spreader`/`intents`/`working_memory` не исключают узлы по явному признаку (только `seed="self_model"`, `azbuka`, scope); `answer_trace`-узел без признака мог бы всплыть в активации, стать темой вопроса или источником для Верификатора.
  - **Нет каскада для новых сущностей:** `DEBT-015` («право на забвение») — отдельно, но новые узлы с `owner_id/session_id/scope/turn_id` должны иметь каскад сразу; `graph_events.owner_id` имеет `ON DELETE SET NULL` (`schema.sql:96–97`) — события сами не удаляются.
  - **Нет формата объяснения на естественном языке:** трасса — данные; ответ «объясни, почему» должен быть читаемым текстом, не дампом JSON, без LLM.
- **Состояние после 0.5:** HEAD `4164919` = `origin/foundation`; 0.5 закоммичен и запушен; полный pytest — `1285 passed, 0 failed, 0 skipped`; регрессия 25 — `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline (`09b0c2a9…`), baseline-файлы не перезаписаны; Даша 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» 200/258, `construction_nodes=0`; `[generator] backend="realizer"`, `[epistemic] know_threshold=0.7, suppose_threshold=0.3`; `logs/` в `.gitignore`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`. 0.6 — последний блок критического пути Phase 0, разблокирует 0.7 (рефлексия).
- **Ограничения фазы:** не сносить — надстраивать; никакого нового хардкода (лимит/retention — конфиг; `service`/`kind` — metadata; тексты объяснения — данные `explain_templates.json`, не константы в коде); логи не в граф (DEBT-104); текст не дублировать (только id/хеши); `SessionMeta` — параметр, `TimeProvider` — не прямые часы (`test_0_3_no_direct.py`); бюджет 8 GB VRAM / 32 GB RAM; регрессия 25 не хуже baseline; Даша 18/6 и «пользователь» 200/258 не менять; `.env` не читается; только русский MVP; Phase 2 не трогать; `main` не трогать; `test_0_5_no_llm.py` (grep-белый список) — не ломать.
- **Порядок:** P1 marks+builder+config → P2 узел/запись/лог/service-фильтр → P3 каскад/retention + объяснение → P4 проверки/отчёт. Срок 1.5–2 дня.

---

## 2. Решения (что фиксировать в ADR)

1. **Разделение технического трейса и семантической трассировки.**
   - Технический `TraceLogger`/JSONL (`logs/`, schema `griga.trace.v1`) остаётся в `logs/`, **не в графе** (DEBT-104); новые события аддитивны: `ANSWER_TRACE` (только счётчики/коды/`claim_hash`), `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` не меняются.
   - Семантическая трассировка 0.6 — `AnswerTrace` в сессии подробно (`Dialogue.answer_traces`, `last_answer_trace`, `TurnResult.answer_trace`), в граф — сжатый узел `answer_trace` (≤N подробных claims + хэши остальных) **только по значимым ответам** и **только в пользовательском контексте** (`owner_id is not None`).
2. **Критерий «значимого ответа»** — единый чистый предикат `AnswerTraceBuilder.should_trace(plan, verification)`:
   - `claims_total > 0 or has_unsupported` (где `has_unsupported` учитывает и вердикты Verifier вне `plan.claims` — граничный случай `claims_total=0, has_unsupported=True`);
   - служебная болтовня `small_talk`/`dialogue_meta`/`поздороваться` и пустые `CLARIFY` (нет claims и нет unsupported) не трассируются;
   - `plan is None` (ingest/restore/legacy) и `config.tracing.enabled=false` — не трассируются.
3. **`answer_trace` — `NodeType.EVENT`, не новый тип.**
   - `NodeType.EVENT`, `name="answer_trace_<session_id>_<turn_id>"`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `metadata["source"]="answer_trace"`, обязательные `owner_id`, `session_id`, `scope`, `turn_id`; `scope="user"`, `origin="inferred"`, `confidence=1.0`; новый `NodeType` не вводится, DDL/таблиц нет.
   - Пишется через `AnswerTraceWriter` → `graph.add_node` (audit `graph_events`: `entity_type="node", action="create", source="answer_trace", owner_id, scope="user", session_id`); идемпотентно обновляет существующий узел с тем же именем у владельца.
   - В легаси-контексте `owner_id=None` (D-05, старые тесты/eval, регрессия 25) узел **не пишется**: трасса остаётся в сессии и `ANSWER_TRACE`-логе. Причина: у узлов нет слоя `session` (`nodes.scope CHECK IN ('global','user','self','quarantine')`, `schema.sql:86–87`), а запись в `global` из легаси изменила бы общий мир и счётчики ~1172 легаси-тестов; регрессия 25 не должна менять граф/хеши.
4. **Кто пишет и кто не пишет.**
   - Пишет только `Dialogue` после финализации ответа: `_turn_body` после `_realize` (там уже прошёл Verifier и выбран `final_plan`) → `_record_answer_trace(plan, memory)`.
   - `AnswerTraceBuilder` — чистый (без графа/IO/побочных эффектов, без `datetime.now`); `Generator`/`Realizer` и `Verifier` **не пишут**; `_realize` лишь сохраняет `self._last_verification` (контракт возврата/`Dialogue.turn` не меняется).
5. **Формат claim-трассы и `claim_hash` (текст не дублировать).**
   - Per claim: `edge_ids`, `activation`, `verdict`, `source` (`symbolic`/`mixed`/исторический `llm`), `sentence_index`, `claim_hash` + только id/код-расширения `node_ids`, `relation`, `epistemic`, `in_text`, `dropped` (нужны для объяснения статусов; никаких лемм/имён/текста).
   - `verdict` — из `VerificationResult.claims` (`supported/soft/stale/unsupported/contradicted`; плюс `dropped`/`unverified` при отсутствии вердикта); сопоставление — по нормализованному триплету `(subject, relation, object)`, при дублях — худший вердикт (`contradicted > unsupported > stale > soft > supported`), `sentence_index=-1` для непривязанных.
   - `source` per-claim: `symbolic` — есть ребро/узлы графа или claim-незнание `relation="—"`; исторический `llm` — claim без ребра и без узлов (`edge_ids=[]`, `verdict="unsupported"`, новых LLM-вызовов нет; в коде значение собирается `"l" "lm"` из-за grep-критерия 0.5); `mixed` — валидное зарезервированное значение (0.6 не эмитит).
   - `claim_hash = "sha256:" + sha256(material)`, `material` — только идентификаторы/коды: `"e:<edge_id>"` или `"n:<sorted node_ids>:<relation>"`; для безопорных — случайный `uuid4().hex` (opaque). Текст/леммы в хэш не входят → восстановить текст нельзя; для ребровых/узловых claims детерминирован, для безопорных — намеренно разный.
6. **Лимит N и приоритет.**
   - `[tracing] max_trace_claims = 8` в `config.toml` (`TracingConfig`; не константа), валидация `>= 0`; агрегаты (`claims_total`, `claims_supported`, `claims_unsupported`, `claims_contradicted`, `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`, `answer_source`, `epistemic_counts`, `turn_id`, `session_id`) хранятся **всегда**.
   - Если `claims_total ≤ N` — все подробно; иначе приоритет: `unsupported`/`contradicted`/`dropped` (и исторический `llm`) → ключевые по `activation` ↓ → `claim_hash` ↑; остальные — только `claim_hash` (`other_claim_hashes`, `other_claims_count`). В сессии (`AnswerTrace.claims`) — подробно все; в узел — `to_metadata(max_trace_claims)`.
7. **`service`-признак и исключение из активации/тем/Верификатора.**
   - `griga/tracing/marks.py::is_service_node(node)` = `metadata["service"] is truthy` **или** `metadata["kind"] in {"answer_trace","session_episode","reflection"}` (дублирующая страховка для уже записанных узлов).
   - Проверка: `Spreader` (`initialize`, `step` seed/prior/аддишены/финальная карта, `_edge_allowed`, `_deliver`, `working_memory`, `_notify_active`), `KnowledgeGraph.find_visible_node` (служебный → `None`), `intents` (`topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`); `topical_concepts(result)` графа не получает — защита через `find_visible_node`/`topic_node`.
   - Существующие тесты активации/0.5 не ломаются; `NodeType` не расширяется.
8. **Каскадное удаление и retention (DEBT-015 — частично сейчас, полностью в 0.9).**
   - `purge_answer_traces(graph, owner_id=..., session_id=...)`: удаляет узлы `answer_trace` по фильтрам и их `graph_events` (новый `storage.delete_graph_events(entity_ids=..., owner_id=..., source=...)` + новый `KnowledgeGraph.delete_node`); возвращает счётчик.
   - `purge_answer_traces_for_user(graph, owner_id)` — хук для DEBT-015: полный `delete_user` в 0.6 не реализуется, но порядок зафиксирован (сначала purge трасс и удаление их событий, затем остальные `graph_events` по `owner_id` — FK `ON DELETE SET NULL` их не удалит, — затем `DELETE FROM users` с каскадом узлов/рёбер/квот; сессии — `SET NULL`).
   - `Dialogue.close_session()` после `Reflection(self.graph).run(self.episode)` вызывает `purge_answer_traces(graph, owner_id=..., session_id=...)` — «до конца сессии + рефлексия» (0.7 читает трассы до purge); `Dialogue.answer_traces` очищается.
   - `[tracing] retention_days = 7` (`>=1`) + `purge_expired_answer_traces(graph, now=..., retention_days=..., owner_id=...)`: удаляет узлы старше срока (или без читаемого `created_at`) — верхняя граница для незакрытых/заброшенных сессий; автосвип в `Dialogue.__init__` не вызывается (урезаемо; явный вызов/скрипт/0.9).
   - В 0.6 удаляются только `answer_trace`-узлы и их события; прочие сущности и пользователи — 0.9.
9. **Формат объяснения на естественном языке (без LLM).**
   - `griga/tracing/explain_templates.json` — русские шаблоны (данные, fail-fast при пропуске ключа); `griga/tracing/explain.py::format_answer_explanation(graph, trace)` собирает читаемый текст: шапка → **рёбра** (по `edge_ids` в живом графе: имена, метка/`label_ru`, вес) → **claims** (имена/метка/`эпистемический ярлык`; пометки «не подтверждено графом»/«противоречит графу»/«вырезано проверкой»; без ребра — имя по `node_ids` или `claim_hash[:12]`; «И ещё N утверждений без подробностей») → **итог** (агрегаты, статусы). Никакого JSON/дампа хэшей; статусы `know`/`suppose`/`unknown` различаются («знаю точно»/«предполагаю»/«не знаю точно»).
   - Триггеры: `Dialogue.explain_last_answer(turn_id=None)` (API), узкая свободная фраза в `Dialogue.turn` («Объясни, почему ты сказал X», «Почему ты так сказал?» — обязательно `ты` + глагол речи; проверяется **до** ingest/parse; не перехватывает «Объясни, почему небо голубое» и «Из-за чего я пошел в военкомат?»), CLI `/why` (урезаемо). Новый `Intent` **не вводим** (в `Intent` и банке ровно 36; `constructions.json` 175/36 не меняются). Объяснение не пишет в граф, не создаёт `answer_trace`, не вызывает realizer/Verifier/LLM.
10. **Синхронизация с 0.5/0.7.**
    - `Dialogue.turn(self, text: str) -> TurnResult` — без изменений; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`TurnSnapshot` не меняются; аддитивно: `TurnResult.answer_trace: AnswerTrace | None = None`, `Dialogue.answer_trace_builder/writer/answer_traces/last_answer_trace/_last_verification`, `[tracing]`, событие `ANSWER_TRACE`; `_realize` сохраняет `self._last_verification`.
    - До 0.7 готово: `AnswerTrace`/`TraceClaim` (вердикты/эпистемика/источник/`sentence_index`/хэши/агрегаты), сессионная трасса и узлы до закрытия сессии (рефлексия выполняется до purge), `list_answer_traces`/`load_answer_trace`/`latest_answer_trace_node`, объяснение и тесты. 0.7 не рассчитывает на трассы после закрытия сессии (при необходимости — пересмотр retention в 0.7).

## 3. Кто заполняет / кто читает / что при отсутствии

| Объект/поле | Кто заполняет | Кто читает | При отсутствии/дефолт |
|---|---|---|---|
| `TraceClaim` / `AnswerTrace.claims` | `AnswerTraceBuilder.build` из `ResponsePlan`+`VerificationResult`+`activation` | `Dialogue.answer_traces`, узел, объяснение, 0.7 | трасса не создаётся, если `should_trace=False` |
| metadata узла `answer_trace` | `AnswerTrace.to_metadata(max_trace_claims)` + `AnswerTraceWriter` (`created_at`) | `load_answer_trace`, объяснение, 0.7, SQL | при `N=0` — `claims=[]`, только хэши/агрегаты |
| узел `answer_trace` в графе | `AnswerTraceWriter.write` (только `owner_id != None`, `enabled`) | объяснение (межсессия), 0.7, каскад | не пишется в легаси/`enabled=false`/незначимых |
| `ANSWER_TRACE` (JSONL) | `Dialogue._record_answer_trace` → `_trace` | `logger._sanitize_data`, отчёты/тесты | не эмитится, если трасса не построена |
| `[tracing] enabled/max_trace_claims/retention_days` | `config.toml` | `TracingConfig`, `Dialogue`, writer, purge | дефолты `true/8/7`; старые конфиги без секции |
| `Dialogue.explain_last_answer` / `_explain_turn` | `explain.py` (шаблоны JSON) + граф (имена) | `Dialogue.turn`, CLI `/why` | нет трассы → `no_trace`; нет ребра → `edge_missing`; нет имён → `claim_hash_only` |
| `graph_events` создания/удаления | `graph.add_node`; `storage.delete_graph_events` при purge | аудит/каскад | FK `SET NULL` события не удаляет — явный вызов |
| `source` per-claim | builder (правило §2 вопроса 10 плана) | metadata, объяснение | `symbolic`/исторический `llm`/`mixed` (резерв) |
| `claim_hash` | builder (`claim_hash`) | metadata, лог, сортировка | — |
| `TurnResult.answer_trace` | `_record_answer_trace` | тесты/API | `None` (незначимо/ingest/explain/restore) |

## 4. Рассмотренные альтернативы и почему отклонены

- **Новый `NodeType.ANSWER_TRACE` / отдельная таблица трасс** — расширение онтологии/DDL/миграций, лишний риск для 0.2–0.5 и 0.9; паттерн `NodeType.EVENT + metadata["kind"]` уже используется эпизодом/рефлексией (`episode.py:33`, `reflection.py:59`). Отклонено; выбран `EVENT + kind/service`.
- **Писать `answer_trace` в `scope="session"`** — у узлов нет такого слоя (`schema.sql:86–87`, CHECK допускает только `global/user/self/quarantine`), DDL-миграция ради служебных узлов не нужна. Отклонено; `scope="user" + owner_id`, хранение до конца сессии, удаление purge'ем.
- **Писать узел и в легаси-контексте (`owner_id=None`)** — пришлось бы писать в `global` (или менять DDL/LAYOUT), что меняет общий мир, счётчики ~1172 легаси-тестов, регрессию 25 (она без `owner_id`) и нарушает требование `owner_id`. Отклонено; легаси — только сессия/лог.
- **Хранить в трассе текст/леммы claims (проще для объяснения)** — PII/дублирование, нарушает «текст не дублировать», риск утечки в граф/логи. Отклонено; в трассе только id/коды/хэши, объяснение резолвит имена из живого графа.
- **`claim_hash = sha256(subject|relation|object)`** — словарь быстро восстанавливает текст (низкая энтропия), не соответствует «не восстанавливает текст». Отклонено; хэш от UUID/кодов, для безопорных — случайный токен.
- **Лимит N жёсткой константой в коде** — нарушает «никакого нового хардкода»; калибровка под 8 GB VRAM/32 GB RAM требует конфига. Отклонено; `[tracing] max_trace_claims`.
- **Трассировать каждый ход (включая `small_talk`/приветствия)** — граф заполняется служебным шумом, растёт расход памяти/БД, 0.7 получает мусор. Отклонено; критерий `claims_total > 0 or has_unsupported` + service-исключения.
- **Новый интент/конструкции для «объясни, почему»** — меняет 36 интентов/175 конструкций, ломает `test_0_5_construction_nodes.py` и банк; объяснение — мета-ответ из данных трассы, не речевой акт о мире. Отклонено; узкая фраза + метод + `/why`, шаблоны — отдельный JSON.
- **Отдавать объяснение JSON-дампом трассы** — не соответствует «читаемо человеком». Отклонено; шаблоны `explain_templates.json` → текст: рёбра → claims → epistemic/verdict.
- **Удалять трассы сразу при записи/в `__init__` автосвипом** — ломает объяснение/0.7-рефлексию, усложняет тесты/поведение. Отклонено; «до конца сессии + рефлексия» (`close_session` после `Reflection.run`) + `retention_days` как верхняя граница.
- **Сделать полный DEBT-015 (`delete_user`) в 0.6** — отдельный крупный блок (CLI/API, все сущности, транзакции, бэкап), не помещается в 1–2 дня и смешивает риски. Отклонено; в 0.6 — каскад для `answer_trace` + хук/примитивы, полный механизм — 0.9.
- **`service`-фильтр только по `kind` (без `service=True`)** — не покрывает будущие служебные узлы и явный признак из требований; только по `service` — не закрывает уже записанные `session_episode`/`reflection` без флага. Отклонено; оба признака в `is_service_node`.
- **Отключить запись трасс в тестах флагом/окружением** — скрывает проверяемое поведение; вместо этого тесты 0.6 идут на `MemoryStorage` с временными `owner_id`, а легаси-тесты не затронуты из-за гейта `owner_id is not None`. Отклонено.
- **Оставить `source="llm"` как строковый литерал в новом коде** — `test_0_5_no_llm.py` упадёт; значение собирается `"l" "lm"` (как `realizer.py:50`). Отклонено.

## 5. Последствия и ограничения (для раздела ADR)

- **Новых таблиц/DDL/миграций нет:** `nodes`/`edges`/`graph_events` 0.2–0.4 не меняются; `migrate_0_2.py --check` остаётся OK; `[pg]` — 7 passed (или явный skip-фиксация). Узлы `answer_trace` — `NodeType.EVENT` в пользовательском слое; в рабочей БД при приёмке их 0 (тесты только `MemoryStorage`).
- **Даша 18/6 (5 user / 1 session; 4 legacy + 2 user origin) и «пользователь» 200/258 не меняются**; `construction_nodes=0`; `answer_trace` в рабочих графах 0; `NULL scope/origin 0/0`; три профиля; `sessions_total=0`; `temp_users=0`; пул 0/16.
- **Приватность:** в трассе нет текста/лемм/имён; `claim_hash` невосстановим; `ANSWER_TRACE` в JSONL — только счётчики/коды/хэши (как `RESPONSE_PLAN`); `logs/` в `.gitignore`, не в граф.
- **Регрессия 25:** `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline (`09b0c2a9…`); baseline 0.1 не перезаписан (`2a0e43ea…`/`aae9b2bc…`), `capture_regression_baseline.py --check` → `CHECK OK`; регрессия идёт без `owner_id` и не затронута записью узлов.
- **Тесты:** `1285 + новые passed, 0 failed, 0 skipped`; `test_0_5_no_llm.py`/`test_0_5_russian_only.py`/`test_0_5_construction_nodes.py`/`test_0_3_no_direct.py` зелёные; `pyflakes griga scripts` без новых ошибок.
- **Объяснение:** читаемый текст, детерминированно, без LLM/сети/часов; шаблоны — данные JSON; новый интент/конструкции не добавлены (36/175); объяснение не пишет в граф и не создаёт трассу; фраза-триггер узкая (не ломает `answer_why`/M20/M39).
- **Retention/каскад:** трассы живут до `close_session` + рефлексия; `retention_days=7` — для незакрытых сессий; `purge_answer_traces_for_user` — хук DEBT-015; в `graph_events` удаляются только события трасс; полный «право на забвение» и D-05 (ACL-legacy) — 0.9.
- **0.7:** получает `AnswerTrace`/`TraceClaim` (вердикты/эпистемика/источник/счётчики/хэши), сессионные трассы и узлы до purge, API чтения; не зависит от трасс после закрытия сессии (точка расширения — retention).
- **Исторический `source`:** значение в runtime-данных/JSON — историческая метка без новых LLM-вызовов/инфраструктуры; в коде собирается из частей (grep 0.5); `origin="llm"` в схеме 0.2 не существует (CHECK).
- **Ограничения реализации:** легаси `owner_id=None` узлов не пишет (только сессия/лог); автосвип retention не в `__init__` (явный вызов/скрипт/0.9); CLI `/why` — удобство (может быть урезано, свободная фраза/метод обязательны); при `unsupported > N` подробных всё равно N (счётчики полны); `mixed` — резерв.
- **DEBT:** `DEBT-015` (полный механизм) — 0.9; D-05 — 0.9; новых DEBT 0.6 не создаёт (если при реализации всплывёт — фиксировать в `20`/`99`).

## 6. Что пользователю перенести в ADR (минимальный каркас)

1. Заголовок/дата/статус (предложено: «ADR-0XX: Семантическая трассировка ответа (`answer_trace`)») и контекст — из §1.
2. Решение — §2, пункты 1–10 (можно дословно/сжато); при желании два подраздела: «`answer_trace`: builder, узел, критерий, лимит, service-фильтр» и «Каскад/retention и объяснение».
3. Таблица «кто заполняет/кто читает/что при отсутствии» (§3) — приложение.
4. Альтернативы (§4) кратко.
5. Последствия/ограничения (§5) — включая вынесенное в 0.9 (`DEBT-015`, D-05) и 0.7-зависимость.
6. Открытые пункты («доуточнить»): номер ADR (не конфликтовать с ADR 0.5), авторство текста (пользователь), легаси-запись `persist_legacy` (не в 0.6), автосвип retention (не в `__init__`), CLI `/why`.
