# Итоговый отчёт: Phase 0 — блок 0.4 «Тело v0»

**Дата:** 30.12.2026 · **Репозиторий:** `H:\GRISHA\griga-v01` · **Ветка:** `foundation`
**HEAD:** `64d1772` (`docs(phase0): overall summary report`; кодовых изменений относительно него нет — изменения 0.4 в рабочем дереве); `main`/`origin/main` = `985463a` (не тронуты); тег `v0.10.1` → `518569c` (не тронут).
**Статус:** **0.4 ПРИНЯТ** приёмкой Даши (`22-dasha-report.md`): ТС-01…ТС-11 — PASS, дефектов уровня FAIL нет.
**Коммиты/пуш:** не выполнялись (по плану `10-stepa-plan.md` — лид после приёмки; план коммитов — `20-anton-report.md` §5, приведён в §7 ниже).
**Автор отчёта:** Стёпа, архитектор (по решению пользователя финальный отчёт 0.4 пишет архитектор). Только чтение; изменён/создан только этот файл.

---

## 1. Что реализовано (семь результатов / P1–P8)

Реализация — Антон по плану `10-stepa-plan.md` (P1–P8) и контракту `11-0-4-contract.md`; приёмка — Даша (`21/22`). Все семь результатов исходного плана `00-source-plan-0.4.md` закрыты.

