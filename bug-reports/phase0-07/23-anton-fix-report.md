# 23-anton-fix-report.md — Исправление дефектов 0.7 по ТС-02 п.5 (Даша, 22-dasha-report.md)

- **Дата:** 01.01.2027. **Ветка / HEAD:** `foundation`, HEAD `b1059cf` = `origin/foundation`; `main` / `origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты. Коммитов и пуша нет.
- **Основание:** `bug-reports/phase0-07/22-dasha-report.md`, ТС-02 FAIL (п.5): два дефекта — превышение `max_open_gestalts` при переоткрытии закрытого гештальта и отсутствие счётчика/лога `GESTALT_CAPPED`/`capped`. Контракт/план: `11-0-7-contract.md` (§3 `open_gestalt`, §4 `MomentReflection`, §9 логи), `10-stepa-plan.md` (вопрос 4: счётчик/лог `GESTALT_CAPPED`), `13-dasha-requirements.md` (ТС-02 п.5).
- **Артефакты Стёпы** `00/01/10/11/12/13`, отчёт `20-anton-report.md`, сценарии/отчёт Даши `21/22` не перезаписывались; `docs/`, `main`, тег, 17 удалённых, личный txt, `.env`, baseline не тронуты. Рабочая БД не изменялась.

---

## 1. Что исправлено

### 1.1. Лимит `max_open_gestalts` при переоткрытии закрытого гештальта

- **Файл/строки:** `griga/reflection/gestalt.py:184-195` (`open_gestalt`, ветка `current.status == "closed"`).
- **Причина:** переоткрытие закрытого узла выполнялось до проверки лимита, из-за чего при `max_open_gestalts=2` сценарий A/B (B закрыт) → C → переоткрытие B давал 3 открытых.
- **Фикс:** перед переоткрытием закрытого гештальта проверяется `len(find_open_gestalts(graph, owner_id=owner_id)) >= config.reflection.max_open_gestalts`; при достигнутом лимите возвращается `(None, "capped")`, закрытый узел **не изменяется** (остаётся `closed`, `closed_at/closed_reason` прежние, `occurrences/tension` не растут, новый узел не создаётся). Существующий **открытый** гештальт при достигнутом лимите по-прежнему можно усиливать (`updated`). После освобождения слота (закрытие другого гештальта) переоткрытие того же закрытого узла снова разрешено и переиспользует существующий узел без дубля.
- **Тест:** `tests/test_0_7_gestalt_model.py:617` `test_reopen_closed_gestalt_respects_max_open_limit` — точный сценарий Даши (A, B; B закрыт; C; переоткрытие B при лимите 2 → `(None, "capped")`, открытых 2, узлов 3; A обновляется; после закрытия A переоткрытие B → `updated`, тот же узел).

### 1.2. Счётчик `MomentReport.capped` и лог `GESTALT_CAPPED`

- **`griga/reflection/models.py:278-285`:** в `MomentReport` добавлено поле `capped: int = 0` (аддитивно, после существующих полей; существующие поля/дефолты и `skipped/reason` сохранены).
- **`griga/reflection/gestalt.py`:** счётчик `capped` формируется в `apply_trace_to_gestalts` (строки `343`, `380`, `408`, `421`) — для unresolved claims, включая `dropped=True`, и для fallback `has_unsupported` без подробных claims; а также в `apply_reflection_report_to_gestalts` (строки `467`, `536`, `551`) — для M51 `conflict_triple`. При статусе `open_gestalt == "capped"` счётчик увеличивается, узел не создаётся/не меняется.
- **`griga/dialogue.py`:**
  - `REFLECTION_MOMENT` (`dialogue.py:1047-1059`) — в payload добавлен счётчик `"capped": int(report.capped)`; существующие ключи `opened/updated/closed/skipped/reason` не переименованы и не удалены, текст/имена/леммы не пишутся;
  - новый лог-шаг `GESTALT_CAPPED` (`dialogue.py:1060-1070`) эмитится только при `report.capped > 0` с payload `{"action": "cap", "capped": int, "reason": "max_open_gestalts"}` (без сырых текстов/имён; в граф не пишется — по контракту §9 логи через `Dialogue._trace`/`logger.py` без правок `logger.py`);
  - `_trace_gestalt_capped` вызывается также из `_post_session_reflection` для пост-сессионных отчётов (`dialogue.py:1135`, `dialogue.py:1147`), чтобы `capped` фиксировался и в пост-сессии.
- **Совместимость:** поле `MomentReport.capped` имеет дефолт `0`, поэтому старые конструкторы `MomentReport(opened=..., closed=...)` и существующие тесты/API не ломаются; `Dialogue.turn`/`TurnResult`/`open_gestalt`-сигнатуры не менялись; `marks.py`, `service`-фильтр 0.6, `learning/reflection.py` M51 не менялись.
- **Тесты:**
  - `tests/test_0_7_gestalt_model.py:652` `test_apply_trace_and_reflection_count_capped` — трасса из двух unresolved claims при `max_open_gestalts=1`: `opened == 1`, `capped == 1`; fallback `has_unsupported` без claims → `capped == 1`; M51 `conflict_triple` на пределе → `capped == 1`; открытых всегда 1;
  - `tests/test_0_7_moment_reflection.py:268` `test_phase_a_capped_logs_gestalt_capped_and_keeps_limit` — через `Dialogue.turn` при уже открытом гештальте и лимите 1: новый гештальт не создаётся, в `REFLECTION_MOMENT` `opened=0`, `capped=1`, в логах ровно одно событие `GESTALT_CAPPED` с `{"action":"cap","capped":1,"reason":"max_open_gestalts"}`, без текста реплики;
  - обновлён существующий тест `test_phase_a_turn_opens_gestalt_and_logs_without_text`: в `REFLECTION_MOMENT` добавлен `capped=0`, при отсутствии cap событие `GESTALT_CAPPED` не эмитится.

---

## 2. Новые/изменённые файлы и строки

**Изменённый код:**
- `griga/reflection/gestalt.py` — лимит при переоткрытии (`184-195`), счётчик `capped` (`343`, `380`, `408`, `421`, `467`, `536`, `551`).
- `griga/reflection/models.py` — `MomentReport.capped` (`278-285`).
- `griga/dialogue.py` — `capped` в `REFLECTION_MOMENT` (`1053`), `GESTALT_CAPPED`/`_trace_gestalt_capped` (`1058-1070`), вызовы в пост-сессии (`1135`, `1147`).
- (Ранее, без изменений в этом фиксе: `config.toml`, `griga/config.py`, `griga/reflection/{__init__,moment,dream,background,aggregates}.py`.)

**Изменённые/новые тесты:**
- `tests/test_0_7_gestalt_model.py:617` — новый тест лимита при переоткрытии; `:652` — новый тест счётчика capped.
- `tests/test_0_7_moment_reflection.py:268` — новый тест `GESTALT_CAPPED` через `Dialogue`; обновлено ожидание payload `REFLECTION_MOMENT` (добавлен `capped`).
- Итого 0.7: 7 файлов, **57 test-функций / 74 pytest-пункта** (было 54/71; добавлено 3 теста).

**Отчёт:** `bug-reports/phase0-07/23-anton-fix-report.md` (этот файл). `20-anton-report.md`, `00/01/10/11/12/13`, `21/22` не изменялись.

---

## 3. Фактические проверки (`.venv\Scripts\python.exe`)

### 3.1. Целевые тесты 0.7 и полный pytest
```
pytest -q -o addopts= tests/test_0_7_reflection_config.py tests/test_0_7_gestalt_model.py tests/test_0_7_moment_reflection.py tests/test_0_7_background_idle.py tests/test_0_7_dream_replay.py tests/test_0_7_private_general.py tests/test_0_7_two_phase_retention.py
74 passed, 348 warnings in 4.66s

