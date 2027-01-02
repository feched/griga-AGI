# 20-anton-report.md — Pre-Phase 1: пункты 2, 4, 5 (отчёт Антона)

- **Дата:** 02.01.2027. **Роль:** Антон, разработчик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `a9ff409` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Статус:** реализация и проверки выполнены; коммитов/пуша нет; рабочая БД не изменялась (только read-only SELECT/`--check`); отчёт готов к приёмке Даши по `13-dasha-requirements.md`.
- **Границы:** `docs/`/README/CHANGELOG/USAGE/Home/VISION/ROADMAP, `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, baseline-файлы, рабочая БД и сессия `d9bc30c6…` не тронуты; артефакты Стёпы `00/10/13` не перезаписывались; Phase 1/2/LLM/en/zh не делались.

## 1. Что сделано

### Пункт 2 — P5 CLI `/reflect`

- **Новый модуль** `griga/interfaces/reflect_cli.py`:
  - `REFLECT_SUBCOMMANDS = ("sleep", "background", "aggregate", "general")`, `REFLECT_USAGE`, `REFLECT_HELP`;
  - `handle_reflect_command(dialogue, config, argument="", *, state=None, now=None) -> str`;
  - guard: `reflection.enabled=false` → `Рефлексия выключена ([reflection] enabled = false).`; легаси без `SessionMeta`/`SessionRegistry` (`owner_id is None`, либо `registry is None` и мета легаси `Channel.TEST`/`last_activity_at is None`) → `Рефлексия 0.7 недоступна: легаси-сессия без SessionMeta/SessionRegistry.`; в обоих случаях no-op без записи в граф/события;
  - `/reflect` — read-only сводка из `Dialogue.reflection_aggregate_delta()` (ходы, claims/вердикты, гештальты, сон-реплеи, рёбра, коды `verdict_counts`/`relation_counts`), без записи и без `close_session`;
  - `/reflect sleep` — `Dialogue.sleep_replay(now=now)`, guard `state["sleep_done"]` после успешного отчёта (второй вызов → `Сон-реплей уже выполнен в этой сессии.`, без дубля `DreamReport`/события);
  - `/reflect background` — `Dialogue.maybe_background_reflection(now=now)`, вывод только счётчиков (`проверено/простаивает/переиграно/пропущено`) и кодов причин, без id сессий;
  - `/reflect aggregate` — `record_reflection_aggregate(...)`, guard `state["aggregate_recorded"]` до записи (повтор → `Агрегат этой сессии уже записан.`, счётчики не удваиваются);
  - `/reflect general` — `run_general_reflection(dialogue.graph.storage, config, now=now)`, только агрегаты/коды и короткий `event_id[:8]` либо `не записан`;
  - `/reflect help`/неизвестный аргумент — `REFLECT_USAGE` + краткий список подкоманд;
  - каждая подкоманда в `try/except Exception`: в вывод только `Не удалось выполнить /reflect <sub>: <ClassName>.`, подробности — `logging.getLogger(__name__).debug(..., exc_info=True)`; чат не падает;
  - вывод не содержит сырых реплик, имён узлов/лемм, `owner_id`, полных UUID.
- **`griga/interfaces/cli.py`:** строка `/reflect [подкоманда]` в `CHAT_HELP_LINES`; импорт `handle_reflect_command`; `reflect_state: dict = {}` рядом с `last_memory = None`; ветка `if name == "/reflect"` в `_run_chat` перед «Неизвестная команда». Путь `once_text` и top-level M51 `_run_reflect` (`python -m griga reflect --session`) не менялись.
- **`griga/interfaces/agent.py`:** строка `/reflect [подкоманда]` в `HELP_LINES`; локальный импорт обработчика; `reflect_state: dict = {}` до цикла; ветка `/reflect` в `main` перед «Неизвестная команда»; в ветке `/user` после создания нового `dialogue` — `reflect_state = {}`.
- **`griga/interfaces/commands.py`** не менялся (`/reflect sleep` уже разбирается в `name="/reflect", argument="sleep"`).
- **Новые тесты** `tests/test_pre1_reflect_cli.py` (11 тестов): read-only сводка и отсутствие личных текстов/UUID, легаси no-op (два варианта), disabled no-op, sleep один раз + guard, background idle/skipped/no_source, aggregate анонимный узел + guard, general global-only узел + `general_enabled=false`, содержательная ошибка без утечки текста, help/unknown, CLI `_run_chat` (`/help`, `/reflect`, `/reflect help`, unknown, sleep, `/foo`), agent `main` с веткой `/reflect` и сбросом состояния в `/user` (2 записи агрегата, 1 «уже записан»). Существующий M51-тест `tests/integration/test_reflection_flow.py::test_cli_reflect_command` зелёный без правок.

### Пункт 4 — TZ-фикс трёх pre-existing тестов

- Изменены **только** `tests/test_m13_events.py` и `tests/test_m16_context.py`:
  - добавлен `FIXED_NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)`;
  - фикстура `parser` обеих файлов: `PerceptionParser(Config(perception=PerceptionConfig(use_syntax=False)), clock=lambda: FIXED_NOW)`;
  - `test_m13_events.py::test_event_turn_is_acknowledged_as_story` получает `parser` и передаёт его в `Dialogue(graph, learning=False, parser=parser)`; сравнение `event.metadata["date"] == FIXED_NOW.date().isoformat()`;
  - `test_m16_context.py` обе проверки `date` заменены на `FIXED_NOW.date().isoformat()`;
  - неиспользуемый импорт `date` убран; семантика проверок (`date_label == "сегодня"`, `time`, отсутствие узла-времени, metadata в snapshot, узел `[Гриша]`, ребро USER→EVENT) сохранена без ослабления.
- Продакшн `griga/perception/*`, `griga/session/{time_provider,relative_time}.py`, `scripts/check_all.py` не изменялись.
- В тестах больше нет `date.today(` в этих файлах; `tests/test_m13_events.py`/`tests/test_m16_context.py` зелёные при `UTC`, `Europe/Moscow`, `Pacific/Kiritimati`, `America/Adak` (по `3 passed`).

### Пункт 5 — `[pg]`-тест `delete_graph_events`

- **Новый файл** `tests/test_pre1_pg_delete_events.py` с одним `@pytest.mark.pg` тестом `test_pg_delete_graph_events_filters_and_idempotency`:
  - хелпер `_pg_test_storage()`: `load_dotenv()`, DSN **только** `os.environ.get("GRIGA_TEST_DATABASE_URL")` (без fallback на `GRIGA_DATABASE_URL`), при отсутствии/недоступности — `pytest.skip`; `truncate_all()` не вызывается;
  - уникальный `tag = f"pre1_{uuid.uuid4().hex[:12]}"`, временные пользователи A/B (`save_user`), события через `log_event` с `source=tag`;
  - проверены: `delete_graph_events()` без фильтров → 0 и все 5 событий целы; `entity_ids=[]` → 0; `owner_id=A` → 3 (e1,e2,e5), чужие B и без владельца живы; `source=tag` → 2 и повтор → 0; свежие события: `entity_ids=[n1]` + `session_id=s1` → 1 (AND-семантика), повтор → 0; отдельные фильтры `entity_ids=[n2]` → 1, `session_id=s2` → 1, `entity_ids=[n3]` + `owner_id=B` → 1; повтор по `source` → 0;
  - `finally`: `delete_graph_events(source=tag)`, `delete_user(A)`, `delete_user(B)`, проверка отсутствия остатков по `tag` и временным пользователям, `storage.close()`;
  - рабочая БД не используется; существующие 7 `[pg]`-тестов не менялись.
- Итог `pytest -q -o addopts= -m pg`: **8 passed, 1522 deselected, 0 skipped, 0 failed**.

## 2. Изменённые/новые файлы

**Новые:**
- `griga/interfaces/reflect_cli.py`
- `tests/test_pre1_reflect_cli.py`
- `tests/test_pre1_pg_delete_events.py`
- `bug-reports/pre-phase1/20-anton-report.md` (этот отчёт)

**Изменённые:**
- `griga/interfaces/cli.py`
- `griga/interfaces/agent.py`
- `tests/test_m13_events.py`
- `tests/test_m16_context.py`

**Не изменялись:** `griga/dialogue.py`, `griga/reflection/*`, `griga/perception/*`, `griga/session/*`, `griga/storage/*`, `schema.sql`, `config.toml`, `scripts/check_all.py`, `docs/*`, baseline-файлы, `bug-reports/phase0-*`, `bug-reports/pre-phase1/00/10/13`.

## 3. Фактические проверки (команды и вывод)

| Проверка | Фактический вывод |
|---|---|
| `pytest -q -o addopts=` (`TZ=UTC`) | **1530 passed in 115.85s** (0 failed / 0 skipped) |
| `pytest -q -o addopts=` (`TZ=Europe/Moscow`, без `check_all.py`) | **1530 passed in 117.87s** (0 failed / 0 skipped) |
| 3 TZ-теста напрямую | `UTC` → `3 passed`; `Europe/Moscow` → `3 passed`; `Pacific/Kiritimati` → `3 passed`; `America/Adak` → `3 passed` |
| Регрессия 25 (`test_0_5_realizer_regression.py` + `test_m45_dialog_regression.py`) | **12 passed in 6.57s** |
| `capture_regression_baseline.py --check` | **CHECK OK**, `total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline не перезаписывался |
| `pytest -q -o addopts= -m pg` | **8 passed, 1522 deselected in 1.38s** (0 skipped) |
| `scripts/check_all.py` (без `TZ`) | **ИТОГ: OK**; pytest `1530 passed`; pg `8 passed, 1522 deselected`; pyflakes griga scripts `0 предупреждений`; baseline CHECK OK; migrate_0_2/0_8 CHECK OK; SHA baseline все OK |
| `scripts/check_all.py` (`TZ=Europe/Moscow`) | **ИТОГ: OK**; pytest `1530 passed`; pg `8 passed, 1522 deselected`; остальные шаги OK |
| `pyflakes griga scripts` | rc=0, вывод пустой (**0 предупреждений**); `pyflakes tests` (отчёт check_all) — 39 предупреждений (pre-existing, не gate) |
| `scripts/migrate_0_2.py --check` | **CHECK OK**, `ok: true`, `violations: []`, Dasha `{nodes:18, edges:6}` |
| `scripts/migrate_0_8.py --check` | **CHECK OK**, `ok: true`, tables_count=8, nodes_total=1002, edges_total=1094, users_total=3, graph_events_total=2960, sessions_total=1, answer_trace_total=3, Dasha 18/6, user_profile 203/258, NULL 0/0, trust_sources_count=8 |
| Инструменты 0.1 `--check` | `capture_regression_baseline.py --check` → CHECK OK; `collect_dead_code.py --check` → **CHECK OK** (`items=90 candidates=27 excluded_dynamic=61 needs_manual=2`, json_sha256 `61af5bc2…`; информационно `cov_files_missing_from_report=['scripts/demo_validation.py']`, rc=0); `map_llm_traces.py --check` → **CHECK OK** (`rows=1661 sha256=713d7956…`); `triage_debt.py --check` → **CHECK OK** (`rows=130 sha256=688285b2…`) |
| `test_0_3_no_direct.py`, `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py`, `test_0_9_ci_contract.py`, M51 `test_cli_reflect_command` | **33 passed in 5.23s**; grep 0.5 (0 совпадений вне whitelist), `test_0_3_no_direct` зелёный, M51 зелёный |
| SHA-256 baseline-файлов | `14-regression-baseline.json` = `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`; `14-regression-baseline.md` = `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`; `30-regression-realizer.json` = `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` (совпадают) |

## 4. SQL-снимок рабочей БД (только read-only SELECT)

- Таблицы (8): `edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`.
- Всего: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`.
- Профили:
  - **Даша** (`d4b6fc2d-…`): **18 узлов / 6 рёбер**, `answer_trace=0`;
  - **«пользователь»** (`a4a19732-…`): **203 / 258 с обязательной оговоркой** — 3 pre-existing `answer_trace`; `sessions=1`, `quota=1` (1/4, disk 0/512), пул `global` 1/16, `graph_events` id 2973–2982 = **10 событий** (8 с `session_id=d9bc30c6…` + 2 `safety allow` с NULL session), quarantine: узлов 0, рёбер 1 (глобальный), событий 1. Pre-existing сессия `d9bc30c63080479cac86887c267fddfa` (`status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`, `closed_at=NULL`) не тронута;
  - **Саша** (`9ed291b6-…`): **5 / 4**.
- `trust_sources=8`: 5 `origin:*` (`inferred 0.5`, `legacy 0.5`, `promoted 0.8`, `system 1.0`, `user 0.5`) + 3 `user:<uuid>` 0.5.
- `temp_users=0`; `NULL scope/origin` узлов/рёбер = **0/0**; узлов с `kind` из `gestalt/dream_replay/reflection_aggregate/general_reflection` = 0; `construction/pattern` = 0; глобальных узлов рефлексии = 0.
- Снимок совпадает с эталоном 0.9 до/после прогонов; рабочая БД не изменялась.

## 5. Отклонения, уточнения и открытые вопросы

1. **Guard `/reflect` до выбора подкоманды:** по плану общий guard (disabled/легаси) стоит до любых действий, поэтому `/reflect help` в выключенной рефлексии или легаси-сессии сообщает «выключена/легаси», а не usage. В обычной сессии `help`/неизвестный аргумент выводят `REFLECT_USAGE` + список подкоманд. Соответствует §1.2 плана; если приёмке нужен help всегда, это одно изменение порядка в `handle_reflect_command`.
2. **`/reflect background` без реестра:** явная `SessionMeta(Channel.CLI, last_activity_at != None)` с `registry=None` не считается легаси и даёт `BackgroundReport(skipped=True, reasons=("no_source",))` (`пропущено=да; причины=no_source.`), граф не меняется. Легаси без `SessionMeta`/`SessionRegistry` перехватывается общим guard (`Channel.TEST`/`last_activity_at is None`).
3. **Метрика quarantine:** по `owner_id` профиля quarantine = 0/0; глобальный `scope='quarantine'` = 1 ребро / 0 узлов / 1 событие — соответствует оговорке 0.9; в отчёте приведены оба среза.
4. **`collect_dead_code.py --check`:** rc=0, `CHECK OK`; печатает информационное `cov_files_missing_from_report=['scripts/demo_validation.py']` (pre-existing, артефакт 0.1 не перезаписывался).
5. **Рабочая БД/сессия `d9bc30c6…`:** не изменялись; новых таблиц/DDL нет; `migrate_0_8.py --apply` не запускался.
6. **Git-гигиена:** HEAD `a9ff409`, ветка `foundation` = `origin/foundation`; `main`/`origin/main` `985463a`; тег `v0.10.1` → `518569c`; коммитов/пуша нет. В рабочем дереве изменены только `griga/interfaces/{cli.py,agent.py}`, `tests/test_m13_events.py`, `tests/test_m16_context.py`; новые — `griga/interfaces/reflect_cli.py`, `tests/test_pre1_*.py`, `bug-reports/pre-phase1/20-anton-report.md`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` остались как pre-existing untracked/deleted и не трогались.

## 6. Статус

Всё по пунктам 2, 4, 5 реализовано и проверено: `pytest` **1530 passed / 0 failed / 0 skipped** (UTC и Europe/Moscow), регрессия **12 passed**, baseline `09b0c2a9…` **CHECK OK** и не перезаписан, `[pg]` **8 passed / 0 skipped**, `check_all.py` **ИТОГ: OK** (без TZ и с `TZ=Europe/Moscow`), `pyflakes griga scripts` = 0, `migrate_0_2/0_8 --check` OK, все `--check` 0.1 OK, SQL-эталоны рабочей БД совпадают. Отчёт готов к приёмке Даши; коммитов/пуша нет.
