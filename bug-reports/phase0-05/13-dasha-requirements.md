# 13-dasha-requirements.md — 0.5 «Генератор без LLM»: требования к сценариям Даши (ТС-01…ТС-12)

Источник: Стёпа, архитектор (`10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`). Даша оформляет формальные тест-кейсы в `bug-reports/phase0-05/21-dasha-scenarios.md` и фактические результаты в `bug-reports/phase0-05/22-dasha-report.md` (см. `01-brief-stepa.md`; у Даши свой бриф, если он есть, — при расхождении действуют этот файл, `10-stepa-plan.md` и `11-0-5-contract.md`).

## Правила приёмки (общие, обязательны)

- **Даша работает только в своём графе/консоли.** Профиль «Даша»: `id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`, личный подграф `owner_id = d4b6fc2d-…`. Эталон на входе и выходе: **18 узлов / 6 рёбер**; по фактическому состоянию после 0.3/0.4: узлы — 18 `scope=user`, `origin=legacy`; рёбра — `scope`: 4 `user` + 1 `user` + 1 `session` (5 `user` / 1 `session`), `origin`: 4 `legacy` + 2 `user`; все узлы/рёбра с непустыми `scope`/`origin` — NULL 0/0. Числа и состав подграфа не менять. Граф основного пользователя «пользователь» (`id = a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200 узлов / 258 рёбер** (узлы: `global/system` 1 + `user/legacy` 199; рёбра: `global/legacy` 15, `global/system` 10, `self/legacy` 7, `session/legacy` 1, `user/legacy` 225), не трогать. `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`).
- **Не засорять 18/6 и 200/258.** Все проверки, требующие записи/новых узлов/сессий/квот/логов/флагов, выполняются на **`MemoryStorage`** (pytest/скрипты) или на **временных пользователях** Postgres с последующей очисткой (как smoke 0.3/0.4: `tmp05…`, удалить после). В профиле Даши — только безопасное чтение (`users`, `/status`, `/history` без хода, SQL `SELECT`), без ходов и без записи фактов. Сценарии «как Даша» — только на `MemoryStorage`/временном пользователе. После любых проверок — SQL-сверка: **Даша = 18/6 (5 user / 1 session; 4 legacy + 2 user origin), «пользователь» = 200/258, NULL scope/origin = 0/0, три профиля, `sessions_total=0`, `temp_users=0`, пул `slots_used=0/16`**.
- **Construction-узлы — только в системном in-memory графе конструкций.** `NodeType.CONSTRUCTION` (175 узлов) не должны появляться в PostgreSQL/пользовательских графах: после прогонов SQL-сверка Даши/пользователя и `SELECT count(*) FROM nodes WHERE type='construction'` → 0 в рабочей БД (если проверка на БД выполняется); в `MemoryStorage` пользовательского графа `Dialogue` — 0 construction-узлов.
- **Baseline 0.1 не перезаписывать.** Файлы `bug-reports/phase0-01/14-regression-baseline.{json,md}` не изменяются; `capture_regression_baseline.py --check` → `CHECK OK`; `json_sha256 = 09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`. Новый отчёт `bug-reports/phase0-05/30-regression-realizer.json` — отдельный файл; фиксировать sha256 до/после для baseline-файлов.
- **`.env` не читать и не цитировать** (секреты). Ручной шаг проверки `.env` до P4 — за пользователем; Даша лишь проверяет наличие отметки пользователя о проверке в `20-anton-report.md`/`22-dasha-report.md` (без содержимого `.env`).
- **Запуск:** PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`; ветка `foundation`; `main`/`origin/main` = `985463a` не трогаются; тег `v0.10.1` → `518569c` не трогается; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются; коммитов/тегов/веток Даша не создаёт, не стейджит.
- **`[pg]`/skip:** PostgreSQL-тесты — `pytest -q -o addopts= -m pg`; ожидается `7 passed`, skip нет (если БД доступна). Если БД недоступна или `[pg]`-тест skipped — фиксируется как **непроверенное**, не PASS (никаких «условных PASS»). Новые 0.5-тесты `[pg]` не требуют (только `MemoryStorage`); DDL/таблицы не меняются (`migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`).
- **Логи/приватность:** в отчёты не копировать сырые личные тексты из `logs/`; в `21/22` — путь, факт наличия, схема, счётчики/хэши; `logs/` и `*.jsonl` в `.gitignore`; новые логи не пишут `LLM_*`/`ARBITER`.
- **Формат `21-dasha-scenarios.md`:** на каждый ТС — цель, предусловия, данные, шаги, ожидаемый результат, способ доказательства (команда + вывод/файл/фрагмент), критерий PASS/FAIL. **`22-dasha-report.md`:** таблица `ТС | PASS/FAIL | факт | доказательство`, ссылки на артефакты, дефекты с шагами воспроизведения (Антону; сама не чинить).
- **Разделение фаз 0.5:** P1–P3 (realizer + feature-flag + регрессия 25) принимаются до P4; P4 (удаление LLM + чистка/тесты) — отдельно, после гейта P3 и подтверждения `.env` пользователем. ТС ниже помечены, к какой фазе относятся; если P4 ещё не выполнен, ТС-08/ТС-09/ТС-10 по LLM-удалению помечаются «ожидает P4», а не FAIL по вине P3.

---

## ТС-01. `construction`-узлы и изоляция системного графа конструкций (P1)

**Проверить:**
1. `griga/speech/construction_nodes.py`: `load_construction_graph()` возвращает `KnowledgeGraph` (in-memory) с **175** узлами `NodeType.CONSTRUCTION` (`type="construction"`), `owner_id=None`, `scope="global"`, `origin="system"`; у каждого metadata содержит `intent`, `template`, `graph_pattern`, `slots`, `weight`, `emotion`, `yes_no`, `label`, `user_only`, `greeting`, `bank_version="constructions.v1"`, `source="constructions.json"`, `order`; имён конструкций — 175 уникальных; интентов — 36 (фактически в `constructions.json`; см. `23-stepa-def-05-01-decision.md` §2).
2. `load_constructions_from_graph(load_construction_graph()) == load_constructions()` из `griga/speech/constructions.py` (тот же состав, порядок, шаблоны, слоты, паттерны; 175 конструкций).
3. `sync_construction_nodes(graph)` идемпотентен: первый вызов на пустом in-memory графе → `created=175, updated=0, total=175`; повторный → `created=0, updated=0, unchanged=175`; битый JSON/узел (неизвестный интент, слот не в шаблоне, плейсхолдер без слота, неверный relation/direction/pos/case) → `ValueError`.
4. **Изоляция:** `Dialogue` (любой backend) не добавляет construction-узлы в пользовательский граф: `KnowledgeGraph(MemoryStorage())` после `Dialogue.turn("привет")` — число узлов типа `construction` = 0; `load_construction_graph()` не принимает пользовательский граф; `tests/test_0_5_construction_nodes.py` зелёный. На рабочей БД (если доступна) — `SELECT count(*) FROM nodes WHERE type='construction'` = 0; Даша/«пользователь» не изменились (см. ТС-12).
5. `NodeType.CONSTRUCTION` есть в `griga/graph/node.py` (строка 17), используется в системном графе; `constructions.py`-валидатор не дублируется по-разному (одинаковые правила).

**Доказательство:** `pytest tests/test_0_5_construction_nodes.py -q -o addopts=`; фрагмент вывода (175/36, равенство, sync-отчёт); фрагмент metadata одного узла (без личных данных); проверка отсутствия construction-узлов в `MemoryStorage`-графе после `Dialogue.turn`; SQL-`SELECT count(*) ... type='construction'` (0) и SQL-сверка Даши/пользователя (до/после).

---

## ТС-02. Realizer v0: план ответа, слоты из активных узлов, конструкции из узлов, без LLM (P1–P2)

**Проверить:**
1. `griga/speech/plan.py`: `EpistemicStatus` (`know`/`suppose`/`unknown`), `PlanClaim`, `ResponsePlan`; `PLAN_SCHEMA == "griga.response_plan.v1"`; поля `turn_index`, `intent`, `construction_id`, `backend`, `text`, `claims`, `tone`, `effort`, `fallback`; свойства `epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements()`, `to_log_payload(include_text=False)`; `frozen=True`; `PlanClaim.to_statement()`; `allowed_statements()` не содержит `unknown`/`relation="—"`/`dropped_by_verifier`.
2. `Realizer.realize(parse, memory, context, owner_id, turn_index)` на `MemoryStorage`-графе с фактами: возвращает `ResponsePlan` c `backend="realizer"`, `schema`, непустым `text`, `intent`/`construction_id` совпадают с `Generator.generate`; `text` совпадает с текстом legacy `Generator` (тот же рендер); `claims` непустые для фактических ответов (например, «Трава — это растение» → claim `трава is_a растение` с `epistemic` по ребру; или ответ с именем/создателем — claim с ребром графа); `source_edge_id`/`source_node_ids` указывают на существующие рёбра/узлы; `tone`/`effort` заполнены (`effort >= 1`).
3. Слоты: значения слотов в тексте приходят из активных узлов (`WorkingMemory`) и/или утверждений реплики; `GeneratedResponse.used_node_ids` покрывают узлы, подставленные в слоты; `topic_node_id` заполнен, когда `choose_intent` вернул тему; при пустой памяти/неразобранной реплике — не падает, уходит в fallback/уточнение.
4. **Без LLM и без хардкода:** `Realizer` не содержит `LLMStylist`/`stylist`/`requests`/Ollama; `realizer.py` не содержит строк-шаблонов ответов/списка конструкций (сканер: нет фраз из `constructions.json`, нет «Я запутался» — текст fallback берётся из construction-узлов); `realizer.py` не импортирует `griga.speech.stylist`.
5. `tests/test_0_5_realizer.py` зелёный.

**Доказательство:** `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=`; фрагмент `ResponsePlan` (intent/construction_id/claims/epistemic/source_edge_id) для 1–2 ответов (без личных текстов, на синтетическом графе); фрагмент проверки равенства текста legacy `Generator`; сканер `realizer.py` на отсутствие шаблонов/LLM.

---

## ТС-03. Fallback: шаблон из узла графа → «не знаю» из банка; без хардкода (P2)

**Проверить:**
1. `Realizer.fallback(...)` при `generated.construction_id == "fallback"`:
   - тема с активным видимым ребром (например, `трава is_a растение`): подбирается `construction`-узел с `graph_pattern.relation == is_a`, `direction="forward"`, слотами `X`/`Y`; текст рендерится через `Generator.render_slots(...)` (например, «Трава — это растение.»); `plan.fallback == "node_template"`; claim с `epistemic` по ребру (`status/origin/confidence/source`), `in_text=True`.
   - тема без рёбер/неизвестный термин: подбирается construction-узел интента `признать_незнание` (`unknown_topic` с `{X}` при теме / slotless `unknown_generic` без темы); `plan.fallback == "unknown"`; claim `epistemic == unknown`, `relation == "—"`, `label == "незнание"`; текст из банка (например, «Я пока не знаю, что такое bioshock. Расскажешь?» / «Я пока не понял, о чём ты. Расскажешь подробнее?»), не «Я запутался…» из `generator._FALLBACK_TEXT`.
2. Обратное направление: входящее ребро темы → `direction="reverse"` (например, `answer_is_a_reverse`-подобная конструкция с тем же relation, если есть; при отсутствии — следующий кандидат/«не знаю», без исключения).
3. Фильтры fallback: retracted/weak/strange/quarantine/self-рёбра (вне self-сессии) не используются; azbuka-рёбра — только если других нет.
4. Пустой/невалидный банк → `ValueError` на этапе загрузки (`load_construction_graph`/`load_constructions_from_graph`/`Realizer.__init__`), fail-fast; в рабочем банке `unknown_generic` присутствует.
5. В `realizer.py` нет запасных строк-шаблонов/констант ответов; проверка сканером (ТС-02 п.4) и тестом.

**Доказательство:** `pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=`; фрагмент плана fallback (node_template и unknown): `fallback`, `construction_id`, `text`, claims (epistemic); фрагмент `construction`-узла, откуда взят шаблон; проверка отсутствия хардкод-строк в `realizer.py`.

---

## ТС-04. Epistemic status `know/suppose/unknown`: правило, пороги, план и приватность (P1–P2)

**Проверить:**
1. Правило (`epistemic_for`/`build_claims`): на синтетических рёбрах/фактах:
   - `status=confirmed` → `know`;
   - `origin=system` (азбука/self-model/synonyms) → `know`;
   - `origin=promoted` (trust 0.2) → `know`;
   - `status=asserted`, `origin=user`, `confidence=0.8` (`>= know_threshold=0.7`), `source != "llm"` → `know`;
   - `confidence=0.5` (в `[0.3, 0.7)`) → `suppose`;
   - `confidence=0.2` (`< suppose_threshold=0.3`) → `unknown`;
   - `origin=inferred` → `suppose`;
   - `metadata.source="llm"` → `suppose` (никогда `know`);
   - нет активного ребра (незнание/уточнение/fallback) → `unknown`.
2. Пороги — в конфиге `[epistemic] know_threshold=0.7, suppose_threshold=0.3`; старый конфиг без секции → дефолты; невалидные (`suppose > know`, вне [0,1]) → `ValueError`; изменение порогов в конфиге меняет статус (тест с `Config(epistemic=EpistemicConfig(know_threshold=0.9, suppose_threshold=0.4))`).
3. План: на реальном ходе (`MemoryStorage`, синтетический граф) `turn.plan.claims` содержат корректные `epistemic`; `epistemic_counts` соответствует claims; `unknown`/`—`/dropped не входят в `allowed_statements()` (и не попадают в белый список Verifier'а).
4. В текст: epistemic не добавляет маркеров-скобок; ответы с `unknown` идут через конструкции `признать_незнание`/`уточнить`; hedge-ответы (если интент `ответить_с_оговоркой`) — через `constructions.json`.
5. `tests/test_0_5_plan_epistemic.py` зелёный; `test_0_5_logs_plan.py` проверяет, что при `include_text=false` в `RESPONSE_PLAN` нет имён/лемм/текста, а `epistemic_counts` есть.

**Доказательство:** `pytest tests/test_0_5_plan_epistemic.py -q -o addopts=`; таблица/вывод по 8–9 кейсам правила с фактическими `epistemic`; фрагмент `Config` с изменёнными порогами и результатом; фрагмент `RESPONSE_PLAN` (include_text=false) без сырых имён; фрагмент `turn.plan.claims`.

---

## ТС-05. Verifier проверяет realizer; `partial_drop` сохранён и обработан (P2)

**Проверить:**
1. `Dialogue._realize` вызывает `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=<lemma>, mode=None, stale_facts=())`: на обычном ответе realizer'а — `allowed=True`; `plan.text == verification.text`; `VERIFIER_RESULT` в JSONL (`allowed`, `reason`, `violations_count`/коды — без сырых строк).
2. Проверки Verifier действуют для realizer'а: искусственный запрещённый паттерн (`data/safety_rules.json`) → `allowed=False`, `reason="safety"` → fallback `unknown`; иностранный текст (англ./CJK) → `reason="language"` → fallback; claim, отсутствующий в белом списке (например, подменить `plan.text` на неподтверждённый факт) → `hallucination`/hard-нарушение; неразрешённое число → hard-нарушение; stale/retracted → соответствующее нарушение.
3. **`partial_drop` сохранён:** на тексте realizer'а с одним hard-claim в одном предложении и корректном другом: `VerificationResult.allowed is True`, `partial is True`, `reason == "partial_drop"`, `text` = уцелевшее предложение, `dropped_sentences` непуст; `VERIFIER_DROP` в логе; claim, чьё предложение вырезано, помечен `dropped_by_verifier=True`; `plan.text` = уцелевший текст; `in_text` пересчитан. Если вырезано всё/текст пуст → `allowed=False` или пустой `verification.text` → fallback `unknown` (`REALIZER_FALLBACK`), пользователь не видит непроверенный/пустой текст.
4. Существующие verifier-тесты не ослаблены: `pytest tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py tests/test_m40_verifier_v2.py tests/test_m44_count.py -q -o addopts=` (и другие verifier-тесты) — зелёные; `VerificationResult`/`ClaimVerdict` поля не изменены.
5. `SOFT_MODES` в потоке realizer'а не используются (`mode=None`); прямой API `Verifier.verify(..., mode=...)` сохранён.

**Доказательство:** `pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py -q -o addopts=`; фрагмент `VerificationResult` для `partial_drop` (allowed/partial/reason/text/dropped_sentences) на синтетическом примере; фрагмент плана до/после (`dropped_by_verifier`, `in_text`); фрагмент `VERIFIER_DROP`/`REALIZER_FALLBACK` из JSONL (счётчики).

---

## ТС-06. Feature-flag `[generator] backend`, `Dialogue(generator_backend=)`, легаси не сломан (P3; P4 — финал)

**Проверить:**
1. `config.toml`/`Config`: секция `[generator] backend`; в P3 дефолт `"llm"`, допустимы `"llm"`/`"realizer"`; неизвестное значение → `ValueError`; старый конфиг без секции → дефолт; `Dialogue(..., generator_backend="realizer")` и `"llm"` работают, явный аргумент приоритетнее конфига; `Dialogue(graph, cfg)` без аргумента — из конфига.
2. `backend="llm"`: прежний путь — FakeStylist/LLM-стилист вызывается при `use_llm_stylist=True` (в P3); тексты/поведение как до 0.5; легаси-тесты зелёные.
3. `backend="realizer"`: `dialogue.realizer is not None`, `stylist is None`; LLM не вызывается (FakeStylist не вызывается/`requests.post` не вызывается); при `use_llm_stylist=True` — warning в логе, но ответ строится realizer'ом; Verifier создан/донастроен; `turn.plan` — `ResponsePlan`, `turn.intent/construction_id/response` согласованы с планом.
4. `Dialogue.turn`: `inspect.signature(Dialogue.turn)` — `(self, text: str) -> TurnResult`, без новых обязательных/ключевых параметров; существующие поля `TurnResult` (`user_text`, `response`, `parse`, `applied`, `memory`, `intent`, `construction_id`, `attempts`, `learned`, `forgotten`, `anomalies`, `stats`, `mode`, `reflection`) сохранены; новое поле `plan` с дефолтом `None`; `TurnSnapshot.plan` есть; для legacy/ingest/restore `plan is None` (или restore-план — по контракту); для realizer-ответа `plan is not None`.
5. Легаси-режим: `--text` без строки состояния; `Dialogue(graph, cfg)` без `session_meta`/`resume_episode` (`Channel.TEST`, нулевой бюджет, `last_activity_at=None`); `--resume/--session` 0.4 не сломаны; `test_m45_dialog_regression.py` без стилиста зелёный; `pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=` зелёные (в P4 — с обновлением LLM-флагов).
6. P3: CLI `chat`/`agent` `--generator {llm,realizer}` (override); P4: `--llm-stylist` и `--generator` удалены, `[generator] backend = "realizer"` — единственное допустимое значение; конфиг с `backend="llm"`/`[llm]` → `ValueError` с понятным сообщением.

**Доказательство:** `pytest tests/test_0_5_feature_flag.py -q -o addopts=`; фрагмент `inspect.signature(Dialogue.turn)`; фрагмент вывода с переключением `llm`/`realizer` на `MemoryStorage` (план/стилист); фрагмент ValueError для неизвестного backend; тесты легаси (`test_0_4_cli_dialog.py` и др.).

---

## ТС-07. Регрессия 25 реплик с realizer'ом; baseline 0.1 не перезаписан; гейт P3 (P3)

**Проверить:**
1. `tests/test_0_5_realizer_regression.py` (или `bug-reports/phase0-05/tools/check_realizer_regression.py`) прогоняет 25 реплик `tests/test_m45_dialog_regression.py::TEXTS` с `Config(memory=MemoryConfig(top_k=8), generator=GeneratorConfig(backend="realizer"))`, `KnowledgeGraph(MemoryStorage())`, `learning=False`:
   - каждая реплика: `Verifier.verify(response, parse.facts(), intent=turn.intent)` → `allowed is True` (25/25);
   - контрольные утверждения baseline (`capture_regression_baseline.py::check_assertions`, те же: 1–25, 3, 6/18/24, 7, 10, 11, 12/21/22, 15, 16, 17, 23) — PASS, `failed=0`;
   - `response_sha256` совпадает с `bug-reports/phase0-01/14-regression-baseline.json` для всех 25 (25/25);
   - для всех 25 `construction_id != "fallback"`; `turn.plan is not None`, `plan.backend == "realizer"`, claims/epistemic присутствуют.
2. `bug-reports/phase0-05/30-regression-realizer.json` создан (сводка: 25 реплик, allowed 25, failed 0, хеши; `baseline_sha`/`created_at`; **без личных данных, только тексты реплик/ответов из открытого теста** — как baseline 0.1).
3. **Baseline 0.1 не перезаписан:** `bug-reports/phase0-01/14-regression-baseline.{json,md}` — sha256/`git diff` до/после совпадают; `capture_regression_baseline.py --check` → `CHECK OK` (в P3 — на дефолтном `llm`; после P4 — уже на `realizer` по умолчанию, тоже `CHECK OK`); `json_sha256=09b0c2a9…`.
4. `pytest tests/test_m45_dialog_regression.py -q -o addopts=` → `9 passed` (в P3 и после P4).
5. Гейт P3→P4: результат зафиксирован в `20-anton-report.md` и `22-dasha-report.md` (ТС-07 PASS); без него ТС-08+ не принимаются.

**Доказательство:** вывод `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=`; фрагмент `30-regression-realizer.json` (totals/первые строки); `capture_regression_baseline.py --check` (`CHECK OK`, sha256); sha256 baseline-файлов до/после; фрагмент плана одной реплики (claims/epistemic).

---

## ТС-08. Удаление LLM: файлы/символы/конфиг удалены; grep-критерий; исторические остатки (P4)

**Предусловие:** подтверждение пользователя о ручной проверке `.env` (LLM-переменных нет/удалены; без значений) и гейт P3 (ТС-07 PASS).

**Проверить:**
1. `griga/speech/stylist.py` отсутствует; `import griga.speech.stylist` → `ModuleNotFoundError`; `LLMStylist`, `DEFAULT_MODEL`, `REASONING_INTENTS`, `normalize_intent` удалены из `griga/speech/__init__.py`; `griga/speech/verifier.py` не содержит `LLMStylist`; `griga/dialogue.py` не содержит `LLMStylist`, `use_llm_stylist`, `stylist`, `last_llm_text`, `last_llm_verification`, `SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_choose_response`, `_stylize`, `_llm_context`, `fact_coverage`, `_stale_fact(s)`/`_stale_fallback`, `_WHY_*`, `_arbiter_allowed_facts` (grep по `griga/dialogue.py` — 0 по этим именам).
2. `config.toml`/`config.py`: нет секции `[llm]`, `LLMConfig`, полей `use_llm_stylist`/`model`/`reasoning_model`/`router`/`url`/`timeout`; `[generator] backend = "realizer"` — единственное допустимое значение (валидация; `"llm"`/`[llm]` → `ValueError`); `[epistemic]` на месте; `requirements.txt` без `requests`; `git grep -n -i "requests" -- griga scripts` → 0.
3. Интерфейсы: `cli.py`/`agent.py` без `--llm-stylist` и без `--generator` (P4); `--help` не содержит LLM/Ollama/`--llm-stylist`; `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md` без LLM-упоминаний (проверить командой/grep).
4. Логи: `griga/logger.py` без веток/строк `LLM_PROMPT`, `LLM_MODEL`, `LLM_RAW_OUTPUT`, `LLM_RETRY`, `LLM_RETRY_OUTPUT`, `LLM_REJECTED`, `ARBITER`; новый прогон `Dialogue(trace=True)` на `MemoryStorage` не содержит событий `LLM_*`/`ARBITER` в `.jsonl`; `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` присутствуют; старые файлы `logs/*` (если есть) не изменены/не в git.
5. **grep-критерий:** выполнить
   ```powershell
   git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
   ```
   → **0 строк** вне белого списка (только `source="llm"`/`source == "llm"` в `griga/perception/parser.py`, `griga/speech/verifier.py` и тесте perception-метки; ≤6 строк; точные regex — в `tests/test_0_5_no_llm.py`). Вывод команды — в `20-anton-report.md`. `pytest tests/test_0_5_no_llm.py -q -o addopts=` зелёный.
6. **Историческое не тронуто:** `CHANGELOG.md`, `docs/adr/*`, `bug-reports/bug-*.md`/`bug-reports/README.md`, `bug-reports/phase0-01/12-llm-traces.*` (снимок v0.10.1) — без изменений (кроме новой записи в `CHANGELOG.md` о 0.5); `docs/DEBT.md` — только статусы `DEBT-326/327/329` (closed + причина) и отметка D-05→0.9; живые доки (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP`) не изменены (перечень LLM-упоминаний — в `20`).
7. `docs/DEBT.md`: `DEBT-326`, `DEBT-327`, `DEBT-329` — closed с причинами (realizer/LLM удалён); D-05 — «перенесено в 0.9».

**Доказательство:** вывод grep-команды (0 вне белого списка или только разрешённые строки с `source="llm"`); `pytest tests/test_0_5_no_llm.py -q -o addopts=`; `python -c "import griga.speech.stylist"` → `ModuleNotFoundError`; фрагмент `config.toml` (без `[llm]`, `[generator] backend="realizer"`); фрагмент `logger.py`/`dialogue.py` (grep имён = 0); фрагмент нового JSONL-прогона (события без `LLM_*`); отметка пользователя о `.env` (без содержимого).

---

## ТС-09. Только русский MVP: нет `en`/`zh`-заглушек; Phase 2 не тронут (P4)

**Проверить:**
1. `griga/session/relative_time.py`: нет `_MONTHS_EN` и веток `if lang == "en"` (grep); `format_moment(..., language="ru")`/`describe_relative`/`resolve_relative` работают; сценарий «концерт» — ровно «26 декабря, суббота, 21:00» (`test_0_4_relative_time.py` зелёный); параметр `language` сигнатуры сохранён (совместимость).
2. `griga/speech/constructions.json`: все шаблоны — русские (кириллица/цифры/пунктуация/пробелы; латинские имена допустимы только как значения слотов, не в шаблонах); нет en/zh-конструкций/заглушек; `griga/speech/realizer.py`/`construction_nodes.py` без языковых веток `"en"`/`"zh"`.
3. `griga/speech/language.py`: `SUPPORTED_LANGUAGES = ("ru", "en", "zh")`, алиасы, детектор — сохранены как параметр сессии 0.4 (M41/M49), не удалены; `tests/test_m41_language.py`/`test_m49_language_profile.py` (переписанные без LLM-частей) зелёные; `UserDirectory.set_language`/CLI `--language` работают.
4. Стилиста с `zh`-веткой промпта нет (ТС-08); новых en/zh-словарей/шаблонов в `griga/` нет (grep по `"en"`/`"zh"` — только `language.py`, `relative_time.py`-детектор/коды, тесты; проверить и зафиксировать перечень).
5. Phase 2 (обучение синонимов/мультиязычность) не затронут: `data/synonyms.json`, `synonyms`-загрузчики, `UserDirectory`/`azbuka` не менялись сверх 0.5.

**Доказательство:** `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=`; grep `_MONTHS_EN`/`if lang == "en"` → 0; фрагмент сканирования `constructions.json` (0 латинских/иероглифических шаблонов); фрагмент `test_0_5_russian_only.py`; перечень оставшихся `en/zh`-кодов (только `language.py`/детектор).

---

## ТС-10. Тесты 0.5, полный pytest, `[pg]`, pyflakes, миграция, DoD-арифметика (P1–P4)

**Проверить:**
1. Новые файлы `tests/test_0_5_{construction_nodes,plan_epistemic,realizer,verifier_realizer,feature_flag,logs_plan,realizer_regression,no_llm,russian_only}.py` существуют и зелёные.
2. LLM-только тесты удалены (перечень `11-0-5-contract.md` §9: `test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py`); переписанные — без `LLMStylist`/`FakeStylist`-LLM-ожиданий (`test_bug_004`, `test_bug_005`, `test_bug_012`, `test_m41_language`, `test_m49_language_profile`, `test_m46_source_llm`, `test_m47_2_stale_reference`, `test_m47_2_identity`, `test_m47_preprocessor`, `test_m46_dialog_regression`, `test_m47_2_dialog_regression`, `test_m48_dialog_regression`, `test_m50_dialog_regression`, `test_m46_retrieval`, `test_m50_history`, `tests/integration/test_p0_session.py`, `test_0_4_logs.py`, `test_m30_2_trace_logger.py`, `test_bug_015_identity_negation.py`, `test_agent_cli.py`, `test_cli.py`); ядро-тесты не ослаблены/не удалены (кроме LLM-специфичных).
3. Полный `pytest -q -o addopts=` → **0 failed**, **0 skipped** (после P4: 6 прежних skip-тестов были LLM log-replay в `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (3), `test_m48_dialog_regression.py` (1) — все три файла переписаны без локальных логов; не-LLM skip нет; `DEF-05-01`/`23-stepa-def-05-01-decision.md`; факт P4 — `1285 passed`). Число passed сверяется с `20-anton-report.md` §5.1 / `22` §4 (арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`, `1420 − 135 = 1285`); точная арифметика (сколько удалено/добавлено/переписано) — в `20`; ни одного теста, требующего Ollama/сеть.
4. `pytest -q -o addopts= -m pg` → `7 passed` (skip нет; если БД недоступна — зафиксировать skip как непроверенное, не PASS; новые 0.5-тесты `[pg]` не требуют).
5. `pyflakes griga scripts` — без новых ошибок (допустимы только известные 4: `forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`; если какие-то исчезли после P4 — отметить).
6. `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`; все `--check` 0.1 (`map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check`, `capture_regression_baseline.py --check`) → `CHECK OK`; `test_0_3_no_direct.py` зелёный, allowlist не расширен.
7. `tests/test_0_5_no_llm.py` фиксирует отсутствие `LLMStylist`/`requests`/`--llm-stylist`/`[llm]`; `tests/test_0_5_russian_only.py` зелёный.

**Доказательство:** итоговая строка `pytest -q -o addopts=` (passed/skipped/failed) и арифметика в `20`; вывод `pytest -m pg` (7 passed или skip-фиксация); вывод `pyflakes`; вывод `migrate_0_2.py --check`; выходы `--check` 0.1; список удалённых/новых тестов.

---

## ТС-11. Документы, ADR-вход, D-05, `.env`, DEBT, CHANGELOG (P0/P2/P4)

**Проверить:**
1. `bug-reports/phase0-05/` содержит `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md`; `00-source-plan-0.5.md` и `01-brief-stepa.md` не перезаписаны/не изменены.
2. `12-adr-input.md` заполнен: контекст, решения 1–10 (realizer, construction-узлы, fallback, epistemic, Verifier+partial_drop, feature-flag, удаление LLM/история/grep, только русский, D-05→0.9, `.env`), таблица «кто заполняет/читает/при отсутствии», альтернативы, последствия, каркас; рекомендация «ADR пишет пользователь» зафиксирована; ADR-текст пользователем не подменён текстом Антона/Даши (проверить отсутствие `docs/adr/0052-…` от исполнителей; если пользователь уже создал — не трогать).
3. **D-05:** решение «перенесено в 0.9» явно зафиксировано (`10` §7, `12` §2/§5, `docs/DEBT.md`/ADR-вход, отметка в `20`); ACL/`materialize`/`graph.py` не изменены (`git diff` этих файлов — только P1–P4-разрешённые правки, без ACL-логики); `phase0-02/14-known-limitations.md` не переписан.
4. **`.env`:** в `20-anton-report.md`/`22-dasha-report.md` есть отметка «ручная проверка `.env` выполнена пользователем: [чисто/удалены]» без значений; `.env` не открывался/не цитировался; `.env.example` не изменён (только БД).
5. `CHANGELOG.md` — запись 0.5 (realizer v0, epistemic, feature-flag, удаление LLM, 0.6-фундамент); `docs/DEBT.md` — `DEBT-326/327/329` closed с причинами, D-05→0.9; живые доки (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP`) не изменены (перечень LLM-упоминаний — в `20` как открытый пункт для пользователя/0.9).
6. `20-anton-report.md` содержит: изменённые/новые/удалённые файлы, фактические проверки (P1–P4), отклонения, арифметику тестов, grep-вывод, список живых доков с LLM-упоминаниями, подтверждение `.env`-шага, открытые вопросы.

**Доказательство:** листинг `bug-reports/phase0-05/`; фрагменты `12-adr-input.md`/`20` (D-05, `.env`-отметка, DEBT, grep); `git diff --stat` по ACL/`materialize`/`graph.py` (нет ACL-изменений); проверка отсутствия нового файла ADR от исполнителей.

---

## ТС-12. Git-гигиена и неизменность графов Даши/«пользователь» (P1–P4, финал)

**Проверить:**
1. **SQL-сверка до/после всех прогонов:** Даша — 18 узлов / 6 рёбер (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` — 5 user / 1 session, 4 legacy + 2 user origin); «пользователь» — 200 / 258 (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`); NULL `scope`/`origin` — 0/0; `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`); `sessions_total=0`; `temp_users=0`; пул `slots_used=0/16`; `SELECT count(*) FROM nodes WHERE type='construction'` = 0; `SELECT count(*) FROM nodes WHERE owner_id='d4b6fc2d-…'` = 18; рёбра Даши = 6; граф «пользователь» = 200/258.
2. Baseline 0.1 не перезаписан: sha256 `bug-reports/phase0-01/14-regression-baseline.{json,md}` до/после совпадают; `git diff -- bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md` пуст; `30-regression-realizer.json` создан отдельно.
3. Git: ветка `foundation`; `HEAD` — коммиты только если лид/пользователь их сделал (Даша/Антон коммитов не создают); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве и **не в индексе**; личный untracked txt в `docs/` не в индексе; `.env` не в индексе/не читался; `logs/` и `*.jsonl` в `.gitignore`, `git status` по `logs/` пуст; новых зависимостей, кроме удаления `requests` в P4, нет; `requirements.txt`/`pyproject.toml` проверены.
4. SQL-сверка данных пользователей: никаких тестовых записей в графах Даши/«пользователь»; временные пользователи `tmp05…` удалены; `sessions` пуст; пул `0/16`.
5. Артефакты `10/11/12/13/20/21/22/99` на месте; `22-dasha-report.md` содержит таблицу `ТС | PASS/FAIL | факт | доказательство`; дефекты — с шагами воспроизведения; `[pg]`/skip зафиксированы честно (не PASS при skip).

**Доказательство:** SQL-выборки до/после (счётчики/слои/рёбра, без личных текстов); sha256 baseline-файлов до/после; `git status --short`, `git diff --cached --name-only`, `git branch --show-current`, `git rev-parse HEAD/main/origin/main`, `git show-ref --tags v0.10.1`; `git check-ignore logs/`; листинг артефактов; таблица ТС в `22-dasha-report.md`.

---

## Приложение: карта ТС → фаза → ключевые команды

| ТС | Фаза | Команды (минимум) |
|---|---|---|
| ТС-01 | P1 | `pytest tests/test_0_5_construction_nodes.py -q -o addopts=`; SQL count construction = 0 |
| ТС-02 | P1–P2 | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=` |
| ТС-03 | P2 | `pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=` |
| ТС-04 | P1–P2 | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_logs_plan.py -q -o addopts=` |
| ТС-05 | P2 | `pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py -q -o addopts=` |
| ТС-06 | P3 (P4 финал) | `pytest tests/test_0_5_feature_flag.py tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=` |
| ТС-07 | P3 (гейт) | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=`; `capture_regression_baseline.py --check` |
| ТС-08 | P4 | grep-критерий; `pytest tests/test_0_5_no_llm.py -q -o addopts=` |
| ТС-09 | P4 | `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=` |
| ТС-10 | P1–P4 | `pytest -q -o addopts=`; `pytest -q -o addopts= -m pg`; `pyflakes griga scripts`; `migrate_0_2.py --check`; все `--check` 0.1 |
| ТС-11 | P0/P2/P4 | листинг `bug-reports/phase0-05/`; фрагменты `12`/`20`; `git diff --stat` ACL-файлов |
| ТС-12 | финал | SQL-сверка Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля; `git status`; sha256 baseline |