pytest -q -o addopts=
1407 passed, 11880 warnings in 103.22s (0:01:43)
```
`0 failed`, `0 skipped`; `1404` (база 0.7 после 20-отчёта) + 3 новых = **1407**.

### 3.2. Регрессия 25 / baseline
```
pytest -q -o addopts= tests/test_m45_dialog_regression.py tests/test_0_5_realizer_regression.py
12 passed, 84 warnings in 6.32s

capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
Baseline-файлы не перезаписывались, SHA-256 без изменений: `14-regression-baseline.json` `2A0E43EA…`, `14-regression-baseline.md` `AAE9B2BC…`, `30-regression-realizer.json` `AB63E059…`.

### 3.3. `[pg]`, pyflakes, migrate, все `--check` 0.1, 0.3/0.5/0.6, grep 0.5
```
pytest -q -o addopts= -m pg
7 passed, 1400 deselected in 1.55s

pyflakes griga scripts
4 известных предупреждения (forgetting.py, constructions.py, generator.py, scripts/demo_validation.py) — новых нет

scripts/migrate_0_2.py --check
{"ok": true, "violations": [], "info": {"events_without_owner": 2415, "events_without_scope": 2882,
 "dasha": {"nodes": 18, "edges": 6}}}
CHECK OK

map_llm_traces.py --check   → CHECK OK sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
triage_debt.py --check      → CHECK OK rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1
collect_dead_code.py --check→ CHECK OK items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03
```
Целевые `test_0_3_no_direct.py` + `test_0_5_no_llm.py` + `test_0_5_russian_only.py` + `test_0_5_construction_nodes.py` + 6 файлов `test_0_6_*`:
```
72 passed, 444 warnings in 7.65s
```
Grep 0.5 — только 3 строки белого списка (`griga/perception/parser.py:1433`, `griga/speech/verifier.py:1750`, `tests/test_0_5_generated_source.py:22`), совпадений вне белого списка — **0**.

