# 24-dasha-recheck-report.md — Повторная проверка ТС-10 после решения по DEF-05-01

- **Дата:** 31.12.2026.
- **Ветка / HEAD:** `foundation`, HEAD `8aceef91380c59c4a4925eaa5723b82755712cde`; `main`/`origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85`; тег `v0.10.1` → `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронуты.
- **Среда:** Windows, PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, запуск из корня `H:\GRISHA\griga-v01`.
- **Область:** повторная проверка **ТС-10** по обновлённым требованиям (`13-dasha-requirements.md` ТС-10, `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`) и решению `23-stepa-def-05-01-decision.md`; сводка по остальным ТС — без изменений.
- **Ограничения соблюдены:** код/тесты/скрипты/доки/конфиги/`docs/`/baseline не правились; коммитов/тегов/веток нет; ничего не застейджено; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не тронуты; `.env` не открывался/не читался/не цитировался (SQL-скрипт вне репозитория использовал только штатный `load_dotenv` для DSN); в графы записи не производились; временные пользователи/сессии не создавались. Написан только этот файл — `bug-reports/phase0-05/24-dasha-recheck-report.md`; исторические `20`/`21`/`22` не переписывались.

## 1. Решение по DEF-05-01 и обновлённые требования

- Прочитан `23-stepa-def-05-01-decision.md`: **DEF-05-01 — дефект требований/ожиданий, а не код 0.5**. Корректное ожидание после P4 — `0 failed, 0 skipped` (факт: `1285 passed, 0 failed, 0 skipped`); требование `6 skipped` после P4 снято как ошибочное (оно описывало состояние до P4 и противоречило перечню переписываемых файлов `11` §9). Все 6 прежних skip-тестов — LLM log-replay в `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (3), `test_m48_dialog_regression.py` (1); все три файла переписаны без локальных логов, не-LLM skip-тестов не было. `20`/`21`/`22` не переписываются.
- Проверены обновлённые требования:
  - `13-dasha-requirements.md` ТС-10 п.3: «Полный `pytest -q -o addopts=` → **0 failed**, **0 skipped** (после P4: 6 прежних skip-тестов были LLM log-replay…; факт P4 — `1285 passed`). Число passed сверяется с `20` §5.1 / `22` §4 (арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`, `1420 − 135 = 1285`); ни одного теста, требующего Ollama/сеть». Противоречий с `22` §4 нет — формулировки совпадают с фактами, зафиксированными в `22` §4 (те же 6 skip-тестов, та же арифметика, те же `0 failed, 0 skipped`).
  - `13-dasha-requirements.md` ТС-01 п.1: «интентов — 36 (фактически в `constructions.json`; см. `23` §2)» — исправлено с 37 на 36.
  - `10-stepa-plan.md` (DoD/вопросы 2/9/12, P1/P3/P4, риски, DoD, вопрос 8): 36 интентов; после P4 — `0 failed, 0 skipped`; база `1347 passed / 6 skipped` помечена как состояние на входе/P3; ссылки на `23`/DEF-05-01.
  - `11-0-5-contract.md` (§2.1, §9 «Арифметика DoD»): 36 интентов; после P4 — `0 failed, 0 skipped`, факт P4 `1285 passed`, пояснение про 6 LLM log-replay skip и не-LLM skip; ссылка на `23`.
  - `12-adr-input.md` (§1, §5): 36 интентов; `0 failed, 0 skipped` после P4 с пояснением и ссылкой на `23`; база 1347/6 — состояние на входе.
- **Итог по документам:** исправления внесены в `10/11/12/13`, согласованы между собой и с `22` §4; `23` на месте (14845 байт, 19:45:07). Исторические `20`/`21`/`22` не изменены: размеры и mtime прежние (`20` — 37805 байт, 19:24:32; `21` — 60691 байт, 19:39:38; `22` — 60343 байт, 19:41:55), sha256: `20` `51476246…`, `21` `dd7c125b…`, `22` `c53831cb…`.

## 2. Фактические результаты повторной проверки ТС-10

| Пункт ТС-10 (обновлённый) | Результат | Доказательство |
|---|---|---|
| 1. Новые файлы `test_0_5_*` существуют и зелёные | **PASS** | В полном прогоне 1285 passed; 10 файлов `test_0_5_*` (9 обязательных + `test_0_5_generated_source.py`) на месте; точечные прогоны ранее — 7/28/5/22/44/41/12/24 passed; в повторном прогоне `test_0_5_no_llm.py` + `test_0_5_russian_only.py` + `test_0_3_no_direct.py` → `17 passed` |
| 2. LLM-тесты удалены/переписаны, ядро не ослаблено | **PASS** | 8 LLM-файлов отсутствуют; переписанные — без LLM-ожиданий (grep-критерий 0 вне белого списка); ядро сохранено (анализ `22` §4, `23` §2; новых изменений кода/тестов нет) |
| 3. Полный `pytest -q -o addopts=` → `0 failed, 0 skipped`, passed сверяется с арифметикой | **PASS** | `.\.venv\Scripts\python.exe -m pytest -q -o addopts=` → `1285 passed, 11184 warnings in 94.80s (0:01:34)`; `0 failed`, `0 skipped`, `0 errors`; совпадает с `1285` и арифметикой `1353 − 125 − 46 + 21 + 83 − 1 = 1285` / `1420 − 135 = 1285` (`20` §5.1, `22` §4) |
| 4. `pytest -q -o addopts= -m pg` → `7 passed`, skip нет | **PASS** | `7 passed, 1278 deselected in 1.40s` — skip нет, БД доступна |
| 5. `pyflakes griga scripts` — без новых ошибок (4 известных) | **PASS** | Ровно 4 известных предупреждения (`forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`), новых нет |
| 6. `migrate_0_2.py --check`; все `--check` 0.1; `test_0_3_no_direct.py` | **PASS** | `migrate_0_2.py --check` → `{"ok": true, "violations": [], "info": {… "dasha": {"nodes": 18, "edges": 6}}}` + `CHECK OK`; `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956…`; `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2…`; `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc2…`; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`; `test_0_3_no_direct.py` зелёный (в составе 17 passed), allowlist не расширялся |
| 7. `test_0_5_no_llm.py` (нет `LLMStylist`/`requests`/`--llm-stylist`/`[llm]`) и `test_0_5_russian_only.py` зелёные | **PASS** | `pytest tests/test_0_3_no_direct.py tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py -q -o addopts=` → `17 passed` |

### 2.1 Grep-критерий и отсутствие Ollama/внешней сети

```
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
→ 2 строки белого списка, 0 строк вне белого списка

git grep -n -I -i "requests" -- griga scripts
→ exit=1 (0 совпадений)
```

Проверка сетевых токенов (`httpx|aiohttp|openai|urllib.request|http.client|socket.create_connection`): внешних/Ollama-зависимостей нет:
- `urllib.request` используется только для **локального** live-визуализатора: `griga/interfaces/graph_view.py:20` и `griga/interfaces/agent.py:187` — `url + "api/health"` (сервер на `127.0.0.1`), и в тестах визуализации (`test_visualization.py`, `test_m28_admin_visualization.py`, `test_0_4_visualization_live.py`) — запросы к локальному тестовому HTTP-серверу;
- `tests/learning/test_reflection.py:400–402` (`httpx`, `openai`, `aiohttp`) — это **негативный** тест `test_reflection_has_no_external_backends`: перечень запрещённых импортов, проверяется их отсутствие в `reflection`/`episode`;
- полный pytest проходит без Ollama и без внешней сети; `requests` в `griga/`/`scripts/` отсутствует; `requirements.txt` без `requests` (проверено ранее, не менялось).

## 3. Итог ТС-10

**ТС-10 — PASS** (по обновлённым требованиям `13`/`10`/`11`/`12` и решению `23`). Все 7 пунктов ТС-10 выполнены; ожидание `0 failed, 0 skipped` подтверждено фактом `1285 passed, 0 failed, 0 skipped`; арифметика сходится с `20` §5.1 / `22` §4. DEF-05-01 закрывается решением архитектора как дефект требований (код 0.5 не менялся).

## 4. Сводка по остальным ТС (без изменений)

По результатам приёмки (`22-dasha-report.md`, исторические `21`/`22` не переписываются):

- **ТС-01…ТС-09, ТС-11, ТС-12 — PASS** (без изменений; ТС-01 — с оговоркой, которая теперь снята исправлением требований: в банке фактически 36 уникальных интентов, исправлено на 36 в `10/11/12/13`).
- Код, тесты, конфиги, `docs/`, baseline и графы в ходе повторной проверки не изменялись; ТС-10 перепроверен только чтением/прогонами.

## 5. Подтверждение неизменности графов, baseline и артефактов

**SQL-сверка (только чтение, после повторного полного pytest и `[pg]`):**
```
TABLES: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша', 'ru'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь', None),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша', None)]
Даша: owner_nodes=18 owner_edges=6
пользователь: owner_nodes=200 owner_edges=258
Саша: owner_nodes=5 owner_edges=4
Даша node_layers: [('user', 'legacy', 18)]
Даша edge_layers: [('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
пользователь node_layers: [('global', 'system', 1), ('user', 'legacy', 199)]
пользователь edge_layers: [('global', 'legacy', 15), ('global', 'system', 10),
  ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
construction_nodes_all: 0 | construction_nodes_dasha: 0 | construction_nodes_user: 0
sessions_total: 0
temp_users: 0
resource_pool: [('global', 0, 16, 0.0, 4096.0)]
user_quotas_sum: [(0, 0)]
user_quotas_dasha: []
nodes_total: 999 | edges_total: 1093
graph_events_total: 2950
```
Графы Даши/«пользователь» не изменились (Даша 18/6; «пользователь» 200/258; NULL 0/0; три профиля; construction-узлов в БД 0; `sessions_total=0`; `temp_users=0`; пул 0/16). Временные пользователи/сессии не создавались; записи в графы не выполнялись. `graph_events_total=2950` и `events_without_owner=2413` в `migrate --check` — ранее зафиксированный в `22` §2.6 audit-след тестового хода временного пользователя из первой приёмки (его узлы/сессии удалены; `nodes_total`/`edges_total` неизменны: 999/1093); к графам Даши/пользователя и к 0.5-коду отношения не имеет.

**Baseline 0.1 и артефакты (sha256, без изменений):**
```
2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139  bug-reports/phase0-01/14-regression-baseline.json
aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9  bug-reports/phase0-01/14-regression-baseline.md
ab63e05901437ba714ea7e53c6aa558b9c6e9c1c1340088427fc4a103f735d39  bug-reports/phase0-05/30-regression-realizer.json
51476246d0f43413c4ef6cd78b2e2aa70ad9923e721d8093785173d14aa38e8b  bug-reports/phase0-05/20-anton-report.md
dd7c125b100ed66cf82da96d393ed0a1b432e27ad9bc5795a5635872250ae29a  bug-reports/phase0-05/21-dasha-scenarios.md
c53831cb1d9a49652ced0cf72199bbdafea0ce6dbef0942636043af53cedbe60  bug-reports/phase0-05/22-dasha-report.md
```
Baseline 0.1 не перезаписан (`capture_regression_baseline.py --check` → `CHECK OK`, `json_sha256=09b0c2a9…`), `30-regression-realizer.json` не перезаписан; `20`/`21`/`22` не изменены.

**Git:**
```
git branch --show-current → foundation
git rev-parse HEAD main origin/main →
  8aceef91380c59c4a4925eaa5723b82755712cde / 985463ae54930f37b4c214bc2c44ab7726e57c85 / 985463ae54930f37b4c214bc2c44ab7726e57c85
git rev-parse v0.10.1^{commit} → 518569cc948eecb2db712810f4904e64ea9c5aee
git diff --cached --name-only → пусто
```
Рабочее дерево — прежнее состояние 0.5 (изменения 0.5 в `griga/`/`tests/`/`interfaces/`/`requirements.txt`/`config.toml`/`CHANGELOG.md`/`docs/DEBT.md`, 17 удалённых `bug-reports/*.md` — ` D` не в индексе, личный untracked txt в `docs/` не в индексе, `logs/` в `.gitignore`); новых правок кода/тестов/доков/конфигов в ходе повторной проверки не делалось.

## 6. Итог

- **ТС-10 — PASS** (обновлённые требования: `0 failed, 0 skipped`; факт `1285 passed, 0 failed, 0 skipped`; `[pg]` 7 passed; pyflakes 4 известных; migrate/`--check` CHECK OK; grep-критерий 2 строки белого списка; `test_0_3_no_direct`/`no_llm`/`russian_only` зелёные).
- **Остальные ТС — PASS без изменений** (ТС-01…ТС-09, ТС-11, ТС-12).
- **Расхождений/дефектов кода 0.5 не выявлено**; DEF-05-01 закрыт решением `23-stepa-def-05-01-decision.md`, требования `10/11/12/13` исправлены и не противоречат `22` §4.
- Графы, baseline и исторические отчёты `20`/`21`/`22` не изменены; создан только `24-dasha-recheck-report.md`.
