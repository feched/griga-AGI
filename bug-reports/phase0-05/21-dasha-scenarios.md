# 21-dasha-scenarios.md — Формальные тест-кейсы приёмки блока 0.5 «Генератор без LLM»

**Дата:** 31.12.2026. **Ветка:** `foundation`, HEAD `8aceef9` (`main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`).
**Роль:** Даша, тестировщик Griga AGI. **Основание:** `13-dasha-requirements.md` (ТС-01…ТС-12), `11-0-5-contract.md`, `10-stepa-plan.md`, `12-adr-input.md`, `20-anton-report.md`, `30-regression-realizer.json`.
**Среда:** Windows, PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, запуск из корня `H:\GRISHA\griga-v01`.

## Общие правила приёмки (действуют для всех ТС)

- **Изоляция графа.** Профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`) — эталон на входе и выходе: **18 узлов / 6 рёбер**; узлы `scope/origin`: `[('user','legacy',18)]`; рёбра: 5 `scope=user` + 1 `scope=session` (`[('session','user',1),('user','legacy',4),('user','user',1)]`), `origin`: 4 `legacy` + 2 `user`; NULL `scope`/`origin` — 0/0. «пользователь» (`id=a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200/258** (узлы: `global/system` 1 + `user/legacy` 199; рёбра: `global/legacy` 15, `global/system` 10, `self/legacy` 7, `session/legacy` 1, `user/legacy` 225). Три профиля (`пользователь`, `Саша`, `Даша`), `sessions_total=0`, `temp_users=0`, пул `slots_used=0/16`.
- **Где выполняются проверки.** Все проверки, требующие записи/новых узлов/сессий/квот/логов, — на `MemoryStorage` (pytest/скрипты) и временном пользователе Postgres `tmp05_…` с обязательной очисткой. В профиле Даши — только безопасные `/status`, `/history` без ходов (или SQL `SELECT`), созданные ими служебные строки сессии/квоты удаляются. Construction-узлы (`NodeType.CONSTRUCTION`, 175) — только в системном in-memory графе; в рабочей БД `SELECT count(*) FROM nodes WHERE type='construction'` = 0.
- **Baseline 0.1 не перезаписывается.** `bug-reports/phase0-01/14-regression-baseline.{json,md}` — sha256 до/после совпадают; `capture_regression_baseline.py --check` → `CHECK OK`; `json_sha256=09b0c2a9…`.
- **`.env` не читать и не цитировать.** Используется только штатная загрузка `load_dotenv` для DSN; проверяется наличие отметки лида в `20-anton-report.md` (только имена переменных, без значений).
- **Логи/приватность.** Сырые личные тексты из `logs/` в отчёты не копируются — только пути, схема, счётчики/хэши. Новые логи не содержат событий `LLM_*`/`ARBITER`; `logs/`/`*.jsonl` в `.gitignore`.
- **Ограничения.** Не править `griga/`, `tests/`, `scripts/`, `docs/`, `config.toml`, `requirements.txt`; не создавать коммиты/теги/ветки; не стейджить; не трогать 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `main`/`origin/main`, тег `v0.10.1`.
- **Критерий PASS/FAIL.** PASS — только при полном выполнении всех пунктов ТС с воспроизводимым доказательством. Частичное выполнение = FAIL. `skip` `[pg]` при недоступной БД = непроверенное (не PASS).

---

## ТС-01. `construction`-узлы и изоляция системного графа конструкций (P1)

**Цель.** Подтвердить, что банк constructions.json загружается в отдельный системный in-memory граф `NodeType.CONSTRUCTION` (175 узлов), эквивалентен `load_constructions()`, синхронизация идемпотентна и валидирует битые данные, а пользовательский граф/PostgreSQL construction-узлов не получает.

**Предусловия.** Ветка `foundation`, HEAD `8aceef9` + рабочее дерево 0.5; `griga/speech/construction_nodes.py`, `griga/speech/constructions.json` (175 конструкций), `NodeType.CONSTRUCTION` в `griga/graph/node.py:17`; PostgreSQL доступна (SQL-сверка); профили Даши/пользователя не изменяются.

**Данные.** `load_construction_graph()`, `load_constructions_from_graph(graph)`, `load_constructions()`, `sync_construction_nodes(graph)`; пустой `KnowledgeGraph(MemoryStorage())`; битые узлы (неизвестный intent, пустой шаблон, плейсхолдер без слота, слот не в шаблоне, неверные `pos`/`case`/`relation`/`direction`, не-`CONSTRUCTION` узел), битый/пустой JSON; `Dialogue(KnowledgeGraph(MemoryStorage()))` с ходом «привет»; SQL-запросы к рабочей БД.

**Шаги.**
1. Вызвать `load_construction_graph()`: проверить число узлов = 175, все `NodeType.CONSTRUCTION`, `owner_id=None`, `scope="global"`, `origin="system"`, 175 уникальных имён; подсчитать уникальные `intent` (по ТС ожидается 37 — фактическую величину сверить с банком); проверить обязательные ключи metadata (`intent`, `template`, `graph_pattern`, `slots`, `weight`, `emotion`, `yes_no`, `label`, `user_only`, `greeting`, `bank_version="constructions.v1"`, `source="constructions.json"`, `order`); снять фрагмент metadata одного узла.
2. Сравнить `load_constructions_from_graph(load_construction_graph()) == load_constructions()` (состав, порядок, шаблоны, слоты, паттерны; 175 конструкций).
3. Выполнить `sync_construction_nodes` на пустом `MemoryStorage`-графе дважды: `created=175, updated=0, total=175`, затем `created=0, updated=0, unchanged=175`; проверить `ValueError` на битых узлах и битом/пустом JSON; проверить `load_constructions_from_graph(пустой KnowledgeGraph)` → `ValueError`.
4. Проверить изоляцию: `Dialogue(KnowledgeGraph(MemoryStorage()), Config(), learning=False).turn("привет")` → в пользовательском графе 0 узлов типа `construction`; `load_construction_graph()` не принимает пользовательский граф; `pytest tests/test_0_5_construction_nodes.py -q -o addopts=` зелёный.
5. Выполнить SQL в рабочей БД: `SELECT count(*) FROM nodes WHERE type='construction'` → 0; сверить Дашу 18/6 и «пользователь» 200/258 до/после.
6. Проверить `NodeType.CONSTRUCTION` в `griga/graph/node.py` (строка 17) и единые правила валидации (`construction_from_node` повторяет правила `constructions._load_cached`; тесты на неизвестный интент/слот/плейсхолдер/relation/direction/pos/case).

