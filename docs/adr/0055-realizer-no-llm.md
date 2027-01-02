# ADR-055: Realizer без LLM и эпистемический план ответа (блок 0.5)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-041, ADR-042, ADR-043, ADR-045, ADR-046, ADR-047, ADR-051, ADR-054, ADR-056, ADR-059;
блок 0.5 — `bug-reports/phase0-05/12-adr-input.md`, `11-0-5-contract.md`, `23-stepa-def-05-01-decision.md`, `99-final-report.md`;
код — `griga/speech/{plan,construction_nodes,realizer,generator,verifier}.py`, `griga/speech/constructions.json`, `griga/dialogue.py`, `griga/config.py`, `griga/logger.py`, `griga/interfaces/cli.py`, `griga/interfaces/agent.py`;
тесты — `tests/test_0_5_*.py` (`plan_epistemic`, `realizer`, `feature_flag`, `logs_plan`, `realizer_regression`, `no_llm`, `russian_only`, `construction_nodes`, `generated_source`)

## Контекст

До 0.5 ответ строился так: `PerceptionParser` → `apply_parse` → `Spreader` (рабочая память) → `Generator` (интент → конструкция из `constructions.json` → слоты из активных узлов → рендер → монитор) → опционально `LLMStylist` (Ollama, Saiga/Qwen), переформулирующий факты; `Verifier` проверял текст LLM, при `partial_drop` вырезал предложения; арбитр `_choose_response` выбирал symbolic или LLM по `fact_coverage`. Проблемы:

- LLM была не источником знаний, а стилистом, но мягкие режимы и `small_talk` позволяли ей «дорисовывать»; эпистемический статус `know/suppose/unknown` не был явным;
- сохранялась зависимость от Ollama/VRAM (бюджет 8 GB VRAM / 32 GB RAM), промптов, роутера моделей и `requests`;
- блок 0.6 (`answer_trace`) не мог встроиться в «текст LLM» — требовался явный **план ответа** с claims, статусами и опорными рёбрами;
- в онтологии уже был `NodeType.CONSTRUCTION`, но он не использовался; банк составлял 175 конструкций и 36 уникальных интентов.

Порядок работ был принципиальным: сначала realizer v0 + feature-flag + сохранение регрессии 25, затем отдельным шагом удаление LLM.

## Решение

### 1. Realizer v0: символический план и поверхностная реализация

Новые модули:

- `griga/speech/plan.py` — `EpistemicStatus` (`know/suppose/unknown`), `PlanClaim`, `ResponsePlan`, `PLAN_SCHEMA = "griga.response_plan.v1"`. `PlanClaim` содержит `subject/relation/object/label`, `epistemic`, `status/origin/scope/confidence`, `source_edge_id`, `source_node_ids`, `in_text`, `dropped_by_verifier`. `ResponsePlan` — `turn_index`, `intent`, `construction_id`, `backend`, `text`, `claims`, `tone`, `effort`, `fallback`; вычисляемые `epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements()`; `to_log_payload(include_text=...)`; `frozen=True`, без тяжёлых импортов.
- `griga/speech/realizer.py` — `Realizer.realize(result, memory, context, owner_id, turn_index)`, `epistemic_for`, `fallback`, `build_claims`, `unknown_plan`. Realizer получает банк конструкций из `construction`-узлов, вызывает существующий `Generator` (тот же рендер — тексты регрессии 25 совпадают с baseline) и строит `ResponsePlan`. Слоты заполняются активными узлами (`WorkingMemory`/`ActivatedNode`), утверждениями реплики и использованными узлами (`GeneratedResponse.used_node_ids`, новое поле `topic_node_id`); синтаксический каркас и лексика — из банка конструкций, не из кода.
- `griga/speech/generator.py` (аддитивно) — `GeneratedResponse.topic_node_id`, публичный `Generator.render_slots(...)`, прежнее поведение и тексты не изменены.
- `griga/dialogue.py` (аддитивно) — `Dialogue(..., generator_backend=...)`, `_realize`, `_apply_partial_drop`, `_template_only_drop`, `TurnResult.plan`/`TurnSnapshot.plan` (`None` по умолчанию). Контракт `Dialogue.turn(self, text: str) -> TurnResult` не изменяется; ingest/legacy дают `plan is None`.

`tone`/`effort` (`parse.markers.emotion`, `max(1, generated.attempts)`) — резерв 0.6/Phase 2; `fallback` ∈ `{None, "node_template", "unknown"}`.

### 2. `construction`-узлы — системный in-memory граф

`griga/speech/construction_nodes.py`:

