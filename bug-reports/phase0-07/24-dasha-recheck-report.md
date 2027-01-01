# 24-dasha-recheck-report.md — Повторная проверка ТС-02 п.5 и приёмки 0.7 после исправлений Антона

- **Дата:** 01.01.2027. **Роль:** Даша, тестировщик Griga AGI.
- **Основание:** `bug-reports/phase0-07/22-dasha-report.md` (ТС-02 FAIL из-за двух дефектов п.5), `bug-reports/phase0-07/23-anton-fix-report.md` (исправления Антона).
- **Репозиторий / ветка / HEAD:** `H:\GRISHA\griga-v01`, `foundation`, HEAD `b1059cf` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Окружение:** Windows PowerShell 5.1, `.\.venv\Scripts\python.exe` (Python 3.10.11, pytest 9.1.1, pyflakes 4.0.3).
- **Изоляция:** все сценарии/тесты 0.7 — только `MemoryStorage`/pytest; рабочая БД — только read-only SQL-снимки до/после; живая открытая CLI-сессия пользователя `d9bc30c6…` не удалялась/не закрывалась/не изменялась; сырые личные тексты не цитировались. Код/тесты/конфиг/docs Дашей не правились; `20/21/22/23` не перезаписывались.
- **Проверка документов:** обновления `10-stepa-plan.md`, `11-0-7-contract.md`, `13-dasha-requirements.md` не вносились — их SHA-256 совпадают с состоянием до фикса (`10` `1B247CF0…`, `11` `22FEC0D9…`, `13` `07F8BD01…`).

---

## 1. Решение по дефектам ТС-02 п.5

| Дефект из 22-dasha-report | Статус | Что проверено фактически |
|---|---|---|
| 3.1. Превышение `max_open_gestalts` при переоткрытии закрытого гештальта | **ИСПРАВЛЕН** | При `max_open_gestalts=2`: A+B открыты (`open=2`); B закрыт `resolved`; C открыт (`open=2`, всего узлов 3); переоткрытие B с тем же `dedup_key` → `(None, "capped")`, открытых остаётся **2**, всего узлов **3**, B остаётся `closed`/`resolved`, metadata B не изменилась (`b_meta_unchanged=true`), `graph_events` не добавились (`events_delta=0`). Обновление уже открытого A на лимите разрешено: `updated`, тот же `id`, `occurrences=2`, `tension=2.0`, открытых 2. После закрытия A слот освобождён: переоткрытие B → `updated`, тот же `id`, `status="open"`, дубля нет (`total_nodes=3`, открытых 2). Код: `griga/reflection/gestalt.py:184-195` (проверка лимита перед переоткрытием). |
| 3.2. Отсутствие счётчика/лога `GESTALT_CAPPED`/`capped` | **ИСПРАВЛЕН** | `MomentReport.capped: int = 0` добавлено аддитивно (старые `MomentReport()` и ожидания полей работают: `MomentReport().capped == 0`, поля `opened/updated/closed/skipped/reason/capped`). `apply_trace_to_gestalts` считает `capped` для unresolved claims (в проверке: 2 capped claims при уже заполненном лимите 1 → `capped=2`, `opened=0`) и для fallback `has_unsupported` без claims (`capped=1`, `opened=0`); `apply_reflection_report_to_gestalts` считает `capped` для M51 `conflict_triple` (`capped=1`, `opened=0`); открытых гештальтов осталось 1. Через `Dialogue.turn` при уже открытом гештальте и `max_open_gestalts=1`: состояние/набор узлов-гештальтов не изменилось (`no_new_gestalt_nodes=true`, `gestalt_count=1`), в `REFLECTION_MOMENT` есть `"capped": 1` (и сохранены `opened/updated/closed/skipped/reason`), ровно одно событие `GESTALT_CAPPED` с payload `{"action":"cap","capped":1,"reason":"max_open_gestalts"}`, без текста/имён (`text_absent=true`); отдельная проверка `MomentReflection.observe` на пределе: `opened=0, capped=1, nodes_delta=0, events_delta=0, gestalts=1`. Логи идут через `Dialogue._trace`/логгер, в граф не пишутся. Код: `griga/reflection/models.py:278-285`, `griga/reflection/gestalt.py:343,380-381,408-409,421,467,536-537,551`, `griga/dialogue.py:1047-1070,1135,1147`. |

