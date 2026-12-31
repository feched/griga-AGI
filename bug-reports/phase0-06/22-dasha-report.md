# 22-dasha-report.md — Отчёт Даши о приёмке блока 0.6 «Трассировка причины (`answer_trace`)»

- **Дата:** 31.12.2026
- **Ветка / HEAD:** `foundation`, HEAD `4164919bd5eaaf2713aa31f7f737356907ef8247` = `origin/foundation`; `main`/`origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85`; тег `v0.10.1` (аннотированный объект `ee36c65e02c1c9b4f4dd9105f2dc4621468389c6`) → коммит `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронуты.
- **Среда:** Windows, PowerShell, `.\.venv\Scripts\python.exe`, запуск из корня `H:\GRISHA\griga-v01`.
- **Область:** ТС-01…ТС-12 (`13-dasha-requirements.md`); формальные сценарии — `21-dasha-scenarios.md`.
- **Ограничения соблюдены:** `griga/`, `tests/`, `scripts/`, `docs/`, `config.toml` не правились; коммитов/тегов/веток/пуша/стейджа нет; 17 удалённых `bug-reports/*.md` остаются ` D` в рабочем дереве и не в индексе; личный untracked txt в `docs/` не индексирован; `.env` не открывался и не цитировался (для DSN использовался штатный `load_dotenv` без вывода значений); сырые личные тексты из `logs/` в отчёт не копировались (только пути, схема, счётчики/хэши); записаны только `21-dasha-scenarios.md` и `22-dasha-report.md`.
- **Живая консоль Даши:** запущенной консоли/процесса `python -m griga chat` и окна Гриши не обнаружено (`Get-CimInstance Win32_Process`, `Get-Process` — пусто). Зафиксировано; выполнен безопасный прогон `chat --user "Даша"` с подачей `/status`, `/history`, `/exit` (ходов 0); созданные строки сессии и `user_quotas` удалены, граф Даши не изменился (18/6).
- **Запись/трассы:** все проверки записи — только `MemoryStorage` (pytest/временные скрипты) с временными `owner_id=uuid4()`; в рабочую БД — только read-only SQL и очистка единственной временной сессионной строки/квоты от безопасного CLI-прогона. Временные пользователи Postgres не создавались (`temp_users=0`).

## 1. Итоговая таблица

| ТС | PASS/FAIL | Факт | Доказательство (команда/вывод/файл/строка) |
|---|---|---|---|
| ТС-01 Конфиг `[tracing]` и чистый `AnswerTraceBuilder` | **PASS** | `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`; `Config().tracing` и `load_config()` дают дефолты; `"tracing"` в `_KNOWN_SECTIONS`; `config.toml` содержит `[tracing]` с комментариями (`# Блок 0.6`, `enabled = true`, `max_trace_claims = 8`, `retention_days = 7`); старый конфиг без секции → дефолты; кастомный (`false/2/3`) читается; невалидные (`<0`, `<1`, bool вместо int, строка вместо bool) → `ValueError`; `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS` = 3 значения; `is_service_node`: `service=True`/`kind in {answer_trace,session_episode,reflection}` → True, обычный/`None`/без metadata → False; таблица `should_trace` (supported/unsupported/zero+extra-unsupported/zero-plain/3 service-интента с claims/`plan=None`/unknown `"—"`) полностью совпала; `build` собирает поля/вердикты/источники/агрегаты и инвариант; `claim_hash` = `sha256:`+64 hex, без кириллицы, детерминирован для ребра/узлов (порядок не важен), случайный для безопорных, `!= sha256(subject\|relation\|object)`; `to_metadata`: N=2 → 2 unsupported, N=4 → 2 unsupported + 2 supported (0.7, 0.6), N=8 → 8+1 хэш, N=0 → 0+9 хэшей, равная активация → `claim_hash` ↑, агрегаты `(9,7,2,has_unsupported=True)` при любом N; в metadata/log нет `subject/object/label/text` и слов claim'ов; `to_log_payload` — только счётчики/коды/хэши | `pytest` 6 файлов 0.6 → **48 passed** (§3.1); `-k "limit or priority or max_trace"` → **2 passed, 9 deselected**; сценарный вывод (§3.1); `griga/tracing/marks.py:11–22`, `builder.py:49–64,166–270,382–483` |
| ТС-02 Узел `answer_trace` в пользовательском контексте и изоляция легаси | **PASS** | Значимый ход на `MemoryStorage`/временном `owner_id`/`session_id`: `turn.answer_trace` — `AnswerTrace`, `dialogue.last_answer_trace is turn.answer_trace`, `answer_traces[-1]` тот же; узел `NodeType.EVENT`, `name=f"answer_trace_{session_id}_{turn_id}"`, `owner_id`, `scope="user"`, `origin="inferred"`, `confidence=1.0`; metadata содержит все обязательные поля (`schema="griga.answer_trace.v1"`, `kind="answer_trace"`, `service=True`, `source="answer_trace"`, `owner_id`, `session_id`, `scope="user"`, `turn_id` int, `intent`, `construction_id`, `answer_source`, счётчики, `has_unsupported`, `epistemic_counts` с ключами `know/suppose/unknown`, `claims`≤N, `other_claim_hashes`, `other_claims_count`, `created_at` ISO, `max_trace_claims`); в JSON metadata нет слов реплики и ключей `subject/object/label/text`; `graph_events`: `entity_type="node"`, `action="create"`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id`; повторный `writer.write` не создаёт второй узел; legacy `owner_id=None`: 0 узлов `answer_trace`, но `turn.answer_trace` есть (scope `"session"`) и `ANSWER_TRACE` эмитится; `enabled=false`: ни узла, ни трассы, ни события; ingest/restore: `answer_trace is None`, ingest `plan is None`, узлов 0; `Dialogue.turn` сигнатура `(self, text: 'str') -> 'TurnResult'`, `TurnResult.answer_trace` default `None` | `pytest tests/test_0_6_answer_trace_node.py` (9 тестов в 48 passed); сценарный вывод (§3.2); `griga/tracing/service.py:70–116`; SQL `dasha_answer_trace=0`, `user_answer_trace=0`, `answer_trace_total=0` |
| ТС-03 Критерий значимого ответа (интеграция) | **PASS** | Обычный факт «трава — это растение»: трасса есть, `claims_total=1`; «привет» (`поздороваться`), «давай поговорим» (`small_talk`), реплика `dialogue_meta` → `answer_trace is None`, 0 узлов, события `ANSWER_TRACE` нет; unknown-вопрос «что такое bioshock?» (`признать_незнание`) → трасса/узел есть, claim `("—","unknown","supported","symbolic",-1)`, `claims_total=1`; синтетика `claims_total=0, has_unsupported=True` (unsupported-вердикт вне плана) → трасса есть, `claims_total=0`, `has_unsupported=True`, 1 узел; синтетика `claims_total=0, has_unsupported=False` → трассы/узла нет; регрессия 25 на `MemoryStorage` без `owner_id`: 25/25 allowed, failed=0, sha=baseline, `answer_trace`-узлов нет. **Наблюдение `20` §4.4 подтверждено:** в owner-контексте факт-узлы ушли в `quarantine`, claim получил `epistemic=unknown`, `verdict=unsupported` (см. §4.1) — на критерий трассировки не влияет | сценарный вывод (§3.3); `pytest tests/test_0_6_answer_trace_builder.py tests/test_0_6_answer_trace_node.py` (в 48); регрессия `12 passed`; `capture_regression_baseline.py --check` → CHECK OK |
| ТС-04 Лимит N и приоритет | **PASS** | Интеграция `max_trace_claims=2` (5 claims): в узле `claims_total=5`, подробных **2**, `other_claims_count=3`, `max_trace_claims=2`, 3 хэша; синтетика 9 claims: N=2 → 2 подробных unsupported (приоритет выше активации), `other=7`; N=4 → 2 unsupported + 2 supported с активацией 0.7/0.6, `other=5`; N=8 → 8 подробных, `other=1`; N=0 → 0 подробных, `other=9`; при равной активации порядок по `claim_hash` ↑ (первые 2 = отсортированные хэши); `other_claim_hashes` ⊆ хэшей claims (детерминизм); 3 claims/N=8 → все 3, `other_claims_count=0`, `other_claim_hashes=[]`; 3 unsupported/N=2 → 2 подробных, `claims_unsupported=3`, `has_unsupported=True`; агрегаты полны при любом N; текста в metadata нет | сценарный вывод (§3.4); `pytest tests/test_0_6_answer_trace_builder.py` (11 passed в 48); `-k "limit or priority or max_trace"` → 2 passed, 9 deselected; `builder.py:166–246` |
| ТС-05 `service`-фильтр в `Spreader`/`intents`/`find_visible_node` | **PASS** | `is_service_node` покрывает оба признака; `Spreader.initialize([service])` → `{}`, `step([service])` → `{}`, служебного нет в `last_activation`/`working_memory`; `prior_state={service:0.9, grass:0.5}` → служебный выброшен, обычная активация идёт; `_edge_allowed(edge_to_service)` → `False`; `_spreading_edges(grass)` не содержит ребро к service; `working_memory({service:1.0, plant:0.9})` → только обычный; `on_activate` для service не вызван; `session_episode`/`reflection` без `service` и произвольный `kind` с `service=True` ведут себя так же; `find_visible_node(service,...)` → `None` (для всех трёх kind), `find_node` сырой видит узел; `topic_node` при памяти/упоминании только service → `None`; `answer_topic(service)` → `None`; `personal_subgraph_targets` исключает service; `visible_edges` не возвращает ребро к service; обычные узлы не фильтруются; существующие тесты активации/0.5 зелёные | сценарный вывод (§3.5); `pytest tests/test_0_6_service_filter.py` (5 тестов в 48); полный pytest 1333 passed (включая `test_spreader.py`, `test_m50_activation.py`, `test_m50_weighted_spread.py`, `test_m50_context_edges.py`, `test_m50_personal_subgraph.py`, `test_m50_shared_scope.py`, `test_m48_service_words.py`) |
| ТС-06 Логи, приватность и отсутствие текста | **PASS** | `SessionLogger(include_text=False)`: 13 записей, все `schema="griga.trace.v1"`, `ANSWER_TRACE` 1 запись; ключи data: `answer_source, claim_hashes, claims_contradicted, claims_dropped, claims_soft, claims_stale, claims_supported, claims_total, claims_unsupported, construction_id, epistemic_counts, fallback, has_unsupported, intent, other_claims_count, schema, stored_claims, turn_id`; ключей `text/claims/subject/object/label` нет; слов «трава»/«растение» в JSONL нет; `claim_hashes` — строки `sha256:`; `seq/ts/dt_ms/turn` на месте; `stored_claims=1`, `other_claims_count=0`; при `include_text=true` (и `LoggingConfig(include_text=true)`) `ANSWER_TRACE` без текста/имён, а `RESPONSE_PLAN` содержит `text` и `claims` (1 claim) — как 0.5; событий LLM/`ARBITER` нет; `logger.py` импортирует только stdlib + `griga.session.time_provider` (AST: forbidden `[]`); `small_talk` с логгером: дельта узлов графа 0; значимый ход: дельта графа 3 (2 факт-узла в quarantine + 1 `answer_trace`), дельта `answer_trace`-узлов = 1, с логгером и без — одинаково `(3,1,True)`; `.gitignore` содержит `logs/` и `*.jsonl`; в JSONL нет текстов/имён; `ANSWER_TRACE` на explain-ход не эмитится (1 событие на факт+объяснение) | сценарный вывод (§3.6); `pytest tests/test_0_4_logs.py tests/test_0_5_logs_plan.py tests/test_m30_2_trace_logger.py` + `test_0_5_feature_flag.py`/`test_0_5_plan_epistemic.py`/`test_m20_causality.py`/`test_m39_penguins.py` → **64 passed**; `test_0_5_no_llm.py` и др. → **24 passed**; `.gitignore`; `logger.py:295–335` |
| ТС-07 Каскад, retention и `graph_events` | **PASS** (оговорка: PostgreSQL-ветка `delete_graph_events` отдельным `[pg]`-тестом не проверена — ограничение, не PASS для этой части; см. §4.2) | `purge_answer_traces(graph, owner_id=A)` → удалено 2 трассы A и их события, B и обычный узел A живы, прочее событие A живы, повторно 0; `purge_answer_traces_for_user` эквивалентен, после purge нет событий удалённых узлов и `owner_id=A, source="answer_trace"`, обычные события A не удалены; purge по `session_id` удаляет только трассы сессии; `close_session` → `ReflectionReport is not None`, узел сессии и его события удалены, `answer_traces=[]`, `last_answer_trace is None`, чужие узлы живы, повторный вызов вернул тот же report; retention (`now=2026-01-20T12:00Z`, 7 дней): удалено 3 (`-8д`, без `created_at`, нечитаемый), `-6д` жив, события удалённых удалены; `graph.delete_node` удаляет узел/индексы/инцидентные рёбра/storage, повторный — no-op, обычный узел не затронут; `storage.delete_graph_events` на `MemoryStorage` фильтрует по `entity_ids/owner_id/source`, пустой вызов → 0, несовпавшее событие с `before/after/session_id/scope` остаётся целым; `PostgresStorage.delete_graph_events` определён, но `[pg]`-теста нет; SQL: `answer_trace_total=0`, `graph_events_total=2950` (не изменился); полный `delete_user`/DEBT-015 → в 0.9 | сценарный вывод (§3.7); `pytest tests/test_0_6_trace_cascade.py` (6 тестов в 48); grep: `delete_graph_events` есть только в `tests/test_0_6_trace_cascade.py` (не `@pytest.mark.pg`); SQL (§3.10) |
| ТС-08 Формат объяснения на естественном языке | **PASS** | После хода с подтверждённым ребром («что такое трава?» → «Трава — это растение.») на «Объясни, почему ты сказал X» получен читаемый русский текст: шапка, «Рёбра, которые сработали: • трава — это → растение (вес 0.90)», «Утверждения ответа: • трава — это → растение: знаю точно», «Итог: утверждений 1, подтверждено 1, без опоры 0; знаю — 1, предполагаю — 0, не знаю — 0.», «Источник ответа: symbolic.»; нет `{`, `"claim_hash"`, `"schema"`; `turn2.intent="explain_answer"`, `construction_id="explain_answer_trace"`, `plan is None`, `answer_trace is None`; граф не изменён (узлы/рёбра), `last_answer_trace` прежний, `answer_traces` прежний, `ANSWER_TRACE` для объяснения не эмитится; `explain_last_answer()` и `explain_last_answer(turn_id=0)` дают тот же текст; синтетика `know/suppose/unknown` → «знаю точно»/«предполагаю»/«не знаю точно»; `unsupported/contradicted/dropped` → «не подтверждено графом»/«противоречит графу»/«вырезано проверкой»; узел с `other_claims_count=3` → «И ещё 3 утверждений без подробностей.», без `sha256`-дампа; claim без имён → `claim_hash_only`; удалённое ребро → «(сейчас недоступно)»; новый `Dialogue` → `no_trace` и на методе, и на «Почему ты так сказал?»; негативные фразы не перехватываются: «Объясни, почему небо голубое» → `tell_story`, «Почему/Из-за чего я пошел в военкомат?» → `answer_why`, «Почему трава зелёная?» → `answer_why`; `/why` реализован в CLI и не вызывает `turn()`; `load_explain_templates` без `intro` → `ValueError("explain templates: missing key intro")`; в `explain.py` нет захардкоженных русских фраз-шаблонов (AST: только триггерный regex и литерал `'е'`), все тексты из `explain_templates.json`; `constructions.json` 175/36, `Intent` 36; `explain.py` импортирует только stdlib + `griga.graph.relations`/`griga.tracing.builder`, без генератора/верификатора/часов/сети | сценарный вывод (§3.8); `pytest tests/test_0_6_explanation.py` (7 тестов в 48); `test_m20_causality.py`/`test_m39_penguins.py` в 64 passed; `griga/tracing/explain.py`, `explain_templates.json`; `griga/interfaces/cli.py:604`; фрагмент ответа (§3.8) |
| ТС-09 Регрессия 25, baseline, no-LLM/russian-only, pyflakes | **PASS** | Регрессия: `12 passed`, `25/25 allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; `capture_regression_baseline.py --check`: `total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0`, `json_sha256=09b0c2a9…`, `CHECK OK`; sha256 baseline-файлов: `14-regression-baseline.json` `2A0E43EA…`, `.md` `AAE9B2BC…`, `30-regression-realizer.json` `AB63E059…`; полный pytest: **1333 passed, 0 failed, 0 skipped** (11544 warnings, 91.87s), арифметика `1285 + 48 = 1333`; `[pg]`: **7 passed, 1326 deselected**, skip нет; `test_0_5_no_llm`/`russian_only`/`construction_nodes`/`0_3_no_direct` → **24 passed**; grep-критерий 0.5: **3 строки белого списка** (`parser.py:1433`, `verifier.py:1750`, `test_0_5_generated_source.py:22`), вне белого списка **0**; `constructions.json` 175/36, `Intent` 36; `pyflakes griga scripts` — только 4 известных предупреждения; `migrate_0_2.py --check`: `ok=true`, `violations=[]`, `dasha 18/6`, `CHECK OK`; `map_llm_traces.py`, `triage_debt.py`, `collect_dead_code.py` `--check` → `CHECK OK` | выводы (§3.9); `pytest`-логи; sha256 (§3.9); `git grep` (§3.9) |
| ТС-10 Изоляция Даши/«пользователя» и SQL-сверка | **PASS** | SQL (до/после всех проверок и очистки): Даша **18 узлов / 6 рёбер**, `node_layers [('user','legacy',18)]`, `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]`, `dasha_answer_trace=0`; «пользователь» **200/258**, `node_layers [('global','system',1), ('user','legacy',199)]`, рёбра `global/legacy 15, global/system 10, self/legacy 7, session/legacy 1, user/legacy 225`, `user_answer_trace=0`; NULL `scope/origin` 0/0; три профиля (`пользователь`, `Саша`, `Даша`); `construction_nodes` 0/0/0; `answer_trace_total=0`; `sessions_total=0`; `temp_users=0`; пул `('global', slots_limit=16, slots_used=0, 4096.0, 0.0)` → **0/16**; `user_quotas_count=0`; 7 таблиц; `nodes_total=999`, `edges_total=1093`, `graph_events_total=2950` — без изменений; `python -m griga users` → 3 профиля; безопасный CLI-прогон Даши `/status`/`/history`/`/exit` (ходов 0) создал сессию/квоту, они удалены | SQL-вывод (§3.10); `python -m griga users` (§3.10); очистка (§2); `migrate_0_2.py --check` |
| ТС-11 Артефакты, ADR-вход и git-гигиена | **PASS** (оговорка: `99-final-report.md` отсутствует — зона архитектора; ADR-текст в `docs/adr/` отсутствует — зона пользователя, вход `12-adr-input.md` готов) | В `bug-reports/phase0-06/`: `00-source-plan-0.6.md` (31163 байт, sha256 `c5fe764124af94d2…`), `01-brief-stepa.md` (6508, `22bbe6d90069bead…`), `02-brief-anton.md` (6334), `03-brief-dasha.md` (6230), `10-stepa-plan.md` (83546), `11-0-6-contract.md` (67660), `12-adr-input.md` (30781), `13-dasha-requirements.md` (43631), `20-anton-report.md` (21092), созданы `21-dasha-scenarios.md`, `22-dasha-report.md`; `12-adr-input.md` содержит контекст, решения 1–10, таблицу «кто заполняет/читает», альтернативы, последствия, каркас; `docs/adr/0052*` отсутствует (ADR пишет пользователь, не блокирует приёмку); `docs/`/код/тесты/конфиги Дашей не менялись; git: ветка `foundation`, HEAD `4164919` = `origin/foundation`, `main`/`origin/main` `985463a`, тег `v0.10.1` → `518569c`, `--cached` пуст, 17 удалённых `bug-reports/*.md` — ` D` не в индексе, личный txt в `docs/` не в индексе, `.env` не читался/не в индексе, `logs/`/`*.jsonl` в `.gitignore`; baseline/30 sha не изменились; в 21/22 нет сырых личных текстов/секретов | листинг/sha (§3.11); `git status --short`, `git rev-parse`, `git show-ref --tags`, `git diff --cached --name-only`; `.gitignore`; sha256 baseline/30 (§3.9) |
| ТС-12 Совместимость контракта 0.5 и 0.6 | **PASS** | `inspect.signature(Dialogue.turn)` = `(self, text: 'str') -> 'TurnResult'`; `TurnResult.answer_trace` default `None`; `TurnSnapshot` не менялся; `git diff --stat -- griga/speech/plan.py griga/speech/constructions.json` — пусто; `PlanClaim`/`ResponsePlan`/`EpistemicStatus`/`PLAN_SCHEMA` не изменены; `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_RESULT`/`VERIFIER_DROP` без изменений (тесты 0.5 зелёные); AST-импорты: `marks` — только `typing`; `builder` — stdlib + `griga.perception.morphology`, `griga.tracing.marks`; `service` — `griga.graph.edge/node`, `griga.session.time_provider`, `tracing.builder/marks`; `explain` — stdlib + `griga.graph.relations`, `tracing.builder`; `dialogue`/`realizer`/`generator`/`verifier` не импортируются; `graph.py` из `tracing` импортирует только `marks`; `import griga.tracing` в подпроцессе → `HEAVY: []`; в `griga/tracing/*.py` прямых `datetime.now(`/`time.time(` — 0; `test_0_3_no_direct.py` зелёный; `test_0_5_feature_flag.py`, `test_0_5_verifier_realizer.py`, `test_0_5_realizer.py`, `test_0_5_construction_nodes.py`, `test_0_5_generated_source.py` и производные регрессионные тесты зелёные; полный pytest 1333 passed, 0 failed, 0 skipped | `inspect.signature` (§3.12); AST-импорты (§3.12); `git diff`; подпроцесс `import griga.tracing`; полный pytest (§3.9, §3.12) |

**Итог:** **PASS — 12 из 12** (ТС-01…ТС-12), **FAIL — 0**. Дефектов кода, блокирующих 0.6, не выявлено. Зафиксированы ограничения/наблюдения (§4), не являющиеся FAIL 0.6: отсутствие отдельного `[pg]`-теста на `delete_graph_events` (не проверено, ограничение), наблюдение `quarantine/unknown` из `20` §4.4 (существующая семантика 0.2/0.5), полный `DEBT-015` — в 0.9, ADR-текст — пользователь, `99-final-report.md` — архитектор.

## 2. Живая консоль Даши, безопасный прогон и очистка

1. **Запущенной консоли нет.** `Get-CimInstance Win32_Process` по `python`/`griga|chat` — пусто; `Get-Process` с окном `Гриша|Griga|griga` — пусто. Зафиксировано.
2. **Безопасный прогон в профиле «Даша» (ходов 0).** Выполнен `"/status\n/history\n/exit" | .\.venv\Scripts\python.exe -m griga chat --user "Даша"`:
   - `RC=0`; баннер: «Пользователь: Даша», `Сессия: 3ffc6603fcf34989b8249ade5b2d7cf9`, `Язык: ru`, `Слоты: 1/4`;
   - `/status`: `канал: cli`, `статус: open`, `ходов в сессии: 0`, `бюджет: слоты лимит 4, использовано 1, свободно 3`, `последнее намерение: —`, `активные: —`, `фон: выкл (Phase 1/3)`;
   - `/history`: «История диалога пуста.»; `/exit`: «Гриша: До встречи.»;
   - логи прогона: `logs/session_2026-12-31_21-23-09.txt`, `logs/session_2026-12-31_21-23-09.jsonl` (каталог в `.gitignore`; содержимое не копировалось).
3. **Очистка.** До очистки: `sessions` — 1 строка (`3ffc6603…`, `owner_id=Даша`, `closed`), `user_quotas` — 1 строка (Даша `slots_used=0, slots_limit=4`), `resource_pool` — `('global', slots_used=0, slots_limit=16)`. Удалены: 1 строка `sessions`, 1 строка `user_quotas`; `reset_pool_rows=0` (пул уже 0). После: `sessions_total=0`, `user_quotas_count=0`, пул `0/16`.
4. **Повторная SQL-сверка после прогона/очистки** полностью совпала с эталоном (§3.10): Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, `construction_nodes=0`, `answer_trace_total=0`, `sessions_total=0`, `temp_users=0`, пул 0/16, `nodes_total=999`, `edges_total=1093`, `graph_events_total=2950`.
5. **Временные пользователи Postgres не создавались**; все записи 0.6 — на `MemoryStorage` с временными `owner_id=uuid4()`.

## 3. Фактические доказательства

### 3.1 ТС-01 — конфиг, marks, builder, `claim_hash`, лимит N

```
pytest 6 файлов 0.6: 48 passed, 372 warnings in 5.15s
pytest tests/test_0_6_answer_trace_builder.py -k "limit or priority or max_trace":
  2 passed, 9 deselected in 0.12s

config defaults: TracingConfig(enabled=True, max_trace_claims=8, retention_days=7) known: True
load_config(): TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)
config.toml [tracing]: [tracing]=True, enabled=true=True, max_trace_claims=8=True,
  retention_days=7=True, "# Блок 0.6"=True
is_service_node: service_true=True, answer_trace=True, session_episode=True,
  reflection=True, plain=False, none=False
should_trace: supported=True, unsupported=True, zero_extra_unsupported=True,
  zero_plain=False, service_skip_with_claims={small_talk:False, dialogue_meta:False,
  поздороваться:False}, plan_none=False, unknown_dash=True
claim_hash: prefix=True, len=71, det_edge=True, det_node_order=True,
  opaque_diff=True, cyrillic=False, ne_text_sha=True
to_metadata N=2: detailed=2, verdicts=[unsupported, unsupported], acts=[0.01,0.01],
  other=7, hashes=7, totals=(9,7,2,True)
to_metadata N=4: detailed=4, verdicts=[unsupported, unsupported, supported, supported],
  acts=[0.01,0.01,0.7,0.6], other=5, hashes=5, totals=(9,7,2,True)
to_metadata N=8: detailed=8, acts=[0.01,0.01,0.7,0.6,0.5,0.4,0.3,0.2], other=1
to_metadata N=0: detailed=0, other=9, hashes=9, totals=(9,7,2,True)
metadata privacy: forbidden_text=False, claim_keys_ok=True, no_claim_words=True
to_log_payload keys: [answer_source, claim_hashes, claims_contradicted, claims_dropped,
  claims_soft, claims_stale, claims_supported, claims_total, claims_unsupported,
  construction_id, epistemic_counts, fallback, has_unsupported, intent,
  other_claims_count, schema, stored_claims, turn_id]
payload no text/claims=True, hashes_sha256=True
tie-break N=2 first2_sorted=True, other_hash_in_all=True
```

Тесты `test_0_6_tracing_config.py` (10 test-функций, включая 5 параметризованных невалидных конфигов) и `test_0_6_answer_trace_builder.py` (11) — зелёные; `test_0_6_tracing_config.py::test_invalid_tracing_values_raise` покрывает `max_trace_claims<0`, `retention_days<1`, bool вместо int, строку вместо bool.

### 3.2 ТС-02 — узел `answer_trace`, события, легаси, флаги

```
significant turn: trace=True intent=запомнить_факт claims_total=1 trace_nodes=1
  last_is_turn=True list_last=True
node: Event=True name_ok=True owner_ok=True scope=user origin=inferred confidence=1.0
  schema=griga.answer_trace.v1 kind=answer_trace service=True source=answer_trace
  scope=user turn_id=0 claims_len<=max=True ep_keys={know, suppose, unknown}
  created_iso=True
node privacy: no_words=True no_forbidden_keys=True
graph_event: entity_type=node action=create source=answer_trace scope=user
  session_id=s-dasha-temp owner_ok=True
idempotent: nodes_stable=True trace_nodes=1
legacy: trace=True scope=session nodes=0 ANSWER_TRACE=True
disabled: trace_none=True last_none=True list_len=0 nodes=0 event=False
ingest: ingest trace_none=True plan_none=True nodes=0
restore: trace_none=True nodes_stable=True
signature: (self, text: 'str') -> 'TurnResult' TurnResult.answer_trace default: None
```

Дополнительно тест `test_significant_turn_writes_answer_trace_node_and_metadata` проверяет `metadata["turn_id"] == turn.plan.turn_index`, `isinstance(turn_id, int)`, `metadata["max_trace_claims"] == 8`, `other_claims_count == claims_total - len(claims)`, `created_at` парсится `datetime.fromisoformat`, отсутствие `трава`/`растение` в JSON metadata и отсутствие `subject/object/label/text`; `test_writer_is_idempotent_for_same_turn` — число узлов не растёт; `test_legacy_owner_none_writes_session_trace_but_no_node` — 0 узлов и `ANSWER_TRACE` в событиях; `test_tracing_disabled_produces_nothing`; `test_ingest_and_restore_have_no_answer_trace`; `test_small_talk_and_meta_are_not_traced`; `test_max_trace_claims_from_config_limits_node_claims`; `test_unknown_claim_trace_is_supported`; `test_answer_trace_log_privacy_without_and_with_text`.

### 3.3 ТС-03 — критерий значимого ответа

```
факт «трава — это растение»: trace=True, claims_total=1, trace_nodes=1
«привет»: intent=поздороваться, trace_none=True, nodes=0, ANSWER_TRACE=False
«давай поговорим»: intent=small_talk, trace_none=True, nodes=0, ANSWER_TRACE=False
dialogue_meta-реплика: intent=dialogue_meta, trace_none=True, nodes=0, ANSWER_TRACE=False
незнание «что такое bioshock?»: intent=признать_незнание, trace=True,
  claims=[('—','unknown','supported','symbolic',-1)], total=1
synthetic claims_total=0 + unsupported вне плана:
  trace=True, claims_total=0, has_unsupported=True, trace_nodes=1
synthetic claims_total=0 без unsupported:
  trace_none=True, trace_nodes=0, last_trace_none=True
регрессия 25: 12 passed; capture_regression_baseline.py --check → CHECK OK
```

Примечание: синтетические интеграционные случаи выполнены подменой `dialogue.realizer.realize`/`dialogue.verifier.verify` (аналог `test_0_5_verifier_realizer.py`); граничный `claims_total=0, has_unsupported=True` реализован `ResponsePlan(claims=())` + `VerificationResult(claims=(ClaimVerdict(claim=<триплет вне плана>, verdict="unsupported"),), allowed=True)`.

### 3.4 ТС-04 — лимит N, приоритет, tie-break

```
интеграция max_trace_claims=2 (5 claims): claims_total=5, detailed=2,
  other_claims_count=3, max_trace_claims=2, len(other_claim_hashes)=3
9 claims: N=2 → 2 unsupported (activation 0.01, 0.01); N=4 → 2 unsupported +
  2 supported (0.7, 0.6); N=8 → 8 detailed + 1 other; N=0 → 0 detailed + 9 hashes;
  totals (9,7,2,has_unsupported=True) при любом N
tie-break при равной активации 0.5: первые 2 = отсортированные claim_hash ↑
other_claim_hashes ⊆ claim_hash набора claims (детерминизм)
3 unsupported / N=2: detailed=2, claims_unsupported=3, has_unsupported=True
3 claims / N=8: detailed=3, other_claims_count=0, other_claim_hashes=[]
```

### 3.5 ТС-05 — `service`-фильтр

```
spreader init/step service: initialize=={} True, step=={} True,
  last_activation без service True, last_memory без service True
spreader prior/edges/wm/on_activate: prior service выброшен True, plant активирован True,
  _edge_allowed(edge_to_service)=False True, _spreading_edges без service edge True,
  working_memory([service:1.0, plant:0.9])=[plant] True, on_activate без service True
visible/topic: find_visible_node(service,None,owner)=None True,
  find_visible_node(service,Event,owner)=None True, find_node(raw)=service True,
  topic_node(memory только service)=None True, visible_edges без service edge True
дублирующий kind: session_episode/reflection без service ведут себя так же
```

`test_0_6_service_filter.py` — 5 тестов, зелёные; полный прогон включает `tests/test_spreader.py`, `tests/test_m50_activation.py`, `tests/test_m50_weighted_spread.py`, `tests/test_m50_context_edges.py`, `tests/test_m50_personal_subgraph.py`, `tests/test_m50_shared_scope.py`, `tests/test_m48_service_words.py` — все зелёные.

### 3.6 ТС-06 — логи и приватность

```
SessionLogger(include_text=False): records=13, schema_set=['griga.trace.v1'],
  ANSWER_TRACE=1; keys = [answer_source, claim_hashes, claims_contradicted,
  claims_dropped, claims_soft, claims_stale, claims_supported, claims_total,
  claims_unsupported, construction_id, epistemic_counts, fallback, has_unsupported,
  intent, other_claims_count, schema, stored_claims, turn_id]
  forbidden_keys=[], hashes_ok=True, raw_words_absent=True,
  seq_ts_dt_turn=True, stored_claims=1, other_claims_count=0
SessionLogger(include_text=True) + LoggingConfig(include_text=True):
  ANSWER_TRACE=1, forbidden_keys=[], raw_words_in_trace=False;
  RESPONSE_PLAN has text=True, has claims=True, claims_n=1
events в JSONL: ACTIVATION, ANSWER_TRACE, FINAL_RESPONSE, GRAPH_APPLIED, INTENT,
  PARSER_MARKERS, PARSER_NODES, PARSER_STATEMENTS, RESPONSE_PLAN,
  SYMBOLIC_RESPONSE, TURN_MODE, USER_INPUT, VERIFIER_RESULT (LLM/ARBITER нет)
logger imports: ['__future__','datetime','griga.session.time_provider','hashlib',
  'json','os','pathlib','re','typing']; forbidden=[]
граф с логгером vs без: significant delta (3 nodes,1 answer_trace,True) ==
  (3 nodes,1 answer_trace,True); small_talk с логгером: delta=0, trace_nodes=0
факт + объяснение с SessionLogger: ANSWER_TRACE=1 (только факт-ход)
.gitignore: logs/ и *.jsonl присутствуют
```

### 3.7 ТС-07 — каскад, retention, `graph_events`

```
setup A/B: trace A1/A2/B = True/True/True, events=4
purge owner A: removed=2; A1/A2 удалены True; B жив True; обычный узел A жив True;
  события A1/A2 удалены True; обычное событие A живo True; повторно=0
purge by session: s-1 удалена, s-2 и B живы (test_purge_for_user_hook_and_by_session)
purge_answer_traces_for_user: эквивалентен, события удалены, обычные события живы
close_session: report=True, own_nodes_before=1, own_deleted=True,
  answer_traces=[], last=None, repeat_same_report=True
retention (now=2026-01-20T12:00Z, 7д): removed=3; old(-8д)=deleted True;
  fresh(-6д)=alive True; no_created=deleted True; bad_created=deleted True;
  события удалённых удалены
delete_graph_events (MemoryStorage): events_before=2 (before/after/session_id/scope),
  delete(entity_ids=[e1], source=answer_trace)=1, remaining=1;
  e2 сохранён целиком (source=other, before=None, after={'b':2}, session_id='s-2', scope='user')
PostgresStorage.delete_graph_events: определён=True
тесты с delete_graph_events: ['test_0_6_trace_cascade.py']; @pytest.mark.pg среди них=False
всего @pytest.mark.pg тестов: 7 (все проходят, см. §3.9)
SQL: answer_trace_total=0; graph_events_total=2950 (без изменений)
```

`test_0_6_trace_cascade.py` — 6 тестов, зелёные.

### 3.8 ТС-08 — объяснение без LLM

Фрагмент фактического ответа на «Объясни, почему ты сказал X» после хода «что такое трава?» по подтверждённому ребру (синтетический граф `MemoryStorage`, временный `owner_id`):

```
Вот почему я так ответил (ход 0):
Рёбра, которые сработали:
• трава — это → растение (вес 0.90)
Утверждения ответа:
• трава — это → растение: знаю точно
Итог: утверждений 1, подтверждено 1, без опоры 0; знаю — 1, предполагаю — 0, не знаю — 0.
Источник ответа: symbolic.
```

Метаданные хода объяснения: `intent=explain_answer`, `construction_id=explain_answer_trace`, `plan is None=True`, `answer_trace is None=True`, `graph_same=True`, `last_trace_same=True`, `traces_same=True`, `explain_last_eq=True`, `by_turn=True`, `no_json_chars=True`. При этом `ANSWER_TRACE` для хода объяснения не эмитится (`logger explain: ANSWER_TRACE count=1` на факт+объяснение).

Дополнительно:

```
labels: знаю точно=True, предполагаю=True, не знаю точно=True,
  не подтверждено графом=True, противоречит графу=True, вырезано проверкой=True
other_claims line: "И ещё 3 утверждений без подробностей."=True, sha256 в тексте=False
claim_hash_only: sha256:aaaaa=True, имён нет=True
no_trace: "Мне пока нечего объяснять: для последнего ответа трасса не сохранилась."
negative: небо голубое=False, военкомат(2 фразы)=False, трава зелёная=False (is_explain_answer_request)
  в Dialogue.turn: tell_story / answer_why / answer_why / answer_why — не explain_answer
template_failfast: explain templates: missing key intro
explain.py Cyrillic literals (не-docstring AST): только триггерный regex и 'е' (нормализация ё→е)
constructions.json: 175, уникальных intent=36; Intent=36
CLI /why: ветка в _run_chat есть; test_cli_why_prints_explanation_without_turn зелёный
```

Статусы/вердикты синтетической трассы: `know`→«знаю точно», `suppose`→«предполагаю», `unknown`→«не знаю точно»; `unsupported`→«не подтверждено графом», `contradicted`→«противоречит графу», `dropped`→«вырезано проверкой»; удалённое ребро → «• ребро <uuid> (сейчас недоступно)».

### 3.9 ТС-09 — регрессия, baseline, полный pytest, `[pg]`, pyflakes, migrate

```
pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=
  12 passed, 84 warnings in 5.32s

pytest -q -o addopts=
  1333 passed, 11544 warnings in 91.87s (0:01:31)   (0 failed, 0 skipped)

pytest -q -o addopts= -m pg
  7 passed, 1326 deselected in 1.22s   (skip нет)

pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py \
  tests/test_0_5_construction_nodes.py tests/test_0_3_no_direct.py -q -o addopts=
  24 passed, 84 warnings in 4.16s

pytest tests/test_0_4_logs.py tests/test_0_5_logs_plan.py \
  tests/test_m30_2_trace_logger.py tests/test_0_5_feature_flag.py \
  tests/test_0_5_plan_epistemic.py tests/test_m20_causality.py \
  tests/test_m39_penguins.py -q -o addopts=
  64 passed, 528 warnings in 7.08s

capture_regression_baseline.py --check
  total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
  json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
  CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…

sha256 baseline/30 (не изменились):
  14-regression-baseline.json  2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139
  14-regression-baseline.md    AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9
  30-regression-realizer.json  AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39

pyflakes griga scripts
  griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
  griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
  griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
  scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused

scripts/migrate_0_2.py --check
  {"ok": true, "violations": [], "info": {"events_without_owner": 2413,
   "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}
  CHECK OK

map_llm_traces.py --check → CHECK OK: csv_rows=1661 md_rows=1661
  sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
triage_debt.py --check → CHECK OK: rows=130
  sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1
collect_dead_code.py --check → CHECK OK: items=90 candidates=27
  json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03

git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
  griga/perception/parser.py:1433:        if source == "llm":
  griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
  tests/test_0_5_generated_source.py:22:    return parser.parse(text, source="llm")
  (3 строки белого списка; вне белого списка 0)
```

### 3.10 ТС-10 — SQL-сверка и профили

SQL read-only (выполнялась в начале и повторно после безопасного CLI-прогона/очистки; результаты идентичны):

```
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
dasha_nodes: 18
dasha_edges: 6
dasha_node_layers: [('user', 'legacy', 18)]
dasha_edge_layers: [('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
dasha_answer_trace: 0
user_nodes: 200
user_edges: 258
user_node_layers: [('global', 'system', 1), ('user', 'legacy', 199)]
user_edge_layers: [('global', 'legacy', 15), ('global', 'system', 10),
                   ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
user_answer_trace: 0
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
construction_nodes: 0
dasha_construction_nodes: 0
user_construction_nodes: 0
answer_trace_total: 0
sessions_total: 0
temp_users: 0
resource_pool: [('global', 16, 0, 4096.0, 0.0, <timestamp>)]  # slots_limit=16, slots_used=0 → 0/16
user_quotas_count: 0
graph_events_total: 2950
nodes_total: 999
edges_total: 1093
tables: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']
nodes_columns: ['id','name','type','owner_id','confidence','metadata','created_at',
                'updated_at','scope','origin']
graph_events_columns: ['id','entity_type','entity_id','action','before','after',
                       'source','created_at','session_id','owner_id','scope']
```

`python -m griga users`:

```
a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [ru]
9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша  [ru]
d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша  [ru]
```

Новых таблиц/колонок нет (7 таблиц схемы; состав колонок `nodes`/`graph_events` соответствует `schema.sql`). `graph_events_total` не изменился (2950, как в 20/0.5). Временные `owner_id` во всех сценарных проверках — `uuid4()` на `MemoryStorage`, в рабочую БД не попадали.

### 3.11 ТС-11 — артефакты, ADR-вход, git

`bug-reports/phase0-06/` (размер, sha256-префикс 16):

```
00-source-plan-0.6.md     31163  c5fe764124af94d2
01-brief-stepa.md          6508  22bbe6d90069bead
02-brief-anton.md          6334  17aad6a21f42e781
03-brief-dasha.md          6230  b01b895337b1b428
10-stepa-plan.md          83546  bef2cd82f2c07a47
11-0-6-contract.md        67660  544f723162013d75
12-adr-input.md           30781  583cc500dbe7cfde
13-dasha-requirements.md  43631  9fbe7561c8f246b8
20-anton-report.md        21092  fc25fdb4a3f8c4e4
21-dasha-scenarios.md     (создан Дашей)
22-dasha-report.md        (этот файл)
```

`99-final-report.md` отсутствует — зона архитектора; `docs/adr/0052*` отсутствует — ADR-текст пишет пользователь, `12-adr-input.md` содержит контекст, решения 1–10, таблицу «кто заполняет/читает», альтернативы, последствия, каркас.

Git-состояние:

```
branch: foundation
HEAD = origin/foundation = 4164919bd5eaaf2713aa31f7f737356907ef8247
main = origin/main = 985463ae54930f37b4c214bc2c44ab7726e57c85
v0.10.1 (tag object) = ee36c65e02c1c9b4f4dd9105f2dc4621468389c6
v0.10.1^{} (commit)  = 518569cc948eecb2db712810f4904e64ea9c5aee
git diff --cached --name-only → пусто
```

`git status --short`: 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве (не в индексе); личный untracked txt в `docs/` — не в индексе; изменены tracked-файлы 0.6 от Антона (`config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/cli.py`, `griga/logger.py`, `griga/speech/intents.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/thinking/spreader.py`), новые `griga/tracing/`, 6 `tests/test_0_6_*.py`, `bug-reports/phase0-06/`; Дашей добавлены только `21-dasha-scenarios.md` и `22-dasha-report.md` (внутри untracked-каталога); коммитов/пуша/стейджа нет; `.env` не читался/не изменялся (не в статусе/индексе); `logs/`/`*.jsonl` — в `.gitignore` (`git status --short -- logs` пуст). Baseline/`30` sha не изменились (§3.9).

### 3.12 ТС-12 — совместимость 0.5/0.6

```
Dialogue.turn signature: (self, text: 'str') -> 'TurnResult'
TurnResult.answer_trace default: None
git diff --stat -- griga/speech/plan.py griga/speech/constructions.json → пусто
imports marks: ['__future__', 'typing']  (без griga.*)
imports builder: ['__future__', 'dataclasses', 'griga.perception.morphology',
  'griga.tracing.marks', 'hashlib', 'typing', 'uuid']
imports service: ['__future__', 'datetime', 'griga.graph.edge', 'griga.graph.node',
  'griga.session.time_provider', 'griga.tracing.builder', 'griga.tracing.marks',
  'typing', 'uuid']
imports explain: ['__future__', 'griga.graph.relations', 'griga.tracing.builder',
  'json', 'pathlib', 're', 'typing']
graph.py tracing imports: ['griga.tracing.marks']
direct clock calls in griga/tracing (datetime.now(/time.time(): 0
import griga.tracing (подпроцесс) → HEAVY: []
```

Целевые тесты 0.5/0.3/0.4: `test_0_5_feature_flag.py`, `test_0_5_verifier_realizer.py`, `test_0_5_realizer.py`, `test_0_5_construction_nodes.py`, `test_0_5_generated_source.py`, `test_0_4_cli_dialog.py`, `test_cli.py`, `test_agent_cli.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m50_history.py` — в составе полного прогона `1333 passed, 0 failed, 0 skipped`; `test_0_5_plan_epistemic.py`/`test_0_5_logs_plan.py`/`test_0_5_feature_flag.py` — в составе 64 passed; `test_0_3_no_direct.py` — в составе 24 passed.

## 4. Наблюдения, ограничения и открытые вопросы (не FAIL 0.6)

1. **Наблюдение из `20` §4.4 (`quarantine`/`unknown`) подтверждено.** В owner-контексте на `MemoryStorage` при первом ходе «трава — это растение» новые факт-узлы уходят в `scope="quarantine"` (наблюдаемые scope графа: `global`, `quarantine`, `user`; факт-узлы «трава»/«растение» — `quarantine`), поэтому claim плана получает `epistemic="unknown"`, `verdict="unsupported"`, `source="symbolic"`, `edge_ids=()` (0), `node_ids` — 2; трасса и узел при этом создаются (`claims_total=1`). Объяснение такого хода покажет имена по `node_ids` и пометки «не знаю точно» + «не подтверждено графом». Для сценария объяснения с `know` используется граф с подтверждённым ребром `confirmed` (как в `test_0_6_explanation.py`), где ход «что такое трава?» даёт claim `know`/`supported` и объяснение «трава — это → растение: знаю точно». Это существующая семантика 0.2/0.5, в 0.6 не менялась; на критерий трассировки не влияет.
2. **Отсутствует отдельный `[pg]`-тест на `PostgresStorage.delete_graph_events`.** Метод в `griga/storage/postgres.py` определён (`def delete_graph_events`), но тесты с `delete_graph_events` есть только в `tests/test_0_6_trace_cascade.py` (на `MemoryStorage`, не `@pytest.mark.pg`). Все 7 `[pg]`-тестов зелёные, но они не покрывают этот метод. **Фиксируется как ограничение: PostgreSQL-ветка `delete_graph_events` не проверена отдельным `[pg]`-тестом — не PASS для этой части.** Контракт 0.6 новых `[pg]`-тестов не требует; SQL-проверка рабочей БД read-only (`answer_trace=0`, `graph_events_total=2950`).
3. **Вне 0.6 (0.9):** полный `delete_user`/`DEBT-015` не реализован; реализованы и проверены на `MemoryStorage` хук `purge_answer_traces_for_user` и примитивы `graph.delete_node`/`storage.delete_graph_events`; зафиксировано «в 0.9» (не FAIL).
4. **ADR и финальный отчёт:** ADR-текст в `docs/adr/` отсутствует (`0052*` не найден) — пишет пользователь; `12-adr-input.md` готов и не блокирует приёмку. `99-final-report.md` отсутствует — зона архитектора.
5. **`source="mixed"`** — валидное значение, принимается `AnswerTrace.from_metadata`/`TraceClaim.from_dict`, но builder в 0.6 его не эмитит (резерв; не FAIL).
6. **Retention:** автосвип в `Dialogue.__init__` не вызывается (по плану); есть `retention_days` в конфиге, `purge_expired_answer_traces(now=...)`, purge в `close_session` после рефлексии и по владельцу/сессии. CLI `/why` реализован (не урезан).
7. **Логи:** безопасный CLI-прогон Даши создал `logs/session_2026-12-31_21-23-09.txt`/`.jsonl` (в `.gitignore`); содержимое не читалось/не копировалось; сырых личных текстов в отчёте нет.

## 5. Дефекты

**Дефектов, препятствующих приёмке 0.6, не выявлено (0).** Все отклонения/ограничения выше — либо существующая семантика 0.2/0.5 (`quarantine/unknown`), либо границы блока 0.6 (`DEBT-015` в 0.9, ADR/99 — зоны пользователя/архитектора), либо непроверенная часть (Postgres `delete_graph_events` без `[pg]`-теста). Шаги воспроизведения для них приведены в §4; исправления не требовались.

## 6. Подтверждение неизменности графов и git-гигиены

- **SQL до/после всех проверок и очистки — идентично:** Даша **18 узлов / 6 рёбер** (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]` — 5 user / 1 session; origin 4 legacy + 2 user), «пользователь» **200/258** (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15, global/system 10, self/legacy 7, session/legacy 1, user/legacy 225`), NULL `scope/origin` **0/0**, **три профиля** (`пользователь`, `Саша`, `Даша`), `construction_nodes` **0/0/0**, `answer_trace_total` **0**, `sessions_total=0`, `temp_users=0`, пул **0/16**, `user_quotas_count=0`, 7 таблиц, `nodes_total=999`, `edges_total=1093`, `graph_events_total=2950` (не вырос).
- **Baseline:** `14-regression-baseline.json` sha256 `2A0E43EA…`, `.md` `AAE9B2BC…`, `30-regression-realizer.json` `AB63E059…` — не изменились; `capture_regression_baseline.py --check` → `CHECK OK` (`09b0c2a9…`).
- **Очистка:** временная сессия `3ffc6603fcf34989b8249ade5b2d7cf9` (`closed`) и строка `user_quotas` Даши удалены; `sessions_total=0`, `user_quotas_count=0`, пул 0/16; временные пользователи Postgres не создавались.
- **Git:** ветка `foundation`, HEAD `4164919` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; `--cached` пуст; коммитов/пуша/стейджа нет; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался/не изменялся; `logs/`/`*.jsonl` в `.gitignore`. Дашей созданы только `bug-reports/phase0-06/21-dasha-scenarios.md` и `bug-reports/phase0-06/22-dasha-report.md`; код/тесты/скрипты/конфиги/`docs/` не изменялись.

**Статус:** приёмка 0.6 завершена; отчёты `21-dasha-scenarios.md` и `22-dasha-report.md` готовы.
