# 20-anton-report.md — Отчёт Антона по блоку 0.7 «Рефлексия v1 (гештальты)»

- **Дата:** 01.01.2027. **Ветка / HEAD:** `foundation`, HEAD `b1059cf` = `origin/foundation`; `main` / `origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты. Коммитов и пуша нет.
- **Объём:** выполнены **P1–P4** по `10-stepa-plan.md`, `11-0-7-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; **P5 (CLI `/reflect`) урезан** (контракт допускает урезание при затягивании; API-методы `Dialogue.sleep_replay`, `maybe_background_reflection`, `reflection_aggregate_delta`, `run_general_reflection` доступны для будущего CLI).
- **Артефакты Стёпы** `00/01/10/11/12/13` не перезаписывались; `docs/` не правились; baseline 0.1, `30-regression-realizer.json`, `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env` не тронуты.
- **Проверки** выполнены штатным `.venv\Scripts\python.exe` (как baseline 0.6).

---

## 1. Что сделано (P1–P4 / P5)

### P1 — конфиг `[reflection]`, модель гештальта, фаза A в `Dialogue`

- **`griga/config.py`, `config.toml`**
  - `ReflectionConfig(enabled=True, max_open_gestalts=200, itch_tension_weight=1.0, itch_occurrence_weight=0.5, itch_age_weight=0.1, itch_age_cap_hours=168.0, priority_threshold=1.0, dream_enabled=True, dream_min_open_gestalts=1, dream_supported_boost=1.05, dream_contradiction_penalty=0.95, dream_min_supported_mentions=2, dream_max_ops=50, background_enabled=True, background_min_itch=1.0, general_enabled=True)`.
  - Поле `Config.reflection`, `"reflection"` в `_KNOWN_SECTIONS`, секция `[reflection]` в `config.toml` с комментариями, строгий парсинг bool/int/float, валидация (`max_open_gestalts >= 1`, веса `>= 0`, `priority_threshold >= 0`, `dream_min_open_gestalts >= 1`, `dream_min_supported_mentions >= 1`, `dream_max_ops >= 1`, `dream_supported_boost > 0`, `dream_contradiction_penalty ∈ (0, 1]`). Старые конфиги без `[reflection]` получают дефолты; `[tracing]` и `[sessions]` не изменены (`retention_days=7`, `idle_threshold_seconds=1800.0`).
- **`griga/reflection/models.py`** — чистый модуль без импортов `graph`/`dialogue`/`storage`/`tracing`/`learning`:
  - константы схем (`griga.gestalt.v1`, `griga.dream_replay.v1`, `griga.reflection_aggregate.v1`, `griga.general_reflection.v1`), `VALID_GESTALT_*`, `UNRESOLVED_VERDICTS`, `RESOLVED_VERDICTS`;
  - `Gestalt` с `to_metadata()`/`from_metadata()` (валидация `ValueError("gestalt metadata is invalid: <key>")`), `MomentReport`, `BackgroundReport`, `DreamReport`, `AggregateDelta` (`to_dict`/`from_dict`), `AggregateSnapshot`, `GeneralReport`;
  - `gestalt_dedup_key` (opaque `sha256:` по хэшам/edge_ids/node_ids/relation/fallback_code, без текста/лемм), `gestalt_opaque_id`, `itch_score` (Zейгарник: `tension*w + min(occurrences,12)*w2 + min(age_hours,cap)*w3`, naive `now` → `ValueError("now must be timezone-aware")`), `decide_priority` (сортировка `(-itch, opened_at, gestalt_id)`, tie-break), `should_act`, `should_run_dream`, `build_aggregate_delta`, `merge_aggregate_deltas`.
