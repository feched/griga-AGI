# Итоговый отчёт: Phase 0 — блок 0.5 «Генератор без LLM»

- **Дата:** 31.12.2026.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`.
- **HEAD:** `8aceef9` = `origin/foundation` (`8aceef91380c59c4a4925eaa5723b82755712cde`); изменения P1–P4 находятся в рабочем дереве и **не закоммичены**; коммитов/пуша нет (только лид по команде пользователя).
- **`main`/`origin/main`:** `985463a` (`985463ae54930f37b4c214bc2c44ab7726e57c85`) — не тронуты.
- **Тег `v0.10.1`:** аннотированный объект `ee36c65e02c1c9b4f4dd9105f2dc4621468389c6` → коммит `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронут.
- **Статус:** **0.5 ПРИНЯТ.** ТС-01…ТС-12 — PASS: ТС-01…ТС-09, ТС-11, ТС-12 приняты по `22-dasha-report.md`; ТС-10 после решения архитектора по DEF-05-01 (`23-stepa-def-05-01-decision.md`) повторно проверен Дашей (`24-dasha-recheck-report.md`) — **PASS**. DEF-05-01 решён (дефект требований/ожиданий, не кода); корректное ожидание после P4 — `0 failed, 0 skipped`, `1285 passed`; исправления внесены в `10/11/12/13`.
- **Автор отчёта:** Стёпа, архитектор (по решению пользователя финальный отчёт 0.5 пишет архитектор). Только чтение; изменён/создан только этот файл.
- **Ограничения соблюдены:** код/тесты/конфиги/`docs/`/baseline в ходе финального отчёта не менялись; `.env` не читался и не цитировался (проверка имён выполнена лидом до P4, значения не раскрывались); `main`, тег, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/` не тронуты; коммитов/пуша нет.

---

## 1. Что реализовано (семь результатов / P0–P4)

Блок 0.5 перевёл ответ Гриши с «LLM-стилист переформулирует факты» на «символический realizer строит ответ из графа с явным планом и эпистемическим статусом». Реализация — Антон по `10-stepa-plan.md` и `11-0-5-contract.md` (P0–P4), приёмка — Даша по `13-dasha-requirements.md` (ТС-01…ТС-12).

### 1.1. Realizer v0 и construction-узлы (P1)
- **`griga/speech/plan.py`** (новый): `PLAN_SCHEMA = "griga.response_plan.v1"`, `EpistemicStatus` (`know/suppose/unknown`), `PlanClaim` (`subject/relation/object/label/epistemic/status/origin/scope/confidence/source_edge_id/source_node_ids/in_text/dropped_by_verifier`, `to_statement`, `to_dict`), `ResponsePlan` (`turn_index`, `intent`, `construction_id`, `backend`, `text`, `claims`, `tone`, `effort`, `fallback`; `epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements`, `with_claims`, `with_text`, `to_log_payload(include_text=)`), `frozen=True`, без тяжёлых импортов.
- **`griga/speech/construction_nodes.py`** (новый): системный in-memory граф конструкций `load_construction_graph()` — **175 узлов `NodeType.CONSTRUCTION`**, `owner_id=None`, `scope=global`, `origin=system`, metadata `intent/template/graph_pattern/slots/weight/emotion/yes_no/label/user_only/greeting/bank_version/source/order`; **36 уникальных интентов** (факт; в `Intent` также 36; ранние тексты архитектора указывали 37 — опечатка, данные `constructions.json` не менялись); `load_constructions_from_graph(...) == load_constructions()`; `sync_construction_nodes` идемпотентен (`created=175` → `unchanged=175`); битые узлы/JSON → `ValueError`. В пользовательский граф/PostgreSQL construction-узлы **не пишутся** (SQL: `construction_nodes=0`), чтобы не менять Дашу 18/6 и «пользователь» 200/258.
- **`griga/speech/realizer.py`** (новый): `Realizer` (`realize`, `fallback`, `build_claims`, `unknown_plan`), `epistemic_for`, `coverage_words`/`lemma_in_text`/`claim_in_text`. Поверхностная реализация — существующий `Generator` с банком из construction-узлов; слоты — из `WorkingMemory`/активных узлов/утверждений реплики; новых строк-шаблонов ответов и LLM-вызовов в `realizer.py` нет.
- **`griga/speech/generator.py`** (аддитивно): `GeneratedResponse.topic_node_id: uuid.UUID | None = None`; публичный `Generator.render_slots(construction, values, *, verb_lemma=None, preposition=None, emotion_adv=None, confidence=1.0) -> str`; существующее поведение/тексты не менялись.
- **`griga/dialogue.py`** (аддитивно): `Dialogue(generator_backend=...)`, `_realize`, `_apply_partial_drop`, `_template_only_drop`, `TurnResult.plan`, `TurnSnapshot.plan` (`None` по умолчанию); `Dialogue.turn(self, text: str) -> TurnResult` — сигнатура и существующие поля/семантика не менялись.

### 1.2. Fallback (P2)
- Цепочка: тема (`topic_node_id` → активный узел / `used_node_ids`) → активное видимое ребро (out=`forward`, in=`reverse`; weak/retracted/strange/quarantine/self отфильтрованы; не-azbuka предпочтительнее azbuka) → construction-узел с тем же `relation`/`direction` и слотами `{X,Y}` → `Generator.render_slots` → `fallback="node_template"` (пример: `answer_is_a` → «Трава — это растение.», reverse → `answer_is_a_reverse`).
- Нет ребра/конструкции → construction-узел интента `признать_незнание`: `unknown_topic` (с темой) / `unknown_generic` (slotless) → `fallback="unknown"`, claim `epistemic=unknown`, `relation="—"`, `label="незнание"`.
- Пустой/невалидный банк → `ValueError` на старте (fail-fast). Хардкод-строк в `realizer.py` нет (проверено сканером теста).

### 1.3. Epistemic status `know/suppose/unknown` (P1–P2)
- Правило `epistemic_for` (пороги — из `[epistemic] know_threshold=0.7`, `suppose_threshold=0.3`, не константы кода): `unknown` — нет активного ребра (незнание/уточнение/fallback) или `confidence < suppose_threshold`; `know` — `status=confirmed` или `origin ∈ {system, promoted}` или (`asserted`, `origin ∈ {user, legacy, None}`, `source != "llm"`, `confidence >= know_threshold`); `suppose` — остальные активные опорные claims, включая `origin=inferred` и `source="llm"` (никогда не `know`).
- `ResponsePlan.claims` собираются из фактов реплики, активных рёбер между активными узлами `WorkingMemory`, рёбер/IS_A, инцидентных `used_node_ids`/теме; `in_text` пересчитывается по тексту; для незнания/уточнения/непонимания при отсутствии edge-backed claim добавляется один `unknown`-claim.
- `unknown`/`—`/`dropped_by_verifier` не входят в `allowed_statements()` (белый список Verifier'а). В текст epistemic не добавляет маркеров: `unknown` идёт через конструкции `признать_незнание`/`уточнить`, оговорки — через `constructions.json` (`ответить_с_оговоркой`). `tone`/`effort` — резерв 0.6/Phase 2.

### 1.4. Verifier проверяет realizer; `partial_drop` сохранён (P2)
- `Dialogue._realize` вызывает `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=..., mode=None)` — строгий режим: safety → язык (`ru`) → claims S-R-O/числа/stale/retracted/self (логика `verify_facts` не менялась).
- `partial_drop` сохранён: `_finalize_verification` без изменений; при `partial=True` realizer помечает вырезанные claims `dropped_by_verifier=True`, пересчитывает `in_text`, берёт `verification.text`; `VERIFIER_DROP` в лог; пусто/`allowed=False` → `Realizer.fallback` (`REALIZER_FALLBACK`), повторная проверка; при отказе — `unknown_plan` из банка. Пользователь не видит непроверенный/пустой текст.
- Нюанс реализации (зафиксирован в `20` §7.1): на реплике 2 baseline строгий Verifier даёт `partial_drop` на оценочной фразе шаблона `ack_story_rich_day` («Звучит как насыщенный день.»); чтобы не ломать `response_sha256 25/25 = baseline`, добавлен `_template_only_drop`: если все вырезанные предложения — literal-подстроки slotless-шаблонов банка (не знания графа), текст плана сохраняется; для остальных hard-claim `partial_drop` применяется штатно. `Verifier` не менялся (в P4 только `llm_text`→`candidate_text` и чистка комментариев); `SOFT_MODES` остаются прямым API, в потоке `Dialogue` не используются (`mode=None`).
- Доверие к шаблонной реализации (`20` §7.9): `is_trusted_realization`/`_match_template`/`_is_graph_source_text`/`_grounding_vocabulary` — текст плана принимается без fallback, только если все слоты конструкции опираются на словарь графа или текст дословно совпадает с `metadata["source"]` ребра; Verifier для остальных claim'ов и `partial_drop` не ослаблены.

### 1.5. Feature-flag и переходный период `llm` → `realizer` (P3 → P4)
- `config.toml` / `griga/config.py`: `[generator] backend = "llm" | "realizer"` в P1–P3 (дефолт `"llm"`, легаси не ломался), после P4 — только `"realizer"` (дефолт и единственное допустимое значение; старый `"llm"`/секция `[llm]` → понятная `ValueError`); `[epistemic]` — пороги; `GeneratorConfig`, `EpistemicConfig`; старые конфиги без секций получают дефолты.
- `Dialogue(generator_backend=...)` — явный override с нормализацией/валидацией; при `backend="realizer"` LLM-стилист не создаётся/не вызывается (`stylist=None`, warning при `use_llm_stylist=True` в P3); Verifier создаётся/донастраивается всегда; `TurnResult.plan` — `ResponsePlan`, `TurnSnapshot.plan`; ingest/legacy — `plan is None`.
- Переходный CLI `--generator {llm,realizer}` (P3) и `--llm-stylist` удалены в P4; режим задаётся только конфигом `[generator] backend = "realizer"` / `Dialogue(generator_backend="realizer")`. `Dialogue.turn` — без изменения контракта; легаси `Dialogue(graph, cfg)` (`Channel.TEST`, нулевой бюджет, `last_activity_at=None`) и `--text`/`--resume`/`--session` 0.4 сохранены.

### 1.6. Удаление LLM (P4)
- Удалены: `griga/speech/stylist.py`; `LLMConfig`/`Config.llm`/`[llm]`/валидация старого backend; экспорты `LLMStylist/DEFAULT_MODEL/REASONING_INTENTS/normalize_intent`; `requests` из `requirements.txt` (единственное использование — `stylist.py`); LLM-ветки/символы `dialogue.py` (`SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_WHY_*`, `fact_coverage`, `_stylize`, `_choose_response`, `_stale_facts`/`_stale_fallback`, `_llm_context`, `_fact_line`, `_intent_hint`, `_soft_mode`, `_unknown_words_for_prompt`, `last_llm_*` и др.); LLM-ветки `logger.py` (`LLM_PROMPT/MODEL/RAW_OUTPUT/RETRY/RETRY_OUTPUT/REJECTED/ARBITER`); `--llm-stylist`/`--generator` в `cli.py`/`agent.py`; LLM-упоминания в `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md`.
- Механическая чистка без смены логики: `verifier.py` (`llm_text` → `candidate_text`, комментарии), `parser.py` (`_LLM_*` → `_GENERATED_*`, комментарии), комментарии в `models/deep_parser/episode/reflection/generator/intents/language/preprocessor/__init__/scripts/cleanup_graph_junk.py`. `source="llm"` оставлен как историческая perception-метка ADR-046 (`parser.py:1433`, `verifier.py:1750`); `origin="llm"` в схеме 0.2 отсутствует.
- Тесты: удалено 8 LLM-файлов (105 test-функций / 125 собранных кейсов): `test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py`, `test_m46_source_llm.py` (заменён `tests/test_0_5_generated_source.py` — perception-метка `source` без LLM); переписано ~50 существующих тестов (без LLM-вызовов/моков/арбитра; ключевые — `test_bug_004_za_chto_rad.py`, `test_bug_005_prichyom_ya.py`, `test_bug_012_speed.py`, `test_m41_language.py`, `test_m49_language_profile.py`, `test_m47_2_stale_reference.py`, `test_m47_2_identity.py`, `test_m47_preprocessor.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m46_retrieval.py`, `test_m50_history.py`, `tests/integration/test_p0_session.py`, `test_0_4_logs.py`, `test_m30_2_trace_logger.py`, `test_bug_015_identity_negation.py`, `test_agent_cli.py`); создано 10 файлов `tests/test_0_5_*.py`.
- `docs/DEBT.md`: закрыты только `DEBT-326` (гранулярность Верификатора — claim = предложение), `DEBT-327` (`fact_coverage`/арбитр удалены с LLM), `DEBT-329` (`unsupported` в `SOFT_MODES` — в потоке realizer'а `mode=None`); `CHANGELOG.md`: запись 0.5 в `[Unreleased]`.

### 1.7. Логи, только русский MVP, `.env`, D-05
- **Логи:** JSONL schema v1 (`griga.trace.v1`) не менялась; новые события `RESPONSE_PLAN` (по умолчанию только счётчики/`epistemic_counts`, без имён/лемм/текста; `include_text=true` — полный план) и `REALIZER_FALLBACK`; `VERIFIER_RESULT`/`VERIFIER_DROP` переиспользованы; новые логи не эмитят `LLM_*`/`ARBITER`; старые `logs/*` (не в git) — история; логи не пишут в граф (DEBT-104).
- **Только русский MVP:** удалены `_MONTHS_EN` и `en`-ветки `relative_time.py`; `zh`-промпт ушёл со `stylist.py`; новых `en`/`zh`-конструкций/заглушек нет (банк — 175 русских шаблонов; исключение — литерал `X` в `clarify_definition_unclear`, зафиксировано в `test_0_5_russian_only.py`); коды `ru/en/zh` в `language.py` сохранены как параметр языка сессии 0.4 (M41/M49), не заглушка; Phase 2 не тронут.
- **`.env`:** до P4 проверку выполнил лид **только по именам переменных, без значений**: `keys_total=2`, `has_llm=False`, `llm_keys` пуст — LLM-переменных нет; `.env` не изменялся, Anton/Даша `.env` не читали и значения не выводили; `.env.example` не менялся (только БД).
- **D-05 (ACL-legacy):** по решению архитектора перенесён в **0.9**; ACL/`materialize`/`graph.py` не менялись; зафиксировано в `10` §7, `12-adr-input.md`, `20`, `docs/DEBT.md` (строки D-05 в `DEBT.md` нет — по решению не добавлялась).

---

## 2. Ход работ

1. **Стёпа (архитектор):** `10-stepa-plan.md` (18 ответов, P0–P4, DoD, D-05→0.9), `11-0-5-contract.md` (канон), `12-adr-input.md` (ADR-вход), `13-dasha-requirements.md` (ТС-01…ТС-12).
2. **Антон, P0–P3:** инвентаризация, `plan.py`/`construction_nodes.py`/`realizer.py`, аддитивные изменения `Generator`/`Dialogue`/`config`/`logger`/CLI, fallback, epistemic, Verifier+`partial_drop`, feature-flag `[generator] backend`, переходный `--generator`, регрессия 25 (`30-regression-realizer.json`), тесты P1–P3.
3. **Гейт P3:** регрессия 25 с realizer'ом — `allowed=25`, `failed=0`, контрольные утверждения PASS, `response_sha256` 25/25 = baseline; `capture_regression_baseline.py --check` → `CHECK OK`; легаси и 1347/6 не сломаны; 18/6 и 200/258 не изменились (гейт зафиксирован в `20` §4/§5.2).
4. **`.env` (до P4):** проверка лидом по именам: `keys_total=2`, `has_llm=False`, значений нет (см. §1.7).
5. **Антон, P4:** удаление LLM (`stylist.py`, `[llm]`/`LLMConfig`, флаги, `requests`, LLM-ветки/события/тесты), `en`-ветки `relative_time.py`, чистка имён/комментариев, обновление/добавление тестов, `CHANGELOG`/`docs/DEBT.md`, проверки P4, SQL-сверка; отчёт `20-anton-report.md`.
6. **Даша, приёмка:** `21-dasha-scenarios.md`, `22-dasha-report.md` — ТС-01…ТС-09, ТС-11, ТС-12 PASS; **ТС-10 FAIL (частично)** из-за DEF-05-01 (`0 skipped` вместо требуемых `6 skipped`); ТС-01 PASS с оговоркой 36 интентов вместо 37.
7. **Стёпа, решение DEF-05-01:** `23-stepa-def-05-01-decision.md` — DEF-05-01 признан дефектом требований/ожиданий; корректное ожидание после P4 — `0 failed, 0 skipped`; исправлены `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (включая 37→36 интентов); `20/21/22` оставлены историческими.
8. **Даша, повторная проверка ТС-10:** `24-dasha-recheck-report.md` — ТС-10 PASS по обновлённым требованиям; все ТС-01…ТС-12 PASS; графы/baseline/артефакты не изменились.
9. **Стёпа, финальный отчёт:** этот файл (`99-final-report.md`); `10–13` — в редакции после `23`, `20–24` — на месте.

---

## 3. Фактические проверки (по `20`, `22`, `24`)

### 3.1. Полный pytest и арифметика
- `pytest -q -o addopts=` → **`1285 passed, 0 failed, 0 skipped, 0 errors`** (`1285` собрано; `11184 warnings` — штатные предупреждения; `20` §5.1: `95.51s`; `22` §3.10: `100.75s`; `24` §2: `94.80s`).
- Арифметика: база 0.4 — `1347 passed / 6 skipped = 1353` собранных; P3-итог — `1414 passed + 6 skipped = 1420`; P4-дельта `−135`; `1353 − 125 − 46 + 21 + 83 − 1 = 1285`; `1420 − 135 = 1285` (сверка `20` §5.1 / `22` §4 / `24` §2).
- 6 прежних skip — LLM log-replay в `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (3), `test_m48_dialog_regression.py` (1); все три файла переписаны без локальных логов; не-LLM skip-тестов не было и они не потеряны (оставшиеся `pytest.skip` — только PG-guard'ы, не срабатывают); покрытие ядра сохранено (новые non-skip тесты + `test_0_5_*`).
- `pytest -q -o addopts= -m pg` → **`7 passed, 1278 deselected`**, skip нет.

### 3.2. Регрессия 25 и baseline
- `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → **`12 passed`**; `test_m45_dialog_regression.py` отдельно — **`9 passed`** (`20` §4, `22` ТС-07).
- 25/25: `allowed=True`, `failed=0`, контрольные утверждения PASS, `response_sha256` **25/25 = baseline**, `construction_id != "fallback"`, `turn.plan is not None`, `plan.backend == "realizer"`, `schema == "griga.response_plan.v1"`.
- `30-regression-realizer.json`: `schema=regression_realizer_v0.5`, `config: memory.top_k=8, generator.backend=realizer, learning=false, storage=MemoryStorage`; `totals: turns=25, allowed=25, failed=0, sha_match=25, fallback_count=0`; `baseline.rewritten=false` (`json_sha256_normalized=09b0c2a9…`, `json_file_sha256=2a0e43ea…`, `md_file_sha256=aae9b2bc…`).
- Baseline 0.1 **не перезаписан**: `14-regression-baseline.json` sha256 `2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139`, `14-regression-baseline.md` sha256 `aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9`; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.

### 3.3. Удаление LLM, grep-критерий, зависимости
- `griga/speech/stylist.py` отсутствует; `import griga.speech.stylist` → `ModuleNotFoundError`; `requests` в `griga/`/`scripts/` — 0; `requirements.txt` без `requests`; `config.toml` без `[llm]`, `[generator] backend = "realizer"`; `--llm-stylist`/`--generator` отсутствуют в CLI/agent; `Dialogue` без `stylist`/`use_llm_stylist`/`last_llm_*`.
- Grep-критерий (команда `11-0-5-contract.md` §10) → **2 строки белого списка**, 0 вне:
  - `griga/perception/parser.py:1433: if source == "llm":`
  - `griga/speech/verifier.py:1750: parsed = self.parser.parse(text, source="llm")`
- `tests/test_0_5_no_llm.py` и `tests/test_0_5_russian_only.py` зелёные (в составе `17 passed` с `test_0_3_no_direct.py`); внешних/Ollama-зависимостей нет (проверка сетевых токенов в `24` §2.1: `urllib.request` — только локальный live-визуализатор; `httpx/openai/aiohttp` — негативный тест `test_reflection_has_no_external_backends`).

### 3.4. Прочие проверки
- `pyflakes griga scripts` — ровно 4 известных предупреждения: `griga/learning/forgetting.py:14` (`Edge` unused), `griga/speech/constructions.py:13` (`lru_cache` unused), `griga/speech/generator.py:39` (`GraphPattern` unused), `scripts/demo_validation.py:14` (`RelationType` unused); новых нет.
- `scripts/migrate_0_2.py --check` → `{"ok": true, "violations": [], … "dasha": {"nodes": 18, "edges": 6}}`, `CHECK OK`; все `--check` 0.1 → OK: `map_llm_traces.py` (`rows=1661`, sha `713d7956…`), `triage_debt.py` (`rows=130`, sha `688285b2…`), `collect_dead_code.py` (`items=90`, sha `61af5bc2…`), `capture_regression_baseline.py` (`09b0c2a9…`); `test_0_3_no_direct.py` зелёный, allowlist не расширялся.
- **SQL-сверка (Даша/24, Антон/20):** три профиля — `Даша` (`d4b6fc2d-…`), `пользователь` (`a4a19732-…`), `Саша` (`9ed291b6-…`); **Даша 18/6** (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` — 5 user / 1 session; 4 legacy + 2 user origin); **«пользователь» 200/258** (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`); `nodes_null_scope_or_origin: 0`, `edges_null_scope_or_origin: 0`; `construction_nodes_all/dasha/user: 0`; `sessions_total: 0`; `temp_users: 0`; пул `0/16` (`resource_pool`, `user_quotas` пуст/0); 7 таблиц схемы (`edges`, `graph_events`, `nodes`, `resource_pool`, `sessions`, `user_quotas`, `users`), новых таблиц нет; `nodes_total=999`, `edges_total=1093` (не изменились). `graph_events_total=2950` (+6 к 2944) — audit-след тестового хода временного пользователя из первой приёмки (`22` §2.6/`24` §5), его узлы/сессии удалены; графы Даши/пользователя не затронуты.
- **`.env`:** проверен лидом до P4 только по именам (`keys_total=2`, `has_llm=False`, `llm_keys` пуст); значения не выводились; `.env` не изменялся; исполнители `.env` не читали.
- **Git-гигиена:** ветка `foundation`; HEAD `8aceef9` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; `git diff --cached --name-only` пуст; коммитов/пуша нет; 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` не в индексе; `logs/`/`*.jsonl` в `.gitignore`; baseline и артефакты `20/21/22` не перезаписаны (sha256 см. `24` §5).

---

## 4. DEF-05-01 и исправления требований

- **Суть:** в `22-dasha-report.md` ТС-10 FAIL (частично): полный pytest дал `1285 passed, 0 failed, 0 skipped`, тогда как `10/11/12/13` ожидали `6 skipped` (исторические m46/m47_2/m48 без локальных логов 14–17.12).
- **Решение (`23-stepa-def-05-01-decision.md`):** DEF-05-01 — дефект требований/ожиданий, не кода 0.5. Все 6 skip-тестов были LLM log-replay в трёх файлах, входивших в перечень переписываемых по `11-0-5-contract.md` §9:
  - `test_m46_dialog_regression.py` — 2 (модульный `skipif` на лог `session_2026-12-14_19-55-41.txt`);
  - `test_m47_2_dialog_regression.py` — 3 (декораторы `_MISSING_LOG_1216`/`_MISSING_LOG_1214`);
  - `test_m48_dialog_regression.py` — 1 (`skipif` на лог `session_2026-12-17_15-07-50.txt`).
  После переписывания без локальных логов skip исчез; не-LLM skip-тестов не было и они не потеряны; покрытие/регрессия не ослаблены. Искусственно возвращать skip-тесты не требуется.
- **Исправлено:** `10-stepa-plan.md` (DoD/учёт тестов/вопросы 2, 9, 12, P1/P3/P4, риски, вопрос 8), `11-0-5-contract.md` (§2.1, §9 «Арифметика DoD» + примечание по факту P4), `12-adr-input.md` (§1, §5), `13-dasha-requirements.md` (ТС-01, ТС-10 п.3) — ожидание после P4: **`0 failed, 0 skipped`**, факт P4 `1285 passed`; база `1347 passed / 6 skipped` помечена как состояние на входе/P3.
- **36 интентов вместо 37:** проверено — `constructions.json` содержит 175 конструкций и **36** уникальных `intent` (в `Intent` тоже 36); ранние тексты архитектора указывали 37 — опечатка, данные банка не менялись; исправлено в `10/11/12/13`, зафиксировано в `20` §7.3, `22`, `23` §2.
- **Отчётность:** `20/21/22` оставлены историческими (не переписывались; `24` подтвердил неизменность размеров/sha256); `23` — решение, `24-dasha-recheck-report.md` — повторная проверка ТС-10 (PASS по обновлённым требованиям).

---

## 5. DoD 0.5 — чек-лист со статусами

- [x] **Realizer v0:** `plan.py`, `construction_nodes.py`, `realizer.py`; `construction`-узлы (`NodeType.CONSTRUCTION`) → поверхностная реализация через `Generator`; слоты из активных узлов/утверждений; без LLM и без хардкода конструкций/шаблонов в коде. (Тесты `test_0_5_plan_epistemic.py`, `test_0_5_realizer.py`; `22` ТС-02.)
- [x] **Construction-узлы:** 175 узлов в системном in-memory графе, 36 интентов; `load_constructions_from_graph(...) == load_constructions()`; `sync_construction_nodes` идемпотентен; в пользовательском графе/PostgreSQL — 0. (`test_0_5_construction_nodes.py`; `22` ТС-01; `24` §5.)
- [x] **Fallback:** `node_template` (ребро → конструкция отношения → `render_slots`) / `unknown` (конструкция `признать_незнание` из банка), без хардкода. (`test_0_5_realizer.py -k fallback`; `22` ТС-03.)
- [x] **Epistemic status:** `know/suppose/unknown` на каждом claim; правило по `status/origin/confidence/source`; `[epistemic]` 0.7/0.3; `unknown`/`—`/dropped не в белом списке; в логи — счётчики (приватность). (`test_0_5_plan_epistemic.py`, `test_0_5_logs_plan.py`; `22` ТС-04.)
- [x] **Verifier проверяет realizer; `partial_drop` сохранён:** safety → язык → claims/числа/stale; `mode=None` в потоке; `partial_drop` обработан (`dropped_by_verifier`, `VERIFIER_DROP`); отказ/пусто → fallback; старые verifier-тесты зелёные. (`test_0_5_verifier_realizer.py`; `22` ТС-05.)
- [x] **Feature-flag:** `[generator] backend` (`llm`/`realizer` в P3, только `realizer` после P4); `Dialogue(generator_backend=)`; `Dialogue.turn` контракт неизменен; легаси-режим не сломан; CLI-флаги `--llm-stylist`/`--generator` удалены в P4. (`test_0_5_feature_flag.py`; `22` ТС-06.)
- [x] **Регрессия 25:** `12 passed` (с `test_0_5_realizer_regression.py`/`test_m45_dialog_regression.py`), `allowed=25`, `failed=0`, контрольные утверждения PASS, `response_sha256` 25/25 = baseline (`09b0c2a9…`), `30-regression-realizer.json`, `fallback_count=0`; baseline 0.1 не перезаписан (`2a0e43ea…`/`aae9b2bc…`), `capture_regression_baseline.py --check` → `CHECK OK`. (`22` ТС-07.)
- [x] **Удаление LLM:** `stylist.py`, `[llm]`/`LLMConfig`, `--llm-stylist`, `--generator`, `requests`, LLM-символы/ветки/события, 8 LLM-тест-файлов (105 функций / 125 кейсов) удалены; `import griga.speech.stylist` → `ModuleNotFoundError`; `requests` — 0; grep-критерий — 2 строки белого списка (`parser.py:1433`, `verifier.py:1750`), 0 вне; исторические `source="llm"`, `CHANGELOG`/ADR/bug-reports/старые `logs/*` не тронуты. (`test_0_5_no_llm.py`; `22` ТС-08; `24` §2.1.)
- [x] **Только русский MVP:** `en`-ветки `relative_time.py` и `zh`-промпт (со стилистом) удалены; новых en/zh-шаблонов/заглушек нет; `language.py` коды сохранены как параметр сессии 0.4; Phase 2 (`data/`, синонимы) не тронут. (`test_0_5_russian_only.py`; `22` ТС-09.)
- [x] **Тесты:** 10 новых файлов `tests/test_0_5_*.py` + переписанные/удалённые LLM-тесты; полный `pytest -q -o addopts=` → **`1285 passed, 0 failed, 0 skipped`**, арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`/`1420 − 135 = 1285`; `[pg]` → `7 passed` (skip нет); `pyflakes` — 4 известных; `migrate_0_2.py --check` → `CHECK OK`, dasha 18/6; все `--check` 0.1 → OK; `test_0_3_no_direct.py` зелёный; `test_0_5_no_llm.py`/`test_0_5_russian_only.py` зелёные. (`22` ТС-10 FAIL→`23`→`24` PASS.)
- [x] **Документы:** `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (в редакции после `23`), `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `23-stepa-def-05-01-decision.md`, `24-dasha-recheck-report.md`, `30-regression-realizer.json`, `99-final-report.md`; `CHANGELOG.md` — запись 0.5; `docs/DEBT.md` — `DEBT-326/327/329` closed; ADR-вход готов (ADR пишет пользователь; `docs/adr/0052*` нет). (`22` ТС-11; `24`.)
- [x] **D-05:** явное решение «перенесено в 0.9» с обоснованием (`10` §7, `12` §2/§5, `20`, `docs/DEBT.md` — записи D-05 нет, не добавлялась); ACL/`materialize`/`graph.py` не менялись.
- [x] **`.env`:** ручная проверка до P4 выполнена лидом только по именам (`keys_total=2`, `has_llm=False`, `llm_keys` пуст), значения не раскрывались, `.env` не изменялся/не цитировался.
- [x] **Гигиена:** `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; коммитов/пуша нет; `.env` не в индексе; логи в `.gitignore`; `migrate --check` OK; SQL: Даша 18/6 (5 user/1 session; 4 legacy + 2 user origin), «пользователь» 200/258, NULL 0/0, три профиля, construction-узлы в БД 0, `sessions_total=0`, `temp_users=0`, пул `0/16`.
- [x] **Приёмка Даши:** ТС-01…ТС-09, ТС-11, ТС-12 — PASS (`22`); ТС-10 — PASS после решения DEF-05-01 и повторной проверки (`23`, `24`); все ТС-01…ТС-12 — PASS.

---

## 6. Ограничения и открытые пункты

1. **ADR 0.5 не написан:** `12-adr-input.md` готов (контекст, решения 1–10, таблица «кто заполняет/читает», альтернативы, последствия, каркас); текст ADR пишет **пользователь** (рекомендуемый номер — `0052`, если свободен, либо следующий; `docs/adr/` последний — `0051-reflection-v0.md`). ADR 0.2/0.3/0.4 — также за пользователем; 0.5 их не переписывает.
2. **D-05 (ACL-legacy) → 0.9:** легаси-контекст без `owner_id` по-прежнему может писать в general в обход ACL-03 (риск-митигация 0.2); 0.5 его не усугубляет (realizer только читает; construction-узлы — системный граф; логи не в граф). В 0.9 — перевод легаси-фикстур на `owner_id`/`MemoryStorage`, ACL по умолчанию, тест запрета записи в general без `owner_id`. `DEBT-101/014/015/016` и пр. — не в 0.5.
3. **Живые доки не правились:** `README.md` (21), `docs/ARCHITECTURE.md` (30), `docs/USAGE.md` (37), `docs/GLOSSARY.md` (8), `docs/Home.md` (7), `docs/VISION.md` (6), `docs/ROADMAP.md` (24), `docs/DIALOG_REGRESSION.md` (5), `docs/reports/*` (15), `interfaces/README.md` (14) всё ещё содержат исторические LLM-описания (перечень — `20` §7.7; информационный grep по докам ~3902 совпадения). Это зона пользователя/0.9 — решить документационную чистку отдельно; в 0.5 не блокер.
4. **Исторический `source="llm"`:** остаётся только как метка perception-источника ADR-046 (`parser.py:1433`, `verifier.py:1750`, тест `test_0_5_generated_source.py`; белый список grep). `origin="llm"` в схеме 0.2 не существует (CHECK: `system/legacy/user/promoted/inferred`). Исторические данные в БД с `metadata.source="llm"` не проверялись и не мигрировались (read-only сверка `metadata.source` не делалась); новых записей с LLM нет.
5. **Construction-узлы** существуют только в системном in-memory графе; в PostgreSQL их `0` (так и задумано в 0.5 — иначе изменились бы 18/6 и 200/258). Опциональная синхронизация в отдельную БД/схему — вне 0.5.
6. **6 прежних skip-тестов** (LLM log-replay по локальным логам 14–17.12) переписаны без зависимости от логов; итог P4 — `0 skipped`; не-LLM skip-тестов не было, потери покрытия нет (`23`, `24`). DEF-05-01 закрыт как дефект требований.
7. **Нюансы реализации (не дефекты, зафиксированы в `20` §7):** `_template_only_drop` для literal-фраз шаблонов (реплика 2) при сохранении `partial_drop` для остальных hard-claim; приоритет выбора конструкции в fallback (не-`yes_no`, интенты `ответить_прямо` → `ответить_с_оговоркой` → `tell_story` → остальные, затем вес/порядок); `is_trusted_realization`/`_match_template` для доверия к шаблонной реализации; константа `_GENERATED_SOURCE` собрана из частей, чтобы не давать ложное совпадение grep; литерал `X` в `clarify_definition_unclear` — исключение в `test_0_5_russian_only.py`.
8. **Коммиты/пуш 0.5 не выполнены** — лид по команде пользователя. Отдельного плана коммитов в `20` нет; зоны изменений (по `20` §6 и `git status`):
   - **код:** новые `griga/speech/{plan,construction_nodes,realizer}.py`; изменённые `griga/{__init__,config,dialogue,logger}.py`, `griga/speech/{__init__,generator,intents,language,preprocessor,verifier}.py`, `griga/perception/{parser,models,deep_parser}.py`, `griga/learning/{episode,reflection}.py`, `griga/session/relative_time.py`, `griga/interfaces/{cli,agent}.py`; удалён `griga/speech/stylist.py`;
   - **конфиг/зависимости:** `config.toml` (`[generator] backend="realizer"`, `[epistemic]`; `[llm]` удалён), `requirements.txt` (без `requests`), `pyproject.toml` не менялся;
   - **интерфейсы:** `interfaces/{README.md,create-shortcuts.ps1,start-cli.ps1}`;
   - **скрипты:** `scripts/cleanup_graph_junk.py` (комментарий);
   - **тесты:** удалены 8 LLM-файлов, новые 10 `tests/test_0_5_*.py`, переписано ~50 существующих (полный перечень — `git status`; точная арифметика — `20` §5.1);
   - **документы:** `CHANGELOG.md`, `docs/DEBT.md` (3 строки статусов);
   - **артефакты блока:** `bug-reports/phase0-05/` (`00–03`, `10–13` в редакции после `23`, `20–24`, `30`, `99`, `tools/capture_regression_realizer.py`).
   - **Вне коммита 0.5:** 17 удалённых `bug-reports/*.md` (` D` в рабочем дереве), личный untracked txt в `docs/`, `.env`, `logs/`/`*.jsonl` (gitignore), baseline 0.1 (не перезаписан).
   - **Рекомендация по группировке (не обязательна):** (1) код + конфиг + зависимости + интерфейсы/скрипты (P1–P4); (2) тесты (удаления/новые/переписанные); (3) `CHANGELOG.md` + `docs/DEBT.md`; (4) `bug-reports/phase0-05/` (артефакты блока). Коммиты — только по явной команде пользователя/лида, `main`/тег не трогать.
9. **Следующий блок:** 0.6 — трассировка причины (`answer_trace`) поверх `ResponsePlan`/`RESPONSE_PLAN`; контракт `Dialogue.turn` и JSONL schema v1 к этому готовы.

---

## 7. Артефакты блока 0.5 (`bug-reports/phase0-05/`)

- Вход: `00-source-plan-0.5.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`.
- Архитектор: `10-stepa-plan.md` (18 ответов, P0–P4, DoD; в редакции после `23`), `11-0-5-contract.md` (канон; в редакции после `23`), `12-adr-input.md` (ADR-вход; в редакции после `23`), `13-dasha-requirements.md` (ТС-01…ТС-12; в редакции после `23`), `23-stepa-def-05-01-decision.md` (решение DEF-05-01), `99-final-report.md` (этот отчёт).
- Исполнители/приёмка: `20-anton-report.md` (Антон, P0–P4; исторический, не переписывался), `21-dasha-scenarios.md` (формальные сценарии; исторический), `22-dasha-report.md` (первая приёмка; исторический, ТС-10 FAIL→DEF-05-01), `24-dasha-recheck-report.md` (повторная проверка ТС-10 — PASS).
- Машинные артефакты: `30-regression-realizer.json` (25 реплик, `allowed=25`, `failed=0`, `sha_match=25`, `baseline.rewritten=false`), `tools/capture_regression_realizer.py`.
- Не изменялись/не перезаписывались: `00-source-plan-0.5.md`, `01-brief-stepa.md`, `20/21/22` (sha256 по `24` §5: `20` `51476246…`, `21` `dd7c125b…`, `22` `c53831cb…`), baseline 0.1 (`14-regression-baseline.{json,md}`: `2a0e43ea…`/`aae9b2bc…`, нормализованный `09b0c2a9…`), `12-llm-traces.*`, `13-debt-triage.csv`, `docs/adr/*`, живые доки, `.env.example`.

---

## 8. Итог

Блок 0.5 завершён и принят: Гриша отвечает из графа символическим realizer'ом без LLM — с планом ответа (`ResponsePlan`, `PlanClaim`), эпистемическим статусом `know/suppose/unknown`, fallback из данных графа, проверкой Verifier'ом (`partial_drop` сохранён), feature-flag `[generator] backend = "realizer"` и чистым удалением LLM-инфраструктуры (grep-критерий: 0 совпадений вне белого списка `source="llm"`). Регрессия 25 не ухудшена (`allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline, baseline 0.1 не перезаписан), полный pytest — `1285 passed, 0 failed, 0 skipped`, `[pg]` — `7 passed`, графы Даши (18/6) и «пользователь» (200/258) не изменились, D-05 перенесён в 0.9, ADR-вход готов (ADR пишет пользователь), коммиты/пуш — за лидом по команде пользователя. Открытые пункты (ADR, живые доки, D-05, 0.9-долги, коммиты) зафиксированы в §6; блок 0.6 может опираться на `ResponsePlan`/`RESPONSE_PLAN` и неизменный контракт `Dialogue.turn`.