| # | Результат | Реализация (файлы) | Ключевые решения (контракт) |
|---|---|---|---|
| 1 | **CLI как диалоговое окно** (P5) | `griga/interfaces/cli.py`, `griga/interfaces/commands.py` (общие `AgentCommand`/`parse_command`, реэкспорт в `agent.py`), `griga/dialogue.py` (`resume_episode`, `resumed`), `griga/learning/episode.py` (`EpisodeJournal(..., episode=...)`) | `chat` — цикл «реплика → ответ → повтор»; команды `/help`, `/status`, `/history [N]`, `/sessions`, `/graph`, `/exit` (+ `выход/exit/quit/пока/спать`); строка состояния `[ход N · сессия … · слоты … · активные: …]` только интерактивно, `--text` не изменён; `--resume` (последняя открытая CLI-сессия) и `--session <id>` (приоритетнее), ошибки → `rc=2` без списания квоты; возврат не берёт второй слот, история/`turn_index`/`last_response` из эпизода, активация не восстанавливается (M50); легаси `Dialogue` без меты не меняется. `11-0-4-contract.md` §1 |
| 2 | **D3 live-срез** (P6) | `griga/visualization/server.py` (`set_memory`, `_scope_data("live")`, `max_nodes`/`truncated`/`total_*`, `source="dialogue"`, `shutdown`), `griga/visualization/static/index.html` + `app.js` (кнопка «⚡ Активный срез», чтение `owner_id` из URL), `griga/interfaces/graph_view.py` (`open_live_visualizer`), `cli.py`/`agent.py` | Существующий визуализатор не переписывался; `owner_id=live` = видимый срез `KnowledgeGraph` текущей сессии; `/graph` в чате поднимает фоновый сервер в том же процессе с тем же графом и после хода вызывает `set_memory(turn.memory)`; лимит `[visualization] max_nodes=500` (конфиг), `truncated`/`total_node_count/edge_count` в `meta`; статика локальная, без сети и новых зависимостей. `11` §2 |
| 3 | **Relative time** (P1) | `griga/session/relative_time.py` (`RelativeTimeResult`, `resolve_relative`, `describe_relative`, `format_moment`, `RelativeTimeResolver`), `griga/perception/timeutil.py` (делегирование; `RELATIVE_DAYS` сохранён) | Только stdlib + `TimeProvider`; aware UTC (`ValueError` на naive); правила: относительные дни, длительности («через час/2 часа/30 минут/полчаса/3 дня/неделю», расширено до единиц без числа), дни недели («в субботу» — ближайшая будущая, включая сегодня; «в прошлую/следующую»), ISO-дата приоритетнее; `format_moment` → «26 декабря, суббота, 21:00»; прямое использование через `parser.self.clock` и `/status`; прямых часов нет. `11` §3 |
| 4 | **JSONL-логи + `.txt`** (P2) | `griga/logger.py` (`StructuredLogger`, `SessionLogger`; `TraceLogger` не изменён), `griga/config.py` + `config.toml` (`[logging] include_text=false, max_event_chars=8192`; `[visualization] max_nodes=500`) | Два файла с общим stem: `logs/session_<ts>.txt` (полный текст, как раньше) + `logs/session_<ts>.jsonl` (schema v1: `schema/seq/ts/session_id/channel/turn/event/dt_ms/data`); `ts`/`dt_ms` через переданный `TimeProvider`; по умолчанию `data` без сырых текстов (`text_len`/`text_sha256`, коды, счётчики, вердикты); `include_text=true` — осознанно через конфиг; `Dialogue(trace=True)` → `SessionLogger`; логи не в граф (DEBT-104); `logs/`/`*.jsonl` в `.gitignore`. `11` §4 |
| 5 | **Environment / BackgroundLoop** (P3) | `griga/environment/{__init__,protocols,stubs}.py` (`Environment`, `BackgroundLoop`, `EnvironmentEvent`, `LoopReport`, `ManualEnvironment`, `NoopBackgroundLoop`) | Только интерфейсы и заглушки без потоков/таймеров/сна/сети/обратных импортов; `ManualEnvironment` — очередь в памяти; `NoopBackgroundLoop.tick()` → нулевой `LoopReport`, `run_forever()` → `NotImplementedError("background loop is deferred to Phase 1/3")`; встроены в создание CLI/agent, цикл не запускается; `/status` → «фон: выкл (Phase 1/3)». `11` §5 |
| 6 | **Body / BodyStub** (P3) | `griga/body/{__init__,body}.py` (`Body`, `BodyStub`, `ThreadHandle`, `DiskAllocation`) | `BodyStub` — фасад над `ResourceManager` без своей БД/таблиц/состояния/логики квот; `acquire/release/available/pool` делегируют; `supports_threads/supports_disk=False`; `spawn_thread`/`allocate_disk` → `NotImplementedError("… is deferred to Phase 4")`; точки входа `cli.py`/`agent.py` получают ресурсы через `body.acquire`/`body.release`; новых таблиц/DDL нет. `11` §6 |
| 7 | **scope/origin** (P4) | `griga/graph/layers.py` (`default_node_layer`, `default_edge_layer`), `griga/graph/graph.py` (дефолты в `add_node`/`add_edge` после существующей ACL-проверки, её условия не менялись), `griga/perception/materialize.py` (`_ensure_node`/`_new_edge` во всех ветках), `griga/learning/episode.py` (`save_episode` → `user|global` + `inferred`), `griga/learning/reflection.py` (узел рефлексии → `user|global` + `inferred`), `griga/memory/users.py` (USER-узлы `user|global` + `system`; `_merge_node` переносит/нормализует слой ребра), `griga/graph/azbuka.py` (`global` + `system`) | Новые узлы/рёбра никогда не получают NULL `scope`/`origin`; значения — в допустимых множествах CHECK 0.2; ACL/карантин/канон+зеркало/self-путь 0.2 не изменены; `EdgeService` не дублируется; инвариант закрыт тестом + `[pg]` (D-04 0.2). `11` §7 |

**Тесты (P7):** 8 новых файлов `tests/test_0_4_{cli_dialog,relative_time,logs,environment,body,scope_origin,pg_acl,visualization_live}.py` (65 тестов); расширен сканер `tests/test_0_3_no_direct.py` (обратные импорты новых пакетов + runtime-mock через `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`; allowlist не расширялся); точечно обновлена проверка `tests/test_0_3_integration.py` (`resources.release` → `body.release`).

**Документы (P8):** `20-anton-report.md` (файлы, проверки, отклонения, план коммитов), `12-adr-input.md` (вход для ADR; готов, реализацию не блокирует), `21/22` (Даша). Новых таблиц/DDL и новых зависимостей нет.

---

## 2. Приёмка (Даша)

**Итог: ТС-01…ТС-11 — все PASS, дефектов уровня FAIL не найдено.** (Приёмка однократная; `23/24` фикс-циклы не потребовались.)

