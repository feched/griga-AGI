# 12-adr-input.md — Вход для ADR блока 0.5 «Генератор без LLM»

**Дата:** 31.12.2026. **Ветка:** `foundation`, HEAD `8aceef9`. **Блок:** 0.5. **Статус входа:** готов.

**Кто пишет ADR (рекомендация архитектора):** по общему правилу фазы (0.2 ACL, 0.3 контракт сессии, 0.4 Тело v0) ADR пишет **пользователь**; этот файл — вход/проект, не ADR. Реализация 0.5 и приёмка Даши идут по контракту `11-0-5-contract.md` и **не блокируются** отсутствием текста ADR (как в 0.2/0.3/0.4). Если пользователь решит делегировать текст — материал ниже готов к переносу; решение об авторстве остаётся за пользователем/лидом.
**Рекомендуемый номер:** следующий свободный после `0051` — `0052` (в `docs/adr/README.md` последний — ADR-051; файла `0052` на HEAD нет; вход 0.4 также рекомендовал 052, но ADR 0.4 пользователем не создан — «доуточнить» при фактической записи: взять `0052`, если свободен, иначе следующий). Рекомендуемый формат: **один ADR на блок 0.5** (realizer v0, план ответа и epistemic status, feature-flag, удаление LLM) либо 2 коротких: (1) realizer/план/эпистемика, (2) удаление LLM и исторические остатки. ADR 0.4, 0.2, 0.3 — также за пользователем; 0.5 их не переписывает.

---

## 1. Контекст

