# 20-anton-report.md — Отчёт Антона по блоку 0.4 «Тело v0»

- **Дата:** 30.12.2026.
- **Ветка:** `foundation`, HEAD `64d1772` (`docs(phase0): overall summary report`).
- **`main`/`origin/main`:** `985463ae54930f37b4c214bc2c44ab7726e57c85` (не тронуты).
- **Тег `v0.10.1`:** аннотированный объект `ee36c65e02c1c9b4f4dd9105f2dc4621468389c6` → коммит `518569cc948eecb2db712810f4904e64ea9c5aee` (не тронут).
- **Коммиты/пуш:** не выполнялись (по плану — лид после приёмки Даши).
- **Ограничения соблюдены:** `.env` не читался и не цитировался; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогались/не индексировались; артефакты Стёпы `10/11/12/13` не менялись; новых таблиц/DDL нет; LLM (0.5), `answer_trace` (0.6), рефлексия/гештальты (0.7), trust (0.8), потоки/диск/гормоны/фоновый цикл (Phase 1–4), DEBT-015/014/шифрование не реализовывались.

## 1. Итог

Блок 0.4 реализован по задачам P1–P8 и контракту `11-0-4-contract.md`. Все обязательные проверки зелёные; полный `pytest` — `1347 passed, 6 skipped, 0 failed`; регрессия 25 реплик — `9 passed`, `allowed=25`; `capture_regression_baseline.py --check` — `CHECK OK`; `pyflakes` — только 4 известных предупреждения; `migrate_0_2.py --check` — `CHECK OK`; все `--check` скриптов 0.1 — `CHECK OK`; `[pg]`-тесты — `7 passed` (БД доступна, skip нет); подграфы Даши `18/6` и «пользователь» `200/258` не изменены; три профиля на месте.

## 2. Изменённые и новые файлы

**Новые:**
- `griga/session/relative_time.py` — `RelativeTimeResult`, `resolve_relative`, `describe_relative`, `format_moment`, `RelativeTimeResolver`.
- `griga/environment/__init__.py`, `protocols.py`, `stubs.py` — `Environment`, `BackgroundLoop`, `EnvironmentEvent`, `LoopReport`, `ManualEnvironment`, `NoopBackgroundLoop`.
- `griga/body/__init__.py`, `body.py` — `Body`, `BodyStub`, `ThreadHandle`, `DiskAllocation`.
- `griga/interfaces/commands.py` — общие `AgentCommand`, `parse_command`.
- `griga/interfaces/graph_view.py` — `open_live_visualizer`.
- `griga/graph/layers.py` — `default_node_layer`, `default_edge_layer`.
- `tests/test_0_4_relative_time.py`, `test_0_4_logs.py`, `test_0_4_environment.py`, `test_0_4_body.py`, `test_0_4_scope_origin.py`, `test_0_4_pg_acl.py`, `test_0_4_cli_dialog.py`, `test_0_4_visualization_live.py`.
- `bug-reports/phase0-04/20-anton-report.md` (этот файл).

**Изменённые:**
- `config.toml`, `griga/config.py` — `VisualizationConfig(max_nodes=500)`, `LoggingConfig(include_text=False, max_event_chars=8192)`, парсинг/валидация (`max_nodes >= 1`, `max_event_chars >= 256`), дефолты при отсутствии секций.
- `griga/logger.py` — `StructuredLogger`, `SessionLogger` (JSONL schema v1, редактирование `data`, общий stem с `TraceLogger`; `TraceLogger` не изменён).
- `griga/dialogue.py` — `resume_episode`, `resumed`, восстановление `history`/`turn_index`/`last_response` без активации, `Dialogue(trace=True)` → `SessionLogger`.
- `griga/learning/episode.py` — `EpisodeJournal(..., episode=...)`, `save_episode` проставляет слой (`user/global`, `inferred`).
- `griga/learning/reflection.py` — узел рефлексии получает `user/global` + `inferred`.
- `griga/perception/timeutil.py` — `find_date_expression` делегирует в `relative_time`; `RELATIVE_DAYS` сохранён; naive `now` из легаси-тестов трактуется как UTC.
- `griga/perception/materialize.py` — `_ensure_node`/`_new_edge` заполняют `scope/origin` во всех ветках.
- `griga/graph/graph.py` — дефолты `scope/origin` в `add_node`/`add_edge` после существующей ACL-проверки (условия ACL не менялись).
- `griga/graph/azbuka.py` — узлы/рёбра азбуки: `global/system`.
- `griga/memory/users.py` — USER-узлы `user/global` + `system`; `_merge_node` переносит/нормализует слой копируемого ребра.
- `griga/interfaces/cli.py` — `--resume`, `--session` для `chat`, `storage=` инъекция, `select_resume_session`, `format_state_line`, `format_chat_status`, `format_dialogue_history`, `format_sessions`, команды `/help`, `/status`, `/history [N]`, `/sessions`, `/graph`, `/exit`/`/quit`, строка состояния только интерактивно, `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`/`SessionLogger`, восстановление эпизода, `finally` с `body.release`.
- `griga/interfaces/agent.py` — реэкспорт `commands`, `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`/`SessionLogger`, расширенный `format_status(..., session_id, budget, background)`, `/status` печатает «фон: выкл (Phase 1/3)», `/graph` через общий helper.
- `griga/visualization/server.py` — `set_memory`, live-срез `owner_id=live`, `max_nodes`/`truncated`/`total_*`, `source="dialogue"`, `shutdown()`, `activate` для live без `_all_graph()`.
- `griga/visualization/static/index.html`, `static/app.js` — кнопка «⚡ Активный срез» (`data-scope="live"`), чтение `owner_id` из URL, отображение источника/усечения.
- `tests/test_0_3_no_direct.py` — дополнен тестами обратных импортов новых пакетов и runtime-mock через `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`; **allowlist не расширялся**.
- `tests/test_0_3_integration.py` — точечно обновлена проверка исходников `resources.release` → `body.release` (по контракту §6, смысл сохранён).