| ТС | PASS/FAIL | Ключевое доказательство (кратко) |
|---|---|---|
| ТС-01 CLI-диалог | **PASS** | `pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py` → `35 passed`; ручной прогон на временном пользователе `tmp04_dasha_2caec2b2`: `rc=0`, баннер/`/status`/`/help`/`/sessions`/`/history`/`/foo`/строка состояния/«До встречи.», слоты `[1×13]` → `0`, сессия `cli/closed/closed_at`, эпизод `user/inferred` (2 хода), рефлексия 1, JSONL 21 запись; `--text` без строки состояния; легаси `Dialogue` — `Channel.TEST`, `SessionBudget(0,0,0.0,0.0)`, `last_activity_at=None`; все 5 слов выхода → `rc=0` |
| ТС-02 Возврат сессии | **PASS** | Ошибки (закрытая/несуществующая/чужая) → `rc=2`, `sessions_changed=0`; `--resume` без открытой → `rc=2`; resume: слоты `[1×5]` → `0` (второй слот не берётся), `turn_index 2`, эпизод 2 хода, рефлексия 1 (дубля нет); приоритет `--session` над `--resume` (older `closed`, newer `open`, `slots_after=1`); mismatch `EpisodeJournal`/`Dialogue(resume_episode=...)` → `ValueError`; `pytest -m pg` → `7 passed` |
| ТС-03 Визуализация D3 | **PASS** | `pytest tests/test_visualization.py tests/test_m28_admin_visualization.py tests/test_0_4_visualization_live.py` → `29 passed`; `snapshot("live")`: `meta.scope="live"`, `source="dialogue"`, активные `растение/трава` `active=True activation=1.0`, ребро `active=True`; после `set_memory(None)` `active_count=0`; `max_nodes=2`: `node_count=2 total=3 truncated=True` (сортировка по имени), `max_nodes=10`: `truncated=False`; HTTP `?owner_id=live` 200; `index.html data-scope="live"`, `app.js` live/`owner_id`/`meta.source`/`truncated`; `d3.min.js` 280622 байт (локально); `graph_view.py` второй `KnowledgeGraph` не создаёт; новых зависимостей нет |
| ТС-04 Relative time | **PASS** | `pytest tests/test_0_4_relative_time.py tests/test_m19_timeline.py` → `23 passed`; «вчера/сегодня/позавчера/завтра/послезавтра»; «через час» → `13:00` (3600), «через 2 часа»/«30 минут»/«полчаса»/«3 дня»/«неделю»; «в субботу» (24.12) → `2026-12-26`, «в прошлую» → `2026-12-19`, «в следующую» → по правилу, в субботу → сегодня; ISO-приоритет; naive → `ValueError`; концерт: `format_moment` → «26 декабря, суббота, 21:00», `describe_relative` → «вчера»; `FakeTimeProvider`; парсер: событие `date=2026-12-26 time=21:00 date_label=вчера`; прямых часов в `relative_time.py` нет. Ограничение future-tense (Phase 1) зафиксировано, не FAIL |
| ТС-05 JSONL-логи | **PASS** | `pytest tests/test_0_4_logs.py tests/test_m30_2_trace_logger.py` → `17 passed`; `.txt`+`.jsonl` с общим stem; 9 полей, `seq` 1..N, `turn` 1/2, `dt_ms≥0`, `ts` из fake; события хода включая `VERIFIER_RESULT`/`ARBITER`; по умолчанию сырых текстов нет (`text_len`/`text_sha256`; `raw phrase in jsonl: False`), `include_text=true` содержит; усечение 512 с `truncated=true`; логи не в граф (дельта `(0,0,0,0)` с логгером и без); `logger.py` без запрещённых импортов; `.gitignore` `logs/` и `*.jsonl`; конфиг/валидация (`<256`/`<1` → `ValueError`, старые конфиги → дефолты) |
| ТС-06 Environment/BackgroundLoop | **PASS** | `pytest tests/test_0_4_environment.py` → `4 passed`; `isinstance` протоколов; очередь `submit/poll(limit)/poll`; `NoopBackgroundLoop`: `is_running=False`, `tick=LoopReport(0,0,(),False)`, `run_forever` → `NotImplementedError("background loop is deferred to Phase 1/3")`; `threads before/after: 1 1`; запрещённые токены/импорты все False; встройка в CLI/agent, «фон: выкл (Phase 1/3)» в `/status` |
| ТС-07 Body/BodyStub | **PASS** | `pytest tests/test_0_4_body.py tests/test_0_3_resource_manager.py tests/test_0_3_integration.py` → `31 passed`; `isinstance Body True`, делегирование `acquire/release/available/pool` (равный результат `ResourceManager`), `released slots_used: 0`; `supports_* False`; `NotImplementedError` «threads/disk are deferred to Phase 4»; запрещённые токены (`storage/execute/CREATE TABLE`) False; `BodyStub` в `cli.py`/`agent.py`, `body.acquire/release`; `QuotaExceededError` пробрасывается |
| ТС-08 scope/origin + 0.2 | **PASS** | `pytest tests/test_0_4_scope_origin.py tests/test_0_2_*.py` → `59 passed`; все точки таблицы дают ожидаемые слои (личное `user/user`; мировое → `quarantine/user`, ребро `owner_id=None`; legacy ingest `global/legacy`; эпизод/рефлексия `user|global/inferred`; USER-узел `user/system`; `_merge_node` сохраняет слой; азбука `global/system`; `add_node/add_edge` дефолты), violations=[]; ACL-03 `ScopeViolationError`; `migrate_0_2.py --check` → `CHECK OK`, `violations=[]`, `dasha 18/6`; `pytest -m pg` → `7 passed` (без skip) |
| ТС-09 Тесты 0.4 | **PASS** | 8 файлов `test_0_4_*.py` → `65 passed`; `test_0_3_no_direct.py` → `6 passed`, allowlist не расширен; `git diff --stat tests/`: только `test_0_3_integration.py` (6 строк) и `test_0_3_no_direct.py` (+59); старые тесты не удалены/не ослаблены; таблица DoD→тест заполнена (`22` §4) |
| ТС-10 ADR-вход и документы | **PASS** | `12-adr-input.md` заполнен (§1 контекст, §2 восемь решений, §3 таблица 12 строк, §4 12 альтернатив, §5 ограничения, §6 каркас); рекомендация «ADR пишет пользователь» зафиксирована во входе и плане; `10/11/12/13/20/21/22` на месте; `20` содержит файлы/проверки/план коммитов/ограничения; открытые вопросы `10` §16 зафиксированы |
| ТС-11 Регрессия и гигиена | **PASS** | `pytest -q -o addopts=` → `1347 passed, 6 skipped` (6 skip — исторические m46/m47_2/m48 без локальных логов 14–17.12, не 0.4); регрессия `9 passed`, baseline `CHECK OK` (`09b0c2a9…`, baseline-файлы не изменены); pyflakes — только 4 известных; все `--check` 0.1 OK; `migrate_0_2.py --check` OK; `[pg]` `7 passed` (skip нет); SQL-сверка Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, временные удалены, пул `0/16`; git-гигиена соблюдена, коммитов нет |