- **`griga/reflection/gestalt.py`**
  - `gestalt_node_name` (`gestalt_<16hex>`), `is_gestalt_node`, `load_gestalt`, `list_gestalts`, `find_open_gestalts`, `find_gestalt_by_dedup`, `open_gestalt`, `close_gestalt`, `apply_trace_to_gestalts`, `apply_reflection_report_to_gestalts`, опциональный хук `purge_gestalts_for_user`.
  - Гештальт — `NodeType.EVENT`, `metadata["kind"]="gestalt"`, `scope="user"`, `origin="inferred"`, `service=False`, `owner_id`, `confidence=1.0`; metadata `griga.gestalt.v1` без `subject/object/label/text`/лемм/имён; запись только при `owner_id is not None` и `reflection.enabled`, лимит `max_open_gestalts`, защита двойного счёта по `last_seen_ref="<session>:<turn>"`.
  - Открытие: `AnswerTrace` claims с `unsupported/contradicted/unverified/dropped` (или `dropped=True`) → `source_kind="answer_trace"`, а при `has_unsupported` без подробных claims — fallback `dedup_key` от кода `unsupported:<intent>`. Закрытие: `supported/soft` по тому же `dedup_key` → `closed_reason="resolved"`; `ReflectionReport` M51 (`repeat`/`conflict_slot` с `after_status="confirmed"`) закрывает гештальты, ссылающиеся на это ребро → `confirmed`; `conflict_triple` M51 открывает гештальт по ребру.
  - `service`-фильтр 0.6 и `griga/tracing/marks.py` не менялись (`"gestalt"` в `SERVICE_NODE_KINDS` отсутствует, `is_service_node(gestalt) is False`).
- **`griga/reflection/moment.py`** — `MomentReflection(graph, config, *, clock=None)`, `observe(trace, *, owner_id, session_id, turn_id, now=None)` (фаза A, часы по умолчанию `SystemTimeProvider`).
- **`griga/dialogue.py`** — аддитивно:
  - в `__init__`: `self.moment_reflection`, `self.moment_reports`, `self.dream_reports`, `self._closed_gestalts`;
  - в `_turn_body` сразу после `_record_answer_trace(plan, memory)`: `if answer_trace is not None: self._moment_reflection(answer_trace)`; ошибки `observe` глушатся в debug (не роняют ход); в легаси `owner_id=None` — guard/no-op; лог `REFLECTION_MOMENT` только со счётчиками/кодами; `Dialogue.turn(self, text)`/`TurnResult` и контракт 0.4–0.6 не менялись.

### P2 — сон-реплей и пост-сессионная фаза до purge

- **`griga/reflection/dream.py`** — `DreamDecision.should_run`, `has_dream_replay`, `DreamReplay.run(owner_id, session_id, reason, exclude_edge_ids, now)`:
  - читает узлы `answer_trace` через `list_answer_traces` + `load_answer_trace` **до purge**;
  - операции без генеративной модели: `gestalt_review` (закрывает подходящий открытый гештальт `resolved`, иначе `reviews += 1`, `last_reviewed_at`), `reinforce_supported` (вес × `dream_supported_boost`, при ≥ `dream_min_supported_mentions` различных упоминаниях `asserted → confirmed`), `soften_contradicted` (вес × `dream_contradiction_penalty`, `validation="conflict"` не ставится);
  - `dream_max_ops` ограничивает число изменений; рёбра M51 этой сессии и `exclude_edge_ids` не трогаются (`skipped_excluded`);
  - идемпотентность по `(owner_id, session_id)` (повтор возвращает тот же `DreamReport` из metadata, граф не меняется);
  - событие `NodeType.EVENT`, `name="dream_replay_<session|all>"`, `kind="dream_replay"`, `service=True`, `scope="user"`, `origin="inferred"`, metadata без текста/имён/лемм: `replay_key`, `reason`, счётчики, `changed_edge_ids`, `closed_gestalt_ids`, `created_at`; M51 (`griga/learning/reflection.py`) не изменён и не дублируется.
- **`griga/dialogue.py::close_session`** — между `Reflection(self.graph).run(self.episode)` и `purge_answer_traces` вызывается `_post_session_reflection(report)` в `try/except` (ошибка 0.7 не ломает M51/purge): сверка по всем трассам сессии до purge, сверка по `ReflectionReport` M51, затем `DreamReplay(reason="close_session", exclude_edge_ids=modified+created M51)`. После — штатный purge 0.6 и очистка `answer_traces`/`last_answer_trace`; повторный `close_session` возвращает тот же `report` без новых узлов/событий.
- **`Dialogue.sleep_replay(*, now=None)`** — явный запуск сон-реплея (не из `turn`), ошибки пробрасываются.