Оба дефекта исправлены; новых дефектов в ходе повторной проверки не выявлено.

---

## 2. Фактические проверки и доказательства

### 2.1. Ручной сценарий ТС-02 п.5 (MemoryStorage, `owner_id=uuid4()`)
Результат временного скрипта (вне репозитория, без рабочей БД):
```json
{
  "step1_open_ab": {"statuses": ["created", "created"], "open": 2},
  "step2_close_b_open_c": {"close_b": true, "status_c": "created", "open": 2, "total_nodes": 3},
  "step3_reopen_b_at_limit": {
    "returned_none": true, "status": "capped", "open": 2, "total_nodes": 3,
    "b_status": "closed", "b_closed_reason": "resolved",
    "b_meta_unchanged": true, "events_delta": 0
  },
  "step4_update_open_a_at_limit": {
    "status": "updated", "same_id": true, "occurrences": 2, "tension": 2.0, "open": 2
  },
  "step5_after_slot_free": {
    "close_a": true, "status": "updated", "same_b_id": true,
    "b_status": "open", "open": 2, "total_nodes": 3
  },
  "step6_moment_report_capped": {
    "unresolved_opened": 0, "unresolved_capped": 2,
    "fallback_opened": 0, "fallback_capped": 1,
    "m51_opened": 0, "m51_capped": 1,
    "open_after": 1, "default_report_capped": 0,
    "fields": ["opened", "updated", "closed", "skipped", "reason", "capped"]
  },
  "step7_dialogue_logs": {
    "response": true, "gestalt_count": 1, "no_new_gestalt_nodes": true,
    "moment_payload": {"opened": 0, "updated": 0, "closed": 0, "capped": 1, "skipped": false, "reason": ""},
    "capped_logs": [{"action": "cap", "capped": 1, "reason": "max_open_gestalts"}],
    "capped_log_count": 1, "text_absent": true,
    "turn_result_fields": ["user_text", "response", "parse", "applied", "memory", "intent",
      "construction_id", "attempts", "learned", "forgotten", "anomalies", "stats",
      "mode", "reflection", "plan", "answer_trace"]
  }
}
```
Отдельная проверка `MomentReflection.observe` при лимите 1 и уже открытом гештальте:
`{'opened': 0, 'capped': 1, 'nodes_delta': 0, 'events_delta': 0, 'gestalts': 1}` — новых узлов/событий графа нет, существующие/новые логи не содержат текста/имён. В `Dialogue.turn` нормальные 0.6-события (включая `answer_trace`) сохраняются; capped-путь новых гештальт-узлов/событий не добавляет.

### 2.2. Тесты
```
pytest -q -o addopts= --disable-warnings (7 файлов tests/test_0_7_*.py)
74 passed, 348 warnings in 4.89s

pytest -q -o addopts= --disable-warnings
1407 passed, 11880 warnings in 100.39s (0:01:40)
```
`0 failed`, `0 skipped`. 0.7: 7 файлов, 57 test-функций / **74** pytest-пункта (было 54/71; +3 теста Антона). Новые/обновлённые тесты:
- `test_reopen_closed_gestalt_respects_max_open_limit` — лимит/переоткрытие/обновление A/освобождение слота;
- `test_apply_trace_and_reflection_count_capped` — `capped` для unresolved/fallback/M51;
- `test_phase_a_capped_logs_gestalt_capped_and_keeps_limit` — `GESTALT_CAPPED` и `capped` в `REFLECTION_MOMENT` через `Dialogue.turn`, без текста.
Регресс остальных ТС-02: полный прогон 1407 passed включает все 0.7-тесты и прежние 0.3/0.5/0.6/M51/M50; ручной сценарий подтвердил прежнее поведение открытия/закрытия/M51/зуда/приоритета/не-Spreader/не-таймера.

```
pytest -q -o addopts= --disable-warnings tests/test_0_6_*.py
48 passed, 372 warnings in 5.06s

pytest -q -o addopts= --disable-warnings tests/test_0_3_no_direct.py tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_5_construction_nodes.py
24 passed, 84 warnings in 4.39s
```