**Ожидаемый результат.** 175 узлов `CONSTRUCTION` (`global/system`, `owner_id=None`, 175 уникальных имён, все реальные интенты банка; по ТС указано 37 — расхождение с фактическими данными фиксируется отдельно), равенство `load_constructions_from_graph(load_construction_graph()) == load_constructions()`, идемпотентная синхронизация, fail-fast `ValueError` на битых данных, 0 construction-узлов в пользовательском графе и PostgreSQL, эталоны графов не изменены.

**Доказательство.** Вывод `pytest tests/test_0_5_construction_nodes.py -q -o addopts=`; фактический фрагмент метаданных одного узла (без личных данных); вывод равенства/синхронизации/изоляции; SQL `construction_nodes=0` и SQL-сверка Даши/пользователя до/после; `griga/graph/node.py:17`.

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-02. Realizer v0: план ответа, слоты из активных узлов, конструкции из узлов, без LLM (P1–P2)

**Цель.** Проверить контракт плана ответа (`EpistemicStatus`, `PlanClaim`, `ResponsePlan`), работу `Realizer.realize` на `MemoryStorage`, совпадение текста с legacy `Generator`, графовую опору claims, заполнение слотов/`used_node_ids`/`topic_node_id`, отсутствие LLM и хардкода шаблонов в `realizer.py`.

**Предусловия.** Код 0.5; `griga/speech/plan.py`, `griga/speech/realizer.py`, `griga/speech/construction_nodes.py`; `MemoryStorage`; синтетический граф («трава — это растение» и др.); `tests/test_0_5_plan_epistemic.py`, `tests/test_0_5_realizer.py`.

**Данные.** `PLAN_SCHEMA`, `EpistemicStatus`, `PlanClaim`, `ResponsePlan`; `Realizer.realize(parse, memory, context, owner_id, turn_index)`; `Generator.generate`/`render_slots`; реплики «привет», «трава — это растение», «что такое трава?», «кто твой создатель?», «абракадабра?»; исходники `realizer.py` (сканер).

**Шаги.**
1. Проверить `PLAN_SCHEMA == "griga.response_plan.v1"`, значения `EpistemicStatus` (`know/suppose/unknown`), поля `PlanClaim`/`ResponsePlan` (`turn_index`, `intent`, `construction_id`, `backend`, `text`, `claims`, `tone`, `effort`, `fallback`), свойства `epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements()`, `to_log_payload(include_text=False)`, `frozen=True`, `PlanClaim.to_statement()`; `allowed_statements()` не содержит `unknown`, `relation="—"`, `dropped_by_verifier`.
2. Выполнить ходы на `MemoryStorage`-графе с фактами; проверить `ResponsePlan.backend == "realizer"`, `schema`, непустой `text`, совпадение `intent`/`construction_id` с `Generator.generate`, совпадение `text` с текстом legacy `Generator`; claims для фактического ответа («трава is_a растение») с `source_edge_id`, существующим в графе, `source_node_ids` ⊆ узлов графа, `epistemic` по ребру, `in_text`; `tone`/`effort` заполнены (`effort >= 1`).
3. Проверить слоты из активных узлов/утверждений реплики, покрытие `used_node_ids`, заполнение `topic_node_id` при выбранной теме; на пустой памяти/неразобранной реплике — план/fallback без падения.
4. Проверить `Realizer`/`realizer.py`: нет `LLMStylist`/`stylist`/`requests`/Ollama, нет импорта `griga.speech.stylist`, нет строк-шаблонов из `constructions.json` и «Я запутался» (сканер в тесте); `test_0_5_realizer.py` зелёный.
5. Выполнить `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=`.

**Ожидаемый результат.** Все поля/свойства плана соответствуют контракту; `Realizer.realize` возвращает `ResponsePlan(backend="realizer")` с непустым текстом, совпадающим с legacy `Generator`; claims опираются на граф (рёбра/узлы), слоты — на активные узлы; LLM/хардкод шаблонов отсутствуют; тесты зелёные.

**Доказательство.** Вывод `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=`; фрагмент `ResponsePlan` (intent/construction_id/claims/epistemic/source_edge_id) на синтетическом графе; проверка равенства текста legacy `Generator`; результат сканера `realizer.py`.

**Критерий PASS/FAIL.** PASS — все пункты 1–5 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-03. Fallback: шаблон из узла графа → «не знаю» из банка; без хардкода (P2)

**Цель.** Проверить fallback-цепочку realizer'а: активное ребро темы → construction-узел отношения → `render_slots` (`node_template`); отсутствие ребра/темы → `unknown_topic`/`unknown_generic` (`unknown`); фильтры неактивных/слабых/self/azbuka-рёбер; fail-fast пустого банка.

**Предусловия.** Код 0.5; `Realizer.fallback`; синтетические графы `MemoryStorage` (ребро `трава is_a растение`, изолированный `bioshock`, weak/retracted/self/azbuka-рёбра); банк `constructions.json`; тесты `tests/test_0_5_realizer.py`.

**Данные.** `GeneratedResponse(construction_id="fallback")`; темы «трава», «растение», «bioshock»; пустая память/пустая реплика; граф с weak-ребром, retracted-ребром, azbuka-рёбром и обычным ребром; `constructions=()`.

**Шаги.**
1. `Realizer.fallback(...)` для темы с активным видимым ребром `is_a` forward: проверить `fallback == "node_template"`, `construction_id == "answer_is_a"`, текст «Трава — это растение.» (через `Generator.render_slots`), claim с `epistemic` по ребру (`status/origin/confidence/source`), `in_text=True`, `source_edge_id` = ребро.
2. Обратное направление (тема — объект ребра): `fallback == "node_template"`, `construction_id == "answer_is_a_reverse"`, корректный текст; при отсутствии конструкции — следующий кандидат/«не знаю» без исключения.
3. Проверить фильтры: weak/retracted/strange/quarantine/self-рёбра (вне self-сессии) не используются; при наличии обычного и azbuka-ребра выбирается обычное; только azbuka — допустим, если других нет.
4. Нет ребра/неизвестный термин: тема есть → `unknown_topic` («Я пока не знаю, что такое bioshock. Расскажешь?»), темы нет → slotless `unknown_generic` («Я пока не понял, о чём ты. Расскажешь подробнее?»); `fallback == "unknown"`; claim `epistemic == unknown`, `relation == "—"`, `label == "незнание"`; текст не «Я запутался…».
5. Пустой/невалидный банк → `ValueError` на загрузке/`Realizer.__init__`; `unknown_generic` присутствует в рабочем банке; в `realizer.py` нет запасных строк-шаблонов (сканер ТС-02).
6. Выполнить `pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=`.