### P3 — фон `is_idle` и частная/общая рефлексия

- **`griga/reflection/background.py`** — `is_session_idle(meta, *, now)` (делегирует `SessionMeta.is_idle_at`, naive `now` → `ValueError`), `BackgroundTrigger(graph, config, *, clock=None).check(session_meta=None, registry=None, owner_id=None, now=None)`:
  - кандидаты: idle `session_meta`, иначе `registry.idle(now)` (порог из `[sessions] idle_threshold_seconds`), иначе `skipped=True, reasons=("no_source",)`;
  - решение: `enabled/background_enabled`, открытые гештальты, топ-`itch >= max(priority_threshold, background_min_itch)`, отсутствие `dream_replay` по сессии; иначе причины `disabled/no_gestalts/below_threshold/already_replayed/...`;
  - только явный вызов `BackgroundTrigger.check` / `Dialogue.maybe_background_reflection`; без потоков, `sleep`, таймеров, цикла и расписаний; `Dialogue.turn` фон не проверяет; `NoopBackgroundLoop`/`ManualEnvironment` не менялись.
- **`Dialogue.maybe_background_reflection(*, now=None) -> BackgroundReport`** — явная проверка фона; лог `BACKGROUND_REFLECTION` (счётчики/причины/`skipped`).
- **`griga/reflection/aggregates.py`** — `AggregateStore.record/snapshot`, `GeneralReflection(config).run(snapshot, *, now=None)`, `record_reflection_aggregate`, `load_aggregate_snapshot`, `run_general_reflection`, реэкспорт `build_aggregate_delta`:
  - частная рефлексия — владельческий граф/ACL, запись только `scope="user"`, чужой владелец не читается; `self`/`quarantine` не читаются без флагов и не промоутятся;
  - общая — `GeneralReflection.run` принимает **только `AggregateSnapshot`** (сигнатура `self, snapshot, now`; без `graph`/`owner_id`), считает `totals`, `ratios` (округление 4), `top_relation_code` (tie-break лексикографически), на пустом снимке — нули/`None`, не падает;
  - `load_aggregate_snapshot` читает только узлы `kind="reflection_aggregate"`, `owner_id is None`, `scope="global"`, с проверкой `owner_id`/`scope`/`node_type` **до** обращения к `metadata` (spy-узлы user/self/quarantine не читаются);
  - `record_reflection_aggregate` пишет/обновляет один бакет `reflection_aggregate_global` (`scope="global"`, `owner_id=None`, `origin="inferred"`, `service=True`, metadata `schema`, `kind`, `service`, `source="reflection"`, `owner_id=None`, `scope="global"`, `origin="inferred"`, `counters`, `buckets=1`, `updated_at`) через системный безвладельческий контекст `KnowledgeGraph(storage, owner_id=None)`; ACL 0.2 не ослаблен — пользовательская запись `global`+`inferred` по-прежнему `ScopeViolationError`;
  - `run_general_reflection` создаёт/обновляет один сервисный узел `general_reflection_global` (`kind="general_reflection"`, `service=True`, `scope="global"`, `owner_id=None`), только числа/коды/`updated_at`; при `general_enabled=False` — только отчёт без записи;
  - `Dialogue.reflection_aggregate_delta(*, now=None) -> AggregateDelta | None` — чистый расчёт анонимных счётчиков сессии (без записи; в легаси/выкл — `None`).

### P4 — тесты, проверки, отчёт

