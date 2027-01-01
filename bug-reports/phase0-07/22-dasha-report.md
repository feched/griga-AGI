# 22-dasha-report.md — Отчёт Даши по приёмке блока 0.7 «Рефлексия v1 (гештальты)»

- **Дата:** 01.01.2027. **Роль:** Даша, тестировщик Griga AGI.
- **Репозиторий / ветка / HEAD:** `H:\GRISHA\griga-v01`, `foundation`, HEAD `b1059cf` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Окружение:** Windows PowerShell 5.1, `.\.venv\Scripts\python.exe` (Python 3.10.11, pytest 9.1.1, pyflakes 4.0.3), запуск из корня репозитория.
- **Вход:** `00-source-plan-0.7.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`, `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, код/тесты 0.7 на HEAD + рабочие изменения.
- **Сценарии:** `bug-reports/phase0-07/21-dasha-scenarios.md`.
- **Изоляция:** все проверки 0.7 — на `MemoryStorage`/pytest; в рабочую БД — только read-only SQL; живая открытая CLI-сессия пользователя `d9bc30c6…` не удалялась, не закрывалась и не изменялась; сырые личные тексты из БД/логов не копировались.

---

## 1. Итоговая таблица ТС

| ТС | PASS/FAIL | Факт | Доказательство |
|---|---|---|---|
| ТС-01. Гештальты: тип/слой/metadata/легаси | **PASS** | `NodeType.EVENT`, `kind="gestalt"`, `scope="user"`, `origin="inferred"`, `service=False`, `name=gestalt_<16hex>`; все обязательные ключи metadata присутствуют; нет `subject/object/label/text`/слов реплики; `owner_id=None`/`enabled=False` — no-op; `NodeType` не расширен, `schema.sql`/7 таблиц без изменений, `marks.py` не изменён, `is_service_node(gestalt) is False` | `test_0_7_gestalt_model.py` (4 теста), `test_0_7_moment_reflection.py` (legacy/disabled), `test_0_6_service_filter.py`; ручной MemoryStorage-скрипт: `missing_keys=[]`, `forbidden_keys=[]`, `node_type=event`, `is_service_node=false`; `git diff --name-only`/`git status` |
| ТС-02. Открытие/закрытие/дедуп/лимит/зуд/приоритет/не таймер | **FAIL** | Все verdict `unsupported/contradicted/unverified/dropped` (и `dropped=True`) открывают гештальт; `supported/soft` закрывают `resolved`; переоткрытие закрытого тем же `dedup_key` без дубля; M51 `conflict_triple` открывает `source_kind="reflection"`, `repeat/conflict_slot`+`confirmed` закрывает `confirmed`; `itch_score`/`decide_priority`/`should_act`/`should_run_dream` и границы работают; `Spreader`/`activation_state` (по именам)/ответы от гештальта не меняются; часы сами ничего не меняют. **Но п.5 «лимит» выполнен не полностью:** (1) переоткрытие закрытого гештальта при уже достигнутом `max_open_gestalts` увеличивает число открытых сверх лимита (3 при лимите 2); (2) при `capped` через `Dialogue`/`MomentReflection` не пишется счётчик/лог `GESTALT_CAPPED` (только возврат строки `"capped"` из `open_gestalt`) | `test_0_7_gestalt_model.py` (7 тестов), `test_0_7_moment_reflection.py` (3), `test_0_7_background_idle.py::test_not_timer...`, `test_spreader.py`; ручной скрипт: все verdict/M51/лимит; дефекты §3.1–3.2 ниже |
| ТС-03. Двухфазность и неизменность 0.4–0.6 | **PASS** | `Dialogue.turn` сигнатура `["self","text"]`; `TurnResult.answer_trace.default is None`; 17 полей `TurnResult` не изменены; ход с `owner_id` открывает гештальт; `REFLECTION_MOMENT` содержит только `opened/updated/closed/skipped/reason`; ошибка `observe` не роняет ход (debug); легаси `owner_id=None` — no-op; контракт 0.4–0.6 не изменён | `tests/test_0_7_moment_reflection.py` — 8 passed; `tests/test_0_5_feature_flag.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_5_logs_plan.py` в составе 55 passed; `git diff` только `config.toml`, `griga/config.py`, `griga/dialogue.py` |
| ТС-04. Чтение `answer_trace` до purge, purge/каскад | **PASS** | Порядок `Reflection.run → list_answer_traces (трасса видна) → DreamReplay → purge_answer_traces`; `close_session` возвращает M51 `report`, `answer_traces==[]`, `last_answer_trace is None`; узел трассы и его `graph_events` удалены; гештальт и `dream_replay` живы; чужие трассы живы; повторный close идемпотентен; трассы нет в графе/сторадже; легаси как 0.6 | `tests/test_0_7_two_phase_retention.py` — 3 passed (включая spy порядка `["m51","list:1","dream","purge"]`, `expired_calls=0`); `tests/test_0_6_*.py` — 48 collected/passed |
| ТС-05. Фон `is_idle` без цикла/таймера | **PASS** | `is_idle_at`: `last_activity_at=None` → False, ровно порог → False, больше → True, naive → `ValueError`; `SessionRegistry.idle` с кастомным порогом 60 возвращает только idle-сессии и подставляет порог; `BackgroundTrigger`: `disabled/no_source/no_gestalts/below_threshold/already_replayed` и успешный replay + registry-путь; `Dialogue.maybe_background_reflection` работает, `turn` фон не запускает; `clock.advance(3600)` граф не меняет; `threading.active_count` не растёт; `NoopBackgroundLoop` не изменён; `[sessions] idle_threshold_seconds=1800.0` | `tests/test_0_7_background_idle.py` — 9 passed; `test_0_7_reflection_config.py::test_config_toml_has_reflection_section_and_keeps_old_sections`; статический grep `griga/reflection/*.py` (нет `threading/sched/asyncio/signal/sleep(/Timer(/schedule`); `git diff` `griga/environment/*` пуст |
| ТС-06. Сон-реплей без дублирования M51 | **PASS** (с примечанием) | `supported` → вес ×1.05 (0.5→0.525), при 2 различных упоминаниях `asserted→confirmed`; 1 упоминание статус не меняет; `contradicted` → вес ×0.95, `validation!="conflict"`; `gestalt_review` закрывает подходящий `resolved`, иначе `reviews+=1`/`last_reviewed_at`; `exclude_edge_ids` и рёбра M51 не тронуты; `dream_max_ops=1` ограничил рёбра до 1 изменения; идемпотентность по `(owner_id,session_id)` (тот же `DreamReport`, второй прогон вес не меняет, узел один); событие `kind="dream_replay"`, `service=True`, `scope="user"`, metadata без текста/имён; `DreamDecision`/`reason="decision"`/`enabled=False/dream_enabled=False/owner_id=None` → no-op; `Dialogue.sleep_replay` явно работает, легаси None; M51 `reflection.py`/`episode.py` без диффа | `tests/test_0_7_dream_replay.py` — 8 passed; ручной прогон `sleep_replay` (explicit True, idempotent True, legacy None); примечание §3.4 про трактовку `dream_max_ops` |
| ТС-07. Частная/общая, изоляция, ACL/карантин | **PASS** (с примечанием) | Владелец A не видит/не меняет узлы/рёбра B; `self`/`quarantine` без флагов не читаются и не промоутятся; запись частной — только `scope="user"`; `GeneralReflection.run` принимает только `AggregateSnapshot` (сигнатура `self, snapshot, now`), spy-узлы user/self/quarantine с падающим `metadata` не читаются; `record_reflection_aggregate`/`run_general_reflection` пишут `global/owner_id=None/origin=inferred/service=True` без `ScopeViolationError`; пользовательская запись `global+inferred` по-прежнему `ScopeViolationError`; `is_service_node` для aggregate/general True, в `Spreader`/`find_visible_node` не попадают; `test_0_2_*`/`test_0_4_scope_origin` зелёные; примечание §3.5 про служебный ключ `owner_id: None` в metadata | `tests/test_0_7_private_general.py` — 7 passed; `tests/test_0_2_*.py` + `test_m50_*.py` — 167 passed; `tests/test_0_4_scope_origin.py` в 55 passed; `migrate_0_2.py --check` CHECK OK |
| ТС-08. Агрегаты: счётчики/коды, накопление, детерминизм | **PASS** (с примечанием) | `build_aggregate_delta` даёт ожидаемые `claims_*`, `epistemic_*`, `gestalts_*`, `dream_*`, `verdict_counts`, `relation_counts` без id/имён/текста/`claim_hash`/UUID; `AggregateStore.record` дважды — один бакет `reflection_aggregate_global`, суммы, `updated_at`; `snapshot` суммы; `GeneralReflection.run` — `totals`/`ratios` (0.3333)/`top_relation_code` tie-break `is_a`; пустой снимок — нули/None; `run_general_reflection` — один узел `general_reflection_global`, повтор обновляет, `general_enabled=False` не пишет | `tests/test_0_7_private_general.py` — 5 соответствующих тестов (всего 7 passed); ручной прогон: bucket/general `owner_id` column=None, `scope=global`, `origin=inferred`, `service=True`; metadata keys перечислены в §3.5 |
| ТС-09. Не таймер: нет расписаний/потоков | **PASS** | В `griga/reflection/*.py` нет `threading`, `sched`, `asyncio`, `signal`, `sleep(`, `Timer(`, `schedule`; нет прямых `datetime.now(`/`time.time(`/`date.today(`/`time.monotonic(` (grep пуст); `Dialogue.__init__`/`turn` не вызывают фон/сон/общую/свип; `close_session` не вызывает `run_general_reflection`/`record_reflection_aggregate`; `test_0_3_no_direct.py` зелёный, allowlist не расширен; `griga/environment/*` без изменений | Статический grep (0 совпадений по запрещённым токенам/часам); `tests/test_0_7_background_idle.py::test_not_timer...`, `::test_no_threads...`; `tests/test_0_3_no_direct.py` в 72 passed; grep по `dialogue.py` |
| ТС-10. Retention `7`/purge 0.6/автосвип выкл | **PASS** (с внешним примечанием) | `[tracing] enabled=true, max_trace_claims=8, retention_days=7`; `load_config` возвращает те же; `purge_expired_answer_traces` авто не вызывается (spy count 0 в `turn`/`close_session`); `test_0_6_tracing_config`/`test_0_6_trace_cascade` зелёные; после close трассы и события удалены, чужие живы; гештальты/dream не удаляются; новых таблиц/настроек нет. В рабочей БД `answer_trace_total=3` — только pre-existing сессия пользователя (не 0.7); до/после снимок идентичен | `tests/test_0_7_two_phase_retention.py::test_retention_days_unchanged_and_no_automatic_sweep`; `test_0_6_*.py` 48; `git diff` по `griga/tracing`/`config.toml` (`[tracing]` не изменён); SQL-снимок §4 |
| ТС-11. Тесты/`pyflakes`/`migrate --check` | **PASS** | 7 файлов 0.7 (54 test-функции / 71 pytest-пункт) на месте; полный `pytest -q -o addopts=` → **1404 passed, 0 failed, 0 skipped** (1333+71); `[pg]` → **7 passed, 1397 deselected** (0 skip); `pyflakes griga scripts` → ровно 4 известных предупреждения; `migrate_0_2.py --check` → `CHECK OK`, `violations: []`; целевые 0.3/0.5/0.6 — **72 passed**; 0.6 — 48 тестов; 0.2/M50 — 167 passed; 0.4/0.5/spreader/эпизоды — 55 passed; grep 0.5 — 3 строки белого списка, вне — 0 | Выводы команд в §2 |
| ТС-12. Регрессия 25/baseline не перезаписан | **PASS** | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → 12 passed; `capture_regression_baseline.py --check` → `total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`, `CHECK OK`; хэши трёх baseline-файлов до/после совпали с эталонными; перезаписи нет | §2.2; `Get-FileHash` до/после |
| ТС-13. Даша 18/6, «Пользователь» 203/258 (pre-existing), БД не изменилась | **PASS** (с внешним примечанием) | Даша: 18/6, node layers `[('user','legacy',18)]`, edge layers `[('session','user',1),('user','legacy',4),('user','user',1)]` (5 user/1 session; 4 legacy + 2 user origin), новые kind 0/0. «Пользователь»: 203/258 (199 legacy+1 global/system+3 user/inferred `answer_trace`) — pre-existing CLI-сессия `d9bc30c6…`, не 0.7; NULL 0/0; 3 профиля; construction 0/0/0; `answer_trace_total=3` (pre-existing); `sessions_total=1`; `temp_users=0`; `user_quotas_count=1` (слот 1); пул 1/16; 7 таблиц; nodes 1002, edges 1094, graph_events 2960; `gestalt/dream_replay/reflection_aggregate/general_reflection=0`. SQL-снимок до/после: SHA-256 `C6D9EA78EE96014EB2809BA392CD04191F279AF52AA093415604384D1B87ECF6` совпал | Read-only SQL-снимок §4 (до/после); проверка 20 §3.8: сессия `d9bc30c63080479cac86887c267fddfa`, канал cli, владелец `a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`, `started_at 2026-12-31T21:54:32.429196+03:00`, `last_activity_at 2026-12-31T21:55:29.224043+03:00`, status open; 3 answer_trace; 1 quarantine-ребро; 10 graph_events id 2973–2982 (8 с session_id + 2 safety allow без session) — совпадает с §3.8 20-anton-report |
| ТС-14. SQL-гигиена и миграции | **PASS** | `schema.sql` не изменён (`git diff` пуст); 7 таблиц; `init_schema` идемпотентна (`[pg]` тест зелёный); `migrate_0_2.py --check` OK; `test_0_4_scope_origin.py` зелёный; новые узлы тестов `user/inferred` и `global/inferred`, metadata scope/origin синхронны (где применимо); новые kind в существующих `nodes`/`graph_events`, `delete_node`/`delete_graph_events` работают | `git diff -- griga/storage/schema.sql`; SQL-снимок (tables 7); `scripts/migrate_0_2.py --check`; `tests/test_0_4_scope_origin.py`; `test_0_6_trace_cascade.py`/ТС-04 |
| ТС-15. Документы и git-гигиена | **PASS** | В `bug-reports/phase0-07/`: 00,01,10,11,12,13,20 на месте (хэши до/после совпали), созданы 21/22, 99 отсутствует (архитектор); `foundation` HEAD `b1059cf` = origin/foundation, main=985463a, тег v0.10.1→518569c; staged пуст; 17 удалённых — только ` D`; личный txt untracked не в индексе; `.env` не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline/30-json не изменены; Дашей правились только 21/22; коммитов/стейджа нет | `git status --short`, `git diff --cached --name-only`, `git rev-parse`, `git rev-list -n 1 v0.10.1`, хэши документов §5 |

**Итог:** **14 PASS / 1 FAIL** (ТС-02 — частично не выполнен п.5 «лимит»; дефекты §3.1–3.2). Остальные 14 ТС — PASS с зафиксированными примечаниями §3.3–3.5, не нарушающими DoD/контракт.

---

## 2. Фактические команды и числа

### 2.1. Полный pytest и новые тесты
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1404 passed, 11856 warnings in 97.19s (0:01:37)
```
- `0 failed`, `0 skipped`. Арифметика: база `1333` + новые `71` pytest-пункт (`54` test-функции в 7 файлах `tests/test_0_7_*.py`) = `1404`.
- `pytest --collect-only -q tests/test_0_7_*.py` → `71 tests collected`.
- `pytest --collect-only -q tests/test_0_6_*.py` → `48 tests collected` (6 файлов).
- Целевые 0.3/0.5/0.6 (`test_0_3_no_direct`, `test_0_5_no_llm`, `test_0_5_russian_only`, `test_0_5_construction_nodes`, 6 файлов `test_0_6_*`): **72 passed, 444 warnings in 5.88s**.
- 0.4/0.5/spreader/эпизоды (`test_0_5_feature_flag`, `test_0_5_logs_plan`, `test_0_4_logs`, `test_0_4_scope_origin`, `test_spreader`, `test_m20_causality`, `test_m39_penguins`): **55 passed, 480 warnings in 5.60s**.
- 0.2/M50 (`test_0_2_*.py`, `test_m50_*.py`): **167 passed, 1752 warnings in 13.06s**.

### 2.2. Регрессия 25 и baseline
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts= tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py
12 passed, 84 warnings in 5.04s

.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
Хэши baseline-файлов до/после (совпали с эталоном, не перезаписывались):
- `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`
- `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`
- `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`

### 2.3. `[pg]`
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
7 passed, 1397 deselected in 1.45s
```
Skip нет. Новых `[pg]`-тестов 0.7 нет (по контракту); штатные `[pg]`-тесты создают временные объекты и очищают их; SQL-снимок до/после совпал.

### 2.4. pyflakes / migrate / `--check` 0.1
```
pyflakes griga scripts
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```
Ровно 4 известных предупреждения, новых нет.

```
scripts/migrate_0_2.py --check
{"ok": true, "violations": [], "info": {"events_without_owner": 2415,
 "events_without_scope": 2882, "dasha": {"nodes": 18, "edges": 6}}}
CHECK OK

map_llm_traces.py --check   → CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
triage_debt.py --check      → CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1
collect_dead_code.py --check→ CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03
```
`test_0_5_construction_nodes.py` зафиксировал 175 узлов/36 интентов и зелёный; `test_0_3_no_direct.py` зелёный, allowlist не расширялся; `test_0_5_no_llm.py` зелёный.

### 2.5. Grep 0.5 (безопасность LLM)
```
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
tests/test_0_5_generated_source.py:22:    return parser.parse(text, source="llm")
```
3 строки белого списка, совпадений вне белого списка — **0**.

### 2.6. Статическая проверка «не таймер» и часов
- В `griga/reflection/*.py`: `threading`, `sched`, `asyncio`, `signal`, `sleep(`, `Timer(`, `schedule` — **0 совпадений**.
- Прямые `datetime.now(`/`time.time(`/`date.today(`/`time.monotonic(` в `griga/reflection/*.py` и в добавленных строках `griga/dialogue.py` — **0 совпадений**.
- `git diff --name-only -- griga/tracing griga/learning griga/graph griga/speech griga/storage griga/logger.py griga/session griga/environment griga/body griga/memory/users.py griga/perception griga/interfaces griga/thinking/spreader.py` → **пусто** (модули не изменены).
- CLI `/reflect` (P5) не добавлялся: в `griga/interfaces/cli.py` остаётся только существующая команда M51 `python -m griga reflect`; API-методы `Dialogue.sleep_replay`, `maybe_background_reflection`, `reflection_aggregate_delta`, `run_general_reflection` доступны. P5 урезан по контракту, не FAIL.

---

## 3. Дефекты и ограничения

### 3.1. Дефект ТС-02 (п.5): превышение `max_open_gestalts` при переоткрытии закрытого гештальта
**Шаги воспроизведения (MemoryStorage, без рабочей БД):**
1. `Config(memory=MemoryConfig(top_k=8), reflection=ReflectionConfig(max_open_gestalts=2))`; `owner_id=uuid4()`; `now=datetime(2026,1,1,12,0,tzinfo=timezone.utc)`.
2. `open_gestalt` A (dedup `sha256('a')`) → `created`; `open_gestalt` B (dedup `sha256('b')`) → `created`; `len(find_open_gestalts)==2`.
3. `close_gestalt(B, reason="resolved", now=now)` → B `closed`; открытых 1.
4. `open_gestalt` C (новый dedup) → `created`; открытых 2.
5. `open_gestalt` B с тем же `dedup_key` → возврат `updated`, B снова `open`; `len(find_open_gestalts)==3` при `max_open_gestalts=2`.
**Ожидание:** предел открытых гештальтов владельца не превышается («третий открытый не создаётся», `11-0-7-contract.md` §3 / `10-stepa-plan.md` вопрос 4, ТС-02 п.5).
**Факт:** 3 открытых гештальта; переоткрытие выполняется до проверки лимита (`griga/reflection/gestalt.py:167-205`: ветка `existing is not None` возвращает `updated` до `len(find_open_gestalts) >= max_open_gestalts`). Дубля узла нет, но лимит открытых нарушен.
**Предложение:** проверять лимит и при переоткрытии закрытого узла (возвращать `capped`, не переводить в `open`), добавить тест на этот сценарий. Код Дашей не правился.

### 3.2. Дефект ТС-02 (п.5): отсутствие счётчика/лога `GESTALT_CAPPED` при `capped`
**Шаги воспроизведения:**
1. `max_open_gestalts=1`; открыть A, затем новый B через `open_gestalt` → `(None, "capped")` (проверено тестом и кодом `gestalt.py:204-205`).
2. Вызвать `apply_trace_to_gestalts`/`MomentReflection.observe` с трассой из двух разных unresolved claims при лимите 1: второй claim не создаёт узел, но `MomentReport` не содержит поля/причины `capped`; `Dialogue._moment_reflection` пишет `REFLECTION_MOMENT` только с `opened/updated/closed/skipped/reason`, `GESTALT_CAPPED` нет; grep по `griga/**/*.py` находит `capped` только в docstring/возврате `open_gestalt` и `itch`-капах, лога/счётчика `GESTALT_CAPPED` нет.
**Ожидание:** «счётчик/лог `capped`» (ТС-02 п.5; `10-stepa-plan.md` вопрос 4), в т.ч. при работе через фазу A.
**Факт:** статус `"capped"` возвращается только прямым API `open_gestalt`; в `MomentReport`/`REFLECTION_MOMENT`/JSONL-логе и графе нет счётчика или события `capped`.
**Предложение:** добавить поле счётчика в `MomentReport` (или отдельный лог `GESTALT`/`GESTALT_CAPPED` с opaque-именем) и тест через `Dialogue`. Код Дашей не правился.

### 3.3. Примечание по ТС-06: трактовка `dream_max_ops`
- При `dream_max_ops=1`, 3 открытых гештальтах и 1 ребре с `supported` в трассе: `edges_reinforced=1` (ребро изменено один раз), но `gestalt_review` обработал все 3 гештальта (`reviews_sum=3`). Это соответствует детализации `11-0-7-contract.md` §5.1, где `ops` инкрементируется в `reinforce_supported`/`soften_contradicted` (изменения рёбер), а `gestalt_review` выполняется всегда; формально ТС-06 п.4 «`dream_max_ops` ограничивает число изменений» можно трактовать шире (включая `reviews`). Зафиксировано как ограничение/вопрос трактовки, не FAIL по канону §5.1.

### 3.4. Примечание по ТС-07/08: служебные поля metadata бакета/итога
- `metadata` узла `reflection_aggregate_global` и `general_reflection_global` содержит служебные ключи `schema/kind/source/service/scope/origin/owner_id=None` (плюс счётчики/числа). Значений `owner_id`/`session_id`/UUID/имён/текста/`claim_hash` в данных нет. Для бакета `owner_id: None` прямо предусмотрен `11-0-7-contract.md` §7 и зафиксирован в `20-anton-report.md` §3.5; для `general_reflection` ключ `owner_id: None` — тот же служебный шаблон. Считаю это ограничением формальной формулировки ТС-07 п.4/ТС-08 п.4, не нарушением приватности/DoD.

### 3.5. Примечание по `close_session` и рабочей БД
- `Dialogue._post_session_reflection` вызывает `DreamReplay.run(reason="close_session", ...)`, который при явном `reason != "decision"` выполняет сон при наличии трасс и открытых гештальтов, не проверяя `should_run_dream` (так задано в `11-0-7-contract.md` §5.2; отмечено в `20-anton-report.md` §3.3). Это не таймер; порог `priority_threshold` применяется в `reason="decision"`/`BackgroundTrigger`.
- В рабочей БД присутствует pre-existing открытая CLI-сессия пользователя `d9bc30c6…` (203/258 узлов/рёбер у «пользователя», 3 `answer_trace`, 1 quarantine-ребро, 10 `graph_events` id 2973–2982, `sessions_total=1`, `user_quotas_count=1`, пул 1/16). Это не результат 0.7-тестов и не изменялось Дашей. Поэтому буквальные 0.6-эталонные «200/258, answer_trace_total=0, sessions_total=0, user_quotas=0, пул 0/16» не совпадают; по брифу и §3.8 20-anton-report это внешнее отклонение. Все 0.7-kind (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) = 0; SQL-снимок до/после совпал.
- P5 CLI `/reflect` урезан по контракту; не требуовался и не является FAIL (в отчёте 20 §1 отмечено).

---

## 4. SQL-сверка рабочей БД (read-only, до/после)

Скрипт-снимок (временный, вне репозитория) читает `.env` через штатный `griga.env.load_dotenv()` без вывода значений и выполняет только `SELECT` с `readonly=True`. Снимок до и после всех проверок:

```
before SHA-256: C6D9EA78EE96014EB2809BA392CD04191F279AF52AA093415604384D1B87ECF6
after  SHA-256: C6D9EA78EE96014EB2809BA392CD04191F279AF52AA093415604384D1B87ECF6
SQL SNAPSHOT MATCH
```

Фактические значения (июнь-июль 2026, 01.01.2027):
```
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
Даша: nodes=18, edges=6
  node_layers [('user','legacy',18)]
  edge_layers [('session','user',1),('user','legacy',4),('user','user',1)]
  construction_nodes=0; answer_trace/gestalt/dream_replay/reflection_aggregate/general_reflection=0