### 3.4. SQL-снимок рабочей БД (read-only, до и после проверок)
Снимок выполнен скриптом только с `SELECT`, `readonly=True`, без вывода значений `.env` и без каких-либо изменений/удалений. SHA-256 канонического JSON-снимка **до и после проверок совпал**:
```
SQL_SNAPSHOT_SHA256: 563859aba2a226f9a28b8f58c8cb7183cd6bc372ed7806d4c388abab281118f2 (до)
SQL_SNAPSHOT_SHA256: 563859aba2a226f9a28b8f58c8cb7183cd6bc372ed7806d4c388abab281118f2 (после)
```
Фактические значения (неизменны):
- пользователей 3: `Даша`, `пользователь`, `Саша`; `temp_users=0`; NULL scope/origin: nodes `(0, 0)`, edges `(0, 0)`;
- Даша 18 узлов / 6 рёбер, слои без изменений; новых видов (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`, `construction` по типу) = **0**;
- «пользователь»: 203 узла / 258 рёбер (`199 legacy + 1 global/system + 3 user/inferred answer_trace` — это ранее существовавшая живая открытая CLI-сессия `d9bc30c63080479cac86887c267fddfa`, 3 answer_trace / 1 quarantine-ребро / 10 events / quota 1 / пул `1/16`); **эти данные пользователя не трогались и не удалялись**;
- `sessions_total=1` (та же сессия `d9bc30c6…`), `user_quotas_count=1`, `resource_pool=[('global',16,1)]`;
- всего `nodes=1002`, `edges=1094`, `graph_events=2960`; таблиц 7 (`edges`, `graph_events`, `nodes`, `resource_pool`, `sessions`, `user_quotas`, `users`), DDL/схема не менялись.

### 3.5. Git-гигиена
```
git rev-parse HEAD origin/foundation → b1059cf8a82b5503baffdec6fc2ada1849fb9b43
git rev-parse main origin/main        → 985463ae54930f37b4c214bc2c44ab7726e57c85
git show-ref --tags v0.10.1           → ee36c65e02c1c9b4f4dd9105f2dc4621468389c6 (518569c не тронут)
git diff --cached --name-only         → пусто
git diff --stat (3 изменённых кода/конфиг файла): config.toml +26, griga/config.py +105, griga/dialogue.py +252 (итого +383)
```
`git status --short`: 17 удалённых `bug-reports/*.md` — ` D` (не в индексе), личный untracked txt в `docs/` — не в индексе, изменены только `config.toml`, `griga/config.py`, `griga/dialogue.py`; untracked — `griga/reflection/`, 7 `tests/test_0_7_*.py`, `bug-reports/phase0-07/`. Коммитов/пуша/стейджа нет; `.env` не читался и не изменялся.

---

## 4. Статус

- **ТС-02 п.5 исправлен по обоим пунктам:** лимит не обходится переоткрытием закрытого гештальта; `capped` фиксируется в `MomentReport.capped`, в `REFLECTION_MOMENT` (аддитивно) и отдельным логом `GESTALT_CAPPED` (только при `capped > 0`, без текста/имён, в граф не пишется).
- **Проверки:** 1407 passed / 0 failed / 0 skipped; целевые `test_0_7_*` 74 passed; регрессия 25/25 allowed, failed=0, baseline `CHECK OK` (`09b0c2a9…`), baseline-файлы не перезаписаны; `[pg]` 7 passed; pyflakes 4 известных; migrate `CHECK OK`; все `--check` 0.1 `CHECK OK`; 0.3/0.5/0.6 целевый прогон 72 passed; grep 0.5 без нарушений.
- **Рабочая БД и графы пользователя/Даши:** не изменялись; SQL-снимок до/после идентичен (`563859ab…`), живая сессия `d9bc30c6…` и её 3 `answer_trace`/1 quarantine/10 events/счётчики не тронуты.
- **Готовность:** Даша может перепроверить ТС-02 п.5; отчёт `23-anton-fix-report.md` готов.