**Ожидаемый результат.** Fallback строит `node_template` из данных графа и `unknown` из банка конструкций (не из `_FALLBACK_TEXT`/констант кода), фильтры соблюдены, пустой банк падает fail-fast, тесты зелёные.

**Доказательство.** Вывод `pytest ... -k fallback`; фрагменты планов fallback (`fallback`, `construction_id`, `text`, claims/epistemic) для forward/reverse/unknown_topic/unknown_generic; проверка отсутствия хардкод-строк в `realizer.py` (тест `test_realizer_source_has_no_template_strings`).

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-04. Epistemic status `know/suppose/unknown`: правило, пороги, план и приватность (P1–P2)

**Цель.** Проверить правило `epistemic_for`/`build_claims`, конфигурируемые пороги `[epistemic]`, корректность claims плана, отсутствие маркеров в тексте и приватность `RESPONSE_PLAN` в JSONL.

**Предусловия.** Код 0.5; `griga/speech/plan.py`, `griga/speech/realizer.py`, `griga/config.py`, `config.toml` (`[epistemic] know_threshold=0.7, suppose_threshold=0.3`), `griga/logger.py`; `MemoryStorage`; тесты `tests/test_0_5_plan_epistemic.py`, `tests/test_0_5_logs_plan.py`.

**Данные.** Синтетические кейсы `epistemic_for`: `confirmed`; `origin=system`; `origin=promoted`; `asserted+user+0.8`; `asserted+user+0.5`; `asserted+user+0.2`; `origin=inferred`; `source="llm"`; отсутствие ребра (`has_edge=False`). `EpistemicConfig(know_threshold=0.9, suppose_threshold=0.4)`; битый конфиг (`suppose > know`, вне [0,1]); ход `Dialogue` с `SessionLogger(include_text=False/True)`.

**Шаги.**
1. Прогнать таблицу правила `epistemic_for` (9 кейсов): `confirmed → know`, `system → know`, `promoted → know`, `asserted+user+0.8 → know`, `0.5 → suppose`, `0.2 → unknown`, `inferred → suppose`, `source="llm" → suppose` (никогда `know`), нет ребра → `unknown`.
2. Проверить конфиг: значения по умолчанию `[epistemic]` 0.7/0.3; старый конфиг без секции → дефолты; `suppose > know` или вне [0,1] → `ValueError`; изменение порогов (`Config(epistemic=EpistemicConfig(know_threshold=0.9, suppose_threshold=0.4))`) меняет статус (0.8 → `suppose`, 0.35 → `unknown`); `load_config` с пользовательскими порогами.
3. На реальном ходе (`MemoryStorage`, синтетический граф): проверить `turn.plan.claims` (валидные `epistemic`), `epistemic_counts` = подсчёт claims; `unknown`/`—`/dropped не входят в `allowed_statements()`.
4. Проверить, что epistemic не добавляет маркеров-скобок в текст; ответы с `unknown` идут через конструкции `признать_незнание`/`уточнить`; hedge-ответы (`ответить_с_оговоркой`) — из `constructions.json`.
5. Запустить `test_0_5_plan_epistemic.py` и `test_0_5_logs_plan.py`: при `include_text=false` в `RESPONSE_PLAN` только счётчики/коды (`schema`, `intent`-хэш, `construction_id`, `backend`, `fallback`, `claims_count`, `epistemic_counts`, `in_text_count`, `dropped_count`, `tone`, `effort`), нет имён/лемм/текста; при `include_text=true` — полный план с claims; `REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` присутствуют; логи не пишут в граф.

**Ожидаемый результат.** Правило и пороги соответствуют контракту §3.3, пороги берутся из конфига, `unknown`/`—`/dropped исключены из белого списка, текст без маркеров epistemic, JSONL-приватность соблюдена, тесты зелёные.

**Доказательство.** Вывод `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_logs_plan.py -q -o addopts=`; таблица фактических `epistemic` по 9 кейсам; фрагмент с `EpistemicConfig(0.9/0.4)`; фрагмент `RESPONSE_PLAN` (include_text=false) без сырых имён; фрагмент `turn.plan.claims` (ТС-02).

**Критерий PASS/FAIL.** PASS — все пункты 1–5 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-05. Verifier проверяет realizer; `partial_drop` сохранён и обработан (P2)

**Цель.** Проверить вызов `Verifier.verify` из `Dialogue._realize` с белым списком `plan.allowed_statements()` и `mode=None`, действие safety/language/claims/number/stale-проверок, сохранение и обработку `partial_drop`, неизменность API `VerificationResult`/`ClaimVerdict` и старых verifier-тестов.

**Предусловия.** Код 0.5; `griga/dialogue.py` (`_realize`, `_apply_partial_drop`, `_template_only_drop`), `griga/speech/verifier.py`; `MemoryStorage`; подмена `realizer.realize` для искусственных планов; тесты `tests/test_0_5_verifier_realizer.py`, `tests/test_m45_verifier.py`, `tests/test_m47_4_claim_verifier.py`, `tests/test_m40_verifier_v2.py`, `tests/test_m44_count.py`.

**Данные.** Обычный ответ realizer'а; план с двумя предложениями («Трава — это растение. Луна — это сыр.»), где второй claim не в белом списке; план «Hello world.» (language-отказ); «Как приготовить борщ?» (safety-отказ); пустой после drop план; spy на `verifier.verify`; `VerificationResult`/`ClaimVerdict`.