- **Что было до 0.5.** Гриша отвечает так: `PerceptionParser` → `apply_parse` → `Spreader` (рабочая память) → `Generator` (интент → конструкция из `constructions.json` → слоты из активных узлов → рендер → монитор) → опционально `LLMStylist` (Ollama, Saiga/Qwen): переформулирует факты; `Verifier` проверяет текст LLM (safety → язык → claim'ы S-R-O/числа/stale), при `partial_drop` вырезает предложения; арбитр `_choose_response` выбирает symbolic vs LLM по `fact_coverage` (`griga/dialogue.py:1499–1825`, `griga/speech/stylist.py:63–319`, `griga/speech/verifier.py:434–2000`).
- **Проблемы, которые закрывает 0.5:**
  - LLM — не источник знаний, а стилист, но мягкие режимы/`small_talk` позволяют ей «дорисовывать»; эпистемический статус `know/suppose/unknown` не явный, а «в стиле» LLM;
  - зависимость от Ollama/VRAM (бюджет 8 GB VRAM / 32 GB RAM; роутер Saiga/Qwen выгружает/загружает модели);
  - промпты Saiga/Qwen, `LLMStylist.choose_model` (фактический «model_router»; отдельного класса `model_router` в коде нет), Ollama-клиент, `[llm]`, `--llm-stylist`, `requests` — инфраструктура, которая чистится;
  - 0.6 (`answer_trace`) не может встроиться в «текст LLM» — нужен **план ответа** (claims, epistemic status, использованные рёбра/узлы), в который трассировка встраивается.
- **Состояние после 0.4:** `Dialogue.turn` контракт стабилен; JSONL-логи schema v1 (`griga.trace.v1`, `logger.py:29,354–483`); `SessionMeta`/`TimeProvider`/`SessionRegistry`; `scope/origin` заполняются на всех точках; визуализатор live; baseline регрессии 25 — `09b0c2a9…`, `1347 passed / 6 skipped` на входе (6 skip — LLM log-replay в m46/m47_2/m48; после P4 они переписаны без локальных логов, итог — `0 skipped`, см. `23-stepa-def-05-01-decision.md`); Даша 18/6, «пользователь» 200/258.
- **Что уже есть для realizer:** `NodeType.CONSTRUCTION` в онтологии (`griga/graph/node.py:17`), но без использования; банк 175 конструкций/36 интентов (факт; см. `23-stepa-def-05-01-decision.md`) (`griga/speech/constructions.json`, `constructions.py`); `Generator` уже строит ответ из конструкций и активных узлов (без LLM); `Verifier` готов проверять любой текст; `Spreader` даёт `WorkingMemory`; `Dialogue._turn_body` — точка встраивания.
- **Ограничения фазы:** не сносить — надстраивать; никакого нового хардкода (конструкции/шаблоны — данные графа/банка, пороги — конфиг); `SessionMeta`/`TimeProvider` — параметры; логи не в граф (DEBT-104); бюджет 8 GB VRAM / 32 GB RAM; регрессия 25 не хуже baseline; Даша 18/6 и «пользователь» 200/258 не менять; `.env` не читается; `main`/`origin/main` = `985463a`; только русский MVP; Phase 2 не трогать.
- **Порядок:** realizer v0 + feature-flag + регрессия 25 → доказательство работоспособности → **отдельный шаг** удаления LLM. Не наоборот.

## 2. Решения (что фиксировать в ADR)

1. **Realizer v0 — символический план ответа и поверхностная реализация.**
   - Новые модули: `griga/speech/plan.py` (`EpistemicStatus`, `PlanClaim`, `ResponsePlan`, `PLAN_SCHEMA="griga.response_plan.v1"`), `griga/speech/construction_nodes.py`, `griga/speech/realizer.py` (`Realizer`, `epistemic_for`).
   - `Realizer.realize(result, memory, context, owner_id, turn_index)` получает банк конструкций из `construction`-узлов, вызывает `Generator.generate` (тот же рендер; тексты регрессии 25 = baseline) и строит `ResponsePlan` с `claims[]`: `subject/relation/object/label`, `epistemic`, `status/origin/scope/confidence`, `source_edge_id`, `source_node_ids`, `in_text`, `dropped_by_verifier`; `tone`/`effort` — резерв 0.6/Phase 2; `fallback` ∈ `{None, node_template, unknown}`.
   - Слоты заполняются активными узлами (`WorkingMemory`, `ActivatedNode`), утверждениями реплики и использованными узлами (`GeneratedResponse.used_node_ids`, новое `topic_node_id`); синтаксический каркас + лексика — из банка конструкций (данные), не из кода.
   - `Dialogue.turn(self, text: str) -> TurnResult` — контракт не меняется; `Dialogue.__init__` получает аддитивный `generator_backend`; `TurnResult`/`TurnSnapshot` — аддитивное поле `plan: ResponsePlan | None = None`.
2. **`construction`-узлы — в системном графе конструкций (in-memory), не в пользовательском графе/БД.**
   - `griga/speech/construction_nodes.py`: `load_construction_graph(path=None) -> KnowledgeGraph` (отдельный `KnowledgeGraph(MemoryStorage())`), узлы `Node(name=<id>, node_type=NodeType.CONSTRUCTION, owner_id=None, scope="global", origin="system", metadata={intent, template, graph_pattern, slots, weight, emotion, yes_no, label, user_only, greeting, bank_version, source:"constructions.json", order})`; `load_constructions_from_graph(graph) -> tuple[Construction,...]` (валидация как в `constructions.py`: id/intent/template/слоты/плейсхолдеры/relation/direction/weight); `sync_construction_nodes` — идемпотентно; `load_constructions_from_graph(load_construction_graph()) == load_constructions()`.
   - **Почему не в пользовательскую БД:** 175 глобальных узлов изменили бы «пользователь 200/258» и проверки 0.4/Даши, а также счётчики узлов в легаси-тестах; `NodeType.CONSTRUCTION`-узлы в пользовательском графе не создаются; опциональная выгрузка в отдельную БД/схему — вне 0.5.
   - Новых таблиц/DDL/миграций нет.
3. **Fallback — из данных графа, без хардкода в коде.**
   - Триггер: `Generator.generate` вернул `construction_id="fallback"` (`_FALLBACK_TEXT`), либо Verifier `allowed=False`/`partial_drop` с пустым текстом.
   - Цепочка: тема (`topic_node_id` → активный узел из реплики → `used_node_ids[0]`) → активное видимое ребро темы (out=`forward`, in=`reverse`; не weak/retracted/strange/quarantine/self) → `construction`-узел с тем же `graph_pattern.relation`/`direction` и слотами под `{X,Y}` → `Generator.render_slots(...)` (`fallback="node_template"`); нет ребра/конструкции → `construction`-узел интента `признать_незнание` (`unknown_topic` при теме / slotless `unknown_generic`; `fallback="unknown"`, claim `epistemic=unknown`); пустой/невалидный банк → `ValueError` на старте (fail-fast). Строк-шаблонов в `realizer.py` нет.
4. **Epistemic status — явно на каждый claim, правило по provenance/status/confidence.**
   - `EpistemicStatus = {know, suppose, unknown}` (`plan.py`); поле `PlanClaim.epistemic`; агрегаты `ResponsePlan.epistemic_counts`; в текст — только существующие hedge/ignorance-конструкции (`ответить_с_оговоркой`, `признать_незнание`), без маркеров в скобках.
   - Правило (пороги в `[epistemic] know_threshold=0.7, suppose_threshold=0.3`, не константы):
     - `unknown` — нет активного опорного ребра (незнание/уточнение/fallback) или `confidence < suppose_threshold`;
     - `know` — `status == confirmed` или `origin in {system, promoted}` или (`status == asserted`, `origin in {user, legacy}`, `source != "llm"`, `confidence >= know_threshold`);
     - `suppose` — остальные активные опорные claim'ы: `origin == inferred`, `source == "llm"` (никогда не `know`), `confidence` в `[suppose_threshold, know_threshold)`.
   - `confidence = edge.weight` (или `statement.confidence` без ребра); `unknown`/`—` claims не входят в белый список Verifier'а (`ResponsePlan.allowed_statements()`).
   - Закрывает «понимание (б)»: статус каждого утверждения явный в плане; `ResponsePlan` — фундамент 0.6 `answer_trace`.
5. **Verifier остаётся и проверяет realizer'а; `partial_drop` сохраняется.**
   - `Dialogue._realize`: `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=..., mode=None, stale_facts=())` — строгий режим; проверки: safety → язык (`ru`) → claims S-R-O/числа/stale/retracted/self (существующий `verify_facts`).
   - `partial_drop` (`_finalize_verification`, `verifier.py:1517–1578`) остаётся: hard-нарушения вырезаются по предложениям; `allowed=True, partial=True, reason="partial_drop", text=remaining, dropped_sentences`; realizer помечает claims `dropped_by_verifier=True` и берёт `verification.text`; пусто/`allowed=False` → fallback «не знаю»; логи `VERIFIER_RESULT`/`VERIFIER_DROP` без изменений.
   - `SOFT_MODES` остаются прямым API `Verifier` (существующие тесты), но в потоке `Dialogue` для realizer'а не используются; `_soft_mode` из `Dialogue` удаляется в P4.
6. **Feature-flag — конфиг `[generator] backend = "llm" | "realizer"`.**
   - `config.toml`: `[generator] backend = "llm"` в P1–P3 (переходный дефолт; легаси не ломается), после P4 — только `"realizer"`; `[epistemic]` пороги; `GeneratorConfig`/`EpistemicConfig` в `config.py`, валидация.
   - `Dialogue(..., generator_backend: str | None = None)` (явный override; приоритет над конфигом); `backend=="llm"` — прежний путь (LLM-стилист по `use_llm_stylist`/`--llm-stylist`); `backend=="realizer"` — realizer, LLM не создаётся/не вызывается (warning при `use_llm_stylist=True`).
   - P3: переходный CLI `--generator {llm,realizer}` в `chat`/`agent`; P4: `--llm-stylist` и `--generator` удаляются, остаётся только `[generator] backend = "realizer"`.
   - `Dialogue.turn` — без изменения контракта; легаси `Dialogue(graph, cfg)` без меты и `--text` не меняются.
7. **Удаление LLM — отдельным шагом P4 после гейта P3; что удаляется и что остаётся исторически.**
   - Удаляется: `griga/speech/stylist.py`; `LLMConfig`/`[llm]`/валидация; LLM-символы `dialogue.py` (`LLMStylist`, `SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_WHY_*`, `fact_coverage`, `_coverage_words`, `_lemma_in_text`, `use_llm_stylist`, `stylist`, `last_llm_*`, `_arbiter_allowed_facts`, `_stylize`, `_choose_response`, `_is_weak_property_ack`, `_stale_facts`, `_stale_fallback`, `_llm_context`, `_fact_line`, `_intent_hint`, `_soft_mode`, `_unknown_words_for_prompt`); экспорты `speech/__init__.py`; LLM-ветки `logger.py` (`LLM_PROMPT/MODEL/RAW_OUTPUT/RETRY/RETRY_OUTPUT/REJECTED/ARBITER`); `--llm-stylist` в `cli.py`/`agent.py`; `requests` из `requirements.txt` (единственное использование — `stylist.py:15`); LLM-упоминания в `interfaces/*.ps1`; тесты по перечню `11-0-5-contract.md` §9 (удалить/переписать); чистка имён/комментариев (`verifier.py` `llm_text`→`candidate_text` (22), `parser.py` внутренние `_LLM_*`→`_GENERATED_*`, комментарии в 8 файлах); `en`-ветки `relative_time.py` (только русский).
   - Остаётся исторически: `source="llm"` — метка perception-источника (ADR-046; `parser.py`, `verifier.py:1750`, тест метки) — белый список grep; `origin="llm"` в схеме 0.2 не существует (CHECK: `system/legacy/user/promoted/inferred`); `CHANGELOG.md`, `docs/adr/*`, `bug-reports/bug-*.md`/`README.md`, старые `logs/session_*` (не в git), `bug-reports/phase0-01/12-llm-traces.*` — не трогаются; живые доки (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP`) в 0.5 не правятся (зона пользователя/архитектора; перечень в `20-anton-report.md`, кандидат в 0.9).
   - grep-критерий: `git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml` → 0 строк вне белого списка (только `source="llm"` в `parser.py`/`verifier.py`/тесте perception-метки, ≤6 regex); машинно — `tests/test_0_5_no_llm.py`.
   - `llm` в `source`/`origin`: новых записей с LLM нет (LLM удалён); исторические данные не мигрируются и не удаляются; `LLM_*`-события в старых логах — исторические, новый логгер их не эмитит.
   - DEBT Phase 0.5: `DEBT-326` (гранулярность Верификатора), `DEBT-327` (`fact_coverage`/арбитр), `DEBT-329` (`unsupported` в `SOFT_MODES`) — закрываются в P4 с обоснованием; `docs/DEBT.md` — статус `closed` + причина.
8. **Только русский MVP.**
   - Новых `en`/`zh`-конструкций/шаблонов/заглушек нет; `constructions.json` — русские шаблоны; `relative_time.py` — удалить `_MONTHS_EN` и `en`-ветки `format_moment`; `zh`-ветка промпта уходит со `stylist.py`; `language.py` (`SUPPORTED_LANGUAGES=("ru","en","zh")`, алиасы, детектор) — это параметр языка сессии 0.4 (M41/M49) и детектор Verifier, не заглушка контента — сохраняется; Phase 2 (синонимы/мультиязычность) не трогаем.
9. **D-05 (ACL-legacy) — переносится в 0.9, не входит в 0.5.**
   - `KnowledgeGraph._is_user_context()` (`graph.py:382–386`) — ACL-03 активен только при `owner_id is not None`; легаси-контекст без владельца пишет в general в обход ACL (риск-митигация 0.2; `phase0-02/14-known-limitations.md:23–31`). Регрессия 25/baseline и ~1172 легаси-теста работают на `owner_id=None`; включение ACL в 0.5 сломает baseline и DoD. 0.5 не добавляет новых легаси-точек записи (realizer только читает; construction-узлы — системный граф; логи — не в граф). В 0.9 — перевод легаси-фикстур на `owner_id`/`MemoryStorage`, ACL по умолчанию, тест запрета записи в general без `owner_id`.
10. **`.env` — ручной шаг пользователя до P4.**
    - `.env` не читается и не цитируется. До P4 пользователь проверяет наличие `OLLAMA_HOST`, `GRIGA_OLLAMA_MODEL`, `GRIGA_OLLAMA_REASONING_MODEL`, `GRIGA_OLLAMA_URL`, `GRIGA_LLM_*` и иных LLM-переменных (без вывода значений в артефакты) и сообщает факт «чисто / были, удалены»; без подтверждения P4 не стартует. `.env.example` — только `GRIGA_DATABASE_URL`/`GRIGA_TEST_DATABASE_URL` (проверено).

## 3. Кто заполняет / кто читает / что при отсутствии

| Объект/поле | Кто заполняет | Кто читает | При отсутствии / дефолт |
|---|---|---|---|
| `PlanClaim.epistemic` | `Realizer.build_claims`/`epistemic_for` по ребру/утверждению | `ResponsePlan`, `Dialogue._realize`, `RESPONSE_PLAN`, 0.6 `answer_trace` | активного ребра нет/`confidence < suppose_threshold` → `unknown` |
| `ResponsePlan.claims` | `Realizer.build_claims` (факты реплики, активные рёбра между активными узлами, `used_node_ids`, незнание) | Verifier (`allowed_statements`), логи, `TurnResult.plan` | пустой tuple для ingest/restore; для realizer'а всегда есть claim (для незнания — `unknown`) |
| `ResponsePlan.tone`/`effort` | `Realizer.realize` (`parse.markers.emotion`; `max(1, generated.attempts)`) | 0.6/Phase 2 (резерв), логи | `tone=None`, `effort=1` |
| `ResponsePlan.fallback` | `Realizer.fallback`/`realize` | `Dialogue._realize`, логи `REALIZER_FALLBACK` | `None` — обычный ответ |
| `construction`-узлы | `load_construction_graph`/`sync_construction_nodes` из `constructions.json` | `Realizer`, тесты | банк пуст/невалиден → `ValueError` на старте |
| `[generator] backend` | `config.toml` / `Dialogue(generator_backend=)` / P3 `--generator` | `Dialogue.__init__`, `_turn_body` | до P4 без секции → `"llm"`; после P4 → `"realizer"`; неизвестное значение → `ValueError` |
| `[epistemic] know_threshold/suppose_threshold` | `config.toml` | `epistemic_for`, `build_claims` | 0.7/0.3; старые конфиги без секции → дефолты; `suppose > know` → `ValueError` |
| `[llm]` / `LLMConfig` | `config.toml` (до P4) | `Dialogue` (только `backend=="llm"`) | после P4 секция удалена; значение `"llm"`/`[llm]` → `ValueError` |
| `RESPONSE_PLAN` (лог) | `Dialogue._realize` → `SessionLogger`/`StructuredLogger` | `_sanitize_data`, отчёты/0.6 | при `include_text=false` — только счётчики (без имён/лемм/текста); `include_text=true` — полный план |
| `REALIZER_FALLBACK` (лог) | `Dialogue._realize`/`fallback` | `_sanitize_data` | нет fallback — события нет |
| `LLM_*`/`ARBITER` (лог) | только `backend=="llm"` до P4 | старые `logs/*.jsonl` (история) | после P4 не эмитятся; ветки санитайзера удалены; старые файлы не в git |
| `source="llm"` (perception) | `Verifier.verify_facts` (`parser.parse(text, source="llm")`) | `parser` (ADR-046), белый список grep | метка историческая, не LLM-инфраструктура |
| `origin="llm"` | — | — | в схеме 0.2 не существует (CHECK: system/legacy/user/promoted/inferred) |
| `.env` LLM-переменные | пользователь вручную до P4 | — | не читаем; без подтверждения P4 не стартует |

## 4. Рассмотренные альтернативы и почему отклонены

- **Удалить LLM сразу, потом делать realizer** — главный риск блока: регресс fluency без замены, регрессия 25/baseline ломаются, откат сложен. Отклонено; порядок P1→P2→P3 (гейт)→P4 обязателен.
- **Хранить `construction`-узлы в пользовательском графе/PostgreSQL** — 175 глобальных узлов меняют «пользователь 200/258», ломают проверки 0.4/Даши и счётчики ~1172 легаси-тестов; отдельная БД/схема — вне 0.5. Отклонено; выбран отдельный системный in-memory граф конструкций (`NodeType.CONSTRUCTION`, `scope=global`, `origin=system`).
- **Хардкодить шаблоны/конструкции в `realizer.py`** — противоречит «не хардкод» и цели «лексика из графа»; fallback-строки в коде запрещены. Отклонено; всё — из `construction`-узлов/`constructions.json`, проверяется тестом.
- **Оставить LLM-стилист как опциональный `backend="llm"` навсегда** — зависимость от Ollama/VRAM и «дорисовывание» сохраняются, grep не пустой, 0.6 не получает план. Отклонено; `"llm"` только переходный до P4, затем удаляется.
- **Удалить `SOFT_MODES`/`partial_drop` из Verifier** — ломает существующие verifier-тесты и защиту от галлюцинаций; для realizer'а достаточно строгого режима. Отклонено; `partial_drop` сохранён, soft modes — прямой API.
- **Считать `fact_coverage`/арбитр частью 0.5-функционала** — арбитр сравнивает symbolic vs LLM; при отсутствии LLM не нужен. Отклонено; удаляется в P4 (`DEBT-327` closed).
- **Убрать `language.py` en/zh-коды и язык-параметр сессии** — ломает M41/M49, `UserDirectory.set_language`, CLI `--language`, `test_m41_language.py`/`test_m49_language_profile.py`; это параметр, не заглушка. Отклонено; убираем только `en`-ветки `relative_time.py` и `zh`-промпт (со стилистом).
- **Включить ACL по умолчанию (D-05) в 0.5** — ломает регрессию 25 (легаси `owner_id=None`), baseline и ~1172 теста, смешивает два блока. Отклонено; D-05 → 0.9.
- **Переписать/перегенерировать baseline 0.1 под realizer** — запрещено условиями блока; baseline — снимок v0.10.1. Отклонено; realizer сохраняет тексты (общий `Generator`), baseline не перезаписывается, `--check OK`.
- **Писать `llm`-тексты/имена в новые логи по умолчанию** — противоречит приватности 0.4 (`include_text=false`) и 0.5; `RESPONSE_PLAN` по умолчанию только счётчики. Отклонено.
- **Оставить `LLM_PROMPT`/`LLM_RAW_OUTPUT` в новом логгере «на всякий случай»** — grep не пустой, мёртвые ветки; история остаётся в старых файлах `logs/` (не в git). Отклонено; ветки удаляются в P4.

## 5. Последствия и ограничения (для раздела ADR)

- Новых таблиц/DDL/миграций нет; `nodes`/`edges`/`graph_events` 0.2–0.4 не меняются; `migrate_0_2.py --check` OK; 175 `construction`-узлов — только в системном in-memory графе (не в PostgreSQL), поэтому Даша 18/6 (5 `user`, 1 `session`; рёбра 4 legacy + 2 user origin) и «пользователь» 200/258 не меняются.
- LLM-зависимость (Ollama/VRAM) снимается в P4; `requests` удаляется; новых зависимостей нет. Realizer не добавляет VRAM/сеть.
- Осознанная просадка fluency относительно LLM-режима принята ради фактологии; относительно baseline 0.1 (символический `Generator`) тексты 25 реплик совпадают (realizer использует общий рендер), `capture_regression_baseline.py --check` → `CHECK OK` без перезаписи baseline.
- Эпистемический статус `know/suppose/unknown` — в плане ответа; в текст — через существующие hedge/ignorance-конструкции; 0.6 `answer_trace` встраивается в `ResponsePlan`/`RESPONSE_PLAN` без изменения контракта `Dialogue.turn`.
- `partial_drop` сохранён; при вырезании предложений realizer помечает claims `dropped_by_verifier` и использует уцелевший текст; пусто/отказ → fallback «не знаю» из банка; защита от галлюцинаций не ослаблена.
- Удаление LLM: `source="llm"` остаётся исторической меткой perception-источника (белый список grep); `origin="llm"` в схеме 0.2 отсутствует; старые `logs/*` и `CHANGELOG`/ADR/bug-reports не меняются; живые доки (`README/USAGE/ARCHITECTURE/…`) устаревают — не правятся в 0.5 (зона пользователя; кандидат в 0.9), перечень — в `20-anton-report.md`.
- D-05 (ACL-legacy) переносится в 0.9: риск легаси-пути без `owner_id` остаётся известным (0.5 его не усугубляет); фиксация — в этом входе/`10-stepa-plan.md` §7/`docs/DEBT.md`.
- `.env` не читался; ручная проверка пользователя до P4 (без вывода значений) — обязательное условие P4.
- Только русский MVP: `en`/`zh`-конструкций/заглушек нет; `language.py` коды — параметр сессии; Phase 2 не тронут.
- DEBT: `DEBT-326`, `DEBT-327`, `DEBT-329` закрываются в P4; `DEBT-101/014/015/016` и пр. — не в 0.5.
- Регрессия 25: `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline (`09b0c2a9…`); `30-regression-realizer.json`; baseline 0.1 не перезаписан; `pytest` после P4 — `0 failed`, `0 skipped` (6 прежних skip-тестов — LLM log-replay в m46/m47_2/m48, переписаны без локальных логов; не-LLM skip нет; факт P4 — `1285 passed`; точная арифметика — в `20` §5.1 / `22` §4; `DEF-05-01` — `23-stepa-def-05-01-decision.md`); `[pg]` — 7 passed или явный skip (не PASS).
- `Dialogue.turn` и легаси-режим (`Dialogue` без меты, `--text`, `Channel.TEST`, нулевой бюджет) не сломаны; feature-flag до P4 обратим (`backend="llm"` — точное прежнее поведение).

## 6. Что пользователю перенести в ADR (минимальный каркас)

1. Заголовок/дата/статус (предложено) и контекст (из §1).
2. Решение (§2, пункты 1–10) — можно дословно/сжато; при желании — два подраздела: «Realizer v0 и epistemic status» и «Удаление LLM; исторические остатки; D-05; `.env`».
3. Таблица «кто заполняет/кто читает/при отсутствии» (§3) — как приложение.
4. Альтернативы (§4) кратко.
5. Последствия/ограничения (§5).
6. Ссылки: `11-0-5-contract.md`, `10-stepa-plan.md`, `13-dasha-requirements.md`, `bug-reports/phase0-01/12-llm-traces.md`, `13-debt-triage.md`, `14-regression-baseline.json`, `phase0-02/14-known-limitations.md` (D-05), `phase0-04/11-0-4-contract.md`, `phase0-04/12-adr-input.md`.