**Наблюдение приёмки — живая консоль Даши (`22` §2, §6):**
- Найдены процессы `python -m griga chat --user Даша` (PID 15464/15468, старт 15:16:33) в окне PowerShell PID 9032. В окне — старый баннер `Гриша v0.3…` без `/help` и без строки `JSONL:`; `griga/interfaces/cli.py` 0.4 записан в 18:06:42 (позже старта); в `HEAD:griga/interfaces/cli.py` — 0 вхождений `parse_command`/`/status`. Следовательно, процесс работал на коде **до 0.4**, и ввод `/status` в него обработался бы как обычная реплика с возможной записью фактов в граф Даши.
- **Ввод в эту консоль не производился.** 0.4 проверен на временном пользователе Postgres `tmp04_dasha_2caec2b2` (с очисткой) и в pytest `_run_chat(storage=MemoryStorage())`. В профиле Даши выполнен только безопасный прогон 0.4-консоли `/status`/`/history`/`/exit` без ходов (0 ходов; `rc=0`; все поля `/status` включая «фон: выкл (Phase 1/3)»; «История диалога пуста.»; «Гриша: До встречи.»); созданные им строка сессии и строка `user_quotas` удалены (`sessions_after: 0`).
- Графы до/после идентичны: Даша 18/6 (5 `scope=user`, 1 `scope=session`), «пользователь» 200/258, NULL 0/0, три профиля, пул `slots_used=0/16`.

---

## 3. Фактические проверки на финале (сводно из `20` §3 и `22` §3)