- **7 новых файлов** `tests/test_0_7_*.py`: **54 test-функции (71 pytest-пункт с параметризацией)**, все зелёные:
  - `test_0_7_reflection_config.py` (6 функций / 23 пункта) — дефолты, `config.toml`, кастомная/старая секция, невалидные значения, frozen;
  - `test_0_7_gestalt_model.py` (13) — opaque `dedup_key`, roundtrip/валидация metadata, поля узла и отсутствие текста, `owner_id=None`/`enabled=False`, dedup/двойной счёт, лимит, переоткрытие, закрытие `resolved`/`confirmed`, `itch_score`/кап/naive, `decide_priority`/tie-break, `should_act`/`should_run_dream`, service-фильтр/`marks.py`, `Spreader`, `apply_trace`/`purge_gestalts_for_user`;
  - `test_0_7_moment_reflection.py` (8) — ход открывает гештальт, `REFLECTION_MOMENT` без текста, закрытие по `supported`, fallback `has_unsupported`, легаси no-op, `enabled=False`, ошибка `observe` не роняет `turn`, сигнатура `Dialogue.turn`/поля `TurnResult`, naive `now`;
  - `test_0_7_background_idle.py` (9) — `SessionMeta.is_idle_at`/`is_session_idle`, `SessionRegistry.idle` с кастомным порогом, `BackgroundTrigger` (`disabled/no_source/not idle/no_gestalts/below_threshold/replay/already_replayed`), путь через реестр, `Dialogue.maybe_background_reflection`, `turn` не запускает фон, «не таймер», нет потоков/`sleep`/`Timer`, `NoopBackgroundLoop`;
  - `test_0_7_dream_replay.py` (8) — `supported` boost + подтверждение при 2 упоминаниях, `contradicted` без `validation=conflict`, `gestalt_review` (закрытие/`reviews`/`last_reviewed_at`), `exclude_edge_ids` + M51-исключение, `dream_max_ops`, идемпотентность и metadata события, решение/`DreamDecision`, `enabled/dream_enabled/owner_id=None`, M51 не изменён;
  - `test_0_7_private_general.py` (7) — `build_aggregate_delta` счётчики/коды/анонимность, изоляция владельцев A/B, `self`/`quarantine` не читаются/не промоутятся, сигнатура `GeneralReflection.run`/снимок/пустой снимок/tie-break/ratios, `AggregateStore` merge/один бакет/spy-узлы не читаются, ACL `ScopeViolationError`, `run_general_reflection`/`general_enabled=False`/service-фильтр, `Dialogue.reflection_aggregate_delta`;
  - `test_0_7_two_phase_retention.py` (3) — порядок `M51 → list_answer_traces (0.7) → DreamReplay → purge`, трасса удалена/события удалены, гештальт и `dream_replay` живы, чужие трассы живы, повторный `close_session` идемпотентен, `retention_days=7` и отсутствие автосвипа, легаси `owner_id=None` как 0.6.

### P5 — CLI `/reflect` (урезано)

- CLI `/reflect` не добавлялся (контракт: «P5 CLI `/reflect` — урезаемо»). Для интеграции в CLI/agent готовы API-точки: `Dialogue.sleep_replay()`, `Dialogue.maybe_background_reflection()`, `Dialogue.reflection_aggregate_delta()`, `record_reflection_aggregate`, `load_aggregate_snapshot`, `run_general_reflection`, `purge_gestalts_for_user` (опциональный хук DEBT-015 реализован).

---

## 2. Новые / изменённые файлы

**Новые (код):**
- `griga/reflection/__init__.py`
- `griga/reflection/models.py`
- `griga/reflection/gestalt.py`
- `griga/reflection/moment.py`
- `griga/reflection/dream.py`
- `griga/reflection/background.py`
- `griga/reflection/aggregates.py`

**Новые (тесты):**
- `tests/test_0_7_reflection_config.py`
- `tests/test_0_7_gestalt_model.py`
- `tests/test_0_7_moment_reflection.py`
- `tests/test_0_7_background_idle.py`
- `tests/test_0_7_dream_replay.py`
- `tests/test_0_7_private_general.py`
- `tests/test_0_7_two_phase_retention.py`

**Изменённые (код/конфиг):**
- `config.toml`, `griga/config.py`, `griga/dialogue.py` (`git diff --stat`: 3 файла, `+367` строк).

**Артефакт:** `bug-reports/phase0-07/20-anton-report.md` (этот файл).

