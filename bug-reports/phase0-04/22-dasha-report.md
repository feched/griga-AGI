# 22-dasha-report.md — Отчёт Даши о приёмке блока 0.4 «Тело v0»

- **Дата:** 30.12.2026.
- **Ветка:** `foundation`, HEAD `64d1772` (`docs(phase0): overall summary report`); `main`/`origin/main` = `985463a` (не тронуты); тег `v0.10.1` (аннотированный объект `ee36c65e…`) → коммит `518569c` (не тронут).
- **Среда:** Windows, PowerShell, `.\.venv\Scripts\python.exe` 3.10.11, pytest 9.1.1, из корня `H:\GRISHA\griga-v01`.
- **Область:** ТС-01…ТС-11 (`13-dasha-requirements.md`), формальные сценарии — `21-dasha-scenarios.md`.
- **Ограничения соблюдены:** `griga/`, `tests/`, `scripts/`, `docs/` не правились; коммитов/тегов/веток нет; ничего не застейджено; 17 удалённых `bug-reports/*.md` остаются ` D` в рабочем дереве; личный untracked txt в `docs/` не индексировался; `.env` не открывался и не цитировался (загружался только штатным `load_dotenv` внутри кода/скриптов); сырые личные тексты из `logs/` в отчёт не копировались (только пути, схема, счётчики/хэши).
- **Запись/сессии:** все проверки записи — на `MemoryStorage` (pytest/скрипты) и временном пользователе Postgres `tmp04_dasha_2caec2b2` с полной очисткой. В профиле Даши — только безопасный прогон 0.4-консоли `/status`/`/history`/`/exit` без ходов (созданные им строка сессии и строка квоты удалены). Живая консоль Даши (процесс от 15:16:33) работала на коде до 0.4 — см. §2.

## 1. Итоговая таблица