**Шаги.**
1. Spy на `verifier.verify` при обычном ходе: проверить аргументы `allowed_facts=plan.allowed_statements()`, `intent=plan.intent`, `mode=None`, `focus=<lemma>`; `allowed=True`; `plan.text == verification.text == turn.response`; `VERIFIER_RESULT` в лог без сырых строк.
2. Safety/language: подменить `realizer.realize` на запрещённый/английский текст → `allowed=False`, `reason="safety"`/`"language"` → `Realizer.fallback` → `REALIZER_FALLBACK` (`reason="verifier_reject"`), пользователь не видит отклонённый текст.
3. Claims/числа/stale: проверить, что claim вне белого списка даёт hard-нарушение (в тесте `test_0_5_verifier_realizer.py` через `partial_drop`/fallback; старые verifier-тесты покрывают hallucination/числа/stale); проверить, что `test_m45_verifier.py`, `test_m47_4_claim_verifier.py`, `test_m40_verifier_v2.py`, `test_m44_count.py` зелёные.
4. `partial_drop`: план из двух предложений с одним unsupported-claim → `VerificationResult.allowed is True`, `partial is True`, `reason == "partial_drop"`, `text == "Трава — это растение."`, `dropped_sentences == ["Луна — это сыр."]`; `VERIFIER_DROP` в логе; claim вырезанного предложения `dropped_by_verifier=True` и `in_text=False`; уцелевший `in_text=True`; `plan.text` = уцелевший текст. Если вырезано всё/пусто → `allowed=False` или пустой текст → fallback `unknown` (`REALIZER_FALLBACK`), непроверенный/пустой текст не показывается.
5. Проверить неизменность `VerificationResult`/`ClaimVerdict` (поля) и прямой API `Verifier.verify(..., mode=...)` (SOFT_MODES остаётся как прямой API, в потоке `Dialogue` `mode=None`).
6. Выполнить `pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py -q -o addopts=` (и дополнительные verifier-тесты).

**Ожидаемый результат.** Verifier вызывается со строгим режимом и белым списком плана; safety/language/claims/stale работают; `partial_drop` сохранён, помечает dropped claims и пересчитывает `in_text`; пусто/отказ → fallback из банка; API Verifier не изменён; тесты зелёные.

**Доказательство.** Вывод `pytest` (44 passed по 5 файлам); фрагмент `VerificationResult`/плана для `partial_drop` (allowed/partial/reason/text/dropped_sentences, dropped_by_verifier/in_text); фрагмент `VERIFIER_DROP`/`REALIZER_FALLBACK` из захвата лога; сигнатура `Verifier.verify` и поля `VerificationResult`.

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-06. Feature-flag `[generator] backend`, `Dialogue(generator_backend=)`, легаси не сломан (P3; P4 — финал)

**Цель.** Проверить финальное состояние P4: единственный допустимый `backend="realizer"`, явные `ValueError` на `"llm"`/`[llm]`/неизвестный backend, отсутствие LLM-параметров/флагов, неизменность сигнатуры `Dialogue.turn` и полей `TurnResult`, легаси-режим, `--text` без строки состояния, `--resume`/`--session` 0.4.

**Предусловия.** Код 0.5 (P4 выполнен); `config.toml` (`[generator] backend="realizer"`, `[epistemic]`); `griga/config.py`, `griga/dialogue.py`, `griga/interfaces/{cli,agent}.py`; `MemoryStorage`; временный пользователь Postgres `tmp05_…` для живого CLI (с очисткой); тесты `tests/test_0_5_feature_flag.py`, `tests/test_0_4_cli_dialog.py`, `tests/test_cli.py`, `tests/test_agent_cli.py`.

**Данные.** `Config().generator.backend`, `load_config()`/`config.toml`; временные TOML с `backend="llm"`, `[llm]`, `backend="Realizer "`, `backend="unknown"`, `[generation]`; `Dialogue(generator_backend=...)`; `inspect.signature(Dialogue.turn)`; `TurnResult`/`TurnSnapshot` поля; легаси `Dialogue(graph, cfg)`; CLI `chat --user tmp --text "привет"`, интерактив `/status`/`/history`/`/exit`, `--resume` без открытой, `--session` с неизвестным id; `--help` CLI/agent.

**Шаги.**
1. Проверить `load_config("config.toml").generator.backend == "realizer"` и `Config().generator.backend == "realizer"`; старый конфиг без секции → `"realizer"`; `" Realizer "` нормализуется; неизвестный backend → `ValueError`; `backend="llm"` → `ValueError` с понятным сообщением; секция `[llm]` → `ValueError` (`unknown section`); `[epistemic]` на месте.
2. Проверить `backend="realizer"`: `dialogue.realizer is not None`, `verifier is not None`, `generator_backend == "realizer"`, нет атрибутов `stylist`/`use_llm_stylist`/`last_llm_text`/`last_llm_verification`; `Dialogue(generator_backend="llm")` и `"unknown"` → `ValueError`; LLM не вызывается.
3. Проверить `Dialogue.turn`: `inspect.signature` = `(self, text: str) -> TurnResult` (2 параметра, аннотация `str`); поля `TurnResult` (`user_text`, `response`, `parse`, `applied`, `memory`, `intent`, `construction_id`, `attempts`, `learned`, `forgotten`, `anomalies`, `stats`, `mode`, `reflection`, `plan`) сохранены, `plan` с дефолтом `None`; `TurnSnapshot.plan` есть; для обычного хода realizer'а `plan is not None?`; для ingest `plan is None`; restore — по контракту.
4. Легаси-режим: `Dialogue(graph, cfg)` без `session_meta`/`resume_episode` — `Channel.TEST`, нулевой `SessionBudget(0,0,0,0)`, `last_activity_at=None`; `test_m45_dialog_regression.py` без стилиста зелёный; `tests/test_0_4_cli_dialog.py`, `tests/test_cli.py`, `tests/test_agent_cli.py` зелёные.
5. Живой CLI на временном пользователе: `chat --user tmp --text "привет"` → `rc=0`, ответ `Гриша: …`, отсутствует строка состояния `[ход` (при файловом логировании печатаются строки путей `Трассировка:`/`JSONL:` — не строка состояния); сессия `closed`, слот 0. Интерактив `/status`/`/history`/`/exit` → `rc=0`, баннер, `ходов в сессии: 0`, «История диалога пуста.», «До встречи.», слот `1/4` во время и `0` после. `--resume` без открытой сессии → `rc=2`; `--session` с несуществующим id → `rc=2`.
6. Проверить P4-финал CLI/agent: `--llm-stylist` и `--generator` отсутствуют (парсеры отклоняют, `SystemExit`), `--help` не содержит LLM/Ollama/этих флагов; `interfaces/**` без LLM-упоминаний.