**Не менялись:** `griga/learning/reflection.py`, `griga/learning/episode.py`, `griga/tracing/*` (включая `marks.py`, `explain_templates.json`), `griga/graph/*`, `griga/thinking/spreader.py`, `griga/speech/*`, `griga/storage/*`, `griga/storage/schema.sql`, `griga/logger.py`, `griga/session/*`, `griga/environment/*`, `griga/body/*`, `griga/memory/users.py`, `griga/perception/*`, `griga/interfaces/*`, `.env`, baseline 0.1, `30-regression-realizer.json`, `docs/`, `00/01/10/11/12/13`.

---

## 3. Отклонения / решения в рамках контракта / открытые вопросы

1. **Переоткрытие закрытого гештальта (рабочее решение Даши, ТС-02 п.3):** при повторном открытии по тому же `dedup_key` существующий закрытый узел переоткрывается (`status="open"`, `closed_at=None`, `closed_reason=None`, `occurrences += 1`, `tension += 1.0`, `last_seen_at`, `last_seen_ref`, `session_id`, `turn_id`), дубль не создаётся. Зафиксировано тестом `test_open_gestalt_limit_and_reopen_closed`.
2. **`DreamReplay` читает трассы через `list_answer_traces` + `load_answer_trace`:** `list_answer_traces` возвращает узлы, а не `AnswerTrace`; без загрузки claims операции не видели вердиктов. Исправлено в `dream.py`; `DreamDecision.should_run` считает трассы по узлам.
3. **Сон-реплей с явным `reason != "decision"`:** выполняется при наличии трасс и открытых гештальтов; `reason="decision"` дополнительно проверяет `should_run_dream` (порог `priority_threshold`, `dream_min_open_gestalts`, `dream_enabled`). Поэтому в `close_session` событие `dream_replay` создаётся, если после M51/фазы A есть открытые гештальты и трассы; при их отсутствии — `None`, граф не меняется.
4. **Семантика `build_aggregate_delta`:** `MomentReport.opened/closed` и `DreamReport.gestalts_opened/gestalts_closed` дают счётчики `gestalts_opened/closed`; `closed_gestalts` (объекты `Gestalt`) даёт разбивку `gestalts_resolved/confirmed` (без двойного счёта `closed`). При отсутствии данных — нули; агрегаты аддитивны между сессиями.
5. **Metadata бакета/итога общей рефлексии:** по контракту §7 сохранено поле `owner_id=None` в metadata бакета (при этом `node.owner_id=None`, все значения — числа/коды/`None`, UUID/имён/текста/`session_id` нет); `GeneralReflection.run` возвращает `event_id=None` (чистый расчёт), `run_general_reflection` — `event_id=str(node.id)` записанного сервисного узла.
6. **P5 CLI `/reflect` урезан** (см. §1); опциональный хук `purge_gestalts_for_user` реализован.
7. **Новых `[pg]`-тестов 0.7 нет** (контракт не требует: те же `nodes`/`graph_events`/`delete_node` 0.6); существующие 7 `[pg]`-тестов зелёные.
8. **SQL-расхождение с эталоном брифа (рабочая БД не изменялась мной):** на момент проверки в рабочей БД присутствует **открытая CLI-сессия пользователя «пользователь»** `d9bc30c63080479cac86887c267fddfa` с метками `31.12.2026 21:54:32–21:55:29 MSK` (до начала этой работы 01.01.2027 ~03:2x MSK), создавшая 3 узла `answer_trace`, 1 quarantine-ребро `2921b117…`, 10 событий `graph_events` (id 2973–2982), строку `sessions`, `user_quotas` (слот 1) и `resource_pool.slots_used=1`. Это не результат тестов 0.7 (все они на `MemoryStorage`/временных `uuid4()`) и не результат `pytest -m pg` (7 passed; временные пользователи Postgres не создавались). Так как ограничение запрещает менять графы «пользователя»/Даши в рабочей БД, я **не удалял** эти записи. Итог SQL: Даша 18/6 без изменений, NULL 0/0, три профиля, `construction/gestalt/dream_replay/reflection_aggregate/general_reflection = 0`, `temp_users=0`, 7 таблиц; но «пользователь» сейчас 203 узла / 258 рёбер (`199 legacy + 1 global/system + 3 user/inferred answer_trace`), `answer_trace_total=3`, `sessions_total=1`, `user_quotas_count=1`, пул `1/16`, `graph_events_total=2960`, `nodes_total=1002`, `edges_total=1094`. **Предлагаемое решение (после подтверждения пользователя/лида):** удалить артефакты этой одной сессии (`nodes` 3 шт., `edges` 1 шт., `sessions` 1 шт., `user_quotas` 1 шт., `graph_events` id 2973–2982, сбросить `resource_pool.slots_used=0`) — тогда вернутся эталонные 200/258, 2950, 999, 1093 и 0/16. Без подтверждения оставляю как есть и фиксирую как открытый вопрос.
9. **Проверки выполнены `.venv\Scripts\python.exe`** (в глобальном Python отсутствовал `ufal.udpipe`, из-за чего парсерные тесты падали; в `.venv` зависимость из `requirements.txt` установлена, baseline снят на `.venv`). Финальные числа ниже — из `.venv`.