| ТС | PASS/FAIL | Факт | Доказательство (команда/вывод/файл/строка) |
|---|---|---|---|
| ТС-01 CLI-диалог | **PASS** | Цикл, баннер, команды, строка состояния, сохранение/закрытие сессии, `--text`, легаси `Dialogue` — всё подтверждено; живой интерактив 0.4 — на временном пользователе Postgres и MemoryStorage | `pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=` → `35 passed`; ручной прогон `tmp04_dasha_2caec2b2`: `rc=0`, слоты `[1×13]` → после `0`, сессия `cli/closed/closed_at set`, эпизод `user/inferred` (2 хода), рефлексия 1, JSONL 21 запись; `--text`: `rc=0`, только `Гриша: …`, без `[ход`; легаси: `Channel.TEST`, `SessionBudget(0,0,0.0,0.0)`, `last_activity_at=None`; все 5 слов выхода → `rc=0` + «До встречи.» (§3.1) |
| ТС-02 Возврат сессии | **PASS** | `--resume`/`--session`, ошибки `rc=2`, приоритет `--session`, восстановление истории/`turn_index`, без второго слота, эпизод+рефлексия без дубля, `EpisodeJournal`/`mismatch ValueError` — подтверждено; `[pg]` без skip | `pytest tests/test_0_4_cli_dialog.py -q -o addopts=` (в составе 35 passed); ручной PG-прогон (§3.2): closed/missing → `rc=2`, `sessions_changed=0`; `--resume` без открытой → `rc=2`; resume: слоты `[1×5]`, после `0`, `turn_index 2`, эпизод 2 хода, рефлексия 1; `--session older` при двух открытых: older `closed`, newer `open`, `slots_after=1`; `pytest -m pg` → `7 passed` |
| ТС-03 Визуализация D3 | **PASS** | Live-срез, подсветка через `set_memory`, снятие подсветки, `max_nodes`/`truncated`/`total_node_count`, HTTP `owner_id=live`, старые срезы, UI, локальный `d3.min.js`, `/graph` через тот же граф — подтверждено | `pytest tests/test_visualization.py tests/test_m28_admin_visualization.py tests/test_0_4_visualization_live.py -q -o addopts=` → `29 passed`; ручной `snapshot("live")`: `meta={"node_count":3,…, "scope":"live", "source":"dialogue", "truncated":false}`, активные `растение/трава active=True activation=1.0`, ребро `active=True`; после `set_memory(None)` `active_count=0`; `max_nodes=2`: `node_count=2 total=3 truncated=True`, имена `['кофе','растение']`; `max_nodes=10`: `truncated=False`; `index.html data-scope="live"` True, `app.js live/owner_id/meta.source/truncated` True; `d3.min.js` 280622 байт; `graph_view.py` без `KnowledgeGraph(` (§3.3) |
| ТС-04 Relative time | **PASS** | Все относительные дни/длительности/дни недели/ISO/none/naive; «вчера»→`2026-12-26`; «через час»→`13:00`; «в субботу»→`2026-12-26`, в субботу→сегодня, «в следующую»→`2027-01-02`; концерт ровно «26 декабря, суббота, 21:00»; FakeTimeProvider; парсер: событие `date=2026-12-26 time=21:00 date_label=вчера`; прямых часов нет; `test_m19_timeline` зелёный. Ограничение future-tense (Phase 1) зафиксировано в `21` и не является FAIL | `pytest tests/test_0_4_relative_time.py tests/test_m19_timeline.py -q -o addopts=` → `23 passed`; фактический вывод `resolve/describe/format_moment` (§3.4); `direct clock patterns in relative_time.py: []` |
| ТС-05 JSONL-логи | **PASS** | `.txt`+`.jsonl` с общим stem; схема v1 (9 полей), `seq` 1..N, `turn` 1/2, `dt_ms≥0`, `ts` из fake; события хода включая `VERIFIER_RESULT`/`ARBITER`; по умолчанию без сырых текстов (`text_len`/`text_sha256`); `include_text=true` содержит; усечение 512 с `truncated=true`; логи не в граф; `.gitignore`; конфиг/валидация | `pytest tests/test_0_4_logs.py tests/test_m30_2_trace_logger.py -q -o addopts=` → `17 passed`; ручной прогон (§3.5): 15 записей, события `USER_INPUT…FINAL_RESPONSE`, `raw phrase in jsonl: False`, `VERIFIER_RESULT allowed=false reason=hallucination`; принятый ответ: `VERIFIER_RESULT allowed=true` + `ARBITER winner=symbolic coverage 0/0 reason=tie`; CLI JSONL 21 запись, `turn [1,2]`, `raw 'Привет'/'Что такое трава'` отсутствуют; контроль графа: дельта `(0,0,0,0)` с логгером и без; `logger.py forbidden imports: []` |
| ТС-06 Environment/BackgroundLoop | **PASS** | Протоколы, `ManualEnvironment` (очередь/лимит/стоп), `NoopBackgroundLoop` (нулевой `LoopReport`, `NotImplementedError Phase 1/3`), без потоков/сна/сети/импортов, встройка в CLI/agent, `/status` «фон: выкл (Phase 1/3)» | `pytest tests/test_0_4_environment.py -q -o addopts=` → `4 passed`; ручной вывод (§3.6): `tick=LoopReport(ticks=0, processed_events=0, actions=(), stopped=False)`, `threads before/after: 1 1`, все запрещённые токены False; строка «фон: выкл (Phase 1/3)» в `/status` временного пользователя и профиля Даши |
| ТС-07 Body/BodyStub | **PASS** | `Body` Protocol, `BodyStub` делегирует `acquire/release/available/pool` с тем же результатом, `supports_* = False`, `spawn_thread/allocate_disk` → `NotImplementedError Phase 4`, нет собственного состояния/SQL/DDL, встроен в `cli.py`/`agent.py`, `QuotaExceededError` пробрасывается | `pytest tests/test_0_4_body.py tests/test_0_3_resource_manager.py tests/test_0_3_integration.py -q -o addopts=` → `31 passed`; ручной вывод (§3.7): `isinstance Body True`, `resources is True`, `budget slots 1/4`, `released slots_used: 0`, сообщения «threads/disk are deferred to Phase 4»; `body.py forbidden tokens` все False; `test_0_3_integration.py` diff — `resources.release` → `body.release` (обосновано в `20-anton-report.md` §4.3) |
| ТС-08 scope/origin + 0.2 | **PASS** | Все точки дают непустые допустимые слои, инвариант без нарушений; ACL-03 `ScopeViolationError`; 0.2-тесты зелёные; `[pg]` 7 passed (без skip); `migrate_0_2.py --check` CHECK OK; SQL-эталон не изменён | `pytest tests/test_0_4_scope_origin.py tests/test_0_2_*.py -q -o addopts=` → `59 passed`; `pytest -m pg` → `7 passed`; таблица фактов (§3.8); `migrate_0_2.py --check` → `{"ok": true, "violations": [], "info": {… "dasha": {"nodes": 18, "edges": 6}}}` + `CHECK OK` |
| ТС-09 Тесты 0.4 | **PASS** | 8 файлов `tests/test_0_4_*.py` (65 тестов) зелёные; сканер `test_0_3_no_direct.py` 6 passed, allowlist не расширен; новые тесты в `tests/`; старые не удалены/не ослаблены (только точечная правка `test_0_3_integration.py` и дополнения сканера) | `pytest` по 8 файлам → `65 passed, 360 warnings in 6.53s`; `pytest tests/test_0_3_no_direct.py` → `6 passed`; `git diff --stat tests/`: только `test_0_3_integration.py` (6 строк) и `test_0_3_no_direct.py` (+59); таблица DoD→тест (§4) |
| ТС-10 ADR-вход и документы | **PASS** | `12-adr-input.md` заполнен (7 решений, таблица, альтернативы, ограничения, каркас); рекомендация «ADR пишет пользователь» зафиксирована; 0.2/0.3 ADR — пользователь, не блокируют; `10/11/12/13/20` на месте; `20` содержит файлы/проверки/план коммитов/ограничения; открытые вопросы §16 зафиксированы; `21/22` заполнены | Файлы `bug-reports/phase0-04/{10,11,12,13,20,21,22}`; выдержки `12-adr-input.md` §0/§2/§3/§4/§5/§6; `10-stepa-plan.md` §16; `20-anton-report.md` §2–§4 (§5) |
| ТС-11 Регрессия и гигиена | **PASS** | Полный pytest 0 failed; 25 реплик 9 passed; baseline `--check` OK (baseline-файлы не изменены); pyflakes только 4 известных; все `--check` 0.1 OK; `migrate --check` OK; `[pg]` 7 passed (0 skip); SQL-эталон Даша 18/6, «пользователь» 200/258, NULL 0/0, 3 профиля, временные удалены, пул 0/16; git-гигиена соблюдена; коммитов нет | `pytest -q -o addopts=` → `1347 passed, 6 skipped, 12564 warnings in 79.03s` (6 skip — исторические логи m46/m47_2/m48, не 0.4); `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed`; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`; pyflakes — 4 известных; `map_llm_traces/triage_debt/collect_dead_code --check` → CHECK OK; §3.9–3.10 |

**Дефектов (FAIL) не выявлено.** Наблюдения и ограничения — §2.

## 2. Живая консоль Даши и ограничения

1. **Запущенная консоль Даши — на коде до 0.4.** Найдены процессы `python -m griga chat --user Даша` (PID 15464/15468, старт 15:16:33) с окном PowerShell PID 9032 (window 918126; было свёрнуто, после осмотра возвращено в свёрнутое состояние). В окне виден **старый баннер** `Гриша v0.3… Выход: «выход»; рефлексия…` без `/help` и без строки `JSONL:`; `cli.py` 0.4 записан в 18:06:42 (позже старта процесса); в `HEAD:griga/interfaces/cli.py` **0 вхождений** `parse_command`/`/status`. Следовательно, ввод `/status` в эту консоль обработался бы как обычная реплика (`dialogue.turn`) и мог бы записать новые факты/эпизод в граф Даши. **Ввод в неё не производился** — изоляция графа соблюдена.
2. **Что выполнено вместо этого:** (а) полный интерактивный сценарий 0.4 — на временном пользователе Postgres `tmp04_dasha_2caec2b2` (с очисткой) и в pytest `_run_chat(storage=MemoryStorage())`; (б) безопасный запуск 0.4-консоли в профиле Даши `python -m griga chat --user Даша` с подачей `/status`, `/history`, `/exit` (ходов 0): `rc=0`, баннер `Пользователь: Даша`, `session_id 171622ace654494daad1e5d5ffb38283`, `/status` — `канал: cli`, `статус: open`, `старт: 30 декабря, среда, 18:24 (сейчас)`, `ходов в сессии: 0`, `бюджет: слоты лимит 4, использовано 1, свободно 3; диск MB лимит 512.0…`, `последнее намерение: —`, `активные: —`, `логи: …txt, …jsonl`, `фон: выкл (Phase 1/3)`; `/history` → «История диалога пуста.»; «Гриша: До встречи.». Созданные сессия и строка `user_quotas` Даши (до прогона их не было) удалены; `sessions_after: 0`; граф Даши после — `18/6`. Логи прогона: `logs/session_2026-12-30_18-24-14.txt` и `.jsonl` (gitignore; содержимое не копировалось).
3. **Совпадение с эталоном.** Вход и выход SQL-сверки идентичны: Даша 18/6 (5 `scope=user` + 1 `scope=session`; `origin`: 4 `legacy` + 2 `user` — фактическое состояние БД до 0.4, как зафиксировано в `20-anton-report.md` §3.6), «пользователь» 200/258, NULL `scope`/`origin` 0/0, три профиля, сессий 0, пул `slots_used=0/16`, временных пользователей 0.
4. **Ограничение future-tense (парсер 0.4).** «Концерт в субботу»/«через час встреча» как будущие факты парсер 0.4 не разбирает — Phase 1 (`11-0-4-contract.md` §3.6, `12-adr-input.md` §2.3). Это отражено в `21-dasha-scenarios.md` (ТС-04) и не является FAIL.
5. **Расхождение контракта `describe_relative` §3.3 vs §3.6** (описано Антоном, `20-anton-report.md` §4.1): календарный день приоритетнее длительности, поэтому концерт 26.12 21:00 при now 27.12 10:00 даёт «вчера» (обязательный тест §3.6). Тесты и сценарий концерта выполнены точно; фиксируется как принятое решение.
6. **DEBT вне 0.4:** DEBT-101 (подвисший слот при аварийном завершении; resume не берёт второй слот — подтверждено), DEBT-015/DEBT-014 не входят в 0.4 и не закрывались; DEBT-107 закрыт частично. Зафиксировано в `10/12/20`.
7. **6 skipped полного pytest** — исторические регрессионные тесты, требующие локальных логов `session_2026-12-14_19-55-41.txt`, `session_2026-12-16_21-08-32.txt`, `session_2026-12-17_15-07-50.txt` (m46/m47_2/m48), не относятся к 0.4; `[pg]` skip нет.
8. **Служебная заметка по очистке:** в моём временном PG-скрипте после сценария приоритета `--session` (две открытые сессии, одна оставалась открытой) остался 1 слот глобального пула; после удаления временного пользователя слот возвращён штатным `PostgresStorage.release_pool("global", 1, 0.0)` → пул `0/16`. К коду 0.4 отношения не имеет.

## 3. Фактические доказательства

### 3.1 ТС-01/02 — pytest и ручной CLI-прогон

```
pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=
35 passed, 252 warnings in 3.97s
```

Ручной прогон на временном пользователе Postgres `tmp04_dasha_2caec2b2` (`MemoryStorage`-тесты покрывают то же): 
- последовательность: `/history`, `Привет`, `""`, `/status`, `/history`, `/history abc`, `/help`, `/sessions`, `/foo`, `Что такое трава?`, `/history 1`, `/status`, `/exit`;
- `rc=0`; `banner_user=True`, `has Сессия=True`, `has /help hint=True`; `empty_history=True` («История диалога пуста.»); `history_after_turn=True`; `bad_history_arg=True` («Нужно число: /history 10», ход не выполнен); `help_count=1`; `unknown=True` («Неизвестная команда: /foo. /help — список.»); `state_line=True` (`[ход 1 · сессия … · слоты … · активные: …]`); `bye=True` («Гриша: До встречи.»);
- `/status` — присутствуют все поля: `пользователь:`, `язык: ru`, `session_id:`, `канал: cli`, `статус: open`, `старт:`, `ходов в сессии:`, `бюджет: слоты лимит`, `диск MB`, `последнее намерение:`, `активные:`, `логи:`, `.txt`, `.jsonl`, `фон: выкл (Phase 1/3)`;
- слоты во время чата: `[1, 1, …, 1]` (13 замеров), после выхода `0`;
- БД: 1 сессия `channel=cli`, `status=closed`, `closed_at` установлен, `last_activity_at >= started_at`, `budget={"slots_used": 1, "slots_limit": 4, "disk_used_mb": 0.0, "disk_limit_mb": 512.0}`;
- эпизод: 1 узел `('user', 'inferred')` с 2 ходами; рефлексия: 1 узел;
- логи CLI: JSONL 21 запись, `schema=griga.trace.v1`, `session_id` совпадает с сессией, `channel=cli`, события `USER_INPUT, TURN_MODE, PARSER_NODES, PARSER_STATEMENTS, PARSER_MARKERS, GRAPH_APPLIED, ACTIVATION, INTENT, SYMBOLIC_RESPONSE, FINAL_RESPONSE` ×2, `turn=[1,2]`, `seq` 1..21, все 9 полей на месте; сырые `Привет`/`Что такое трава` в `.jsonl` отсутствуют; `.txt`: заголовок «=== ГРИША ТРАССИРОВКА ===» и маркеры `--- [USER_INPUT] ---` и т.п. (21 шаг);
- `--text`: `rc=0`, первая строка `Гриша: …`, `[ход` отсутствует, сессия `closed`, `closed_at` установлен, слоты `0`;
- ошибки: закрытая/несуществующая сессия → `rc=2`, `sessions_changed=0`, `slots=0`; `--resume` без открытой → `rc=2`;
- resume с эпизодом (1 ход): до — `slots=1`, эпизод 1 ход; `rc=0`, «(возобновлена)», id показан, «Вы: привет» в `/history`, «сессия возобновлена», `ходов в сессии: 2`, `[ход 2…`; слоты во время resume `[1,1,1,1,1]`, после `0`; сессия `closed`; эпизод 2 хода; узлов рефлексии по эпизоду — 1;
- приоритет `--session` над `--resume`: две открытые сессии, выбран `older`, после выхода `older=closed`, `newer=open`, `slots_after=1` (слот newer сохранён);
- слова выхода (`выход`, `exit`, `quit`, `пока`, `спать`) — все `rc=0`, «До встречи.»;
- легаси `Dialogue`: `channel: Channel.TEST | budget: SessionBudget(0,0,0.0,0.0) | last_activity_at: None | resumed: False`;
- `pytest -m pg` → `7 passed, 1346 deselected in 1.11s` (без skip).

### 3.2 ТС-02 — повтор (сводка)

`--resume` не берёт второй слот: `observed slots during resume: [1, 1, 1, 1, 1] | slots_after: 0`; тест в `tests/test_0_4_cli_dialog.py::test_run_chat_resume_restores_history_without_second_slot`; `EpisodeJournal` mismatch → `ValueError` (`test_episode_journal_with_ready_episode`), `Dialogue` mismatch → `ValueError("resume_episode mismatch")` (`test_dialogue_resume_episode_restores_history_and_not_activation`).

### 3.3 ТС-03 — `snapshot("live")` до/после `set_memory`

```
before set_memory: meta= {"node_count": 3, "edge_count": 1, "active_count": 0, "scope": "live", "total_node_count": 3, "total_edge_count": 1, "truncated": false}
before nodes: [('кофе', False, 0.0), ('растение', False, 0.0), ('трава', False, 0.0)]
after set_memory: meta= {"node_count": 3, "edge_count": 1, "active_count": 2, "scope": "live", "source": "dialogue", "total_node_count": 3, "total_edge_count": 1, "truncated": false}
after nodes: [('кофе', False, 0.0), ('растение', True, 1.0), ('трава', True, 1.0)]
after edges: [(True, None)]
after set_memory(None): meta= {"… "active_count": 0, "scope": "live", …} active_nodes= []
max_nodes=2: nodes= ['кофе', 'растение'] | meta= {"node_count": 2, "total_node_count": 3, "truncated": true}
max_nodes=10: node_count= 3 truncated= False
index.html data-scope=live: True | view-live: True
app.js live/owner_id/meta.source/truncated: True
graph_view.py creates KnowledgeGraph: False
local d3.min.js exists: True size= 280622
```

HTTP `/api/graph?owner_id=live` → 200, `meta.scope == "live"`, старые срезы и 400 на некорректный UUID — `tests/test_0_4_visualization_live.py::test_http_live_endpoint_and_old_scopes` (в составе 29 passed). `/graph` в чате — `test_run_chat_graph_command_uses_live_visualizer_helper` (в составе 35 passed). Новых зависимостей нет: `git diff --stat -- requirements.txt pyproject.toml` пуст.

### 3.4 ТС-04 — значения relative time

```
resolve('сегодня', 2026-12-24T12:00Z) -> kind=date iso=2026-12-24 label=сегодня delta=0
resolve('вчера', 2026-12-24T12:00Z) -> kind=date iso=2026-12-23 label=вчера delta=-86400
resolve('позавчера', …) -> 2026-12-22; 'завтра' -> 2026-12-25; 'послезавтра' -> 2026-12-26
resolve('через час', 2026-12-30T12:00Z) -> kind=datetime iso=2026-12-30T13:00:00+00:00 delta=3600
resolve('через 2 часа') -> 14:00 (7200); 'через 30 минут' -> 12:30 (1800); 'через полчаса' -> 12:30 (1800)
resolve('через 3 дня') -> 2027-01-02T12:00:00+00:00 (259200); 'через неделю' -> 2027-01-06T12:00:00+00:00 (604800)
resolve('в субботу', 2026-12-24) -> iso=2026-12-26 label=в субботу
resolve('в прошлую субботу', 2026-12-24) -> iso=2026-12-19 label=в прошлую субботу
resolve('в следующую субботу', 2026-12-24) -> iso=2026-12-26 label=в следующую субботу
resolve('в субботу', 2026-12-26 суббота) -> iso=2026-12-26
resolve('в следующую субботу', 2026-12-26 суббота) -> iso=2027-01-02
resolve('в прошлую субботу', 2026-12-26 суббота) -> iso=2026-12-19
ISO priority: RelativeTimeResult(iso='2026-12-01', kind='date', label=None, delta_seconds=None)
none: RelativeTimeResult(iso=None, kind='none', label=None, delta_seconds=None)
naive ValueError: now must be timezone-aware
format_moment concert: '26 декабря, суббота, 21:00'
describe_relative concert: 'вчера'
other year: '26 декабря 2025, пятница, 21:00'
HH:MM leading zero: '5 января, понедельник, 09:05'
describe [сейчас] -> 'сейчас'; [через минуту] -> 'через минуту'; [через час] -> 'через час';
         [вчера] -> 'вчера'; [завтра] -> 'завтра'; [в субботу] -> 'в субботу'; [в прошлую субботу] -> 'в прошлую субботу'
FakeTimeResolver: 2026-12-26 | вчера | 26 декабря, суббота, 21:00
direct clock patterns in relative_time.py: []
timeutil.find_date_expression('я вчера ходил', aware) -> ('2026-12-26', 'вчера')
event node: ходил_2026-12-26_21:00 | date= 2026-12-26 | time= 21:00 | date_label= вчера
```

### 3.5 ТС-05 — JSONL (редактированные поля, без сырых текстов)

```
files: session_2026-12-30_18-22-05.txt | session_2026-12-30_18-22-05.jsonl | same stem: True
txt header: True | [STEP]-маркеры: --- [USER_INPUT] ---, --- [INTENT] ---, --- [FINAL_RESPONSE] ---
jsonl records: 15 | fields: ['channel','data','dt_ms','event','schema','seq','session_id','ts','turn']
schema: ['griga.trace.v1'] | seq: [1..15] | turns: [1] | dt_ms nonzero: False (FakeTime)
events: ['USER_INPUT','TURN_MODE','PARSER_NODES','PARSER_STATEMENTS','PARSER_MARKERS','GRAPH_APPLIED','ACTIVATION','INTENT','SYMBOLIC_RESPONSE','LLM_PROMPT','LLM_MODEL','LLM_RAW_OUTPUT','VERIFIER_RESULT','LLM_REJECTED','FINAL_RESPONSE']
raw phrase in jsonl: False
USER_INPUT data keys: ['text_len','text_sha256'] | sha ok: True
VERIFIER_RESULT (отказ): {"allowed": false, "reason": "hallucination", "message_len": 38, "message_sha256": "ae2199b5…", "violations_count": 1, "violation_codes": ["hallucination"]}
include_text=true raw present: True
truncation len<=512: True | truncated flag: True
logger.py forbidden imports: []
.gitignore logs/ and *.jsonl: True True
repo logs/: 164 sessions (txt 111, jsonl 53); последний .txt содержит «=== ГРИША ТРАССИРОВКА ===»
```

Принятый LLM-ответ (small-talk `привет` → «Привет! Как дела?»): события `… LLM_RAW_OUTPUT, VERIFIER_RESULT, ARBITER, FINAL_RESPONSE`; `VERIFIER_RESULT {"allowed": true, "reason": null, "violations_count": 0, "violation_codes": []}`; `ARBITER {"winner": "symbolic", "coverage_symbolic": 0, "coverage_llm": 0, "reason": "tie"}`; `raw phrase in jsonl: False`.

Логи не в граф: контрольная пара `no-logger` vs `with-logger` на реплике «Привет»: `graph before/after (103,110)->(103,110)` в обоих случаях, дельта `(0,0,0,0)`; фактическая реплика с фактами (с логгером) даёт одинаковые изменения графа, сырого текста в JSONL нет. Конфиг: `LoggingConfig()` (`include_text=False`, `max_event_chars=8192`), `Vis(max_nodes=500)`, `<256`/`<1` → `ValueError`, старые конфиги → дефолты (`test_logging_and_visualization_config_defaults_and_validation` — passed).

### 3.6 ТС-06 — Output

```
isinstance Environment/BackgroundLoop: True True
now == clock.now(): True
poll(limit=1): True | poll(): True | poll(): True
is_running: False | tick: LoopReport(ticks=0, processed_events=0, actions=(), stopped=False) | tick(now): …
is_stopping after request_stop: True
run_forever NotImplementedError: background loop is deferred to Phase 1/3
threads before/after: 1 1
environment forbidden tokens: {'threading.Thread': False, 'time.sleep': False, 'import asyncio': False, 'import socket': False, 'griga.dialogue': False, 'griga.graph': False, 'griga.storage': False}
environment __init__ exports: ['BackgroundLoop','Environment','EnvironmentEvent','LoopReport','ManualEnvironment','NoopBackgroundLoop']
```

### 3.7 ТС-07 — Output

```
isinstance Body: True | resources is: True | supports_threads/disk: False False
budget: SessionBudget(slots_limit=4, slots_used=1, disk_limit_mb=512.0, disk_used_mb=0.0)
available: SessionBudget(slots_limit=4, slots_used=1, …) | pool: SessionBudget(slots_limit=16, slots_used=1, …)
released slots_used: 0
NotImplementedError: threads are deferred to Phase 4
NotImplementedError: disk is deferred to Phase 4
body.py forbidden tokens: {'storage': False, 'execute': False, 'CREATE TABLE': False}
cli/agent BodyStub: True | body.acquire/release: True
cli/agent ManualEnvironment/NoopBackgroundLoop: True | фон: выкл (Phase 1/3): True
```

### 3.8 ТС-08 — таблица «точка → ожидаемый слой → факт»

| Точка | Ожидаемый слой | Факт (тест/ручной скрипт) |
|---|---|---|
| пользовательский диалог: личное | `user/user` | `('user','user')`; violations=[] |
| пользовательский диалог: мировое → карантин | `quarantine/user`, ребро `owner_id=None`, `origin=user` | `('quarantine','user')` по узлам и рёбрам; `owner_id=None` у рёбер; violations=[] |
| `apply_parse(..., owner_id=None)` (legacy ingest) | узлы/рёбра `global/legacy` | `('global','legacy')`; violations=[] |
| `save_episode` (owner / без owner) | `user/inferred` / `global/inferred` | `('user','inferred')` / `('global','inferred')`; violations=[] |
| узел рефлексии | `user/inferred` / `global/inferred` | `('user','inferred')`; violations=[] |
| `UserDirectory.ensure` (USER-узел) | `user/system` | `('user','system')`; violations=[] |
| `_merge_node` (копия ребра) | сохраняет `scope/origin` | `[('user','user')]`; violations=[] |
| `load_azbuka` | `global/system` (узлы и рёбра) | узлы `[('global','system')]`, рёбра `[('global','system')]`; 93/100; violations=[] |
| `add_node/add_edge` без слоя (без owner) | `global/legacy` | `('global','legacy')`, `('global','legacy')`; violations=[] |
| `add_node/add_edge` без слоя (owner) | `user/user` | `('user','user')`, `('user','user')`; violations=[] |
| ACL-03: явная запись `global`+`origin=user` в пользовательском контексте | `ScopeViolationError` | `ScopeViolationError: direct write to general is forbidden; use quarantine/promotion`; `test_0_2_acl` passed (ACL-07 shared не пишется; ACL-06/08 — passed) |

```
migrate_0_2.py --check:
{"ok": true, "violations": [], "info": {"events_without_owner": 2407, "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}
CHECK OK
```

`pytest tests/test_0_4_scope_origin.py tests/test_0_2_acl.py tests/test_0_2_scope_origin.py tests/test_0_2_canon_mirror.py tests/test_0_2_promotion.py tests/test_0_2_self_path.py tests/test_0_2_migration.py tests/test_0_2_debt_260.py -q -o addopts=` → `59 passed`; `pytest -m pg -q -o addopts=` → `7 passed, 1346 deselected in 1.11s` (включая `test_pg_new_node_and_edge_columns_not_null`, `test_pg_checks_scope_origin_on_nodes_and_edges`, индексы/фильтры/ACL).

### 3.9 ТС-11 — регрессия, baseline, pyflakes, `--check`

```
pytest -q -o addopts=
1347 passed, 6 skipped, 12564 warnings in 79.03s
# 6 skipped: test_m46_dialog_regression (2), test_m47_2_dialog_regression (3), test_m48_dialog_regression (1) — отсутствуют локальные логи 14–17.12, не 0.4.

pytest tests/test_m45_dialog_regression.py -o addopts= -q
9 passed, 36 warnings in 3.42s

capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…
# baseline JSON/MD не изменены: git diff по ним пуст; sha256 файла 14-regression-baseline.json = 2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139

pyflakes griga scripts:
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
# только 4 известных, новых нет

map_llm_traces.py --check → CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956…
triage_debt.py --check      → CHECK OK: rows=130 sha256=688285b2…
collect_dead_code.py --check→ CHECK OK: items=90 candidates=27 json_sha256=61af5bc2…
capture_regression_baseline.py --check → CHECK OK (см. выше)
migrate_0_2.py --check      → CHECK OK
```

### 3.10 SQL-сверка до/после (идентична)

```
USERS:
  d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша  [ru]
  a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [None]
  9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша  [None]
users_count: 3
Даша: nodes=18 edges=6
  node_layers: [('user', 'legacy', 18)]
  edge_layers: [('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
пользователь: nodes=200 edges=258
  node_layers: [('global', 'system', 1), ('user', 'legacy', 199)]
  edge_layers: [('global', 'legacy', 15), ('global', 'system', 10),
                ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
sessions_total: 0
temp_users: 0
pool: [{'pool_id': 'global', 'slots_limit': 16, 'slots_used': 0, 'disk_limit_mb': 4096.0, 'disk_used_mb': 0.0}]
```

Проверено до всех прогонов и после (включая после безопасного прогона `/status`/`/history` в профиле Даши и очистки): числа и слои не изменились. `python -m griga users` → три профиля (`пользователь`, `Саша`, `Даша`).

### 3.11 Git-гигиена

```
git rev-parse HEAD main origin/main → 64d17725a01bc45eb7c7f1ddcdbcf930f24e92a3 / 985463ae54930f37b4c214bc2c44ab7726e57c85 / 985463ae54930f37b4c214bc2c44ab7726e57c85
git cat-file -p v0.10.1 → object 518569cc948eecb2db712810f4904e64ea9c5aee, tag v0.10.1
git diff --cached --name-only → пусто (ничего не застейджено)
git status: 17 файлов bug-reports/*.md — ' D' (не в индексе); личный untracked txt в docs/ — '??' (не в индексе);
  изменения 0.4 (config.toml, griga/*, tests/test_0_3_integration.py, tests/test_0_3_no_direct.py) + новые пакеты/модули/тесты 0.4 + bug-reports/phase0-04/ (включая 21/22);
  logs/ в git status отсутствует (.gitignore); новых зависимостей нет; коммитов/тегов/веток Даша не создавала.
```

## 4. ТС-09 — соответствие DoD 0.4 → тесты (все PASS)

| Пункт DoD 0.4 | Файл | Тесты (ключевые) |
|---|---|---|
| CLI-диалог/команды/состояние/история/сессия/возврат/легаси | `tests/test_0_4_cli_dialog.py` | `test_run_chat_interactive_commands_and_session_lifecycle`, `test_run_chat_text_has_no_state_line`, `test_run_chat_bad_session_ids_return_2`, `test_run_chat_resume_restores_history_without_second_slot`, `test_run_chat_session_specific_has_priority_over_resume`, `test_run_chat_graph_command_uses_live_visualizer_helper`, `test_run_chat_quota_exceeded_returns_2`, `test_dialogue_resume_episode_restores_history_and_not_activation`, `test_dialogue_legacy_without_meta_still_works`, `test_episode_journal_with_ready_episode`, `test_select_resume_session_rules`, `test_format_helpers`, `test_format_chat_status_contains_contract_fields`, `test_parse_command_shared_and_reexported`, `test_cli_parser_has_resume_and_session_flags` |
| Визуализация: live/подсветка/лимит/статика/UI | `tests/test_0_4_visualization_live.py` (+ `test_visualization.py`, `test_m28_admin_visualization.py`) | `test_live_slice_returns_visible_graph`, `test_set_memory_highlights_live_slice`, `test_http_live_endpoint_and_old_scopes`, `test_max_nodes_truncates_snapshot`, `test_index_and_app_js_support_live`, `test_open_live_visualizer_starts_background_and_sets_memory`, `test_graph_view_does_not_create_second_graph` |
| Relative time: дни/длительности/дни недели/концерт/FakeTime/парсер | `tests/test_0_4_relative_time.py` (+ `test_m19_timeline.py`) | `test_relative_days`, `test_relative_day_normalizes_case_and_yo`, `test_durations`, `test_weekdays`, `test_weekday_including_today_and_next_week`, `test_iso_date_priority_and_none`, `test_naive_datetime_rejected`, `test_describe_relative_durations_and_days`, `test_format_moment_concert_and_other_year`, `test_concert_contract_scenario`, `test_resolver_uses_fake_clock`, `test_parser_integration_concert_scenario`, `test_relative_time_module_has_no_direct_clocks` |
| JSONL-логи/приватность/не в граф/конфиг | `tests/test_0_4_logs.py` (+ `test_m30_2_trace_logger.py`) | `test_structured_logger_writes_schema_v1`, `test_structured_logger_sanitizes_known_events`, `test_structured_logger_include_text_and_truncation`, `test_session_logger_writes_text_and_jsonl_with_same_stem`, `test_dialogue_writes_jsonl_steps_without_raw_text`, `test_dialogue_include_text_writes_raw_text`, `test_logs_do_not_go_into_graph`, `test_trace_logger_unchanged_and_gitignore`, `test_logging_and_visualization_config_defaults_and_validation` |
| Environment/BackgroundLoop | `tests/test_0_4_environment.py` | `test_manual_environment_protocol_and_queue`, `test_noop_background_loop_does_nothing`, `test_environment_hat_no_threads_timers_or_network`, `test_environment_is_wired_into_entry_points` |
| Body/BodyStub | `tests/test_0_4_body.py` (+ `test_0_3_resource_manager.py`, `test_0_3_integration.py`) | `test_body_stub_protocol_and_delegation`, `test_body_stub_threads_and_disk_not_implemented`, `test_body_stub_propagates_quota_exceeded`, `test_body_stub_has_no_storage_or_ddl`, `test_body_stub_wired_into_entry_points` |
| scope/origin + 0.2 + `[pg]` | `tests/test_0_4_scope_origin.py`, `tests/test_0_4_pg_acl.py` (+ `test_0_2_*`) | `test_user_dialogue_and_quarantine_layers`, `test_legacy_ingest_layers`, `test_episode_and_reflection_layers`, `test_user_directory_and_merge_edge_layers`, `test_azbuka_layers`, `test_graph_add_node_and_edge_defaults`, `test_scope_origin_module_helpers`, `test_pg_new_node_and_edge_columns_not_null`; `test_pg_checks_scope_origin_on_nodes_and_edges`, `test_pg_partial_unique_indexes_exist_and_work`, `test_pg_sql_filters_self_and_quarantine`, `test_pg_acl_forbids_direct_general_write` |
| Сканер без расширения allowlist | `tests/test_0_3_no_direct.py` | `test_0_4_new_packages_have_no_upward_imports`, runtime-mock через `BodyStub`/`ManualEnvironment`/`NoopBackgroundLoop`; всего 6 passed; diff — только добавления |

Итог: `pytest` по всем 8 файлам `test_0_4_*.py` → **65 passed**; `test_0_3_no_direct.py` → **6 passed**; новые тесты — в `tests/` (8 файлов), в `scripts/` новых нет; старые тесты не удалялись; единственная правка старого теста — `tests/test_0_3_integration.py` (`resources.release` → `body.release`, смысл сохранён; обоснование в `20-anton-report.md` §4.3).

## 5. ТС-10 — документы и ADR-вход

- `12-adr-input.md` заполнен: §1 контекст; §2 решения по 8 темам (CLI-диалог и возврат; D3 live-срез/подсветка/`max_nodes`; relative time с ограничением future-tense; JSONL/приватность/не в граф; `Environment`/`BackgroundLoop`; `Body` vs `ResourceManager`; `scope`/`origin`; конфиг/совместимость); §3 таблица «кто заполняет/читает/при отсутствии» (12 строк); §4 отклонённые альтернативы (12); §5 последствия/ограничения; §6 каркас ADR.
- Авторство ADR: в шапке и §2/§0 плана явно — **рекомендация: ADR пишет пользователь** (как 0.2/0.3); `12-adr-input.md` — вход/проект, не ADR; реализация и приёмка идут по контракту `11-0-4-contract.md` и **не блокируются** отсутствием текста ADR; подмена ADR текстом архитектора/Даши не допускается. ADR по ACL (0.2) и контракту сессии (0.3) — также пользователь.
- Документы блока: `10-stepa-plan.md`, `11-0-4-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md` — на месте.
- `20-anton-report.md` содержит: новые/изменённые файлы (§2), фактический вывод всех проверок (§3: pytest 1347/6, регрессия 9, baseline CHECK OK, pyflakes 4, migrate CHECK OK, 0.1 `--check`, `[pg]` 7 passed, SQL-сверка, git), отклонения/решения/ограничения (§4: DEBT-101 resume, парсер future-tense Phase 1, DEBT-015/014 вне 0.4, `[pg]` без skip, `_LabelledSession`, логи, правка `test_0_3_integration.py`), план коммитов (§5, не выполнены).
- Открытые вопросы `10-stepa-plan.md` §16 зафиксированы как известные и не блокирующие приёмку (авторство ADR, флаги возврата `--resume`/`--session`, семантика «в субботу», `max_nodes=500`, `include_text=false`, DEBT-015/014, live-`/graph`).

## 6. Дефекты

**Дефектов уровня FAIL не найдено.** Все ТС-01…ТС-11 — PASS с воспроизводимым доказательством.

Наблюдения/ограничения (не дефекты кода 0.4, учтены в приёмке):
1. Живая консоль Даши запущена до появления кода 0.4 (15:16:33 vs `cli.py` 18:06:42; старый баннер, нет `/help`/`/status`/JSONL). Ввод в неё не выполнялся во избежание записи фактов в граф Даши; сценарии 0.4 выполнены через временного пользователя/`MemoryStorage` и безопасный `/status`/`/history` в профиле Даши (§2).
2. `describe_relative`: календарный день приоритетнее длительности (решение Антона для обязательного теста концерта `вчера`; `20-anton-report.md` §4.1).
3. Future-tense события («концерт в субботу», «через час встреча») парсером 0.4 не разбираются — Phase 1 (`12-adr-input.md` §2.3; ТС-04 п.6).
4. `origin` рёбер Даши: 4 `legacy` + 2 `user` (существующее состояние БД до 0.4; `scope`: 5 `user` + 1 `session` по эталону; `20-anton-report.md` §3.6).
5. DEBT-101/DEBT-015/DEBT-014 вне 0.4; DEBT-107 закрыт частично.

## 7. Подтверждение изменённости/неизменности

- **Графы:** Даша — 18 узлов / 6 рёбер (5 `scope=user`, 1 `scope=session`; `origin`: 4 `legacy` + 2 `user`), «пользователь» — 200 узлов / 258 рёбер, NULL `scope`/`origin` — 0/0, три профиля (`пользователь`, `Саша`, `Даша`), временных пользователей/сессий нет, `sessions_total=0`, пул `slots_used=0/16` — **до и после всех прогонов идентично** (SQL-сверка §3.10).
- **Изоляция Даши:** в её профиль не добавлено ни одного факта/хода; безопасный прогон `/status`/`/history`/`/exit` (0 ходов) не изменил граф; созданные им сессия/квота удалены.
- **Репозиторий:** `HEAD=64d1772`, `main`/`origin/main=985463a`, тег `v0.10.1` → `518569c`; коммитов/тегов/веток Даша не создавала; индекс пуст; 17 удалённых `bug-reports/*.md` — ` D` не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не открывался/не цитировался; `logs/` в `.gitignore`, `git status` по `logs/` пуст.
- **Записаны только:** `bug-reports/phase0-04/21-dasha-scenarios.md` и `bug-reports/phase0-04/22-dasha-report.md` (untracked, не застейджены).
- **Код 0.4 не исправлялся** (по условию; дефектов нет).