пользователь: nodes=203, edges=258
  node_layers [('global','system',1),('user','inferred',3),('user','legacy',199)]
  edge_layers [('global','legacy',15),('global','system',10),('self','legacy',7),('session','legacy',1),('user','legacy',225)]
  kinds: answer_trace=3 (pre-existing); construction/dream_replay/gestalt/reflection_aggregate/general_reflection=0
Саша: nodes=5, edges=4 (user/legacy)
nodes_total=1002; edges_total=1094; graph_events_total=2960 (max id 2982)
nodes_null_scope_origin=(0,0); edges_null_scope_origin=(0,0)
kind_totals: construction=0, answer_trace=3, gestalt=0, dream_replay=0,
             reflection_aggregate=0, general_reflection=0, reflection=6, session_episode=6
sessions_total=1 (open=1); user_quotas_count=1; resource_pool global slots 1/16; temp_users=0
tables (7): edges, graph_events, nodes, resource_pool, sessions, user_quotas, users
```
Pre-existing сессия (сверка с §3.8 20-anton-report): `d9bc30c63080479cac86887c267fddfa`, owner `a4a19732-…`, channel `cli`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`, `status=open`, `closed_at=None`; 3 узла `answer_trace` (`user/inferred`); 1 quarantine-ребро; `graph_events` id 2973–2982 = 10 строк (8 с `session_id`, 2 `safety allow` без session_id; в снимке только структура/длины/действия, без сырых текстов). Сессия не закрывалась/не удалялась/не изменялась; снимок до/после идентичен. В тестах 0.7 рабочая БД не использовалась; `[pg]`-тесты очистили временные объекты — это подтверждено совпадением снимка.