---

## 4. Фактические проверки

### 4.1 Полный pytest
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1404 passed, 11856 warnings in 97.94s (0:01:37)
```
`0 failed`, `0 skipped`; арифметика: база `1333` + новые `71` pytest-пункт (`54` test-функции) = `1404`.

### 4.2 Регрессия 25 и baseline
```
pytest tests/test_m45_dialog_regression.py → 9 passed, 36 warnings in 3.52s
pytest tests/test_0_5_realizer_regression.py → 3 passed, 60 warnings in 4.12s
вместе → 12 passed, 84 warnings in 4.91s

capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
SHA-256 baseline-файлов (до/после совпадают, не перезаписывались):
- `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`
- `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`
- `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`

### 4.3 `[pg]`
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
7 passed, 1397 deselected in 1.44s
```
Skip нет.

### 4.4 pyflakes / migrate / все `--check` 0.1
```
pyflakes griga scripts
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```
Только 4 известных предупреждения, новых нет.

```
scripts/migrate_0_2.py --check
{"ok": true, "violations": [], "info": {"events_without_owner": 2415,
 "events_without_scope": 2882, "dasha": {"nodes": 18, "edges": 6}}}
CHECK OK

map_llm_traces.py --check   → CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
triage_debt.py --check      → CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1
collect_dead_code.py --check→ CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03
```

### 4.5 Целевые тесты 0.3/0.5/0.6 и grep 0.5
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts= tests/test_0_3_no_direct.py tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_5_construction_nodes.py tests/test_0_6_trace_cascade.py tests/test_0_6_answer_trace_node.py tests/test_0_6_tracing_config.py tests/test_0_6_service_filter.py tests/test_0_6_explanation.py tests/test_0_6_answer_trace_builder.py
72 passed, 444 warnings in 7.93s
```
`test_0_3_no_direct.py` зелёный (allowlist не расширялся, в новых модулях/`dialogue.py` нет прямых часов); `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36) зелёные; все 6 файлов `test_0_6_*` (48 тестов) зелёные; `test_0_7_*` 71 passed.

Grep-критерий 0.5:
```
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
tests/test_0_5_generated_source.py:22:    return parser.parse(text, source="llm")
```
3 строки белого списка, совпадений вне белого списка — **0**.

### 4.6 SQL-сверка (read-only, рабочая БД)
```
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
dasha_nodes: 18
dasha_edges: 6
dasha_node_layers: [('user', 'legacy', 18)]
dasha_edge_layers: [('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
dasha_kind_counts: []        # construction/answer_trace/gestalt/dream_replay/reflection_aggregate/general_reflection = 0
user_nodes: 203             # 199 legacy + 1 global/system + 3 user/inferred answer_trace (см. §3.8)
user_edges: 258
user_node_layers: [('global', 'system', 1), ('user', 'inferred', 3), ('user', 'legacy', 199)]
user_edge_layers: [('global', 'legacy', 15), ('global', 'system', 10),
                   ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
user_kind_counts: [('answer_trace', 3)]
construction_nodes_by_type: 0   # Даша 0 / пользователь 0
answer_trace_total: 3           # см. §3.8 (pre-existing CLI-сессия)
gestalt_total: 0
dream_replay_total: 0
reflection_aggregate_total: 0
general_reflection_total: 0
nodes_null_scope_or_origin: [(0, 0)]
edges_null_scope_or_origin: [(0, 0)]
sessions_total: 1               # pre-existing open CLI-сессия d9bc30c63080479cac86887c267fddfa
temp_users: 0
resource_pool: [('global', 16, 1)]   # 1/16 из-за той же сессии
user_quotas_count: 1            # та же сессия «пользователя»
graph_events_total: 2960        # 2950 + 10 событий сессии (id 2973–2982)
nodes_total: 1002               # 999 + 3 answer_trace
edges_total: 1094               # 1093 + 1 quarantine-ребро
tables: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']
```
Даша 18/6, NULL 0/0, три профиля, construction/gestalt/dream_replay/reflection_aggregate/general_reflection = 0, `temp_users=0`, 7 таблиц — совпадают с эталоном. Расхождение по «пользователь» 203/258, `answer_trace_total=3`, `sessions_total=1`, квоте/пулу и totals — только следы pre-existing CLI-сессии `d9bc…` (31.12.2026 21:54–21:55 MSK), не созданной тестами 0.7; подробно в §3.8. Рабочая БД не изменялась.

### 4.7 Git-гигиена
```
git rev-parse HEAD origin/foundation main origin/main
b1059cf8a82b5503baffdec6fc2ada1849fb9b43  HEAD / origin/foundation
985463ae54930f37b4c214bc2c44ab7726e57c85  main / origin/main
git show-ref --tags v0.10.1 → ee36c65e02c1c9b4f4dd9105f2dc4621468389c6 refs/tags/v0.10.1 (518569c не тронут)
git diff --cached --name-only → пусто
git diff --stat -- config.toml griga/config.py griga/dialogue.py
 config.toml       |  26 ++++++
 griga/config.py   | 105 ++++++++++++++++++++++++
 griga/dialogue.py | 236 ++++++++++++++++++++++++++++++++++++++++++++++++++++++
 3 files changed, 367 insertions(+)
```
`git status --short`: 17 удалённых `bug-reports/*.md` — только ` D` (не в индексе); личный untracked txt в `docs/` не в индексе; изменены только `config.toml`, `griga/config.py`, `griga/dialogue.py`; новые (untracked) — `griga/reflection/`, 7 `tests/test_0_7_*.py`, `bug-reports/phase0-07/`. Коммитов/пуша/стейджа нет; `.env` не читался и не изменялся (SQL-сверка — через штатный `griga.env.load_dotenv()` без вывода значений).

---

## 5. Статус и итог

- **P1–P4:** выполнены; 71 новый pytest-пункт (54 test-функции) зелёный; полный `1404 passed, 0 failed, 0 skipped`; регрессия 25 — `25/25 allowed`, `failed=0`, `CHECK OK` (`09b0c2a9…`), baseline-файлы не перезаписаны; `[pg]` 7 passed; pyflakes — 4 известных; migrate и все `--check` 0.1 OK; `test_0_3_no_direct`, `test_0_5_*`, `test_0_6_*`, `test_0_7_*` зелёные; grep 0.5 — 3 строки белого списка, вне — 0.
- **P5:** CLI `/reflect` урезан по контракту; API-методы готовы.
- **Открытый вопрос (не блокирует код 0.7, требует решения):** следы pre-existing CLI-сессии `d9bc…` в рабочей БД (3 `answer_trace`, 1 quarantine-ребро, сессия/квота/пул 1/16, 10 событий). Не удалял из-за запрета менять рабочую БД; предложение по точечной очистке — §3.8.
- **Отчёт:** этот файл (`bug-reports/phase0-07/20-anton-report.md`) готов.