- **Полный pytest:** `pytest -q -o addopts=` → **`1347 passed, 6 skipped, 0 failed`** (`12564 warnings`); база до 0.4 — `1281 passed, 6 skipped`; добавлено 66 passed (65 в `tests/test_0_4_*.py` + 1 новый тест сканера).
- **Регрессия 25 реплик и baseline:** `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **`9 passed`**; `capture_regression_baseline.py --check` → `total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0`, **`CHECK OK`**, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline `.json`/`.md` не перезаписывались (`git diff` пуст, sha256 `14-regression-baseline.json` = `2A0E43EA…`).
- **pyflakes `griga scripts`:** новых ошибок нет — только 4 известных `imported but unused` (`forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`).
- **`scripts/migrate_0_2.py --check`:** `{"ok": true, "violations": [], "info": {"events_without_owner": 2407, "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}` + **`CHECK OK`**.
- **Все `--check` 0.1:** `map_llm_traces.py` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956…`; `triage_debt.py` → `CHECK OK: rows=130 sha256=688285b2…`; `collect_dead_code.py` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc2…`; `capture_regression_baseline.py` → `CHECK OK` (см. выше).
- **`[pg]`-тесты:** `pytest -q -o addopts= -m pg` → **`7 passed, 1346 deselected`**, skip нет (новые `test_0_4_pg_acl.py` — 4 теста: CHECK `scope/origin`, частичные уникальные индексы, SQL-фильтры `include_self/include_quarantine`, ACL-запрет записи в general; `[pg]`-smoke в `test_0_4_scope_origin.py`; существующие 0.3).
- **SQL-сверка (до/после прогонов идентична):** Даша — 18 узлов / 6 рёбер (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1), ('user','legacy',4), ('user','user',1)]`); «пользователь» — 200 / 258 (`node_layers [('global','system',1), ('user','legacy',199)]`; рёбра `global/legacy 15`, `global/system 10`, `self/legacy 7`, `session/legacy 1`, `user/legacy 225`); NULL `scope`/`origin` — 0/0; `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`); `sessions_total=0`; `temp_users=0`; пул `slots_used=0/16`. (Примечание: «язык» в `python -m griga users` в `20` показан `[ru]`, в `22` — `[None]` у «пользователь»/«Саша» — расхождение вывода двух отчётов, состав и числа не менялись; на приёмку не влияет.)
- **Git-гигиена:** `HEAD=64d17725a01b…` (`64d1772`), `main`=`origin/main`=`985463ae5493…` (`985463a`), `v0.10.1` — аннотированный тег → `518569c`; `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве и не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не открывался/не цитировался; `logs/` в `.gitignore` (`git status` по `logs/` пуст); новых зависимостей нет (`requirements.txt`/`pyproject.toml` не менялись); коммитов/тегов/веток не создавалось.

---

## 4. Отклонения, решения и ограничения

1. **Конфликт контракта `describe_relative` (§3.3 vs §3.6).** По §3.3 при `|Δ| < 24 ч` — длительность, но обязательный тест §3.6 требует для `moment=2026-12-26 21:00 UTC`, `now=2026-12-27 10:00 UTC` (Δ=13 ч) строку «вчера». Решение Антона: **календарный день приоритетнее длительности** — в пределах одного календарного дня длительность, иначе календарное слово («вчера»/«завтра»/…). Сценарий с концертом выполнен точно: `format_moment` → «26 декабря, суббота, 21:00», `describe_relative` → «вчера». Принято Дашей как решение, не дефект.
2. **`griga/body/body.py` без импорта `Channel`.** Сканер `test_0_3_no_direct.py` запрещает импорт `Channel` вне `griga/session/` и `griga/interfaces/`; allowlist не расширялся, аннотация параметра `channel` в `body.py` заменена на `Any`; сигнатуры вызовов и поведение сохранены.
3. **Точечная правка `tests/test_0_3_integration.py`:** проверка исходников `resources.release` → `body.release` (разрешено контрактом §6; смысл — освобождение слота точкой входа — сохранён); единственная правка старого теста; `test_0_3_no_direct.py` только дополнен (allowlist не менялся).
4. **Длительности без числа.** Обязательные ТС-04 и таблица контракта требуют «через неделю» — регулярка расширена до единиц без числа (кроме «через час»/«через полчаса»).
5. **`origin` рёбер Даши: 4 `legacy` + 2 `user`.** Фактическое состояние БД до 0.4 (4 узла/ребра мигрированы в 0.3 как `user/legacy`); 0.4 данные Даши не менял. Расхождение с ориентиром «`origin=user` у всех рёбер» в `13-dasha-requirements.md` — состояние данных до 0.4; если нужен строгий `origin=user`, это отдельное решение по данным Даши вне 0.4. Граф не изменён (18/6, `scope`: 5 `user` + 1 `session`).
6. **Future-tense парсер — Phase 1.** «Концерт в субботу»/«через час встреча» как будущие факты парсер 0.4 не разбирает (statements пусты); 0.4 даёт механизм `resolve/describe/format`, даты существующих событий (прошедшее время первого лица) и сценарий с концертом через `FakeTimeProvider`. Зафиксировано в `11` §3.6, `12` §2.3/§5, `21`/`22`; не FAIL.
7. **DEBT.** `DEBT-101` (подвисший слот при аварийном завершении; resume не берёт второй слот; reconcile) — остаётся открытым, не в 0.4; `DEBT-107` закрыт частично (структурные логи; метрики — 0.9); `DEBT-015` (TTL/удаление/экспорт личных данных) и `DEBT-014` (критерий перехода рабочая→долговечная память) в 0.4 не входят и не закрывались (отложены на 0.9/приватность), несмотря на маршрутизацию триажа 0.1; `DEBT-104` — логи не в граф (соблюдено).
8. **ADR.** Текст ADR 0.4 пишет **пользователь** (как ADR 0.2/0.3); `12-adr-input.md` — готовый вход/проект, не ADR; реализация и приёмка шли по `11-0-4-contract.md` и отсутствием ADR не блокировались; подмена ADR текстом архитектора/Даши не допускается.
9. **Прочие принятые решения реализации (`20` §4):** `/sessions` — внутренняя обёртка `_LabelledSession`, т.к. `SessionMeta` 0.3 не содержит `status` и `griga/session/*` не менялись; `Dialogue(trace=True)` создаёт `SessionLogger` (`.txt` + `.jsonl`), легаси-путь с явным `trace_logger=TraceLogger` не изменён (`test_m30_2_trace_logger.py` зелёный); `timeutil.find_date_expression` трактует naive `now` из легаси-тестов как UTC.
10. **Открытые вопросы §16 `10-stepa-plan.md`** (авторство ADR; флаги `--resume`/`--session`; семантика «в субботу»; `max_nodes=500`; `include_text=false`; DEBT-015/014; live-`/graph`) — зафиксированы как известные, не блокирующие приёмку; решения по ним зафиксированы в плане/контракте/ADR-входе (п. 1–9 выше).
11. **Уточнение по отчёту Антона:** в `20` §2 `griga/interfaces/cli.py` упомянут среди изменённых, а `git status` показывает и `griga/visualization/static/*`, `griga/dialogue.py`, `griga/learning/episode.py` и др. — всё перечислено в `20` §2; новых таблиц/DDL нет; `git diff --stat` по `griga/storage/schema.sql` пуст.

---

## 5. DoD 0.4 — чек-лист со статусами (`10-stepa-plan.md` §15)

- [x] **CLI-диалог:** цикл, `--text` без изменений; `/status`, `/history [N]`, `/help`, `/sessions`, `/graph`, `/exit` (+ русские слова выхода); строка состояния после хода только интерактивно; сессия через `SessionRegistry` (`register`/`touch`/`close`); возврат `--resume`/`--session` с восстановлением истории из эпизода; легаси `Dialogue` без меты — подтверждено (ТС-01, ТС-02).
- [x] **Визуализация D3:** `griga visualize` и `/graph` в чате; live-срез `owner_id=live`, `set_memory`, `max_nodes`/`truncated`; старые тесты зелёные; без сети/новых зависимостей — подтверждено (ТС-03).
- [x] **Relative time через `TimeProvider`:** `resolve/describe/format` для «вчера», «через час», «в субботу»; концерт «26 декабря, суббота, 21:00» с `FakeTimeProvider`; интеграция с `timeutil`/парсером; прямых часов нет; `test_m19_timeline.py` зелёный — подтверждено (ТС-04).
- [x] **Логи:** `.txt` + JSONL `logs/session_*.jsonl` (schema v1, шаги, тайминги через `clock`, вердикты, счётчики); по умолчанию без сырых текстов (`[logging] include_text=false`); в граф не пишутся; `logs/`/`*.jsonl` в `.gitignore` — подтверждено (ТС-05).
- [x] **`Environment`/`BackgroundLoop`:** интерфейсы + `ManualEnvironment`/`NoopBackgroundLoop`; без потоков/таймеров/сна; встроены в CLI/agent; `/status` «фон: выкл (Phase 1/3)»; `run_forever` → `NotImplementedError` — подтверждено (ТС-06).
- [x] **`Body`:** `Body` Protocol + `BodyStub` — фасад над `ResourceManager` без дублирования/состояния; делегирование `acquire/release/available/pool`; `spawn_thread/allocate_disk` → `NotImplementedError` («Phase 4»); точки входа через `BodyStub` — подтверждено (ТС-07).
- [x] **`scope`/`origin`:** новые узлы/рёбра не NULL во всех точках (materialize, `add_node/add_edge`, episode, рефлексия, users, azbuka, `_merge_node`, legacy ingest); 0.2 ACL/карантин/канон+зеркало/self не сломаны; `migrate_0_2.py --check` OK — подтверждено (ТС-08).
- [x] **Тесты:** новые `tests/test_0_4_*.py` (8 файлов, 65 тестов) + `[pg]` D-04 зелёные; сканер покрывает новые модули (обратные импорты, runtime-mock), allowlist не расширен; 0 старых падений — подтверждено (ТС-09).
- [x] **Регрессия:** полный pytest `1347 passed, 6 skipped, 0 failed`; 25 реплик — `9 passed`, `allowed=25`; `capture_regression_baseline.py --check` → `CHECK OK` (baseline не перезаписан); pyflakes без новых ошибок; все `--check` 0.1 OK; `[pg]` `7 passed` (skip нет) — подтверждено (ТС-11).
- [x] **Даша 18/6, «пользователь» 200/258, три профиля** — не изменены; тестовые записи не попали в их графы; SQL-сверка до/после — подтверждено (ТС-08, ТС-11; наблюдение §2).
- [x] **ADR:** `12-adr-input.md` готов; рекомендация об авторстве зафиксирована; ADR-текст пользователя не подменяется — подтверждено (ТС-10).
- [x] **Гигиена:** только `foundation`; `main`/`origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался; коммитов/пуша исполнителями нет; отчёты `20/21/22` заполнены; `99-final-report.md` — этот файл — подтверждено (ТС-11).

---

## 6. Изменённые/новые файлы и план коммитов

**Новые файлы (рабочее дерево, untracked):**
- `griga/session/relative_time.py`; `griga/environment/{__init__,protocols,stubs}.py`; `griga/body/{__init__,body}.py`; `griga/interfaces/{commands,graph_view}.py`; `griga/graph/layers.py`.
- `tests/test_0_4_{cli_dialog,relative_time,logs,environment,body,scope_origin,pg_acl,visualization_live}.py`.
- `bug-reports/phase0-04/` (00–03, 10–13, 20–22, 99 — этот файл).

**Изменённые файлы:**
- `config.toml`, `griga/config.py` (`[logging]`, `[visualization]`, `LoggingConfig`, `VisualizationConfig`, валидация).
- `griga/logger.py` (`StructuredLogger`, `SessionLogger`; `TraceLogger` не изменён).
- `griga/dialogue.py` (`resume_episode`, `resumed`, восстановление истории, `SessionLogger` при `trace=True`), `griga/learning/episode.py` (`EpisodeJournal(episode=...)`, слой эпизода), `griga/learning/reflection.py` (слой узла рефлексии).
- `griga/perception/timeutil.py` (делегирование в `relative_time`), `griga/perception/materialize.py` (`_ensure_node`/`_new_edge` — слои).
- `griga/graph/graph.py` (дефолты `scope/origin` в `add_node`/`add_edge` после ACL), `griga/graph/azbuka.py`, `griga/memory/users.py` (USER-узлы, `_merge_node`).
- `griga/interfaces/cli.py`, `griga/interfaces/agent.py` (CLI-команды/состояние/возврат, `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`/`SessionLogger`, `format_status`).
- `griga/visualization/server.py`, `griga/visualization/static/{index.html,app.js}`.
- `tests/test_0_3_no_direct.py` (дополнения), `tests/test_0_3_integration.py` (точечная правка `resources.release` → `body.release`).

**План коммитов из `20-anton-report.md` §5 (фактически НЕ выполнены; коммит/пуш — только лид по команде пользователя):**
1. `feat(0.4): relative time resolver and formatter in session package` — `griga/session/relative_time.py`, `griga/perception/timeutil.py`, тесты relative time.
2. `feat(0.4): structured JSONL dialogue logs and logging/visualization config` — `griga/logger.py`, `griga/config.py`, `config.toml`, тесты логов/конфига.
3. `feat(0.4): Environment/BackgroundLoop stubs and Body facade over ResourceManager` — `griga/environment/`, `griga/body/`, встройка в CLI/agent, тесты.
4. `fix(0.4): fill scope/origin on every node/edge creation path` — `griga/graph/layers.py`, `graph.py`, `materialize.py`, `episode.py`, `reflection.py`, `users.py`, `azbuka.py`, тесты scope/origin + `[pg]` D-04.
5. `feat(0.4): CLI dialog commands, state, history restore and session resume` — `commands.py`, `dialogue.py`, `episode.py`, `cli.py`, `agent.py`, тесты CLI.
6. `feat(0.4): live dialogue slice and working-memory highlight in D3 visualizer` — `visualization/server.py`, `static/*`, `graph_view.py`, тесты live-визуализации.
7. `test(0.4): contract invariants, scanner coverage and regression checks` — дополнение `test_0_3_no_direct.py`, правка проверки `test_0_3_integration.py`.
8. `docs(0.4): Anton implementation report` — `bug-reports/phase0-04/20-anton-report.md`.

При фактическом коммите лиду также потребуется включить артефакты `bug-reports/phase0-04/` (в т.ч. `21/22` и этот `99`) и не затронуть 17 удалённых `bug-reports/*.md`, личный txt в `docs/` и `.env`.

---

## 7. Открытые пункты / что дальше

- **ADR 0.4** — текст пишет пользователь на основе `12-adr-input.md` (готов; рекомендуется один ADR на блок или 4 коротких: Body, Environment/BackgroundLoop, логи, relative time); ADR 0.2/0.3 — также за пользователем.
- **Коммиты/пуш 0.4** — лид после приёмки, по команде пользователя (план выше; `main`/`origin/main` не трогать).
- **0.5 (realizer без LLM)** — разблокирован: диалоговое окно, история/возврат, relative time, JSONL-логи, `Dialogue.turn` без изменения контракта, легаси-режим готовы; `Body`/`Environment` — только интерфейсы, 0.5 их не требует.
- **0.6 (`answer_trace`)** — опирается на JSONL-логи (schema v1, расширение полей обратно совместимо) и диалоговое окно.
- **0.9 / отложенное:** `DEBT-101` (reconcile подвисшего слота), `DEBT-015` (TTL/удаление/экспорт личных данных), `DEBT-014` (критерий перехода рабочая→долговечная память), метрики `DEBT-107` (частично закрыт), мёртвый код.
- **Phase 1/3/4 (вне 0.4):** фоновый цикл/когнитивные функции, future-tense парсер («в субботу концерт»), потоки/диск, гормоны, LLM-стилист.

---

## 8. Артефакты блока и ссылки

- `bug-reports/phase0-04/00-source-plan-0.4.md` — исходный план 0.4.
- `bug-reports/phase0-04/10-stepa-plan.md` — архитектурный план (16 решений, задачи P1–P8, риски, DoD, открытые вопросы §16).
- `bug-reports/phase0-04/11-0-4-contract.md` — канонический контракт (CLI/история/возврат, D3 live, relative time, JSONL, `Environment`/`BackgroundLoop`, `Body`, `scope`/`origin`, конфиг, тесты, карта файлов).
- `bug-reports/phase0-04/12-adr-input.md` — вход/проект ADR для пользователя.
- `bug-reports/phase0-04/13-dasha-requirements.md` — требования к сценариям Даши (ТС-01…ТС-11).
- `bug-reports/phase0-04/20-anton-report.md` — отчёт Антона (файлы, фактические проверки, отклонения, план коммитов).
- `bug-reports/phase0-04/21-dasha-scenarios.md` — формальные тест-кейсы приёмки.
- `bug-reports/phase0-04/22-dasha-report.md` — отчёт о приёмке (таблица ТС, доказательства, наблюдения).
- `bug-reports/phase0-04/99-final-report.md` — этот итоговый отчёт (автор — архитектор по решению пользователя).