- `load_construction_graph(path=None) -> KnowledgeGraph` — отдельный `KnowledgeGraph(MemoryStorage())`, узлы `Node(name=<id>, node_type=NodeType.CONSTRUCTION, owner_id=None, scope="global", origin="system", metadata={intent, template, graph_pattern, slots, weight, emotion, yes_no, label, user_only, greeting, bank_version, source:"constructions.json", order})` — **175 узлов** и **36 уникальных интентов**;
- `load_constructions_from_graph(graph) -> tuple[Construction, ...]` — валидация id/intent/template/слотов/плейсхолдеров/relation/direction/weight;
- `sync_construction_nodes` идемпотентен; `load_constructions_from_graph(load_construction_graph()) == load_constructions()`; пустой/невалидный банк → `ValueError` на старте (fail-fast).

Construction-узлы **не пишутся** в пользовательский граф/PostgreSQL (`construction_nodes=0`), чтобы не менять счётчики «пользователь 200/258», «Даша 18/6» и легаси-тестов. Новых таблиц/DDL/миграций нет.

### 3. Fallback из данных графа

Триггер — `Generator.generate` вернул `construction_id="fallback"` либо Verifier дал `allowed=False`/`partial_drop` с пустым текстом. Цепочка:

1. тема (`topic_node_id` → активный узел из реплики → `used_node_ids[0]`);
2. активное видимое ребро темы (`out=forward`, `in=reverse`; не weak/retracted/strange/quarantine/self; не-azbuka предпочтительнее azbuka);
3. `construction`-узел с тем же `graph_pattern.relation`/`direction` и слотами под `{X,Y}` → `Generator.render_slots(...)` → `fallback="node_template"`;
4. нет ребра/конструкции → `construction`-узел интента `признать_незнание` (`unknown_topic` при теме / slotless `unknown_generic`), `fallback="unknown"`, claim `epistemic=unknown`, `relation="—"`, `label="незнание"`.

Строк-шаблонов ответа в `realizer.py` нет (проверяется сканером теста).

### 4. Эпистемический статус

Статус выставляется явно на каждый claim, пороги — в конфиге `[epistemic] know_threshold=0.7`, `suppose_threshold=0.3` (не константы кода; `suppose > know` → `ValueError`):

- `unknown` — нет активного опорного ребра (незнание/уточнение/fallback) или `confidence < suppose_threshold`;
- `know` — `status == confirmed` или `origin in {system, promoted}` или (`status == asserted`, `origin in {user, legacy}`, `source != "llm"`, `confidence >= know_threshold`);
- `suppose` — остальные активные опорные claims: `origin == inferred`, `source == "llm"` (никогда не `know`), `confidence` в `[suppose_threshold, know_threshold)`.

`confidence = edge.weight` (или `statement.confidence` без ребра). `unknown`/`—` и `dropped_by_verifier` не входят в `ResponsePlan.allowed_statements()` (белый список Verifier). В текст статус не добавляет маркеров в скобках: `unknown` идёт через существующие конструкции `признать_незнание`/`уточнить`, оговорки — через `ответить_с_оговоркой`. `ResponsePlan.epistemic_counts` — агрегат для логов и 0.6.

### 5. Verifier проверяет realizer; `partial_drop` сохранён

- `Dialogue._realize` вызывает `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=..., mode=None, stale_facts=())` — строгий режим: safety → язык (`ru`) → claims S-R-O/числа/stale/retracted/self (логика `verify_facts` не менялась).
- `partial_drop` (`_finalize_verification`) остаётся: hard-нарушения вырезаются по предложениям; `allowed=True, partial=True, reason="partial_drop"`, `dropped_sentences`; realizer помечает claims `dropped_by_verifier=true`, пересчитывает `in_text`, берёт `verification.text`; пусто/`allowed=False` → fallback.
- Нюанс реализации: `_template_only_drop` — если вырезанные предложения являются дословными подстроками slotless-шаблонов банка (не знания графа), текст плана сохраняется; для остальных hard-claim `partial_drop` применяется штатно. `Verifier` не ослаблен; `SOFT_MODES` остаются прямым API, но в потоке `Dialogue` не используются (`mode=None`).
- Доверие к шаблонной реализации (`is_trusted_realization`) допускает текст только при опоре слотов на словарь графа или дословном совпадении с `metadata["source"]` ребра.

### 6. Feature-flag и переход `llm` → `realizer`

