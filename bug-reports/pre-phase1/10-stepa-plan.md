# 10-stepa-plan.md — Pre-Phase 1: чистки пунктов 2, 4, 5 (план Стёпы)

- **Дата:** 02.01.2027. **Роль:** Стёпа, архитектор Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `a9ff409` = `origin/foundation` (0.9 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `bug-reports/pre-phase1/00-brief-stepa.md`; `phase0-07/{10-stepa-plan,11-0-7-contract,99-final-report}.md`; `phase0-09/{11-0-9-contract,20-anton-report,99-final-report}.md`; код на HEAD `a9ff409`.
- **Статус:** этот план — для Антона; приёмка — Даша по `13-dasha-requirements.md`. Архитектор код/тесты/конфиги/`docs/` не правит; коммитов/пуша нет; создаются только файлы в `bug-reports/pre-phase1/` (`10-stepa-plan.md`, `13-dasha-requirements.md`).
- **Срок:** 1 рабочий день с момента старта: реализация ~4–6 ч (P5 ~2–3 ч, TZ ~1 ч, `[pg]` ~1–2 ч), приёмка Даши ~2–3 ч.
- **Границы:** только `foundation`; не трогать `main`/тег/17 удалённых `bug-reports/*.md`/личный txt в `docs/`/`.env`/рабочую БД/сессию `d9bc30c6…`/baseline/`docs/`/живые доки/ADR. Пункты 3 и 6 (живые доки, ADR) — за пользователем, в этот объём не входят.

---

## 0. Ключевые решения (коротко)

| № | Вопрос | Решение |
|---|---|---|
| 1 | Синтаксис P5 | Интерактивная слэш-команда `/reflect [sleep|background|aggregate|general|help]` в `cli.py` (chat) и `agent.py`; без аргумента — read-only сводка счётчиков. Top-level `python -m griga reflect --session` (M51) **не менять**. |
| 2 | Общий код P5 | Новый модуль `griga/interfaces/reflect_cli.py` с `handle_reflect_command(dialogue, config, argument="", *, state=None, now=None) -> str`; оба интерфейса только печатают результат. Без новых зависимостей. |
| 3 | Что показывать | Только счётчики/коды/короткие id событий: `AggregateDelta`/`DreamReport`/`BackgroundReport`/`GeneralReport`; **никаких** сырых реплик, имён узлов/лемм, `owner_id`, полных UUID, текстов ошибок с данными. Ошибки — нейтральное сообщение + debug-лог. |
| 4 | Легаси | Без явной `SessionMeta`/`SessionRegistry` (легаси `Channel.TEST`, `registry is None`) или без владельца `/reflect` — сообщение «недоступно» и **no-op** (граф/события не меняются); `sleep_replay`/`maybe_background_reflection`/`reflection_aggregate_delta` уже возвращают `None`/`skipped`/`None` (`dialogue.py:1177–1246`, `background.py:48–140`). |
| 5 | Повторы в P5 | `/reflect aggregate` — один раз на сессию (guard в `state`), иначе счётчики `AggregateStore.record` суммируются дважды (`aggregates.py:88–127`). `/reflect sleep` — guard по успешному отчёту, иначе `Dialogue.sleep_replay` добавит дубль `DreamReport` в `dream_reports` и раздует `dream_runs` в дельте. |
| 6 | TZ-фикс | Только тесты: фиксированные aware-UTC часы в `PerceptionParser(clock=...)` и сравнение с фиксированной датой вместо `date.today()`. Продакшн `timeutil`/`time_provider`/`relative_time` и `check_all.py` не менять. |
| 7 | `[pg]`-тест | Новый `@pytest.mark.pg` тест `PostgresStorage.delete_graph_events` в `tests/test_graph_postgres.py` (или отдельный `tests/test_pre1_pg_delete_events.py`) на **только** `GRIGA_TEST_DATABASE_URL`; без fallback на `GRIGA_DATABASE_URL`, без `truncate_all`, с уборкой только своих строк по временному `source`/пользователю. |
| 8 | Проверки | Полный `pytest -q -o addopts=` → `1518+ passed / 0 failed / 0 skipped`; `-m pg` → `8+ passed / 0 skipped`; регрессия 25 = baseline `09b0c2a9…`; baseline-файлы не перезаписывать; `check_all.py` OK; `pyflakes griga scripts` 0; `test_0_3_no_direct`, `test_0_5_no_llm` (0 вне whitelist), `test_0_5_russian_only` зелёные. |

---

## 1. Пункт 2 — P5 CLI `/reflect` (Антон)

### 1.1. Факты на HEAD `a9ff409`

- API 0.7 уже готовы в `Dialogue`:
  - `Dialogue.sleep_replay(*, now=None) -> DreamReport | None` — `griga/dialogue.py:1177–1207` (`None` при `owner_id is None`/`reflection.enabled=False`; иначе `DreamReplay.run(reason="explicit")`).
  - `Dialogue.maybe_background_reflection(*, now=None) -> BackgroundReport` — `griga/dialogue.py:1209–1232`; вызывает `BackgroundTrigger.check(session_meta=self.session_meta, registry=self.registry, owner_id=self.owner_id, now=now)`.
  - `Dialogue.reflection_aggregate_delta(*, now=None) -> AggregateDelta | None` — `griga/dialogue.py:1234–1246`; чистый расчёт из `turn_index`, `answer_traces`, `moment_reports`, `dream_reports`, `_closed_gestalts`.
  - `dialogue.py:374–377` — `moment_reflection`, `moment_reports`, `dream_reports`, `_closed_gestalts`.
- Агрегаты/общая рефлексия: `griga/reflection/aggregates.py:232–247` (`record_reflection_aggregate`, `load_aggregate_snapshot`), `:250–301` (`run_general_reflection`, пишет/обновляет `general_reflection_global`, `event_id` в `GeneralReport`); глобальная запись — через системный контекст `_system_graph` (`aggregates.py:45–54`); `GeneralReflection.run` принимает только `AggregateSnapshot` (`aggregates.py:163–229`).
- Фон: `griga/reflection/background.py:48–140`; при `session_meta` не idle и `registry is None` → `BackgroundReport(skipped=True, reasons=("no_source",))` (`background.py:80–81`); при `enabled/background_enabled=False` → `reasons=("disabled",)` (`:58–62`). Потоков/таймеров нет.
- Легаси: `Dialogue.__init__` при отсутствии `session_meta` создаёт `legacy_session_meta(...)` с `Channel.TEST`, `last_activity_at=None` (`dialogue.py:316–324`; `griga/session/models.py:171–198`); `registry` по умолчанию `None` (`dialogue.py:257,302`). `PerceptionParser` создаётся в `dialogue.py:333`.
- CLI/agent:
  - `griga/interfaces/cli.py`: `CHAT_HELP_LINES` `:151–159`; интерактивный цикл `_run_chat` `:397–724`; разбор слэш-команд `:580–677`; существующий top-level M51 `_run_reflect` `:901–961`; `main` `:1087–1161`.
  - `griga/interfaces/agent.py`: `HELP_LINES` `:31–42`; `main` `:306–580`; разбор команд `:416–569`; ветка `/user` `:468–537`; `_finish_session` `:282–303`.
  - `griga/interfaces/commands.py:8–20`: `AgentCommand`/`parse_command` уже разбирают `/reflect sleep` → `name="/reflect", argument="sleep"`; менять не нужно.
- Тесты, которые нельзя сломать: `tests/integration/test_reflection_flow.py:128–151` (M51 `--session`, ожидает `ReflectionReport`/`conflict_triple=2`); `tests/test_0_4_cli_dialog.py:287–329` (интерактивные команды, `/foo` → «Неизвестная команда: /foo»); `tests/test_m49_language_profile.py:260` (`/language [код]` в `HELP_LINES`); `tests/test_0_7_*` (74 пункта); `tests/test_0_6_*` (48); `tests/test_0_9_*` (52).

### 1.2. Канон P5 (что реализовать)

**Новый модуль `griga/interfaces/reflect_cli.py`** (без прямых часов — `test_0_3_no_direct.py:25–44,55–71`; без запрещённых токенов из `tests/test_0_5_no_llm.py:18–53` — в коде/комментариях/тестах писать «без генеративной модели», «детерминированно»):

```python
REFLECT_SUBCOMMANDS = ("sleep", "background", "aggregate", "general")
REFLECT_USAGE = "Использование: /reflect [sleep|background|aggregate|general]"

def handle_reflect_command(
    dialogue, config, argument: str = "", *,
    state: dict | None = None, now=None,
) -> str: ...
```

- `state` — per-session словарь `{"sleep_done": False, "aggregate_recorded": False}`; в `_run_chat` создать рядом с `last_memory = None` (`cli.py:537`), в `agent.py` — до цикла; в ветке `/user` (`agent.py:468–537`) сбрасывать `state = {}`.
- Общий guard до любых действий: если `not config.reflection.enabled` → `"Рефлексия выключена ([reflection] enabled = false)."`; если сессия легаси (`dialogue.owner_id is None` или `dialogue.registry is None` и `session_meta` легаси: `Channel.TEST` / `last_activity_at is None`) → `"Рефлексия 0.7 недоступна: легаси-сессия без SessionMeta/SessionRegistry."` и **ничего не писать** (проверять по графу/событиям).
- Каждая подкоманда в `try/except Exception`: при ошибке — debug-лог (`logging.getLogger(__name__).debug(..., exc_info=True)`), пользователю — `"Не удалось выполнить /reflect <sub>: <ClassName>."`; чат не падает; сырые тексты/трейсбек не печатать.

| Команда | Действие | Вывод пользователю (только числа/коды) |
|---|---|---|
| `/reflect` | `delta = dialogue.reflection_aggregate_delta()` (read-only, без записи в граф/события) | `Рефлексия 0.7 (сессия): ходов=N; claims total=… supported=… soft=… unsupported=… contradicted=… dropped=… unverified=…; гештальты открыто=… закрыто=… (resolved=…, confirmed=…); сон-реплеев=…; рёбер усилено=… ослаблено=…; вердикты: k=v…; отношения: k=v…; подкоманды: sleep, background, aggregate, general.` При `delta is None` — сообщение о недоступности. |
| `/reflect sleep` | Если `state["sleep_done"]` → `"Сон-реплей уже выполнен в этой сессии."`; иначе `report = dialogue.sleep_replay(now=now)` (при поддержке `now`, иначе без него; см. `dialogue.py:1177–1207`) | `report is None` → `"Сон-реплей не выполнен: нет трасс/открытых гештальтов, выключен или легаси."`; иначе `state["sleep_done"]=True` и `"Сон-реплей (reason=…): трасс=… claims=…; гештальты открыто=… закрыто=…; рёбра усилено=… ослаблено=…; пропущено=…."` |
| `/reflect background` | `report = dialogue.maybe_background_reflection(now=now)` (`dialogue.py:1209–1232`) | `"Фон: проверено=…; простаивает=…; переиграно=…; пропущено=…; причины=…."` — только длины `idle_sessions`/`replayed_sessions` и коды `reasons` (`disabled`, `no_source`, `no_owner`, `no_gestalts`, `below_threshold`, `already_replayed`, `not_run`), без id сессий. |
| `/reflect aggregate` | Если `state["aggregate_recorded"]` → `"Агрегат этой сессии уже записан."`; иначе `delta = dialogue.reflection_aggregate_delta()`; при `delta is None` — сообщение; иначе `node = record_reflection_aggregate(dialogue.graph, delta, config=config, now=now)` (`aggregates.py:232–240`) и `state["aggregate_recorded"]=True` | `"Агрегат записан: узел <id[:8]>; claims=…; гештальты открыто/закрыто=…/…; сон-реплеев=…; рёбра усилено/ослаблено=…/…"` — без owner/session/claim_hash/имён. |
| `/reflect general` | `report = run_general_reflection(dialogue.graph.storage, config, now=now)` (`aggregates.py:250–301`; если `general_enabled=False` — отчёт без записи, `event_id=None`) | `"Общая рефлексия: бакетов=…; claims total=… supported=…; гештальты открыто/закрыто=…/…; сон-реплеев=…; доля supported=…; топ-отношение=…; узел=<id[:8]|не записан>."` — только агрегаты/коды. |
| `/reflect help` / неизвестный аргумент | без действий | `REFLECT_USAGE` + краткий список подкоманд. |

- `now`: в продакшн-цикле CLI/agent не передавать (API сами берут `TimeProvider`/`SystemTimeProvider`); параметр оставить для детерминированных тестов.

**Встраивание:**
1. `griga/interfaces/cli.py`:
   - в `CHAT_HELP_LINES` (`:151–159`) добавить `("/reflect [подкоманда]", "рефлексия 0.7: сводка, сон, фон, агрегат, общая")`;
   - в `_run_chat` импортировать `handle_reflect_command` (локально или вверху), создать `reflect_state: dict = {}` рядом с `last_memory = None` (`:537`);
   - в разборе команд (`:580–677`, перед `print(f"Неизвестная команда…")` на `:676`) добавить:
     ```python
     if name == "/reflect":
         print(handle_reflect_command(dialogue, cfg, command.argument, state=reflect_state))
         continue
     ```
   - путь `once_text` (`:539–544`) и `_run_reflect` M51 (`:901–961`) **не менять**.
2. `griga/interfaces/agent.py`:
   - в `HELP_LINES` (`:31–42`) добавить `("/reflect [подкоманда]", "рефлексия 0.7: сводка, сон, фон, агрегат, общая")`;
   - до цикла (`:386–390`) создать `reflect_state: dict = {}`; в ветке `/user` (`:468–537`) после создания нового `dialogue` — `reflect_state = {}`;
   - в разборе команд (`:416–569`, перед `print(f"Неизвестная команда…")` на `:569`) добавить тот же вызов `handle_reflect_command(dialogue, cfg, command.argument, state=reflect_state)`.
3. `griga/interfaces/commands.py` не менять.

### 1.3. Тесты P5 (новый `tests/test_pre1_reflect_cli.py`; имена ориентировочные)

1. `test_reflect_summary_read_only_and_no_personal_text` — `MemoryStorage` + временный `uuid4()`, `SessionMeta`/`SessionRegistry`, ход с фактом; `/reflect` печатает счётчики, граф/события не меняются, в выводе нет текста реплики/имени факта/`owner_id`/полного UUID.
2. `test_reflect_legacy_without_meta_or_registry_is_noop` — `Dialogue(graph, cfg, learning=False)` + `owner_id=None` (и отдельно `owner_id=uuid4()` без `session_meta`/`registry`); все подкоманды → сообщение, узлы/рёбра/`graph_events` не изменились, исключений нет (`dialogue.py:316–324`, `:1177–1246`, `background.py:80–81`).
3. `test_reflect_disabled_in_config_is_noop` — `ReflectionConfig(enabled=False)`: сообщение, граф не меняется.
4. `test_reflect_sleep_runs_once_and_reports_counters` — вызов `/reflect sleep`; `DreamReplay`/событие `dream_replay` или `None`, повторный вызов → guard-сообщение, второго события/дубля в `dream_reports` нет.
5. `test_reflect_background_checks_idle_without_timer` — `FakeTimeProvider`/`now`, `SessionMeta` с `last_activity_at` старше порога; отчёт: проверено/простаивает/переиграно/причины; без idle → `no_gestalts`/`below_threshold`/`no_source`; граф не меняется при `skipped`.
6. `test_reflect_aggregate_writes_anonymous_bucket_once` — после ходов `/reflect aggregate`: узел `reflection_aggregate_global` (`owner_id=None`, `scope="global"`, `service=True`, `kind="reflection_aggregate"`), в metadata нет `owner_id` значения/UUID/имён/текста/`claim_hash`; повтор → «уже записан», счётчики не удвоились.
7. `test_reflect_general_writes_only_global_service_node` — после aggregate `/reflect general`: `general_reflection_global` (`scope="global"`, `owner_id=None`, `service=True`), вывод содержит `бакетов`/`топ-отношение`; при `general_enabled=False` запись не создаётся; пользовательский `user`-граф не загрязняется.
8. `test_reflect_command_error_is_contained` — monkeypatch `sleep_replay`/`record_reflection_aggregate` на исключение с «секретным» текстом; вывод не содержит текста исключения, чат/граф не падают.
9. `test_reflect_in_cli_chat_and_agent_help` — `main`/`_run_chat` с monkeypatch `builtins.input` (по образцу `tests/test_0_4_cli_dialog.py:287–329`): `/help` содержит `/reflect`, `/reflect` не даёт «Неизвестная команда», `/foo` по-прежнему неизвестна; `agent.HELP_LINES` содержит `/reflect`; `test_m49_language_profile` зелёный.
10. `test_reflect_does_not_break_m51_cli` — существующий `tests/integration/test_reflection_flow.py::test_cli_reflect_command` зелёный без правок (top-level `reflect --session` не тронут).

Ожидаемо: `1518+ passed` (новая база 1518 + ~10 новых), `0 skipped` при тестовой БД; регрессия 25 = baseline `09b0c2a9…`; 0.6/0.7/0.9 целевые зелёные; `test_0_3_no_direct`, `test_0_5_no_llm`, `test_0_5_russian_only`, `test_0_5_construction_nodes` зелёные; `pyflakes griga scripts` = 0.

---

## 2. Пункт 4 — TZ-фикс трёх pre-existing тестов (Антон)

### 2.1. Причина (код/строки)

- Парсер по умолчанию берёт **UTC**-часы: `PerceptionParser.__init__` — `griga/perception/parser.py:418–433` (`self.clock = clock or SystemTimeProvider().now`); `SystemTimeProvider.now()` → `datetime.now(timezone.utc)` (`griga/session/time_provider.py:21–25`).
- Дату события парсер считает через `self.clock()`: `parser.py:1006–1007`, `:1971`, `:2018–2019`, `:2039–2041`, `:2949–2950`, `:4132`, `:4209`, `:4618–4619`, `:4728–4729` → `timeutil.event_date` (`griga/perception/timeutil.py:63–71`) → `find_date_expression` (`:42–60`) → `resolve_relative(text, _aware(now))` (`griga/session/relative_time.py:141`), где «сегодня» = `now.date()` (`relative_time.py:170`). Для `SystemTimeProvider` это **UTC-дата**.
- Тесты сравнивают метаданные события с **локальной** `date.today()`:
  - `tests/test_m13_events.py:155` (`test_event_turn_is_acknowledged_as_story`, `Dialogue(graph, learning=False)` — `:141`, без явного парсера);
  - `tests/test_m16_context.py:77` (`test_event_time_is_metadata_not_graph_node`) и `:92` (`test_snapshot_exposes_event_time_for_tooltip`), парсер из фикстуры `:20–26` передаётся в `Dialogue` через `make_dialogue` `:32–33`.
- Около полуночи по МСК (00:00–03:00 MSK = 21:00–24:00 UTC предыдущих суток) локальная дата уже следующая, а UTC-дата в метаданных — предыдущая → 3 падения. Днём даты совпадают, поэтому дефект «плавающий». Это pre-existing граница дат, не регрессия 0.7/0.9 (`phase0-09/99-final-report.md` §4 TZ, §7 п.6).

### 2.2. Исправление (канон; менять только тесты)

- Не менять продакшн: `griga/perception/timeutil.py`, `griga/session/time_provider.py`, `griga/session/relative_time.py`, `griga/perception/parser.py` остаются как есть; `check_all.py` продолжает принудительно ставить `TZ=UTC` (`scripts/check_all.py:27–41, 52–58`; тест `tests/test_0_9_ci_contract.py:60–68`).
- В обоих тест-файлах зафиксировать детерминированный aware-UTC момент и передать его в парсер:
  ```python
  from datetime import datetime, timezone
  FIXED_NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
  # фикстура parser:
  PerceptionParser(
      Config(perception=PerceptionConfig(use_syntax=False)),
      clock=lambda: FIXED_NOW,
  )
  ```
  - `tests/test_m13_events.py`: в `test_event_turn_is_acknowledged_as_story` создавать `Dialogue(graph, learning=False, parser=parser)` (использовать существующую фикстуру `parser`, `:22–26`, с фиксированным `clock`) и заменить `date.today().isoformat()` (`:155`) на `FIXED_NOW.date().isoformat()` (`"2026-01-15"`); остальные проверки (`time == "12:00"`, `date_label == "сегодня"`, узел `[Гриша]`, ребро USER→EVENT) сохранить без ослабления.
  - `tests/test_m16_context.py`: фикстура `parser` (`:20–26`) получает `clock=lambda: FIXED_NOW`; в `test_event_time_is_metadata_not_graph_node` (`:67–80`) и `test_snapshot_exposes_event_time_for_tooltip` (`:83–95`) заменить `date.today().isoformat()` (`:77`, `:92`) на `FIXED_NOW.date().isoformat()`; проверки `date_label == "сегодня"`, `time == "07:00"`, отсутствие узла времени, metadata в snapshot — сохранить.
  - Убрать неиспользуемый импорт `date` из обоих файлов (pyflakes на `tests` — отчёт, но чистоту держать).
- Почему так: тест становится воспроизводимым в любом `TZ` и в любое время суток; проверяется та же семантика (дата события = UTC-дата переданного момента, метка «сегодня», время, metadata), проверки не ослабляются; продакшн-контракт `TimeProvider` (aware UTC) не меняется.
- Не делать альтернативу «заменить `date.today()` на `datetime.now(timezone.utc).date()`»: остаётся гонка на границе UTC-суток и дублирование источника времени; фиксированные часы надёжнее.

### 2.3. Проверка TZ

- `pytest -q -o addopts= tests/test_m13_events.py::test_event_turn_is_acknowledged_as_story tests/test_m16_context.py::test_event_time_is_metadata_not_graph_node tests/test_m16_context.py::test_snapshot_exposes_event_time_for_tooltip` — `3 passed` при `TZ=UTC`, `TZ=Europe/Moscow`, `TZ=Pacific/Kiritimati`, `TZ=America/Adak`.
- Полный `pytest -q -o addopts=` при `TZ=Europe/Moscow` (без обёртки `check_all.py`) → `1518+ passed / 0 skipped`.
- В этих тестах больше нет `date.today(`; в `tests/` `date.today(` остаётся только в сканерах (`test_0_3_no_direct.py:29`, `test_0_4_relative_time.py:235`).

---

## 3. Пункт 5 — `[pg]`-тест `delete_graph_events` (Антон)

### 3.1. Факты

- `PostgresStorage.delete_graph_events(*, entity_ids=None, owner_id=None, source=None, session_id=None) -> int` — `griga/storage/postgres.py:348–379`: условия объединяются `AND`; без фильтров → `0`; `entity_ids=[]` → `0` (`:359–362`); иначе `DELETE FROM graph_events WHERE ...` и `cur.rowcount`.
- Схема `graph_events`: `griga/storage/schema.sql:58–78` (`entity_id UUID NOT NULL`, `source TEXT`, `session_id TEXT`), `:96–98` (`owner_id UUID REFERENCES users(id) ON DELETE SET NULL`, `scope TEXT`). Вставка события — `PostgresStorage.log_event(...)` (`postgres.py:299–346`).
- Аналог в памяти: `griga/storage/memory.py:225–264` (та же семантика фильтров).
- Сейчас `@pytest.mark.pg` — 7 тестов: `tests/test_0_4_scope_origin.py:298`, `tests/test_0_4_pg_acl.py:43,75,121,184`, `tests/test_0_3_resource_manager.py:203`, `tests/test_0_3_session_registry.py:204`; `delete_graph_events` не покрыт. `tests/test_graph_postgres.py:13–33` имеет фикстуру с fallback `GRIGA_TEST_DATABASE_URL or GRIGA_DATABASE_URL` и `truncate_all()` — **для нового теста её не использовать**, чтобы не рисковать рабочей БД.

### 3.2. Канон теста (новый `@pytest.mark.pg` в `tests/test_graph_postgres.py` или отдельный `tests/test_pre1_pg_delete_events.py`)

- Хелпер `_pg_test_storage()`: `load_dotenv()`; DSN **только** `os.environ.get("GRIGA_TEST_DATABASE_URL")`; если пусто или подключение/`init_schema()` не удалось → `pytest.skip(...)`; никакого fallback на `GRIGA_DATABASE_URL`, никакого `truncate_all()`.
- Подготовка (в `try/finally`):
  - `tag = f"pre1_{uuid.uuid4().hex[:12]}"` — уникальный `source` для всех тестовых событий (уборка в `finally` через `storage.delete_graph_events(source=tag)`);
  - временный пользователь A и B: `storage.save_user(uuid.uuid4(), f"tmp_{tag}_a/b")` (`save_user` — как в `tests/test_graph_postgres.py:85`);
  - события через `storage.log_event("node", entity_id, "create", source=tag, session_id=..., owner_id=..., scope="user"/None)`:
    - e1: owner=A, entity=n1, session=s1;
    - e2: owner=A, entity=n2, session=s2;
    - e3: owner=B, entity=n1, session=s1;
    - e4: owner=None, entity=n3, session=s3;
    - e5: owner=A, entity=n3, session=s1.
- Проверки:
  1. `delete_graph_events()` без фильтров → `0`; все 5 событий на месте (`SELECT ... WHERE source = %s` или `storage.load_events(limit=...)`);
  2. `delete_graph_events(entity_ids=[])` → `0`;
  3. `delete_graph_events(owner_id=A)` → `3` (e1, e2, e5); события B (e3) и без владельца (e4) живы;
  4. добить свежие события с тем же `tag` (или отдельные события) и проверить:
     - `entity_ids=[n1]` + `session_id=s1` → удаляет только e1 (AND-семантика; e3 с другим owner и e? с другим session не тронуты);
     - `session_id=s1` → удаляет события только s1;
     - `source=tag` → удаляет все оставшиеся тестовые;
     - повторный вызов с теми же фильтрами → `0` (идемпотентность).
  5. `finally`: `storage.delete_graph_events(source=tag)`, `storage.delete_user(A)`, `storage.delete_user(B)` (сначала события — из-за FK `owner_id REFERENCES users ON DELETE SET NULL`), `storage.close()`; проверить, что тестовых событий/пользователей не осталось (SELECT по `tag`/id).
- Изоляция: рабочая БД не затрагивается (используется только `GRIGA_TEST_DATABASE_URL`; при её отсутствии тест skipped, и в полном режиме `check_all.py` skip запрещён — в CI/приёмке DSN задан); новых таблиц/DDL нет (`schema.sql` не менять); существующие 7 `[pg]`-тестов и 0.8/0.9 поведение не ломать (`test_0_9_delete_user.py`, `test_graph_postgres.py:162–180`).
- Проверка: `pytest -q -o addopts= -m pg` (с `GRIGA_TEST_DATABASE_URL`) → **`8 passed, 0 skipped`**; без DSN — только корректный skip; SQL-снимок рабочей БД до/после не меняется.

---

## 4. DoD, риски, порядок работ

### DoD (все пункты обязательны)

- [ ] **P5:** `/reflect` и подкоманды `sleep|background|aggregate|general` работают в интерактивных `chat` (`cli.py`) и `agent` (`agent.py`); `/help` содержит `/reflect`; вывод — только счётчики/коды/короткие id; легаси без `SessionMeta`/`SessionRegistry` и выключенная рефлексия — no-op; ошибки не роняют чат; M51 `reflect --session` не изменён; новые тесты `tests/test_pre1_reflect_cli.py`.
- [ ] **TZ:** 3 теста используют фиксированные aware-UTC часы вместо `date.today()`; прямой `pytest` без `TZ=UTC` около полуночи/при любом `TZ` зелёный; продакшн-код и `check_all.py` не изменены.
- [ ] **`[pg]`:** новый `@pytest.mark.pg` тест `delete_graph_events` покрывает owner/entity/session/source/AND/no-filter/empty-list/повтор; только `GRIGA_TEST_DATABASE_URL`; уборка без сирот; `-m pg` → `8+ passed / 0 skipped`.
- [ ] **Регрессия:** `pytest -q -o addopts=` → `1518+ passed / 0 failed / 0 skipped`; регрессия 25 → `12 passed` и `capture_regression_baseline.py --check` → `CHECK OK`, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline-файлы (SHA `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`) не перезаписаны; 0.2/0.4/0.5/0.6/0.7/0.8/0.9 целевые зелёные; `scripts/check_all.py` (в т.ч. `TZ=Europe/Moscow`) → `ИТОГ: OK`; `pyflakes griga scripts` = 0 (0.9-порог; на HEAD 0).
- [ ] **Гигиена:** изменены только `griga/interfaces/{reflect_cli.py,cli.py,agent.py}` и тесты `tests/test_m13_events.py`, `tests/test_m16_context.py`, `tests/test_graph_postgres.py` (+ новый тест-файл); `config.toml`, `docs/`, `schema.sql`, baseline, `bug-reports/phase0-*`, 17 удалённых `bug-reports/*.md`, личный txt, `.env`, рабочая БД, сессия `d9bc30c6…`, `main`/тег не тронуты; коммитов/пуша нет; отчёт Антона — `bug-reports/pre-phase1/20-anton-report.md`.

### Риски и меры

1. **Приватность вывода `/reflect`:** не печатать `DreamReport.owner_id/session_id`, `BackgroundReport.idle_sessions/replayed_sessions` (id), `GeneralReport.totals` — только счётчики/коды; ошибки — без текста исключения (класс), подробности в debug-лог. Тесты на отсутствие реплик/имён/`owner_id`/UUID в `capsys`.
2. **Двойной учёт:** `Dialogue.sleep_replay` при повторе добавляет дубль `DreamReport` в `dream_reports` (`dialogue.py:1191–1192`), а `DreamReplay.run` идемпотентен по событию; `AggregateStore.record` суммирует дельты (`aggregates.py:106–116`). Меры — `state`-guard в `reflect_cli.py`; `Dialogue` 0.7 не менять (если guard недостаточен — обсудить с архитектором).
3. **Сломать M51/CLI-тесты:** не менять `_run_reflect` (`cli.py:901–961`), вывод `/help`/`/status` существующих строк; добавить только новую строку помощи и ветку `/reflect`; `/foo` оставить неизвестной.
4. **Сканеры 0.3/0.5:** в новом `griga/interfaces/reflect_cli.py` и тестах — без `datetime.now(`/`date.today(`/`time.time(` (`test_0_3_no_direct.py:25–33`) и без токенов списка `test_0_5_no_llm.py:28–41` (в т.ч. в комментариях/именах тестов); `reflect_cli.py` получает `now`/использует API.
5. **TZ-фикс «хаков»:** не менять продакшн на локальные даты (нарушит контракт `TimeProvider`/`test_0_3_no_direct` и тесты `relative_time`); не ослаблять проверки в тестах; фиксированные часы — единственный источник времени в тесте.
6. **`[pg]` и рабочая БД:** не использовать фикстуру `tests/test_graph_postgres.py:13–33` (fallback на `GRIGA_DATABASE_URL` + `truncate_all`) в новом тесте; только `GRIGA_TEST_DATABASE_URL`, уборка по `tag`/id, без DDL/миграций.
7. **Границы:** пункты 3/6 (живые README/CHANGELOG/USAGE/Home/VISION/ROADMAP, ADR 0.2–0.9) — за пользователем; Антон их не трогает, `docs/DEBT.md` и `docs/ARCHITECTURE.md` тоже не трогать в этой задаче.

### Порядок/срок (1 рабочий день)

1. P5: `reflect_cli.py` + вставки в `cli.py`/`agent.py` + тесты (~2–3 ч).
2. TZ: правки `test_m13_events.py`/`test_m16_context.py` + прогоны с разными `TZ` (~1 ч).
3. `[pg]`: новый тест + прогон `-m pg` на тестовой БД (~1–2 ч).
4. Полный `pytest`, регрессия/baseline `--check`, `check_all.py`, отчёт `20-anton-report.md` (~1 ч). Затем приёмка Даши по `13-dasha-requirements.md` (~2–3 ч).

---

## 5. Зоны изменений (ожидаемые)

- **Новые:** `griga/interfaces/reflect_cli.py`; `tests/test_pre1_reflect_cli.py`; отчёт `bug-reports/pre-phase1/20-anton-report.md` (Антон); приёмка — файлы Даши в `bug-reports/pre-phase1/`.
- **Изменяемые:** `griga/interfaces/cli.py` (help + ветка `/reflect`), `griga/interfaces/agent.py` (help + ветка `/reflect` + сброс `state` в `/user`), `tests/test_m13_events.py`, `tests/test_m16_context.py`, `tests/test_graph_postgres.py` (или новый pg-файл).
- **Не изменять:** `griga/dialogue.py`, `griga/reflection/*`, `griga/perception/*`, `griga/session/*`, `griga/storage/*`, `schema.sql`, `config.toml`, `docs/*`, baseline-файлы, `scripts/check_all.py`, `bug-reports/phase0-*`, `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt, `.env`, рабочую БД/сессию `d9bc30c6…`.
