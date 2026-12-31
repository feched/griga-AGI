# 21-dasha-scenarios.md — Формальные тест-кейсы приёмки блока 0.4 «Тело v0»

**Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `64d1772` (`main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`).
**Роль:** Даша, тестировщик Griga AGI. **Основание:** `13-dasha-requirements.md` (ТС-01…ТС-11), `11-0-4-contract.md`, `10-stepa-plan.md`, `12-adr-input.md`, `20-anton-report.md`.

## Общие правила приёмки (действуют для всех ТС)

- **Изоляция графа.** Профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) — эталон на входе и выходе: **18 узлов / 6 рёбер** (5 рёбер `scope=user`, 1 `scope=session`; фактически `origin`: 4 `legacy` + 2 `user` — состояние БД до 0.4), NULL `scope`/`origin` — 0/0. «пользователь» (`id=a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200/258**. Три профиля: `пользователь`, `Саша`, `Даша`. Временных пользователей/сессий после проверок нет.
- **Где выполняются проверки.** Запись, сессии, квоты, новые факты — только на `MemoryStorage` (pytest/скрипты), временных пользователях Postgres (`tmp04…`) с очисткой. В графе Даши — только безопасные чтения: `/status`, `/history` без ходов (или SQL-чтение). Живой интерактивный сценарий — через запущенную консоль Даши, если она исполняет код 0.4; если консоль недоступна или запущена на старом коде — зафиксировать и выполнить через временного пользователя/`MemoryStorage` + безопасный `/status`/`/history` в профиле Даши с очисткой.
- **Запуск:** PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`.
- **Ограничения:** не править `griga/`, `tests/`, `scripts/`, `docs/`; не создавать коммиты/теги/ветки; не стейджить; не трогать 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `main`/`origin/main`, тег `v0.10.1`; `.env` не читать и не цитировать; не копировать в отчёт сырые личные тексты из `logs/` (только пути, схема, счётчики/хэши).
- **Критерий PASS/FAIL:** PASS — только при полном выполнении всех пунктов ТС с воспроизводимым доказательством. Частичное выполнение = FAIL. `skip` `[pg]` при недоступной БД = непроверенное (не PASS).

---

## ТС-01. CLI как диалоговое окно: цикл, команды, состояние, история

**Цель.** Убедиться, что `griga chat` работает как диалоговое окно 0.4: цикл «реплика → ответ → ввод», слэш-команды, строка состояния, сохранение/закрытие сессии, `--text` без изменений, легаси `Dialogue`.

**Предусловия.** Ветка `foundation`, HEAD `64d1772` + рабочее дерево 0.4; PostgreSQL доступна; для интерактивного прогона — временный пользователь `tmp04…` или `MemoryStorage`; профиль Даши не получает ходов.

**Данные.** Временный пользователь; реплики теста (`Привет`, вопрос о факте); последовательность команд `/history`, `/status`, `/help`, `/sessions`, `/foo`, `/history abc`, `/exit`; слова выхода `выход/exit/quit/пока/спать`.

**Шаги.**
1. Запустить `python -m griga chat --user <временный>` с подачей строк (или `_run_chat(storage=MemoryStorage())` с подменённым `input`): пустая строка, реплика, `/status`, `/history`, `/help`, `/sessions`, `/foo`, `/history abc`, `/history 1`, `/exit`.
2. Проверить баннер: пользователь, `session_id`, подсказка `/help`; цикл: ответ `Гриша: …` и возврат к вводу; пустая строка игнорируется; `/exit` и каждое слово выхода печатают «До встречи.», `rc=0`.
3. Проверить `/status`: пользователь, язык, `session_id`, канал `cli`, статус `open`, время старта (`format_moment`/относительное), число ходов, бюджет (слоты лимит/использовано/свободно, диск MB), последнее намерение, активные top-k, пути `.txt` и `.jsonl`, «фон: выкл (Phase 1/3)».
4. Проверить `/history [N]`: пустая история → «История диалога пуста.»; после ходов видит пары «Вы: … / Гриша: …», `N` ограничивает выдачу; нечисловой аргумент → подсказка, ход не выполняется; `/help` — список команд; `/foo` → «Неизвестная команда: /foo. /help — список.», ход не выполняется, сессия не меняется.
5. Проверить строку состояния после хода в интерактивном режиме (`[ход N · сессия … · слоты … · активные: …]`) и её отсутствие в `--text`.
6. Проверить сессию в БД (`MemoryStorage.sessions`/таблица `sessions`): `channel='cli'`, `status='open'` на старте, `last_activity_at` обновлён после хода, после выхода `status='closed'`, `closed_at` установлен, `user_quotas.slots_used` вернулся к 0.
7. Проверить `python -m griga chat --user <временный> --text "…"`: один ход, только `Гриша: …` (и прежняя заметка о конфликте), без строки состояния, `rc=0`, сессия закрыта, слот освобождён.
8. Проверить легаси `Dialogue(graph, cfg)` без `session_meta`/`resume_episode`: `Channel.TEST`, нулевой бюджет, `last_activity_at=None`; `pytest tests/test_cli.py tests/test_agent_cli.py` зелёные.

**Ожидаемый результат.** Все пункты 1–8 выполнены; вывод соответствует контракту `11-0-4-contract.md` §1.

**Доказательство.** `pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=`; фактический вывод интерактивного прогона (временный пользователь и/или MemoryStorage) с баннером, `/status`, `/history`, строкой состояния; SQL/память-выборка `sessions`/`user_quotas`; smoke `--text`; вывод легаси-проверки.

**Критерий PASS/FAIL.** PASS — все пункты 1–8 подтверждены воспроизводимо; FAIL — любой пункт не выполнен/не подтверждён.

---

## ТС-02. Возврат сессии (`--resume` / `--session`) и восстановление истории

**Цель.** Проверить возобновление открытой CLI-сессии, приоритет `--session`, отсутствие повторного списания слота, восстановление истории/эпизода, обработку ошибок и `EpisodeJournal`/`Dialogue(resume_episode=...)`.

**Предусловия.** Код 0.4; `MemoryStorage`-тесты и временный пользователь Postgres с очисткой; открытая CLI-сессия с эпизодом (1 ход) для временного пользователя; две открытые сессии для проверки приоритета.

**Данные.** Закрытая/несуществующая/чужая/agent-сессия; открытая CLI-сессия с сохранённым эпизодом; флаги `--resume`, `--session <id>`; `EpisodeJournal(session_id, episode=...)`; `Dialogue(..., resume_episode=...)` с чужим `session_id`.

**Шаги.**
1. Создать сессию, 1–2 хода, выйти (сессия `closed`). Запустить `chat --user U --session <id>` для закрытой/несуществующей/чужой/agent-сессии: сообщение, `rc=2`, диалог не создаётся, новых сессий/списаний нет.
2. Создать открытую CLI-сессию того же пользователя (и вторую открытую для приоритета). Запустить `chat --user U --resume`: выбирается последняя открытая CLI-сессия этого пользователя (не чужая, не agent); печатается «(возобновлена)»/id. Запустить `chat --user U --resume --session <старый id>`: возобновляется конкретная (`--session` приоритетнее `--resume`).
3. При возврате: `slots_used` не растёт (1 до и во время, 0 после выхода — второй слот не берётся); `/history` показывает сохранённые реплики; `turn_index` продолжается (N+1); новый ход добавляется в тот же эпизод; закрытие сохраняет эпизод со старыми+новыми ходами; повторная рефлексия не создаёт дубль (один узел `рефлексия_<episode_id>`); активация прошлых ходов не восстанавливается (`session_history`/`activation_state` пусты).
4. Проверить `EpisodeJournal(episode=...)`/`Dialogue(resume_episode=...)`: несовпадение `session_id` → `ValueError("resume_episode mismatch")`; без `resume_episode` поведение 0.3 не меняется.
5. Найти в `tests/test_0_4_cli_dialog.py` тест «resume не берёт второй слот»; прогнать `[pg]`-smoke на временном пользователе (очистка после).

**Ожидаемый результат.** Все пункты 1–5 выполнены; ошибочные id → `rc=2` без побочных эффектов; resume без второго слота; история/эпизод восстановлены и продолжены; дубль рефлексии отсутствует.

**Доказательство.** `pytest tests/test_0_4_cli_dialog.py -q -o addopts=`, `pytest -m pg -q -o addopts=`; фактический вывод return-прогона (slots до/во время/после, history, turn_index, эпизод, рефлексия); SQL-выборка `sessions`/узлов эпизода временного пользователя; фиксация отсутствия skip `[pg]`.

**Критерий PASS/FAIL.** PASS — пункты 1–5 выполнены полностью (включая `[pg]` без skip); FAIL — любой пункт не выполнен или `[pg]` пропущен.

---

## ТС-03. Визуализация D3: активный срез, подсветка, лимит, офлайн

**Цель.** Проверить live-срез `owner_id=live`, подсветку активации через `set_memory`, лимит `[visualization] max_nodes`/`truncated`, статику без сети, UI и `/graph` в чате.

**Предусловия.** Код 0.4; `MemoryStorage`-граф с глобальными и пользовательским узлами и ребром; тестовый `Config` с `max_nodes=50`/`2`/`10`; HTTP через `VisualizerServer.start_background()`.

**Данные.** Узлы «трава» (`global/system`), «растение» (`global/system`), «кофе» (`user/user`), ребро `is_a` `global/system`; `WorkingMemory` от `Spreader.activate([трава])`; `max_nodes=2` и `10`; файлы `static/index.html`, `static/app.js`, `static/vendor/d3.min.js`.

**Шаги.**
1. `pytest tests/test_visualization.py tests/test_m28_admin_visualization.py tests/test_0_4_visualization_live.py -q -o addopts=`.
2. `snapshot("live")`: узлы видимого среза (global+user+session), `meta.scope == "live"`.
3. `set_memory(memory)` → в `snapshot("live").to_dict()`: активные узлы `active=true`, `activation > 0`, активное ребро `active=true`, `meta.source == "dialogue"`, `meta.active_count > 0`; после `set_memory(None)` подсветка снята.
4. HTTP `GET /api/graph?owner_id=live` → 200, `meta.scope == "live"`; старые срезы (`global`, `self`, UUID) работают; некорректный UUID → 400.
5. `max_nodes=2` при 3 узлах → в снимке ≤2 узлов (сортировка по имени), `meta.truncated == true`, `meta.total_node_count == 3`, `meta.node_count == 2`; при `max_nodes=10` → `truncated == false`, `node_count == 3`.
6. `/graph` в чате: `_run_chat` вызывает `open_live_visualizer` (тест с подменой), URL содержит `owner_id=live`; фоновый сервер стартует и получает память после хода; при повторном открытии переиспользуется слушающий health; `graph_view.py` не создаёт второй `KnowledgeGraph`.
7. UI: `index.html` содержит `data-scope="live"`/`view-live`; `app.js` обрабатывает `live`, читает `owner_id` из URL, показывает `meta.source`/`truncated`; `vendor/d3.min.js` локальный (>1000 байт); новых зависимостей нет (`git diff` по `requirements.txt`/`pyproject.toml` пуст).

**Ожидаемый результат.** Все пункты 1–7 выполнены; live-срез и подсветка работают; лимит/truncated корректны; сеть не используется; старые тесты визуализации зелёные.

**Доказательство.** Вывод pytest (29 passed); JSON-фрагмент `snapshot("live")`/`/api/graph?owner_id=live` до/после `set_memory` (meta, имена/active/activation, без личных текстов); размер `d3.min.js`; фрагменты `index.html`/`app.js`; тест `/graph`.

**Критерий PASS/FAIL.** PASS — все пункты 1–7 подтверждены; FAIL — любой пункт не выполнен.

---

## ТС-04. Relative time через `TimeProvider`: «вчера», «через час», «в субботу», концерт

**Цель.** Проверить `resolve_relative`/`describe_relative`/`format_moment`/`RelativeTimeResolver`, `FakeTimeProvider`, интеграцию с `timeutil`/парсером, сценарий с концертом и отсутствие прямых часов.

**Предусловия.** Код 0.4; aware UTC `now`; `PerceptionParser(cfg, clock=fake.now)`; `Config(perception=PerceptionConfig(use_syntax=False))`.

**Данные.**
- `now=2026-12-24 12:00 UTC` (четверг): «сегодня/вчера/позавчера/завтра/послезавтра» → `2026-12-24/23/22/25/26`, `kind="date"`, нормализованные `label` без ё.
- `base=2026-12-30 12:00 UTC`: «через час» → `2026-12-30T13:00:00+00:00` (3600), «через 2 часа» (7200), «через 30 минут» (1800), «через полчаса» (1800), «через 3 дня» (259200), «через неделю» (604800).
- Дни недели при `2026-12-24`: «в субботу» → `2026-12-26`; «в прошлую субботу» → `2026-12-19`; «в следующую субботу» → `2026-12-26`. При `now=2026-12-26` (суббота): «в субботу» → `2026-12-26` (сегодня), «в следующую субботу» → `2027-01-02`, «в прошлую субботу» → `2026-12-19`.
- ISO `2026-12-01` приоритетнее «вчера»; невалидная/несогласованная → `kind="none"`; naive `now`/`moment` → `ValueError`.
- Концерт: `moment=2026-12-26 21:00 UTC`, `now=2026-12-27 10:00 UTC` → `format_moment == "26 декабря, суббота, 21:00"`, `describe_relative == "вчера"`; другой год → с годом; `HH:MM` с ведущим нулём (`5 января, понедельник, 09:05`).
- `describe_relative`: «сейчас», «через минуту», «через час», «вчера», «завтра», «в субботу», «в прошлую субботу». `FakeTimeProvider`: `RelativeTimeResolver(fake)` использует fake.
- Парсер: «я вчера ходил на концерт в 21:00» при `fake=2026-12-27 10:00 UTC` → событие/узел с `date="2026-12-26"`, `time="21:00"`, `date_label="вчера"`.
- **Ограничение (фиксируется, не FAIL):** «концерт в субботу»/«через час встреча» как будущие факты парсер 0.4 не разбирает — это Phase 1 (`11-0-4-contract.md` §3.6, `12-adr-input.md` §2.3). ТС проверяет механизм/формат/даты существующих событий.

**Шаги.** Выполнить сценарии из данных через функции модуля и парсер; прогнать тесты; grep/сканер прямых часов в `relative_time.py`; проверить `timeutil.find_date_expression` и `test_m19_timeline.py`.

**Ожидаемый результат.** Все значения совпадают; концерт ровно «26 декабря, суббота, 21:00»; событие парсера с `date/time/date_label`; прямых `datetime.now()`/`time.time()`/`date.today()` нет; `test_m19_timeline.py` зелёный.

**Доказательство.** `pytest tests/test_0_4_relative_time.py tests/test_m19_timeline.py -q -o addopts=` (23 passed); фактический вывод `resolve/describe/format_moment` и метаданных узла события; список прямых паттернов (пусто).

**Критерий PASS/FAIL.** PASS — все пункты (кроме явно ограниченного Phase 1 future-tense) подтверждены; FAIL — любое расхождение даты/формата/метки или наличие прямых часов.

---

## ТС-05. Структурированный лог JSONL + текстовый трейс; не в граф; приватность

**Цель.** Проверить `SessionLogger`/`StructuredLogger` (JSONL schema v1, шаги/вердикты/тайминги), текстовый `.txt`-трейс, приватность по умолчанию, `include_text=true`, усечение, «логи не в граф», `.gitignore`, конфиг `[logging]`.

**Предусловия.** Код 0.4; `tmp_path` для логгеров; `Dialogue` с `FakeStylist` (принятый и отклонённый ответ); `FakeTimeProvider`; `logs/` в репозитории только для чтения списка/схемы (сырые личные тексты не копировать).

**Данные.** `SessionLogger(log_dir, clock=fake, session_id, channel="cli")`; фраза с уникальной подстрокой (`секретный вопрос про траву` / `уникальная реплика для проверки`); `_FakeStylist` с разрешённым ответом small-talk и с отклонённым фактом; `include_text=true`; `max_event_chars=512`; `max_event_chars=100` (валидация); старый конфиг без секции `[logging]`.

**Шаги.**
1. `Dialogue(trace_logger=SessionLogger(...))` → в каталоге оба файла `session_<ts>.txt` и `session_<ts>.jsonl` с общим stem; `.txt` начинается с «=== ГРИША ТРАССИРОВКА ===», шаги в `--- [STEP_NAME] ---`.
2. Каждая строка `.jsonl` — валидный JSON с полями `schema="griga.trace.v1"`, `seq` (1..N), `ts` (ISO aware; у FakeTime — ровно fake), `session_id`, `channel`, `turn` (1 на `USER_INPUT`, все события хода с текущим номером), `event` (верхний регистр), `dt_ms` (≥0; на FakeTime 0), `data` (объект).
3. События хода: `USER_INPUT`, `PARSER_NODES`, `PARSER_STATEMENTS`, `GRAPH_APPLIED`, `ACTIVATION`, `INTENT`, `SYMBOLIC_RESPONSE`, `LLM_PROMPT`, `LLM_RAW_OUTPUT`, `VERIFIER_RESULT` (`allowed`, `reason`, `violations_count`/коды; при отказе `allowed=false` + `reason`), `ARBITER` (`winner`, `coverage_symbolic`, `coverage_llm`, `reason`), `FINAL_RESPONSE`; в данных парсера/активации — счётчики/типы/активации без имён/лемм; текстовые данные — `text_len`/`text_sha256`.
4. По умолчанию (`include_text=false`) сырой фразы нет в `.jsonl`, вместо неё `text_len`/`text_sha256`; при `include_text=true` фраза присутствует; `max_event_chars` усекает строку с `truncated=true`.
5. Логи не в граф: контрольная пара «Dialogue без логгера vs с логгером» на одинаковой реплике даёт одинаковое изменение узлов/рёбер (и 0 для small-talk); `griga/logger.py` не содержит импортов `griga.storage`/`griga.graph`/`griga.dialogue`; `test_m30_2_trace_logger.py` зелёный.
6. `.gitignore` содержит `logs/` и `*.jsonl`; `git status --porcelain logs/` пуст; в отчёт не копировать сырые тексты.
7. Конфиг: `load_config()` → `include_text=False`, `max_event_chars=8192`; невалидный `<256` → `ValueError`; старые конфиги без секции → дефолты; `[visualization] max_nodes=500`, `<1` → `ValueError`.

**Ожидаемый результат.** Пункты 1–7 выполнены; схема/тайминги/вердикты соответствуют `11-0-4-contract.md` §4; приватность соблюдена; логи не попадают в граф.

**Доказательство.** `pytest tests/test_0_4_logs.py tests/test_m30_2_trace_logger.py -q -o addopts=` (17 passed); фрагмент JSONL с отредактированными полями (без личных текстов); список файлов `logs/` (пути/счётчики); контрольная пара графа; фрагмент `.gitignore`; конфиг-тесты.

**Критерий PASS/FAIL.** PASS — все пункты 1–7 подтверждены; FAIL — отсутствие события/поля, сырой текст по умолчанию, рост графа из-за логов или нарушение конфига.

---

## ТС-06. `Environment` / `BackgroundLoop` — заглушки без фонового цикла

**Цель.** Проверить протоколы и заглушки `ManualEnvironment`/`NoopBackgroundLoop`, отсутствие потоков/таймеров/сна/сети, встройку в CLI/agent и строку `/status`.

**Предусловия.** Код 0.4; `FakeTimeProvider`; `MemoryStorage`; исходники `griga/environment/*`, `griga/interfaces/{cli,agent}.py`.

**Данные.** `EnvironmentEvent(kind, payload, at)`; `ManualEnvironment(clock)`; `NoopBackgroundLoop(env)`; события `message`/`timer`; `threading.active_count()`.

**Шаги.**
1. `isinstance(env, Environment)`, `isinstance(loop, BackgroundLoop)`; `env.clock is clock`, `env.now() == clock.now()`; `submit` двух событий; `poll(limit=1)` → первое, `poll()` → второе, `poll()` → пусто; `request_stop()` → `is_stopping() is True`.
2. `NoopBackgroundLoop`: `environment is env`; `is_running is False`; `tick()`/`tick(now=...)` → `LoopReport(ticks=0, processed_events=0, actions=(), stopped=False)` и не забирает события из очереди; `request_stop()` — no-op; `run_forever(max_ticks=1)` → `NotImplementedError` с текстом про `Phase 1/3`.
3. `threading.active_count()` до/после `tick()` не растёт; в исходниках пакета нет `threading.Thread`, `time.sleep`, `import asyncio`, `import socket`; нет импортов `griga.dialogue/graph/storage/learning/perception/thinking`.
4. В `cli.py` и `agent.py` есть `ManualEnvironment`/`NoopBackgroundLoop`, фоновый цикл не запускается, `/status` содержит «фон: выкл (Phase 1/3)».

**Ожидаемый результат.** Пункты 1–4 выполнены.

**Доказательство.** `pytest tests/test_0_4_environment.py -q -o addopts=` (4 passed); фактический вывод `tick()`/`run_forever`; `threading.active_count` до/после; результаты grep запрещённых токенов (все False); строка «фон: выкл (Phase 1/3)» из `/status` временного пользователя/профиля Даши.

**Критерий PASS/FAIL.** PASS — все пункты 1–4 подтверждены; FAIL — любой пункт не выполнен.

---

## ТС-07. `Body` — заглушка-фасад над `ResourceManager` (без потоков/диска)

**Цель.** Проверить `Body` Protocol и `BodyStub`: делегирование `ResourceManager`, `supports_threads/supports_disk=False`, `NotImplementedError` для потоков/диска, отсутствие собственного состояния/SQL/DDL, встройку в точки входа.

**Предусловия.** Код 0.4; `MemoryStorage` + `FakeTimeProvider`; `Config` с дефолтными квотами и с `default_slots_limit=1` для `QuotaExceededError`; исходники `griga/body/body.py`, `cli.py`, `agent.py`.

**Данные.** Два независимых `MemoryStorage` с одинаковым owner; `ResourceManager` vs `BodyStub`; `acquire(owner, Channel.CLI, slots=1)`, `release(owner, slots=1, disk_mb=0)`, `available`, `pool`; `spawn_thread`, `allocate_disk`; исходники.

**Шаги.**
1. `isinstance(body, Body)`; `body.resources is resources`; `body.environment is env`; `supports_threads is False`, `supports_disk is False`.
2. `BodyStub.acquire/release/available/pool` дают те же `SessionBudget`/изменения счётчиков, что и прямой `ResourceManager` (сравнение двух хранилищ); после `release` `slots_used == 0`; при исчерпании квоты `BodyStub` пробрасывает `QuotaExceededError`.
3. `spawn_thread(owner, name="t")` → `NotImplementedError` с «Phase 4»; `allocate_disk(owner, mb=10.0)` → `NotImplementedError` с «Phase 4»; потоков/файлов не создаётся.
4. В `body.py` нет `storage`/`execute`/`CREATE TABLE`; `ResourceManager`/схема 0.3 не изменены (новых таблиц нет; `git diff griga/storage/schema.sql` пуст).
5. В `cli.py`/`agent.py` используется `BodyStub`, `body.acquire`/`body.release`; `Dialogue` ресурсы не трогает; `test_0_3_integration.py` обновлён (`resources.release` → `body.release`) с обоснованием в `20-anton-report.md`.

**Ожидаемый результат.** Пункты 1–5 выполнены; `pytest tests/test_0_4_body.py tests/test_0_3_resource_manager.py tests/test_0_3_integration.py` зелёный.

**Доказательство.** `pytest ...` (31 passed); фактический вывод делегирования (budget/available/pool/release) и `NotImplementedError`; токены `body.py` (False); исходники точек входа; ссылка на `20-anton-report.md` §2/§4.3.

**Критерий PASS/FAIL.** PASS — все пункты 1–5 подтверждены; FAIL — любой пункт не выполнен.

---

## ТС-08. `scope`/`origin` при создании новых узлов и рёбер (все точки) + 0.2 не сломан

**Цель.** Проверить, что новые узлы/рёбра во всех точках получают непустые допустимые `scope`/`origin`, 0.2-инварианты (ACL/карантин/канон+зеркало/self) сохранены, `migrate_0_2.py --check` OK, `[pg]`-тесты проходят.

**Предусловия.** Код 0.4; `MemoryStorage`-сценарии; временный пользователь Postgres для `[pg]`-smoke; рабочая БД для `--check` и SQL-сверки (графы Даши/пользователя не менять).

**Данные и ожидаемые слои (таблица проверки).**

| Точка | Ожидаемый слой |
|---|---|
| пользовательский диалог (личное + мировое) | личное `user/user`; мировое → `quarantine/user`, `owner_id=None` у ребра |
| `apply_parse(..., owner_id=None)` (legacy ingest) | узлы `global/legacy`, рёбра `global/legacy` |
| `save_episode` (owner / без owner) | `user/inferred` / `global/inferred` |
| узел рефлексии | `user/inferred` / `global/inferred` |
| `UserDirectory.ensure` / USER-узел | `user/system` |
| `_merge_node` (копия ребра) | сохраняет `scope/origin` исходного ребра |
| `load_azbuka` | `global/system` (узлы и рёбра) |
| `KnowledgeGraph.add_node/add_edge` без слоя | `global/legacy` без owner; `user/user` при owner; ACL-03 `ScopeViolationError` на `global`+`origin=user`; `system/promoted` разрешены; `shared` не пишется |

**Шаги.**
1. Прогнать сценарии на `MemoryStorage`; после каждого проверить инвариант: у всех узлов/рёбер `scope`/`origin` не `None`, в допустимых множествах (`global/user/self/quarantine`; `global/user/session/self/quarantine`; `system/legacy/user/promoted/inferred`).
2. Проверить ACL-03 (`ScopeViolationError`), ACL-07 (`shared` не пишется), карантин не виден в обычном срезе, зеркала не дублируют факты, self-путь не затронут.
3. `pytest tests/test_0_4_scope_origin.py tests/test_0_2_*.py -q -o addopts=`; `pytest -m pg -q -o addopts=`; `scripts/migrate_0_2.py --check` → `CHECK OK` (NULL 0/0, `dasha: 18/6`, violations пусто).
4. SQL-сверка после всех прогонов: Даша 18/6 (5 `scope=user`, 1 `scope=session`), «пользователь» 200/258, NULL 0/0, три профиля.

**Ожидаемый результат.** Все точки дают непустые допустимые слои; 0.2-тесты зелёные; `[pg]` без skip; `--check` OK; SQL-эталон не изменён.

**Доказательство.** Вывод pytest (59 passed; `-m pg` 7 passed); вывод `migrate_0_2.py --check`; фактическая таблица «точка → ожидаемый слой → факт»; SQL-выборка до/после.

**Критерий PASS/FAIL.** PASS — инвариант выполнен во всех точках, 0.2 не сломан, `--check` OK, `[pg]` без skip, SQL-эталон сохранён; FAIL — любой NULL/недопустимое значение, сломанный 0.2-тест, skip `[pg]` или изменение графов.

---

## ТС-09. Тесты 0.4 (перечень обязательных проверок в pytest)

**Цель.** Убедиться, что все обязательные тесты 0.4 фактически есть в `tests/`, зелёные, покрывают контракт, сканер дополнен без расширения allowlist, старые тесты не удалены/не ослаблены.

**Предусловия.** Код 0.4; полный состав `tests/`.

**Данные.** Файлы `tests/test_0_4_{cli_dialog,visualization_live,relative_time,logs,environment,body,scope_origin,pg_acl}.py`; `tests/test_0_3_no_direct.py`; `git diff --stat tests/`.

**Шаги.**
1. Собрать и прогнать все `tests/test_0_4_*.py` (0 failed; зафиксировать passed/skipped).
2. Сверить DoD-пункты 0.4 с тестами: CLI/команды/история/resume; live-срез/подсветка/лимит/статика; relative time/концерт/FakeTimeProvider/парсер; JSONL/приватность/не в граф; `Environment`/`BackgroundLoop`; `Body`; `scope`/`origin` + `[pg]`; сканер (`обратные импорты`, runtime-mock, allowlist не расширен); легаси `Dialogue` без `session_meta`; `resume_episode` mismatch → `ValueError`.
3. Проверить `tests/test_0_3_no_direct.py` (6 passed) и diff: только добавления, allowlist не менялся.
4. Проверить, что новые тесты — в `tests/`, не в `scripts/`; `git diff --stat tests/` показывает только `test_0_3_integration.py` (точечная замена `resources.release` → `body.release`) и `test_0_3_no_direct.py` (дополнения); старые тесты не удалены.

**Ожидаемый результат.** Все 65 тестов 0.4 зелёные; таблица «ID DoD → файл → тест → PASS» заполнена; сканер зелёный без расширения allowlist; изменения в тестах обоснованы.

**Доказательство.** `pytest` по всем 8 файлам (65 passed); `pytest tests/test_0_3_no_direct.py` (6 passed); перечень тестов (`--collect-only`); `git diff -- tests/`.

**Критерий PASS/FAIL.** PASS — все пункты 1–4 подтверждены; FAIL — отсутствует/красный тест, расширен allowlist, старые тесты удалены/ослаблены без обоснования.

---

## ТС-10. ADR-вход и документы блока

**Цель.** Проверить полноту `12-adr-input.md`, фиксацию рекомендации об авторстве ADR, наличие документов блока и содержимое `20-anton-report.md`.

**Предусловия.** Каталог `bug-reports/phase0-04/`.

**Данные.** `10-stepa-plan.md`, `11-0-4-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`.

**Шаги.**
1. Проверить `12-adr-input.md`: контекст; решения по CLI-диалогу, D3 live-срезу, relative time, логам (JSONL/приватность/не в граф), `Environment`/`BackgroundLoop`, `Body` vs `ResourceManager`, `scope`/`origin`; таблица «кто заполняет/читает/при отсутствии»; альтернативы; ограничения; каркас ADR.
2. Проверить явную фиксацию: рекомендация — ADR пишет **пользователь** (вход готов; 0.4 не блокируется; подмена ADR текстом архитектора/Даши не допускается); ADR по ACL (0.2) и контракту сессии (0.3) — также пользователь.
3. Проверить документы блока (`10/11/12/13`), `20-anton-report.md`: файлы/изменения, результаты проверок с фактическим выводом, план коммитов, ограничения (DEBT-101 resume, парсер future-tense, DEBT-015/014 вне 0.4, `[pg]` без skip / фиксация). Проверить наличие `21/22`.
4. Проверить, что открытые вопросы `10-stepa-plan.md` §16 зафиксированы как известные, не блокирующие приёмку (авторство ADR, флаги возврата, семантика «в субботу», `max_nodes`, `include_text`, DEBT-015/014, live-`/graph`).

**Ожидаемый результат.** Все документы на месте и заполнены; рекомендация по автору ADR зафиксирована; открытые вопросы перечислены; `20` содержит обязательные разделы.

**Доказательство.** Ссылки на файлы `bug-reports/phase0-04/`; выдержки/строки из `12-adr-input.md` (§2–§6), `10-stepa-plan.md` §16, `20-anton-report.md` §2–§4; список файлов блока.

**Критерий PASS/FAIL.** PASS — все пункты 1–4 подтверждены; FAIL — отсутствует раздел/файл/фиксация.

---

## ТС-11. Регрессия и гигиена (обязательно)

**Цель.** Подтвердить отсутствие регрессий (полный pytest, 25 реплик/baseline, pyflakes, `--check` скрипты, `[pg]`), неизменность подграфов и гигиену репозитория.

**Предусловия.** Код 0.4; рабочая БД; эталон SQL на входе (Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, временных нет).

**Данные.** Полный `tests/`; `tests/test_m45_dialog_regression.py`; `bug-reports/phase0-01/tools/capture_regression_baseline.py --check`; `bug-reports/phase0-01/{map_llm_traces,triage_debt,collect_dead_code}.py --check`; `scripts/migrate_0_2.py --check`; `pyflakes griga scripts`; git.

**Шаги.**
1. `pytest -q -o addopts=` → 0 failed; зафиксировать passed/skipped (база до 0.4: 1281 passed, 6 skipped; новые `test_0_4_*` добавляют passed).
2. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; `allowed=True` ×25; `capture_regression_baseline.py --check` → **CHECK OK**; baseline JSON/MD не перезаписан (git diff пуст, хэш/`created_at` не изменились).
3. `pyflakes griga scripts` — только известные 4 предупреждения (`forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`), новых нет.
4. Все `--check` 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) → OK; `scripts/migrate_0_2.py --check` → `CHECK OK`.
5. `pytest -q -o addopts= -m pg` → PASS или явный skip с фиксацией (не PASS); существующие `[pg]` 0.3 не сломаны.
6. SQL-сверка до/после: Даша 18/6 (5 `scope=user`, 1 `scope=session`; `origin`: 4 `legacy` + 2 `user`), NULL scope/origin 0/0; «пользователь» 200/258 не изменён; `python -m griga users` → три профиля; временные пользователи/сессии удалены; пул `slots_used=0`.
7. Гигиена: `git status --porcelain`/`git diff --stat` — только изменения 0.4 + артефакты `bug-reports/phase0-04/`; 17 удалённых `bug-reports/*.md` — ` D`, не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не цитировался; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; коммитов/тегов/веток Даша не создавала; `git diff --cached` пуст; новых зависимостей нет.
8. Отчёты: `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md` заполнены; `99-final-report.md` — лид.

**Ожидаемый результат.** Все пункты 1–8 выполнены; 0 failed; эталон SQL и git сохранены.

**Доказательство.** Выводы команд (pytest, регрессия, baseline `--check` с `json_sha256`, pyflakes, все `--check`, `migrate --check`); `git status --porcelain`/`git diff --stat`; `git rev-parse HEAD main origin/main` и `git rev-list -n 1 v0.10.1`; SQL-выборка (узлы/рёбра/слои/NULL/профили/сессии/пул/временные); `python -m griga users`; подтверждение отсутствия коммитов.

**Критерий PASS/FAIL.** PASS — все пункты 1–8 подтверждены воспроизводимо; FAIL — любой failed/skip `[pg]`, изменение эталона/refs/индекса или отсутствие доказательства.