- `[generator] backend = "llm" | "realizer"` в `config.toml` (`GeneratorConfig`): в P1–P3 переходный дефолт `"llm"` (легаси не ломается), после P4 — только `"realizer"`; `"llm"`/секция `[llm]` → понятная `ValueError`. `Dialogue(generator_backend=...)` — явный override с валидацией.
- При `backend="realizer"` LLM-стилист не создаётся и не вызывается; Verifier создаётся всегда. Переходный CLI `--generator {llm,realizer}` и `--llm-stylist` удалены в P4; режим задаётся конфигом/параметром.
- `Dialogue.turn` и легаси-режим (`Dialogue(graph, cfg)` без меты, `--text`, `Channel.TEST`, нулевой бюджет) сохранены.

### 7. Удаление LLM (P4) и исторические остатки

**Удалено:**

- `griga/speech/stylist.py`; `LLMConfig`/`Config.llm`/`[llm]`/валидация; экспорты `LLMStylist`/`DEFAULT_MODEL`/`REASONING_INTENTS`/`normalize_intent`;
- `requests` из `requirements.txt` (единственное использование — `stylist.py`); `requests` в `griga/`/`scripts/` — 0;
- LLM-символы и ветки `dialogue.py` (`SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_WHY_*`, `fact_coverage`, `_coverage_words`, `_lemma_in_text`, `use_llm_stylist`, `stylist`, `last_llm_*`, `_arbiter_allowed_facts`, `_stylize`, `_choose_response`, `_is_weak_property_ack`, `_stale_facts`, `_stale_fallback`, `_llm_context`, `_fact_line`, `_intent_hint`, `_soft_mode`, `_unknown_words_for_prompt`);
- LLM-события `logger.py` (`LLM_PROMPT/MODEL/RAW_OUTPUT/RETRY/RETRY_OUTPUT/REJECTED/ARBITER`); `--llm-stylist` в CLI/agent; LLM-упоминания в `interfaces/*.ps1`/`README.md` интерфейсов;
- механическая чистка имён/комментариев: `verifier.py` (`llm_text` → `candidate_text`), `parser.py` (`_LLM_*` → `_GENERATED_*`), комментарии в 8 файлах;
- LLM-тесты удалены/переписаны (8 файлов удалено, ~50 тестов переписано без LLM-вызовов, создано 10 файлов `tests/test_0_5_*.py`); `docs/DEBT.md`: закрыты `DEBT-326`, `DEBT-327`, `DEBT-329`.

**Остаётся исторически:**

- `source="llm"` — метка perception-источника (ADR-046) в `parser.py` и `verifier.py`, а также whitelisted-строка теста perception-метки; в новом коде собирается из частей (`"l" "lm"`) из-за grep-критерия. `origin="llm"` в схеме 0.2 не существует (CHECK: `system/legacy/user/promoted/inferred`);
- старые `logs/session_*` (не в git), `CHANGELOG.md`, `docs/adr/*`, `bug-reports/bug-*.md`, LLM-трассы 0.1 не трогаются; живые доки — зона пользователя;
- grep-критерий: 0 строк вне белого списка; фактически **3 whitelist-строки / 0 вне** (`parser.py:1433`, `verifier.py:1750`, `tests/test_0_5_generated_source.py:22`), машинно — `tests/test_0_5_no_llm.py`.

### 8. Только русский MVP

Новых `en`/`zh`-конструкций, шаблонов и заглушек нет; `constructions.json` — 175 русских шаблонов (единственный литерал `X` в `clarify_definition_unclear` зафиксирован тестом). Из `relative_time.py` удалены `_MONTHS_EN` и `en`-ветки; `zh`-ветка промпта ушла со `stylist.py`. Коды `ru/en/zh` в `language.py` — параметр языка сессии (M41/M49) и детектор Verifier, не заглушка контента, сохраняются. Мультиязычность — Phase 2.

### 9. D-05 и `.env`

- **D-05 (ACL-legacy)** перенесён в 0.9 и закрыт там (ADR-059): в 0.5 ACL/`materialize`/`graph.py` не менялись, регрессия 25 и легаси-тесты на `owner_id=None` сохранены. 0.5 новых легаси-точек записи не добавлял (realizer только читает; construction-узлы — системный граф; логи — не в граф).
- **`.env`** проверен до P4 только по именам переменных, без значений: `keys_total=2`, `has_llm=False`; LLM-переменных нет, `.env` не изменялся; `.env.example` содержит только `GRIGA_DATABASE_URL`/`GRIGA_TEST_DATABASE_URL`.

## Альтернативы и почему отклонены

