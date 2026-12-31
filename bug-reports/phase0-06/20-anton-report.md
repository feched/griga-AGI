# 20-anton-report.md — Отчёт Антона по блоку 0.6 «Трассировка причины (`answer_trace`)»

- **Дата:** 31.12.2026
- **Ветка / HEAD:** `foundation`, HEAD `4164919` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
- **Объём:** выполнены **P1–P4** по `10-stepa-plan.md`, `11-0-6-contract.md`, `13-dasha-requirements.md`; отчёт ниже. Коммитов/пуша нет.
- **Артефакты Стёпы** `00/01/10/11/12/13` не перезаписывались; baseline 0.1 и `30-regression-realizer.json` не перезаписывались; `.env` не читался и не изменялся (SQL-сверка — через штатный `load_dotenv` без вывода значений).

---

## 1. Что сделано (P1–P4)

### P1 — ядро трассировки и конфиг

- **`griga/tracing/__init__.py`** — пустой пакет (без тяжёлых импортов).
- **`griga/tracing/marks.py`** — листовой модуль без импортов `griga`: `ANSWER_TRACE_KIND="answer_trace"`, `SERVICE_NODE_KINDS={"answer_trace","session_episode","reflection"}`, `is_service_node(node)` (проверка `metadata["service"]` + дублирующая по `kind`, безопасна для `None`/без metadata).
- **`griga/tracing/builder.py`** — чистый builder без графа/IO/часов:
  - `TRACE_SCHEMA="griga.answer_trace.v1"`, `TRACE_SOURCE="answer_trace"`, `LEGACY_GENERATED_SOURCE="l" "lm"` (без литерала), `SERVICE_SKIP_INTENTS={"small_talk","dialogue_meta","поздороваться"}`;
  - `TraceClaim`, `AnswerTrace` (`to_metadata(max_trace_claims)`, `to_log_payload()`, `with_created_at`, `from_metadata` с валидацией `ValueError("answer_trace metadata is invalid: <key>")`), `claim_hash` (`sha256:` + 64 hex от id/кода отношения; безопорные — случайный opaque), `AnswerTraceBuilder.should_trace/build`;
  - критерий `claims_total > 0 or has_unsupported` (с учётом вердиктов Verifier вне плана), служебные интенты и пустые CLARIFY не трассируются;
  - `source` per claim: `symbolic` (ребро/узлы/`"—"`), исторический `LEGACY_GENERATED_SOURCE` (без ребра/узлов, принудительно `verdict="unsupported"`, `edge_ids=[]`), `mixed` принимается валидатором, но builder'ом не эмитится; `answer_source` агрегируется;
  - агрегаты и инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`; `claims_dropped`, `claims_soft`, `claims_contradicted`, `has_unsupported`, `epistemic_counts`;
  - `to_metadata`: лимит N, приоритет `unsupported/contradicted/dropped`/исторический источник → `activation` ↓ → `claim_hash` ↑; остальные — `other_claim_hashes`/`other_claims_count`; `N=0` → только хэши; агрегаты всегда; без имён/лемм/текста;
  - `to_log_payload`: только счётчики/коды/хэши (`schema`, `intent`, `construction_id`, `turn_id`, `answer_source`, счётчики, `has_unsupported`, `epistemic_counts`, `claim_hashes`, `stored_claims`, `other_claims_count`, `fallback`).
- **`griga/config.py`, `config.toml`** — `TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`, поле `Config.tracing`, `"tracing"` в `_KNOWN_SECTIONS`, секция `[tracing]` с комментариями, парсинг и валидация (`max_trace_claims >= 0`, `retention_days >= 1`, строгий bool для `enabled`). Старые конфиги без `[tracing]` → дефолты.

### P2 — узел, запись из `Dialogue`, лог, service-фильтр

- **`griga/tracing/service.py`** — `answer_trace_node_name`, `AnswerTraceWriter` (пишет только при `tracing.enabled` и `owner_id is not None` и `scope=="user"`; идемпотентно обновляет узел; `NodeType.EVENT`, `scope="user"`, `origin="inferred"`, `confidence=1.0`; `created_at` из `TimeProvider`; mandatory-поля проверяются), `load_answer_trace`, `list_answer_traces`, `latest_answer_trace_node`.
- **`griga/dialogue.py`** — аддитивно:
  - `TurnResult.answer_trace: AnswerTrace | None = None`;
  - в `__init__`: `answer_trace_builder`, `answer_trace_writer`, `answer_traces`, `last_answer_trace`, `_last_verification`;
  - `_realize` сохраняет финальный `verification`/`fv` (`_last_verification`), возврат не изменён;
  - `_turn_body`: после `_realize` вызывается `_record_answer_trace(plan, memory)` (только `restore_snapshot is None`); при `owner_id=None` узел не пишется, но сессионная трасса и лог `ANSWER_TRACE` есть; `TurnResult(..., answer_trace=...)`;
  - сигнатура `Dialogue.turn(self, text: str)` не изменена; `Generator`/`Realizer`/`Verifier` ничего не пишут;
  - `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` не изменялись.
- **`griga/logger.py`** — ветка `ANSWER_TRACE` в `_sanitize_data`: только разрешённые ключи; `claim_hashes` сохраняют строки `sha256:…` (не сворачиваются в len+sha256); `logger.py` не импортирует граф/хранилище/диалог; JSONL schema v1 не изменена.
- **service-фильтр** (через `marks.is_service_node`, дублирующая проверка `kind`):
  - `griga/thinking/spreader.py`: `initialize`, `step` (seed/prior/аддишены/финальная карта), `_step`, `_deliver`, `_edge_allowed`, `working_memory`, `_notify_active`;
  - `griga/graph/graph.py`: `find_visible_node` → `None` для служебных; `find_node` остался сырым;
  - `griga/speech/intents.py`: `topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges` (фильтр рёбер с служебным концом).

### P3 — каскад/retention и объяснение

- **`griga/graph/graph.py::delete_node(node_id)`** — удаляет узел из `nodes`/`_by_key`/`_by_name`, инцидентные рёбра из `edges`/`_all_edges`/`_out_edges`/`_in_edges`, вызывает `storage.delete_node`; без audit-события; повторный вызов — no-op.
- **`griga/storage/memory.py`, `griga/storage/postgres.py`** — `delete_graph_events(*, entity_ids=None, owner_id=None, source=None) -> int`: фильтрация по всем заданным условиям, без фильтров — 0; Postgres — `DELETE FROM graph_events WHERE …` с `ANY(%s)`, без DDL/миграций; легаси-дублёры без метода обрабатываются безопасно (`getattr`).
- **`griga/tracing/service.py`** — `purge_answer_traces(graph, owner_id=..., session_id=...)` (узлы `EVENT` + `kind=="answer_trace"`; удаление событий по `entity_ids` и при `owner_id` — `owner_id+source="answer_trace"`; затем `graph.delete_node`), `purge_answer_traces_for_user` (хук DEBT-015), `purge_expired_answer_traces(graph, now=..., retention_days=..., owner_id=...)` (просроченные/без читаемого `created_at`).
- **`griga/dialogue.py::close_session`** — после `Reflection(self.graph).run(self.episode)` purge трасс сессии (если `tracing.enabled` и `owner_id is not None`), очистка `answer_traces`/`last_answer_trace`; ошибки purge ловятся в debug; повторный `close_session` идемпотентен.
- **`griga/tracing/explain.py` + `griga/tracing/explain_templates.json`** — шаблоны данных (русские), `load_explain_templates` (fail-fast `missing key`), `is_explain_answer_request` (узкая формула; позитивные/негативные фразы покрыты тестами), `format_no_trace`, `format_answer_explanation` (рёбра → claims → epistemic/verdict → итог; без JSON/часов/сети/LLM; `edge_missing`, `claim_hash_only`, `other_claims`).
- **`griga/dialogue.py`** — `explain_last_answer(turn_id=None)` (из памяти/по `turn_id` → `latest_answer_trace_node` → `load_answer_trace` → `no_trace`), `_explain_turn` (до `_is_learning_text`/`parser.parse`, без записи в граф и без новой трассы; `intent="explain_answer"`, `construction_id="explain_answer_trace"`, `plan=None`, `answer_trace=None`).
- **`griga/interfaces/cli.py`** — `/why` в `_run_chat` (печатает `dialogue.explain_last_answer()` без `turn()`), строка в `CHAT_HELP_LINES`.
- Новые интенты/конструкции не вводились: `constructions.json` — 175 конструкций / 36 интентов, `Intent` не менялся.

### P4 — тесты, проверки, отчёт

- Новые тесты (6 файлов, 48 test-функций): `test_0_6_tracing_config.py` (10), `test_0_6_answer_trace_builder.py` (11), `test_0_6_answer_trace_node.py` (9), `test_0_6_service_filter.py` (5), `test_0_6_trace_cascade.py` (6), `test_0_6_explanation.py` (7).

---

## 2. Новые / изменённые файлы

**Новые (код):**
- `griga/tracing/__init__.py`
- `griga/tracing/marks.py`
- `griga/tracing/builder.py`
- `griga/tracing/service.py`
- `griga/tracing/explain.py`
- `griga/tracing/explain_templates.json`

**Новые (тесты):**
- `tests/test_0_6_tracing_config.py`
- `tests/test_0_6_answer_trace_builder.py`
- `tests/test_0_6_answer_trace_node.py`
- `tests/test_0_6_service_filter.py`
- `tests/test_0_6_trace_cascade.py`
- `tests/test_0_6_explanation.py`

**Изменённые (код/конфиг):**
- `griga/config.py`, `config.toml`
- `griga/dialogue.py`
- `griga/graph/graph.py`
- `griga/logger.py`
- `griga/thinking/spreader.py`
- `griga/speech/intents.py`
- `griga/storage/memory.py`, `griga/storage/postgres.py`
- `griga/interfaces/cli.py`

**Артефакт:** `bug-reports/phase0-06/20-anton-report.md` (этот файл). `00/01/10/11/12/13`, baseline 0.1, `30-regression-realizer.json`, `main`/тег/17 удалённых `bug-reports/*.md`/личный txt в `docs/`/`.env` не тронуты.

---

## 3. Фактические проверки

### 3.1 Полный pytest
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1333 passed, 11544 warnings in 87.51s (0:01:27)
```
`0 failed`, `0 skipped`; арифметика: база `1285` + новые `48` = `1333`.

### 3.2 Регрессия 25 и baseline
```
pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=
12 passed, 84 warnings in 5.36s
capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
SHA-256 файлов baseline (не изменились):
- `14-regression-baseline.json`: `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`
- `14-regression-baseline.md`: `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`
- `bug-reports/phase0-05/30-regression-realizer.json`: `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` (не менялся; tracked-файл вне diff).

### 3.3 `[pg]`
```
pytest -q -o addopts= -m pg
7 passed, 1326 deselected in 1.28s
```
PostgreSQL доступна, skip нет.

### 3.4 pyflakes
```
pyflakes griga scripts
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```
Только 4 известных предупреждения; новых нет.

### 3.5 migrate и все `--check` 0.1
```
scripts/migrate_0_2.py --check
ok=true, violations=[], dasha: nodes=18 edges=6, events_without_owner=2413, events_without_scope=2876
CHECK OK

map_llm_traces.py --check
CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba

triage_debt.py --check
CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1

collect_dead_code.py --check
CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03
```

### 3.6 grep-критерий 0.5 и целевые тесты
```
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
tests/test_0_5_generated_source.py:22:    return parser.parse(text, source="llm")
```
3 строки белого списка (2 кода + whitelisted-тест), совпадений вне белого списка — **0**; `tests/test_0_5_no_llm.py` зелёный. Целевой прогон: `test_0_5_no_llm`, `test_0_5_russian_only`, `test_0_5_construction_nodes`, `test_0_3_no_direct`, `test_0_6_explanation` — `31 passed` (до финальной правки объяснения); после неё `test_0_6_explanation` + `test_0_5_no_llm` — `13 passed`; полный прогон — `1333 passed`. `test_0_5_russian_only.py`, `test_0_3_no_direct.py` в полном прогоне зелёные (allowlist не расширялся, в `griga/tracing/*.py` нет `datetime.now(`/`time.time(`).

### 3.7 SQL-сверка (read-only, рабочая БД)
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
answer_trace_total: 0
sessions_total: 0
temp_users: 0
resource_pool: [(0, 16)]
user_quotas_count: 0
graph_events_total: 2950
nodes_total: 999
edges_total: 1093
tables: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']
```
`python -m griga users` — три профиля: `пользователь` (a4a19732-…), `Саша` (9ed291b6-…), `Даша` (d4b6fc2d-…). `graph_events_total=2950` (не вырос; как в приёмке 0.5), `nodes_total/edges_total=999/1093` без изменений; `align_0_2` — `ok=true`; DDL не менялись.

### 3.8 Git-гигиена
```
git rev-parse HEAD origin/foundation main origin/main
4164919bd5eaaf2713aa31f7f737356907ef8247   (HEAD)
4164919bd5eaaf2713aa31f7f737356907ef8247   (origin/foundation)
985463ae54930f37b4c214bc2c44ab7726e57c85   (main)
985463ae54930f37b4c214bc2c44ab7726e57c85   (origin/main)
git show-ref --tags v0.10.1 → ee36c65e… refs/tags/v0.10.1 (518569c не тронут)
git diff --cached --name-only → пусто
```
`git status --short`: 17 удалённых `bug-reports/*.md` — ` D` и не в индексе; личный untracked txt в `docs/` — не в индексе; изменены только `config.toml`, `griga/config.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/interfaces/cli.py`, `griga/logger.py`, `griga/speech/intents.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/thinking/spreader.py`; новые — `griga/tracing/`, 6 `tests/test_0_6_*.py`, `bug-reports/phase0-06/`. Коммитов/пуша нет.

---

## 4. Отклонения, решения и открытые вопросы

1. **Объяснение claim'а с `node_ids` без ребра.** По контракту §6.2 при отсутствии ребра допустимы имена из `node_ids`; реализовано: если `edge_ids` нет, но `node_ids` есть (и relation не `"—"`), в `claim_item` подставляются имена узлов из графа и `RelationType(code).label_ru`; при отсутствии и `node_ids` — `claim_hash_only`. Для `source` исторической метки добавлен необязательный ключ шаблона `source_legacy` («историческая метка источника»), чтобы не показывать внутренний код; обязательные ключи §6.1 не менялись.
2. **`to_log_payload`.** Сигнатура без `max_trace_claims` (по контракту), поэтому `stored_claims = len(self.claims)`, `other_claims_count = 0`; все хэши — в `claim_hashes`. В `logger._sanitize_data` для `ANSWER_TRACE` значения `claim_hashes` вида `sha256:<64 hex>` (длина 71) сохраняются строками, чтобы выполнить ТС-06 («`claim_hashes` — строки `sha256:`»), несмотря на общий лимит `_safe_str` 64 символа.
3. **`tracing.enabled`.** Валидация строгая (bool): строка `enabled = "false"` → `ValueError("tracing.enabled must be a boolean")` (контракт: булев флаг, не строка); старые конфиги без секции → дефолты.
4. **Наблюдение для сценария ТС-08 (владелец).** В пользовательском контексте новые узлы факта из `apply_parse` уходят в `quarantine` (поведение 0.2, не менялось), поэтому на *первом* ходе «трава — это растение» план-claim ack'а не имеет активного ребра, `epistemic=unknown`, а Verifier даёт `unsupported`. Объяснение этого хода покажет имена узлов (по `node_ids`) и «не знаю точно» + «не подтверждено графом». Для сценария «ребро/claim `know`» нужен активный факт в пользовательском графе (подтверждённое ребро — как в `test_0_6_explanation.py`, где граф сидируется ребром `confirmed`, затем ход «что такое трава?» → ответ с ребром/`know` → «Объясни, почему ты сказал X» показывает «трава — это → растение: знаю точно»). Это существующая семантика 0.2/0.5, в 0.6 не менялась; отметка для Даши.
5. **`explain_last_answer(turn_id=...)`** при отсутствии хода в памяти падает на `latest_answer_trace_node` (контракт: «если нет — latest…»); при нескольких узлах `latest` выбирается по `(turn_id, порядок в графе)`.
6. **PostgreSQL `delete_graph_events`** реализован по схеме `graph_events` без DDL; тесты 0.6 проверяют его на `MemoryStorage` (новых `[pg]`-тестов контракт не требует; `[pg]` — 7 passed). SQL-проверка рабочей БД — read-only, `answer_trace` в ней 0.
7. **Вне 0.6:** полный `delete_user`/DEBT-015 (0.9) — реализован только хук `purge_answer_traces_for_user` и примитивы `graph.delete_node`/`storage.delete_graph_events`; автосвип retention в `Dialogue.__init__` не вызывается (по плану), CLI `/why` реализован.
8. **Непроверенное/ограничения:** ADR-текст пишет пользователь; тесты 0.6 не создают реальных пользователей/сессий в PostgreSQL (только `MemoryStorage`); `TurnResult.answer_trace` в restore/ingest/explain — `None` (по контракту).

**Статус отчёта:** готов, фактические выводы приведены выше.