---

## 5. Документы, git и неизменность

- В `bug-reports/phase0-07/`: `00-source-plan-0.7.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`, `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md` — на месте; хэши до/после работы Даши совпали (см. `Get-FileHash` в журнале проверки: 00 `C5FD6672…`, 01 `B0CFC6EA…`, 10 `1B247CF0…`, 11 `22FEC0D9…`, 12 `CF0B3B2F…`, 13 `07F8BD01…`, 20 `3CDA4EBF…`). Созданы `21-dasha-scenarios.md`, `22-dasha-report.md`; `99-final-report.md` отсутствует (создаёт архитектор).
- Git:
```
git rev-parse HEAD origin/foundation main origin/main
b1059cf8a82b5503baffdec6fc2ada1849fb9b43  HEAD == origin/foundation
985463ae54930f37b4c214bc2c44ab7726e57c85  main == origin/main
git rev-list -n 1 v0.10.1 → 518569cc948eecb2db712810f4904e64ea9c5aee
git check-ignore -v .env logs/ → .gitignore:28:.env, .gitignore:42:logs/
```
- `git diff --cached --name-only` — пусто; `git status --short` — 17 удалённых `bug-reports/*.md` только в рабочем дереве (` D`, не в индексе), изменённые `config.toml`, `griga/config.py`, `griga/dialogue.py` (рабочие изменения Антона), untracked `griga/reflection/`, 7 `tests/test_0_7_*.py`, `bug-reports/phase0-07/`, личный txt в `docs/` — не в индексе. Коммитов/стейджа/пуша Даша не делала. `.env` не изменялся; `docs/`, baseline 0.1, `30-regression-realizer.json`, `main`, тег, 17 удалённых, личный txt не тронуты.

---

## 6. Статус

- **Отчёт 21/22:** `bug-reports/phase0-07/21-dasha-scenarios.md` и `bug-reports/phase0-07/22-dasha-report.md` созданы.
- **Готовность к приёмке:** 14/15 ТС PASS; ТС-02 FAIL по двум дефектам п.5 (превышение лимита при переоткрытии и отсутствие счётчика/лога `capped`). Требуется решение Антона/Стёпы по исправлению ТС-02 и повторной проверке ТС-02; остальные инварианты 0.7/0.6, регрессия 25/baseline, `[pg]`, SQL-снимок и графы/сессия подтверждены неизменными.