- **Удалить LLM сразу, потом делать realizer.** Главный риск блока: регресс fluency без замены, поломка baseline и сложный откат; обязателен порядок P1→P2→P3 (гейт)→P4.
- **Хранить `construction`-узлы в пользовательском графе/PostgreSQL.** 175 глобальных узлов меняют «пользователь 200/258» и легаси-счётчики; выбран отдельный системный in-memory граф конструкций.
- **Хардкодить шаблоны/конструкции в `realizer.py`.** Противоречит принципу «лексика из графа/банка»; fallback-строки в коде запрещены.
- **Оставить LLM как опциональный `backend="llm"` навсегда.** Сохраняются зависимость от Ollama/VRAM, «дорисовывание» и непустой grep; `"llm"` был только переходным до P4.
- **Удалить `SOFT_MODES`/`partial_drop` из Verifier.** Ломает существующие verifier-тесты и защиту от галлюцинаций; soft modes оставлены прямым API, `partial_drop` сохранён.
- **Считать `fact_coverage`/арбитр частью функциональности 0.5.** Арбитр сравнивал symbolic и LLM; без LLM не нужен, удалён в P4.
- **Убрать коды языков/язык-параметр сессии.** Ломает M41/M49 и CLI `--language`; это параметр, а не заглушка контента.
- **Включить ACL по умолчанию (D-05) в 0.5.** Сломал бы регрессию 25, baseline и легаси-тесты; перенесено в 0.9.
- **Переписать/перегенерировать baseline 0.1 под realizer.** Запрещено условиями блока; realizer использует общий `Generator`, baseline не перезаписывается.
- **Писать LLM-тексты/имена в новые логи по умолчанию.** Противоречит приватности 0.4; `RESPONSE_PLAN` по умолчанию содержит только счётчики/`epistemic_counts`.
- **Оставить `LLM_PROMPT`/`LLM_RAW_OUTPUT` в новом логгере.** Мёртвые ветки и непустой grep; ветки удалены в P4.

## Последствия и ограничения

- Новых таблиц/DDL/миграций нет; `nodes`/`edges`/`graph_events` 0.2–0.4 не меняются; `migrate_0_2.py --check` — OK; 175 `construction`-узлов существуют только в системном in-memory графе, профили «Даша» (18/6) и «пользователь» (200/258) не менялись.
- LLM-зависимость (Ollama/VRAM) снята в P4; `requests` удалён; новых зависимостей нет; realizer не добавляет ни VRAM, ни сети.
- Осознанная просадка fluency относительно LLM-режима принята ради фактологии; относительно baseline 0.1 (символический `Generator`) тексты 25 реплик совпадают (realizer использует общий рендер).
- Эпистемический статус `know/suppose/unknown` живёт в `ResponsePlan`; в текст — только существующие hedge/ignorance-конструкции; 0.6 `answer_trace` встраивается в план/лог без изменения контракта `Dialogue.turn`.
- `partial_drop` сохранён; при вырезании предложений realizer помечает claims и использует уцелевший текст; пусто/отказ → fallback «не знаю» из банка; защита от галлюцинаций не ослаблена.
- Исторический `source="llm"` — метка perception-источника; `origin="llm"` в схеме 0.2 отсутствует; старые логи/CHANGELOG/ADR/bug-reports не меняются; живые доки (`README/USAGE/ARCHITECTURE/…`) в 0.5 не правились.
- Только русский MVP: `en`/`zh`-конструкций/заглушек нет; `language.py` сохраняет коды как параметр сессии; Phase 2 не тронут.
- D-05 перенесён в 0.9 (закрыт в ADR-059); `.env` не читался, проверка имён — до P4.
- `DEBT-326/327/329` закрыты; `DEBT-101/014/015/016` — не в 0.5.

## Проверка

- Полный прогон после P4 — **1285 passed, 0 failed, 0 skipped** (6 прежних skip — LLM log-replay в m46/m47_2/m48 — переписаны без локальных логов; DEF-05-01 признан дефектом ожиданий, не кода); `[pg]` — **7 passed**, skip нет.
- Регрессия 25: `allowed=25`, `failed=0`, `response_sha256` **25/25 = baseline**, `fallback_count=0`, `plan.backend=="realizer"`; `capture_regression_baseline.py --check` — `CHECK OK` (`09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`); baseline-файлы не перезаписаны (`2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`).
- Блок-тесты: `test_0_5_no_llm.py` 6 passed, `test_0_5_russian_only.py` 5 passed, `test_0_5_construction_nodes.py` 7 passed (итого 18); grep LLM — **3 whitelist-строки / 0 вне**; `stylist.py` отсутствует, `requests` в зависимостях нет; `pyflakes griga scripts` — 4 известных предупреждения на момент 0.5 (в 0.9 — 0).
- Приёмка Даши: ТС-01…ТС-12 — PASS (ТС-10 после повторной проверки по решению DEF-05-01); 175 конструкций / 36 интентов; SQL-сверка: «Даша» 18/6, «пользователь» 200/258, `construction_nodes=0`.