## 3. Фактический вывод обязательных проверок

### 3.1 Полный pytest
```
pytest -q -o addopts=
1347 passed, 6 skipped, 12564 warnings in 78.01s (0:01:18)
```
Базово до 0.4: `1281 passed, 6 skipped`. Добавлено **66 passed**: 65 тестов в `tests/test_0_4_*.py` (`65 passed, 360 warnings in 6.41s`) + 1 новый тест сканера в `tests/test_0_3_no_direct.py`. Провалов нет.

### 3.2 Регрессия 25 реплик и baseline
```
pytest tests/test_m45_dialog_regression.py -o addopts= -q
9 passed, 36 warnings in 3.32s
```
```
python bug-reports/phase0-01/tools/capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f (нормализованный JSON без created_at; стабилен между запусками)
raw_json_sha256=6e9c00bf9c4f82ecb61e4bc1264b498cfe8200fdae03ee527bb3f8022579abed (свежий JSON с created_at; меняется от запуска к запуску)
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
Baseline `.json/.md` не перезаписывались.

### 3.3 pyflakes
```
pyflakes griga scripts
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```
Новых ошибок нет (только 4 известных).

### 3.4 Миграция и `--check` скриптов 0.1
```
python scripts/migrate_0_2.py --check
{
  "ok": true,
  "violations": [],
  "info": {
    "events_without_owner": 2407,
    "events_without_scope": 2876,
    "dasha": {"nodes": 18, "edges": 6}
  }
}
CHECK OK
```
Все `--check` скриптов 0.1:
- `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`, exit=0.
- `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1`, exit=0.
- `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03`, exit=0.
- `capture_regression_baseline.py --check` → `CHECK OK` (см. §3.2).

### 3.5 `[pg]`-тесты
```
pytest -q -o addopts= -m pg
7 passed, 1346 deselected in 1.15s
```
БД доступна, skip нет. Выполнены новые: `test_0_4_pg_acl.py` (4 теста: CHECK `scope/origin` на nodes/edges, частичные уникальные индексы/дубль в слое, SQL-фильтры `include_self`/`include_quarantine`, ACL-запрет записи в general) и `[pg]`-smoke в `test_0_4_scope_origin.py` (создание узла/ребра временным пользователем → колонки не NULL → очистка); существующие `[pg]`-тесты 0.3 также прошли.

### 3.6 SQL-сверка профилей (до/после прогонов; временные данные очищены)
```
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
users_count: 3
Даша: nodes=18 edges=6
  node_scopes=[('user', 18)]
  edge_scopes=[('session','user',1), ('user','legacy',4), ('user','user',1)]