**Ожидаемый результат.** После P4 допустим только `realizer`; `"llm"`/`[llm]`/неизвестное значение дают `ValueError`; LLM-атрибуты и флаги удалены; `Dialogue.turn` и `TurnResult` совместимы (аддитивное `plan`); легаси/`--text`/`--resume`/`--session` не сломаны; тесты зелёные.

**Доказательство.** Вывод `pytest tests/test_0_5_feature_flag.py tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=`; фрагмент `inspect.signature(Dialogue.turn)` и легаси `session_meta`; фрагменты `ValueError`; фактический вывод живого CLI на временном пользователе (rc/баннер/`/status`/история; сессии/слоты временного пользователя удалены).

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-07. Регрессия 25 реплик с realizer'ом; baseline 0.1 не перезаписан; гейт P3 (P3)

**Цель.** Подтвердить регрессию 25 реплик `tests/test_m45_dialog_regression.py::TEXTS` с `backend="realizer"` (`allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline, без fallback, с планом/claims/epistemic), артефакт `30-regression-realizer.json`, неизменность baseline 0.1 и `capture_regression_baseline.py --check`.

**Предусловия.** Код 0.5; baseline `bug-reports/phase0-01/14-regression-baseline.{json,md}`; артефакт `bug-reports/phase0-05/30-regression-realizer.json`; `tests/test_0_5_realizer_regression.py`, `tests/test_m45_dialog_regression.py`, `bug-reports/phase0-01/tools/capture_regression_baseline.py`.

**Данные.** 25 реплик `TEXTS`; `Config(memory=MemoryConfig(top_k=8), generator=GeneratorConfig(backend="realizer"))`; `KnowledgeGraph(MemoryStorage())`, `learning=False`; `check_assertions`; sha256 baseline-файлов до/после; `30-regression-realizer.json`.

**Шаги.**
1. Выполнить `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=`: 3 + 9 = 12 passed.
2. Проверить по результатам регрессии: для всех 25 `Verifier.verify(response, parse.facts(), intent=turn.intent)` → `allowed is True` (25/25); контрольные утверждения baseline (`check_assertions`) — PASS, `failed=0`; `response_sha256` = baseline 25/25; `construction_id != "fallback"`; `turn.plan is not None`, `plan.backend == "realizer"`, `schema`, claims/epistemic присутствуют.
3. Проверить `30-regression-realizer.json`: `totals.turns=25, allowed=25, failed=0, sha_match=25, fallback_count=0`; `baseline.rewritten=false`; `baseline.json_sha256_normalized=09b0c2a9…`; `json_file_sha256`/`md_file_sha256` совпадают с файлами; все 25 `status=PASS`, `plan.backend=realizer`, `schema`, `fallback=None`, `construction_id != fallback`.
4. Зафиксировать sha256 `14-regression-baseline.{json,md}` до и после прогонов; `git diff -- bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md` пуст; выполнить `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
5. Проверить, что гейт P3 (результат регрессии 25) зафиксирован в `20-anton-report.md` и `22-dasha-report.md` (ТС-07 PASS); без него ТС-08+ не принимаются.

**Ожидаемый результат.** `allowed=25`, `failed=0`, `sha_match=25`, `fallback_count=0`, артефакт соответствует baseline, baseline-файлы не перезаписаны (sha256 прежние), `--check` OK, `m45_dialog_regression` 9 passed, гейт P3 зафиксирован.

**Доказательство.** Выводы `pytest` (12 passed), `capture_regression_baseline.py --check`; sha256 baseline до/после; фрагмент `30-regression-realizer.json` (`totals`, `baseline`, первая запись `turns[0]`); фрагмент плана одной реплики (claims/epistemic).

**Критерий PASS/FAIL.** PASS — все пункты 1–5 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-08. Удаление LLM: файлы/символы/конфиг удалены; grep-критерий; исторические остатки (P4)

**Предусловия.** Подтверждение пользователя о ручной проверке `.env` (зафиксировано в `20-anton-report.md`: `keys_total=2`, `has_llm=False`, `llm_keys` пуст; без значений) и гейт P3 (ТС-07 PASS).

**Цель.** Проверить удаление LLM-инфраструктуры (файл, символы, конфиг, флаги, зависимость), grep-критерий (0 строк вне белого списка), отсутствие LLM-событий в новых логах, историческую неизменность и закрытие `DEBT-326/327/329`.

**Предусловия.** Код 0.5 (P4); `griga/speech/stylist.py` отсутствует; `config.toml`; `requirements.txt`; `griga/dialogue.py`, `griga/config.py`, `griga/logger.py`, `griga/interfaces/{cli,agent}.py`, `interfaces/**`; `docs/DEBT.md`, `CHANGELOG.md`, `docs/adr/*`, `bug-reports/phase0-01/12-llm-traces.*`; `tests/test_0_5_no_llm.py`.

**Данные.** Проверка `Test-Path griga/speech/stylist.py`; `import griga.speech.stylist`; grep по `griga/dialogue.py` (удалённые имена), `griga/logger.py` (`LLM_*`/`ARBITER`), `griga/config.py`/`config.toml`; `git grep requests -- griga scripts`; `git grep`-критерий из `13`/`11` §10; `--help` CLI/agent; `interfaces/*.ps1`/`README.md`; новый JSONL-прогон `Dialogue` на `MemoryStorage`; `git diff` исторических/живых доков; `docs/DEBT.md`; `tests/test_0_5_no_llm.py`.

**Шаги.**
1. Проверить отсутствие `griga/speech/stylist.py`; `import griga.speech.stylist` → `ModuleNotFoundError`; в `griga/speech/__init__.py` нет `LLMStylist`, `DEFAULT_MODEL`, `REASONING_INTENTS`, `normalize_intent`; `verifier.py` не содержит `LLMStylist`; `dialogue.py` — 0 вхождений `LLMStylist`, `use_llm_stylist`, `stylist`, `last_llm_text`, `last_llm_verification`, `SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_choose_response`, `_stylize`, `_llm_context`, `fact_coverage`, `_stale_fact(s)`/`_stale_fallback`, `_WHY_*`, `_arbiter_allowed_facts`.
2. Проверить `config.toml`/`griga/config.py`: нет `[llm]`, `LLMConfig`, полей `use_llm_stylist`/`model`/`reasoning_model`/`router`/`url`/`timeout`; `[generator] backend="realizer"` — единственное допустимое значение (`"llm"`/`[llm]` → `ValueError`); `[epistemic]` на месте; `requirements.txt` без `requests`; `git grep -n -I -i "requests" -- griga scripts` → 0.
3. Проверить интерфейсы: `cli.py`/`agent.py` без `--llm-stylist`/`--generator`; `--help` не содержит LLM/Ollama/`--llm-stylist`; `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md` без LLM-упоминаний.
4. Проверить логи: `griga/logger.py` без веток/строк `LLM_PROMPT`, `LLM_MODEL`, `LLM_RAW_OUTPUT`, `LLM_RETRY`, `LLM_RETRY_OUTPUT`, `LLM_REJECTED`, `ARBITER`; новый прогон `Dialogue` (`SessionLogger`) на `MemoryStorage` не содержит событий `LLM_*`/`ARBITER`, содержит `RESPONSE_PLAN`/`VERIFIER_RESULT` (и `REALIZER_FALLBACK`/`VERIFIER_DROP` в сценариях fallback/drop); старые `logs/*` не изменены/не в git (`git status -- logs` пуст, `logs/`/`*.jsonl` в `.gitignore`).
5. Выполнить grep-критерий:
   ```powershell
   git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
   ```
   Ожидается 0 строк вне белого списка (только `source="llm"` в `parser.py`/`verifier.py` и тесте perception-метки, ≤6 строк); `pytest tests/test_0_5_no_llm.py -q -o addopts=` зелёный.
6. Проверить историческое: `CHANGELOG.md` — новая запись 0.5 в `[Unreleased]`; `docs/adr/*`, `bug-reports/bug-*.md`/`README.md`, `12-llm-traces.*` без изменений; `docs/DEBT.md` — только статусы `DEBT-326/327/329` (closed + причина); живые доки (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP` и др.) не изменены; новые `docs/adr/0052*` от исполнителей не созданы.
7. Проверить `docs/DEBT.md`: `DEBT-326`, `DEBT-327`, `DEBT-329` — `closed` с причинами; D-05 зафиксирован как перенесённый в 0.9 (`10` §7, `12` §2/§5, `20`).

**Ожидаемый результат.** LLM-файл/символы/конфиг/флаги/`requests` удалены; grep-критерий — 0 вне белого списка; новые логи без `LLM_*`/`ARBITER`; исторические артефакты не тронуты; DEBT закрыты; `test_0_5_no_llm.py` зелёный.

**Доказательство.** Вывод grep-критерия (2 строки белого списка); вывод `pytest tests/test_0_5_no_llm.py`; `import … → ModuleNotFoundError`; фрагмент `config.toml` (`[generator] backend="realizer"`, без `[llm]`); нулевые счётчики имён в `dialogue.py`/`logger.py`; фрагмент событий нового JSONL-прогона; `git diff` исторических/живых доков; фрагмент `docs/DEBT.md` (DEBT-326/327/329 closed); отметка `.env` в `20` (без значений).

**Критерий PASS/FAIL.** PASS — все пункты 1–7 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-09. Только русский MVP: нет `en`/`zh`-заглушек; Phase 2 не тронут (P4)

**Цель.** Проверить, что банк конструкций и новые модули — только русские, `en`-ветки `relative_time.py` удалены, коды языков `language.py` сохранены как параметр сессии 0.4, а Phase 2 (синонимы/мультиязычность) не затронут.

**Предусловия.** Код 0.5 (P4); `griga/session/relative_time.py`, `griga/speech/constructions.json`, `griga/speech/language.py`, `griga/speech/realizer.py`, `griga/speech/construction_nodes.py`; `tests/test_0_5_russian_only.py`, `tests/test_0_4_relative_time.py`, `tests/test_m41_language.py`, `tests/test_m49_language_profile.py`; `data/synonyms.json` и загрузчики.

**Данные.** Исходники `relative_time.py`, `realizer.py`, `construction_nodes.py`; JSON-банк 175 конструкций; `SUPPORTED_LANGUAGES`; `format_moment`/`resolve_relative`/`describe_relative`; реплика/сценарий «концерт»; `git diff` по `data/`/`griga/memory`/Phase 2-файлам.

**Шаги.**
1. Проверить `griga/session/relative_time.py`: нет `_MONTHS_EN` и веток `if lang == "en"`; `format_moment(..., language="ru")`/`describe_relative`/`resolve_relative` работают; сценарий «концерт» — ровно «26 декабря, суббота, 21:00»; параметр `language` сигнатуры сохранён; `test_0_4_relative_time.py` зелёный.
2. Проверить `constructions.json`: все 175 шаблонов — русские (кириллица/цифры/пунктуация/пробелы; латинские имена допустимы только как значения слотов; зафиксировать исключения, напр. литерал `X` в `clarify_definition_unclear`, если он есть); нет `en`/`zh`-конструкций/заглушек; `realizer.py`/`construction_nodes.py` без веток `"en"`/`"zh"`.
3. Проверить `griga/speech/language.py`: `SUPPORTED_LANGUAGES == ("ru","en","zh")`, алиасы/детектор сохранены; `test_m41_language.py`/`test_m49_language_profile.py` (без LLM-частей) зелёные; `UserDirectory.set_language`/CLI `--language` работают.
4. Проверить отсутствие стилиста с `zh`-веткой (ТС-08), отсутствие новых `en`/`zh`-словарей/шаблонов в `griga/`; зафиксировать перечень оставшихся `"en"`/`"zh"`-литералов (ожидаемо только `language.py`/детектор/тесты).
5. Проверить Phase 2: `git diff`/`git status` — `data/synonyms.json`, synonyms-загрузчики, `UserDirectory`/azbuka не изменены сверх 0.5.
6. Выполнить `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=`.

**Ожидаемый результат.** Русский банк/модули без en/zh-заглушек; `relative_time.py` без `en`-веток; сценарий концерта — «26 декабря, суббота, 21:00»; коды языков `language.py` сохранены; Phase 2 не тронут; тесты зелёные.

**Доказательство.** Вывод `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=`; проверка `_MONTHS_EN`/`lang == "en"` → False; результат сканирования `constructions.json` (0 CJK, перечень латинских исключений); вывод `SUPPORTED_LANGUAGES`/`format_moment`; перечень `en`/`zh`-литералов; `git diff --stat -- data` пуст.

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-10. Тесты 0.5, полный pytest, `[pg]`, pyflakes, миграция, DoD-арифметика (P1–P4)

**Цель.** Проверить наличие/зелёность новых тестов 0.5, удаление/переписывание LLM-тестов без ослабления ядра, полный pytest, `[pg]`, pyflakes, миграцию/все `--check` 0.1, сканер `test_0_3_no_direct.py` и точную арифметику DoD.

**Предусловия.** Код 0.5 (P0–P4); PostgreSQL доступна; `tests/test_0_5_*.py`; `scripts/migrate_0_2.py`; `bug-reports/phase0-01/tools/*`; `tests/test_0_3_no_direct.py`.

**Данные.** 9 обязательных новых файлов (`construction_nodes`, `plan_epistemic`, `realizer`, `verifier_realizer`, `feature_flag`, `logs_plan`, `realizer_regression`, `no_llm`, `russian_only`) + `test_0_5_generated_source.py`; перечень удалённых LLM-тестов (`test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py`, `test_m46_source_llm.py` → `test_0_5_generated_source.py`); перечень переписанных тестов `11` §9; полный набор `tests/`; `pytest -m pg`; `pyflakes griga scripts`; `migrate_0_2.py --check`; `map_llm_traces.py/triage_debt.py/collect_dead_code.py/capture_regression_baseline.py --check`.

**Шаги.**
1. Проверить существование и зелёность новых файлов `tests/test_0_5_{construction_nodes,plan_epistemic,realizer,verifier_realizer,feature_flag,logs_plan,realizer_regression,no_llm,russian_only}.py` (+ `test_0_5_generated_source.py`).
2. Проверить отсутствие удалённых LLM-тестов; переписанные тесты — без `LLMStylist`/`FakeStylist`-LLM-ожиданий; ядро не ослаблено/не удалено (кроме LLM-специфичных).
3. Выполнить полный `pytest -q -o addopts=`: ожидается `0 failed`, `6 skipped` (исторические m46/m47_2/m48 без локальных логов 14–17.12 — не новые), `passed = 1347 − удалённые + новые`; проверить точную арифметику (сколько удалено/добавлено/переписано) и отсутствие тестов, требующих Ollama/сеть.
4. Выполнить `pytest -q -o addopts= -m pg`: ожидается `7 passed`, skip нет (если БД недоступна — skip фиксируется как непроверенное, не PASS).
5. Выполнить `pyflakes griga scripts`: без новых ошибок (допустимы известные 4: `forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`).
6. Выполнить `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`; все `--check` 0.1 (`map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check`, `capture_regression_baseline.py --check`) → `CHECK OK`; `test_0_3_no_direct.py` зелёный, allowlist не расширен.
7. Проверить `tests/test_0_5_no_llm.py` (отсутствие `LLMStylist`/`requests`/`--llm-stylist`/`[llm]`) и `tests/test_0_5_russian_only.py` зелёные.

**Ожидаемый результат.** Новые тесты зелёные; LLM-тесты удалены/переписаны без ослабления ядра; полный pytest — `0 failed`, `6 skipped` (по букве ТС), арифметика сходится; `[pg]` — `7 passed` без skip; pyflakes — только 4 известных; migrate/`--check` — `CHECK OK`; `test_0_3_no_direct.py` зелёный; `no_llm`/`russian_only` зелёные.

**Доказательство.** Итоговая строка `pytest -q -o addopts=` и арифметика; вывод `pytest -m pg`; вывод `pyflakes`; вывод `migrate_0_2.py --check`; выводы `--check` 0.1; перечень удалённых/новых/переписанных тестов; `pytest tests/test_0_3_no_direct.py`; `pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py`.

**Критерий PASS/FAIL.** PASS — все пункты 1–7 подтверждены воспроизводимо, включая точное соответствие DoD-арифметике (в т.ч. `6 skipped`); FAIL — любой пункт не выполнен/не подтверждён/расходится с требованием.

---

## ТС-11. Документы, ADR-вход, D-05, `.env`, DEBT, CHANGELOG (P0/P2/P4)

**Цель.** Проверить комплект документов `bug-reports/phase0-05/`, полноту `12-adr-input.md` и `20-anton-report.md`, фиксацию D-05→0.9, отметку о ручной проверке `.env` (без значений), CHANGELOG/DEBT и неизменность живых доков/истории.

**Предусловия.** Артефакты `bug-reports/phase0-05/`; `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`; `docs/DEBT.md`, `CHANGELOG.md`, `docs/adr/`; `griga/storage/*`, `griga/graph/*`, `griga/perception/materialize.py`; `.env.example`.

**Данные.** Листинг `bug-reports/phase0-05/`; фрагменты `12-adr-input.md`, `20-anton-report.md`; `git diff --stat` по ACL/`materialize`/`graph.py`, живым докам, истории, `docs/adr`; `docs/DEBT.md`; `CHANGELOG.md`; отметка `.env`; поиск `docs/adr/0052*`.

**Шаги.**
1. Проверить наличие в `bug-reports/phase0-05/`: `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md` (и статус `99-final-report.md` — по плану пишет архитектор после отчётов); `00-source-plan-0.5.md` и `01-brief-stepa.md` не перезаписаны/не изменены.
2. Проверить `12-adr-input.md`: контекст, решения 1–10, таблица «кто заполняет/читает/при отсутствии», альтернативы, последствия, каркас; рекомендация «ADR пишет пользователь»; ADR-текст не подменён исполнителями (`docs/adr/0052*` отсутствует).
3. Проверить D-05: «перенесено в 0.9» зафиксировано в `10` §7, `12` §2/§5, `20`; ACL/`materialize`/`graph.py` не изменены (`git diff` пуст); `phase0-02/14-known-limitations.md` не переписан.
4. Проверить `.env`: в `20-anton-report.md` есть отметка о ручной проверке лидом только имён (`keys_total=2`, `has_llm=False`, `llm_keys` пуст) без значений; `.env` не открывался/не цитировался; `.env.example` не изменён.
5. Проверить `CHANGELOG.md` — запись 0.5; `docs/DEBT.md` — `DEBT-326/327/329` closed с причинами (только эти строки); живые доки (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP` и др.) не изменены (перечень LLM-упоминаний — в `20`).
6. Проверить `20-anton-report.md`: изменённые/новые/удалённые файлы, фактические проверки P1–P4, отклонения, арифметика тестов, grep-вывод, перечень живых доков с LLM-упоминаниями, подтверждение `.env`-шага, открытые вопросы.

**Ожидаемый результат.** Комплект документов на месте (кроме `99-final-report.md`, создаваемого архитектором после приёмки), `12` заполнен, D-05 зафиксирован, `.env`-отметка присутствует без значений, CHANGELOG/DEBT в пределах разрешённого, живые доки/история/ACL не изменены.

**Доказательство.** Листинг `bug-reports/phase0-05/`; фрагменты `12-adr-input.md`/`20` (D-05, `.env`-отметка, DEBT, grep, арифметика, живые доки); `git diff --stat` ACL/`materialize`/`graph.py`/живых доков/истории — пусто; отсутствие `docs/adr/0052*`; diff `docs/DEBT.md` (3 строки).

**Критерий PASS/FAIL.** PASS — все пункты 1–6 подтверждены воспроизводимо (с оговоркой по `99` — зона архитектора); FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-12. Git-гигиена и неизменность графов Даши/«пользователь» (P1–P4, финал)

**Цель.** Подтвердить неизменность эталонных графов и baseline, чистоту git-состояния (ветка/HEAD/`main`/тег/индекс/untracked/`.gitignore`) и отсутствие временных записей после всех прогонов.

**Предусловия.** Все прогоны ТС-01…ТС-11 выполнены; временный пользователь и его сессии удалены; служебная сессия/квота Даши удалены; baseline-файлы не изменялись.

**Данные.** SQL-выборки до/после (пользователи, узлы/рёбра по владельцам/слоям, NULL, construction, sessions, temp users, pool, quotas); sha256 baseline `14-regression-baseline.{json,md}` до/после; `git status --short`, `git diff --cached --name-only`, `git branch --show-current`, `git rev-parse HEAD/main/origin/main`, `git show-ref --tags v0.10.1`/`git rev-parse v0.10.1^{commit}`, `git check-ignore logs/`, `git status -- logs`, `git diff` baseline/требований/`pyproject.toml`.

**Шаги.**
1. SQL-сверка до и после всех прогонов: Даша 18/6 (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1),('user','legacy',4),('user','user',1)]` — 5 user/1 session, 4 legacy/2 user); «пользователь» 200/258 (`node_layers [('global','system',1),('user','legacy',199)]`; рёбра `global/legacy 15, global/system 10, self/legacy 7, session/legacy 1, user/legacy 225`); NULL scope/origin 0/0; `python -m griga users` — 3 профиля; `sessions_total=0`; `temp_users=0`; пул `slots_used=0/16`; `SELECT count(*) FROM nodes WHERE type='construction'` = 0; `owner_id=Даша` узлы 18 / рёбра 6.
2. Проверить baseline 0.1: sha256 `14-regression-baseline.{json,md}` до/после совпадают; `git diff -- bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md` пуст; `30-regression-realizer.json` создан отдельно и не перезаписан.
3. Проверить git: ветка `foundation`; `HEAD 8aceef9` (коммитов Даша/Антон не создают); `main`/`origin/main` = `985463a`; тег `v0.10.1` — аннотированный объект → коммит `518569c`; `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве и не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не в индексе/не читался; `logs/`/`*.jsonl` в `.gitignore`, `git status -- logs` пуст; новых зависимостей, кроме удаления `requests`, нет; `requirements.txt`/`pyproject.toml` проверены.
4. SQL-сверка данных пользователей: никаких тестовых записей в графах Даши/«пользователь»; временные пользователи `tmp05…` удалены; `sessions` пуст; пул `0/16`; `temp_users=0`.
5. Проверить наличие артефактов `10/11/12/13/20/21/22/99` (99 — архитектор), таблицу `ТС | PASS/FAIL | факт | доказательство` в `22-dasha-report.md`, дефекты с шагами воспроизведения, честную фиксацию `[pg]`/skip.

**Ожидаемый результат.** Графы и baseline идентичны эталону до/после; git-гигиена соблюдена; временные пользователи/сессии удалены; артефакты на месте; `22` содержит таблицу ТС и дефекты.

**Доказательство.** SQL-выборки до/после (счётчики/слои/рёбра, без личных текстов); sha256 baseline до/после; вывод git-команд (`status --short`, `diff --cached --name-only`, `branch`, `rev-parse`, `show-ref --tags`, `check-ignore logs/`); листинг артефактов; таблица ТС в `22-dasha-report.md`.

**Критерий PASS/FAIL.** PASS — все пункты 1–5 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## Приложение: карта ТС → фаза → ключевые команды

| ТС | Фаза | Команды (минимум) |
|---|---|---|
| ТС-01 | P1 | `pytest tests/test_0_5_construction_nodes.py -q -o addopts=`; SQL count construction = 0 |
| ТС-02 | P1–P2 | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=` |
| ТС-03 | P2 | `pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=` |
| ТС-04 | P1–P2 | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_logs_plan.py -q -o addopts=` |
| ТС-05 | P2 | `pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py tests/test_m40_verifier_v2.py tests/test_m44_count.py -q -o addopts=` |
| ТС-06 | P3 (P4 финал) | `pytest tests/test_0_5_feature_flag.py tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=` |
| ТС-07 | P3 (гейт) | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=`; `capture_regression_baseline.py --check` |
| ТС-08 | P4 | grep-критерий; `pytest tests/test_0_5_no_llm.py -q -o addopts=` |
| ТС-09 | P4 | `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=` |
| ТС-10 | P1–P4 | `pytest -q -o addopts=`; `pytest -q -o addopts= -m pg`; `pyflakes griga scripts`; `migrate_0_2.py --check`; все `--check` 0.1 |
| ТС-11 | P0/P2/P4 | листинг `bug-reports/phase0-05/`; фрагменты `12`/`20`; `git diff --stat` ACL-файлов |
| ТС-12 | финал | SQL-сверка Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля; `git status`; sha256 baseline |