### 2.3. Регрессия 25 / baseline
```
pytest -q -o addopts= --disable-warnings tests/test_m45_dialog_regression.py tests/test_0_5_realizer_regression.py
12 passed, 84 warnings in 5.30s

capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK
```
Хэши baseline-файлов после прогонов не изменились:
- `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`
- `bug-reports/phase0-01/14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`
- `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`

### 2.4. `[pg]`, pyflakes, migrate, все `--check` 0.1, grep 0.5
```
pytest -q -o addopts= --disable-warnings -m pg
7 passed, 1400 deselected in 1.17s
```
Skip нет.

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
Grep 0.5 — 3 строки белого списка (`griga/perception/parser.py:1433`, `griga/speech/verifier.py:1750`, `tests/test_0_5_generated_source.py:22`), вне белого списка — **0**. `test_0_3_no_direct.py` зелёный; allowlist не расширялся; в `griga/reflection/*.py` нет потоков/`sleep`/таймеров/планировщика и прямых часов.

---

## 3. SQL-снимок рабочей БД (read-only, до/после)

Снимок выполнен временным скриптом вне репозитория: только `SELECT`, `readonly=True`, `.env` читается штатным `griga.env.load_dotenv()` без вывода значений. До и после всех проверок:
```
before SHA-256: C6D9EA78EE96014EB2809BA392CD04191F279AF52AA093415604384D1B87ECF6
after  SHA-256: C6D9EA78EE96014EB2809BA392CD04191F279AF52AA093415604384D1B87ECF6
SQL RECHECK MATCH
```
Факты (совпадают с 22-dasha-report и 20-anton-report §3.8):
- users: 3 (`Даша`, `пользователь`, `Саша`), `temp_users=0`;
- **Даша:** 18 узлов / 6 рёбер; слои `[('user','legacy',18)]` и `[('session','user',1),('user','legacy',4),('user','user',1)]`; новые kind `gestalt/dream_replay/reflection_aggregate/general_reflection/construction = 0`;
- **«Пользователь»:** 203 узла / 258 рёбер (199 legacy + 1 global/system + 3 user/inferred `answer_trace`) — pre-existing открытая CLI-сессия `d9bc30c63080479cac86887c267fddfa` (3 `answer_trace`, 1 quarantine-ребро, 10 `graph_events` id 2973–2982, `sessions_total=1`, `user_quotas_count=1`, пул `1/16`); данные не изменялись;
- NULL `scope/origin`: nodes `(0, 0)`, edges `(0, 0)`; всего `nodes=1002`, `edges=1094`, `graph_events=2960`; таблиц 7; `answer_trace_total=3` (pre-existing), `gestalt/dream_replay/reflection_aggregate/general_reflection=0`.

---

## 4. Итог приёмки 0.7 и git-неизменность

- **ТС-02 п.5: PASS** (оба дефекта исправлены и фактически перепроверены).
- **Общий итог ТС-01…ТС-15: 15 PASS / 0 FAIL.** Ранее PASS по ТС-01, ТС-03…ТС-15 сохраняются; полный pytest и регрессия подтверждают отсутствие регресса. Ранее зафиксированные примечания/ограничения (трактовка `dream_max_ops`, служебные `owner_id: None` в metadata, `close_session` с `reason="close_session"`, P5 CLI `/reflect` урезан, pre-existing сессия в рабочей БД) не нарушают DoD/контракт.
- **Документы:** `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `23-anton-fix-report.md` и `10/11/13` не перезаписывались (хэши до записи этого отчёта зафиксированы и совпали); создан только `24-dasha-recheck-report.md`.
- **Git:** `HEAD`/`origin/foundation` `b1059cf`, `main`/`origin/main` `985463a`, тег `v0.10.1` → `518569c`; `git diff --cached --name-only` пуст; коммитов/стейджа/пуша нет; 17 удалённых — только ` D`; личный txt не в индексе; `.env`, baseline, `docs/`, `30-regression-realizer.json` не изменялись; новых правок Даши, кроме `24-dasha-recheck-report.md`, нет.
- **Статус:** отчёт `bug-reports/phase0-07/24-dasha-recheck-report.md` готов; блок 0.7 может быть принят (15/15 PASS).