пользователь: nodes=200 edges=258
  node_scopes=[('global',1), ('user',199)]
  edge_scopes=[('global','legacy',15), ('global','system',10),
               ('self','legacy',7), ('session','legacy',1), ('user','legacy',225)]
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
temp_users: 0
```
`python -m griga users`:
```
a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [ru]
9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша  [ru]
d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша  [ru]
```
Числа и состав подграфов не изменялись. **Фактическое уточнение:** у Даши 5 рёбер `scope=user` и 1 `scope=session`, но `origin` распределён как `legacy` (4 user-ребра) + `user` (1 user-ребро и 1 session-ребро); это существующее состояние БД до работ 0.4 (4 узла Даши уже были мигрированы в `user/legacy`), 0.4 их не менял. Если эталон требует строго `origin=user` у всех рёбер — это отдельное решение по данным Даши вне 0.4.

### 3.7 Git-гигиена
- `HEAD` = `64d1772`; `main` = `origin/main` = `985463a`; тег `v0.10.1` (commit `518569c`) не тронут; коммитов/пуша нет.
- `git diff --cached --name-only` — пусто (ничего не застейджено).
- 17 удалённых `bug-reports/*.md` остаются ` D` в рабочем дереве и не в индексе; личный untracked txt в `docs/` не в индексе.
- В рабочем дереве: изменённые файлы из §2, новые пакеты/модули/тесты, `bug-reports/phase0-04/` (untracked).
- `logs/` и `*.jsonl` в `.gitignore`; сгенерированные тестами логи в `git status` не видны.

## 4. Отклонения, решения и ограничения

1. **Противоречие в контракте `describe_relative` (§3.3 vs §3.6).** По §3.3 при `|Δ| < 24 ч` должна возвращаться длительность, но обязательный тест §3.6 требует для `moment=2026-12-26 21:00`, `now=2026-12-27 10:00` (Δ=13 ч) строку `«вчера»`. Решение: если календарный день отличается — возвращается календарное слово (`вчера`/`завтра`/…); длительность используется в пределах одного календарного дня. Обязательный сценарий с концертом выполнен точно: `format_moment` → `«26 декабря, суббота, 21:00»`, `describe_relative` → `«вчера»`.
2. **`body.py` без импорта `Channel`.** Сканер `test_0_3_no_direct.py` запрещает импорт `Channel` вне `griga/session/` и `griga/interfaces/`. Allowlist не расширялся; в `griga/body/body.py` аннотация параметра `channel` заменена на `Any`, поведение и сигнатуры вызовов сохранены.
3. **`test_0_3_integration.py`:** проверка исходников `resources.release` → `body.release` (разрешено контрактом §6; смысл — освобождение слота точкой входа — сохранён).
4. **Длительности «через неделю/минуту/день/месяц/год».** Обязательный ТС-04/таблица контракта требует «через неделю»; регулярка расширена до единиц без числа (кроме «через час»/«через полчаса»).
5. **Парсер future-tense.** Фразы вида «концерт в субботу»/«через час встреча» как будущие факты парсер 0.4 не разбирает — ограничение Phase 1 (зафиксировано в `12-adr-input.md`). 0.4 даёт механизм `resolve/describe/format`, даты существующих событий и сценарий с концертом через `FakeTimeProvider`.
6. **DEBT.** `DEBT-101` остаётся открытым (resume не берёт второй слот; reconcile/подвисший слот — не в 0.4); `DEBT-107` закрыт частично (структурные логи; метрики — 0.9); `DEBT-015`/`DEBT-014` не входят в 0.4 и не закрывались.
7. **ADR.** `12-adr-input.md` не переписывался; рекомендация — текст ADR пишет пользователь; реализация/приёмка идут по контракту. `21/22/99` — зона Даши/лида.
8. **`/sessions` и статус.** `SessionMeta` (0.3) не содержит `status` и файлы `griga/session/*` не менялись; для человекочитаемого статуса open/closed в CLI используется внутренняя обёртка `_LabelledSession`, `format_sessions` по умолчанию показывает `open` для обычных `SessionMeta`.
9. **Логи.** `Dialogue(trace=True)` теперь создаёт `SessionLogger` (`.txt` + `.jsonl` с общим stem); легаси-путь с явным `trace_logger=TraceLogger` не изменён, тесты `test_m30_2_trace_logger.py` зелёные. По умолчанию JSONL без сырых текстов (`include_text=false`), тексты — только в локальном `.txt`; логи не пишутся в граф.

## 5. План коммитов (не выполнены — лид после приёмки Даши)

1. `feat(0.4): relative time resolver and formatter in session package` — `griga/session/relative_time.py`, `griga/perception/timeutil.py`, тесты relative time.
2. `feat(0.4): structured JSONL dialogue logs and logging/visualization config` — `griga/logger.py`, `griga/config.py`, `config.toml`, тесты логов/конфига.
3. `feat(0.4): Environment/BackgroundLoop stubs and Body facade over ResourceManager` — `griga/environment/`, `griga/body/`, встройка в CLI/agent, тесты.
4. `fix(0.4): fill scope/origin on every node/edge creation path` — `griga/graph/layers.py`, `graph.py`, `materialize.py`, `episode.py`, `reflection.py`, `users.py`, `azbuka.py`, тесты scope/origin + `[pg]` D-04.
5. `feat(0.4): CLI dialog commands, state, history restore and session resume` — `commands.py`, `dialogue.py`, `episode.py`, `cli.py`, `agent.py`, тесты CLI.
6. `feat(0.4): live dialogue slice and working-memory highlight in D3 visualizer` — `visualization/server.py`, `static/*`, `graph_view.py`, тесты live-визуализации.
7. `test(0.4): contract invariants, scanner coverage and regression checks` — дополнение `test_0_3_no_direct.py`, правка проверки `test_0_3_integration.py`.
8. `docs(0.4): Anton implementation report` — `bug-reports/phase0-04/20-anton-report.md`.
