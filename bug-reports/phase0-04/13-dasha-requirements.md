# 0.4 — Требования к сценариям Даши (ТС-01…ТС-11)

Источник: Стёпа, архитектор (`10-stepa-plan.md`, `11-0-4-contract.md`, `12-adr-input.md`). Даша оформляет формальные тест-кейсы в `bug-reports/phase0-04/21-dasha-scenarios.md` и фактические результаты в `bug-reports/phase0-04/22-dasha-report.md` (см. `01-brief-stepa.md`; у Даши свой бриф, если он есть, — при расхождении действует этот файл и план 0.4).

## Правила приёмки (общие, обязательны)

- **Даша работает только в своём графе/консоли.** Профиль «Даша»: `id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`, личный подграф `owner_id = d4b6fc2d-…`. Эталон на входе и выходе: **18 узлов / 6 рёбер** (фактически по итогам 0.3: 5 рёбер `scope=user`, 1 ребро `scope=session`, `origin=user`; все узлы/рёбра с непустыми `scope`/`origin` — NULL 0/0). Числа и состав подграфа не менять. Граф основного пользователя «пользователь» (`id = a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`) — **200 узлов / 258 рёбер**, не трогать. `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`).
- **Не засорять 18/6 и 200/258.** Проверки, требующие записи (сессии, квоты, CLI-команды, визуализация, `scope/origin`, временные пользователи), выполняются на **`MemoryStorage`** (pytest/скрипты) или на **временных пользователях** Postgres с последующей очисткой (как smoke 0.3: `tmp04…`, удалить после). Диалоги/сценарии «как Даша» — только через её профиль (`python -m griga chat --user "Даша"`) и **без добавления новых фактов** в её подграф: для проверки CLI-диалога/истории использовать только временного пользователя; в её графе — максимум чтение/`/status`/`/history` без хода или сценарии на `MemoryStorage`. После любых проверок — SQL-сверка: **Даша = 18/6 (5 user / 1 session), «пользователь» = 200/258, NULL scope/origin = 0/0, три профиля**.
- Запуск: PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`; ветка `foundation`; `main`/`origin/main` = `985463a` не трогаются; `.env` не читается и не цитируется; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются; коммитов/тегов/веток Даша не создаёт, не стейджит.
- В `21-dasha-scenarios.md` на каждый ТС: цель, предусловия, данные, шаги, ожидаемый результат, способ доказательства (команда + вывод/файл/фрагмент), критерий PASS/FAIL. В `22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство`, ссылки на артефакты, дефекты с шагами воспроизведения (Антону; сама не чинить).
- «Зелёный» ТС: ожидания выполнены полностью, доказательство воспроизводимо. Частичное выполнение = **FAIL** с указанием непроверенного (никаких «условных PASS»; `skip` по `[pg]` при недоступной БД — фиксируется как непроверенное, не PASS).
- Логи/файлы из `logs/` в артефакты не копировать построчно с личными текстами: в отчёте — путь, факт наличия, схема, счётчики/хэши; сырые тексты в git-артефакты не тащить.

---

## ТС-01. CLI как диалоговое окно: цикл, команды, состояние, история

**Проверить (на временном пользователе Postgres или `MemoryStorage`-тестах; граф Даши не трогать):**
1. `python -m griga chat --user <временный>` (или `_run_chat` с `MemoryStorage` в pytest): приветствие/баннер содержит пользователя, `session_id`, подсказку команд; цикл: реплика → ответ `Гриша: …` → возврат к вводу; пустая строка игнорируется; выход по «выход/exit/quit/пока/спать» и `/exit` печатает «До встречи.» и завершает процесс с rc=0.
2. `/status`: выводит пользователя, язык, `session_id`, канал `cli`, статус `open`, время старта (формат «26 декабря, суббота, 21:00»/относительное), число ходов, бюджет (слоты лимит/использовано/свободно; диск MB), последнее намерение, активные top-k, пути `.txt` и `.jsonl` логов, «фон: выкл (Phase 1/3)».
3. `/history [N]`: показывает последние N пар «Вы: … / Гриша: …»; после 2+ ходов видит их; нечисловой аргумент — подсказка, ход не выполняется; пустая история — «История диалога пуста.».
4. `/help` — список команд; неизвестная `/foo` — «Неизвестная команда…», ход не выполняется, сессия не меняется.
5. После каждого хода в интерактивном режиме печатается компактная строка состояния (`[ход N · сессия … · слоты … · активные: …]`); в `--text`-режиме строки состояния **нет** (вывод только `Гриша: …` + прежняя заметка о конфликте).
6. Сессия сохраняется: после старта в `sessions` (или `MemoryStorage.sessions`) есть строка `channel='cli'`, `status='open'`, `owner_id` пользователя; после хода `last_activity_at` обновился; после выхода `status='closed'`, `closed_at` установлен, слот освобождён (`user_quotas.slots_used` вернулся; для временного пользователя — сверка).
7. `--text "…"`: один ход, ответ, закрытие сессии, rc=0; вывод не содержит строки состояния.
8. Легаси `Dialogue(graph, cfg)` без `session_meta`/`resume_episode` работает (`Channel.TEST`, нулевой бюджет, `last_activity_at=None`); существующие `tests/test_cli.py`, `tests/test_agent_cli.py` зелёные.

**Доказательство:** `pytest tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=`; фрагмент вывода интерактивного прогона (или pytest с fake input) с `/status`, `/history`, строкой состояния; SQL/память-выборка `sessions` по временной сессии (id/channel/status/last_activity_at/closed_at); smoke `chat --text` на временном пользователе с очисткой.

---

## ТС-02. Возврат сессии (`--resume` / `--session`) и восстановление истории

**Проверить:**
1. Новая сессия, 1–2 хода, выход (сессия `closed`). Запуск `chat --user U --session <id>`: закрытая/несуществующая/чужая/не-CLI сессия → сообщение и rc=2, диалог не создаётся, квота не списывается.
2. Открытая сессия (например, процесс завершён без закрытия или сессия создана в `MemoryStorage`/временным пользователем со `status='open'`): `chat --user U --resume` находит **последнюю открытую** CLI-сессию этого пользователя (не чужую, не agent-канал), печатает «(возобновлена)»/id; `--session <id>` возобновляет конкретную; `--session` приоритетнее `--resume`.
3. При возврате: квота **не** списывается повторно (`slots_used` не растёт; в мете бюджет из сохранённой сессии); `Dialogue` восстанавливает `history` (видно `/history`), `turn_index` (следующий ход — N+1), `last_response`; активация прошлых ходов не восстанавливается (`activation_state` пуст); новый ход добавляется в тот же эпизод; закрытие сохраняет эпизод со старыми+новыми ходами; повторная рефлексия не создаёт дубль (один узел `рефлексия_<episode_id>`).
4. `EpisodeJournal(episode=...)`/`Dialogue(resume_episode=...)`: при несовпадении `session_id` → `ValueError`; без `resume_episode` поведение 0.3 не меняется.
5. `test_0_4_cli_dialog.py` содержит тест «resume не берёт второй слот»; `[pg]`-smoke (если БД доступна) на временном пользователе: регистрация и чтение открытой сессии новым экземпляром реестра; очистка после.

**Доказательство:** `pytest tests/test_0_4_cli_dialog.py -q -o addopts=` (+ `-m pg` если доступна); вывод прогона return (до/после: `slots_used`, `history`, `turn_index`); SQL-выборка `sessions`/`episode`-узла временной сессии; фиксация skip `[pg]`, если БД недоступна (не PASS).

---

## ТС-03. Визуализация D3: активный срез, подсветка, лимит, офлайн

**Проверить:**
1. `pytest tests/test_visualization.py tests/test_m28_admin_visualization.py tests/test_0_4_visualization_live.py -q -o addopts=` — зелёные: snapshot, HTTP, live-reload, статика (`d3.min.js` локальный, размер > 1000 байт, сеть не используется), старые срезы `global`/`self`/UUID работают.
2. Live-срез: `GET /api/graph?owner_id=live` на сервере с графом пользователя/сессии возвращает видимый срез `KnowledgeGraph` (global + user + session; в тесте — граф с узлом пользователя и общим узлом), `meta.scope == "live"`.
3. Подсветка активации: `server.set_memory(memory)` (или после хода в `/graph`-режиме) → в `/api/graph?owner_id=live` узлы рабочей памяти `active=true`, `activation > 0`, рёбра между активными `active=true`; `meta.source == "dialogue"`; после `set_memory(None)`/reset подсветка снимается.
4. Лимит: при `[visualization] max_nodes` меньше числа узлов (тестовый конфиг, например 2) снимок содержит ≤ max_nodes узлов, `meta.truncated == True`, `meta.total_node_count` = исходное число; при достаточном лимите `truncated == False`; `node_count` = число показанных.
5. `/graph` в `chat`: команда не блокирует чат, поднимает фоновый сервер (или переиспользует уже слушающий health), открывает URL с `owner_id=live` (в тесте `open_browser=False`/проверка URL); после хода сервер получает память; при недоступном порте — сообщение, чат продолжается.
6. UI: `index.html` содержит кнопку `data-scope="live"`; `app.js` обрабатывает `live` и читает `owner_id` из URL; старый тест `test_server_serves_index_and_assets` зелёный.
7. Бюджет: новых зависимостей/сетевых вызовов нет; `/graph` в чате использует тот же объект `graph` (второй `KnowledgeGraph` не создаётся — проверка по коду/тесту).

**Доказательство:** `pytest tests/test_visualization.py tests/test_m28_admin_visualization.py tests/test_0_4_visualization_live.py -q -o addopts=`; JSON-фрагмент `/api/graph?owner_id=live` до/после `set_memory` (id/active/activation/meta, без личных текстов); фрагмент запуска `/graph` с временным пользователем/`MemoryStorage`; проверка `index.html`/`app.js`; фиксация отсутствия новых зависимостей.

---

## ТС-04. Relative time через `TimeProvider`: «вчера», «через час», «в субботу», концерт

**Проверить:**
1. Модуль `griga/session/relative_time.py`: `resolve_relative(text, now)` с aware `now`:
   - «сегодня/вчера/позавчера/завтра/послезавтра» → правильные ISO-даты и `label` (нормализованные без ё);
   - «через час» → `now + 3600 s` (`kind="datetime"`), «через 2 часа», «через 30 минут», «через полчаса», «через 3 дня», «через неделю»;
   - «в субботу» при `now=2026-12-24 12:00 UTC` (четверг) → `2026-12-26`; «в прошлую субботу» → `2026-12-19`; «в следующую субботу» → `2026-12-26` (по правилу «строго после сегодня» — проверить и для дня, совпадающего с сегодня: например, в субботу «в субботу» → сегодня, «в следующую субботу» → +7);
   - ISO-дата сохраняет приоритет; несовпадение → `kind="none"`; naive `now` → `ValueError`.
2. `describe_relative`: «сейчас», «через минуту», «через час», «вчера», «завтра», «в субботу», «в прошлую субботу» (проверить на FakeTime-парах).
3. `format_moment`: **концерт** — `moment=2026-12-26 21:00 UTC`, `now=2026-12-27 10:00 UTC` (воскресенье) → строка ровно **«26 декабря, суббота, 21:00»**; другой год → с годом; `HH:MM` с ведущим нулём.
4. `FakeTimeProvider`: `RelativeTimeResolver(fake)` использует fake; `SessionMeta.timestamp`/события — из fake; прямых `datetime.now()`/`time.time()` в модуле нет (сканер 0.3).
5. Интеграция с парсером/`timeutil`: `PerceptionParser(cfg, clock=fake.now)` на «я вчера ходил на концерт в 21:00» (при `fake=2026-12-27 10:00 UTC`) даёт событие/узел с `date="2026-12-26"`, `time="21:00"`, `date_label="вчера"`; вопрос «Что я ел вчера?»/«вчера»-сценарий `tests/test_m19_timeline.py` зелёный; «сегодня/вчера/позавчера» не изменились.
6. Ограничение зафиксировано: «концерт в субботу»/«через час встреча» как будущие факты парсер 0.4 не разбирает (это Phase 1); ТС не требует ответа генератора про будущий концерт — только механизм/формат/даты существующих событий (см. `11-0-4-contract.md` §3.6). Проверить, что в `21-dasha-scenarios.md` это отражено, чтобы не было ложного FAIL.

**Доказательство:** `pytest tests/test_0_4_relative_time.py tests/test_m19_timeline.py -q -o addopts=`; вывод `resolve/describe/format_moment` для концерта (ровно «26 декабря, суббота, 21:00»); фрагмент события/метаданных узла с `date/time/date_label`; grep/сканер отсутствия прямых часов.

---

## ТС-05. Структурированный лог JSONL + текстовый трейс; не в граф; приватность

**Проверить:**
1. При `chat`/`Dialogue(trace=True)` создаются оба файла в `logs/` (или в `tmp_path` в тесте): `session_<ts>.txt` (заголовок «=== ГРИША ТРАССИРОВКА ===», шаги в `[STEP]`) и `session_<ts>.jsonl` (одна JSON-строка на событие, UTF-8).
2. Схема JSONL v1: каждая строка — валидный JSON-объект с полями `schema="griga.trace.v1"`, `seq` (1,2,…), `ts` (ISO aware UTC; с FakeTimeProvider — ровно fake-время), `session_id`, `channel` (`cli`/`agent`/`test`/null), `turn` (0 до хода; +1 на `USER_INPUT`; все события хода с текущим номером), `event` (верхний регистр: `USER_INPUT`, `INTENT`, `FINAL_RESPONSE`, …), `dt_ms` (≥0, по часам провайдера; на FakeTime — 0), `data` (объект).
3. Шаги/вердикты: для хода с LLM-стилистом (FakeStylist или существующие тесты) в JSONL есть `USER_INPUT`, `PARSER_NODES`/`PARSER_STATEMENTS` (счётчики, без лемм), `GRAPH_APPLIED`, `ACTIVATION` (count/типы/активации, без имён), `INTENT`, `SYMBOLIC_RESPONSE`, `LLM_PROMPT` (длины/счётчики), `LLM_RAW_OUTPUT`, `VERIFIER_RESULT` (`allowed`, `reason`, `violations_count`/коды — без сырых строк), `ARBITER` (`winner`, `coverage_symbolic`, `coverage_llm`, `reason`), `FINAL_RESPONSE`; у `VERIFIER_RESULT` при отклонении `allowed=false` и код причины (`reason`) присутствуют.
4. Приватность по умолчанию (`include_text=false`): сырой текст реплики и ответа **отсутствует** в `.jsonl` (проверка подстроки с уникальной фразой), вместо него `text_len`/`text_sha256`; при `[logging] include_text=true` (или параметре) текст присутствует; `max_event_chars` ограничивает строку (усечение с `truncated=true`).
5. Логи **не в граф**: число узлов/рёбер до и после ходов с логом не меняется; `griga/logger.py` не импортирует storage/graph/dialogue; `TraceLogger`-тесты `tests/test_m30_2_trace_logger.py` зелёные.
6. `logs/` и `*.jsonl` в `.gitignore`; `git status --porcelain` не показывает новых файлов из `logs/`; в отчёт не копировать сырые тексты.
7. Конфиг: `[logging] include_text=false`, `max_event_chars=8192`; невалидный `max_event_chars` (< 256) → `ValueError`; старые конфиги без секции работают (дефолты).

**Доказательство:** `pytest tests/test_0_4_logs.py tests/test_m30_2_trace_logger.py -q -o addopts=`; фрагмент JSONL с редактированными полями (без личных текстов); `ls`/`Get-ChildItem logs` (пути `.txt`/`.jsonl`); проверка неизменности графа; фрагмент `.gitignore`/`git status`.

---

## ТС-06. `Environment` / `BackgroundLoop` — заглушки без фонового цикла

**Проверить:**
1. `griga/environment/protocols.py`: `EnvironmentEvent`, `LoopReport`, runtime-checkable `Environment` (`clock`, `now`, `submit`, `poll`, `is_stopping`, `request_stop`) и `BackgroundLoop` (`environment`, `is_running`, `tick`, `run_forever`, `request_stop`).
2. `ManualEnvironment(clock)`: `now() == clock.now()` (FakeTimeProvider), `submit()`/`poll(limit=0/1)` сохраняют порядок и очищают очередь, `request_stop()` → `is_stopping()` True.
3. `NoopBackgroundLoop(environment)`: `isinstance(..., BackgroundLoop)`; `is_running is False`; `tick()`/`tick(now=...)` → `LoopReport(ticks=0, processed_events=0, actions=(), stopped=False)` и ничего не вызывает/не пишет в граф; `request_stop()` — no-op; `run_forever()` → `NotImplementedError` с текстом про Phase 1/3.
4. Потоков/таймеров/сна/сети нет: `threading.active_count()` до/после не растёт; в исходниках пакета нет `threading.Thread`/`time.sleep`/`asyncio`/сокетов (проверка по коду).
5. Встроено в CLI/agent: в `cli.py`/`agent.py` создаются `ManualEnvironment`/`NoopBackgroundLoop`; `/status` показывает «фон: выкл (Phase 1/3)»; фоновый цикл не запускается.
6. Пакет не импортирует `griga.dialogue/graph/storage/learning/perception/thinking`.

**Доказательство:** `pytest tests/test_0_4_environment.py -q -o addopts=`; фрагмент вывода `tick()`/`run_forever`; проверка отсутствия потоков; grep импортов; строка `/status` из прогона с временным пользователем/`MemoryStorage`.

---

## ТС-07. `Body` — заглушка-фасад над `ResourceManager` (без потоков/диска)

**Проверить:**
1. `griga/body/body.py`: runtime-checkable `Body` Protocol (`resources`, `supports_threads`, `supports_disk`, `environment`, `acquire`, `release`, `available`, `pool`, `spawn_thread`, `allocate_disk`) и `BodyStub`.
2. `BodyStub(resources, environment)`: `resources is resources`; `supports_threads is False`, `supports_disk is False`; `isinstance(body, Body)`; `acquire(owner, Channel.CLI, slots=1)` и `release(owner, slots=1)` дают те же `SessionBudget`/изменения счётчиков, что и прямой `ResourceManager` на `MemoryStorage` с `FakeTimeProvider` (сравнение до/после; `available`/`pool` совпадают).
3. `spawn_thread(owner, name=…)` → `NotImplementedError` (сообщение про Phase 4); `allocate_disk(owner, mb=…)` → `NotImplementedError`; никаких потоков/файлов не создаётся.
4. `BodyStub` не хранит собственную БД/таблицы/кэш и не дублирует SQL: в `body.py` нет `storage`/`execute`/`CREATE TABLE`; `ResourceManager`/схема 0.3 не изменены (новых таблиц нет).
5. Точки входа: в `cli.py` и `agent.py` создаётся `BodyStub(resources, environment)`, `acquire`/`release` идут через `body`; при `QuotaExceededError` поведение CLI/agent прежнее (сообщение, rc=2/продолжение цикла); `Dialogue` ресурсы не трогает (0.3-тест зелёный; если `test_0_3_integration.py` проверял строку `resources.release` — обновление проверки на `body.release` зафиксировано в `20-anton-report.md`, смысл сохранён).

**Доказательство:** `pytest tests/test_0_4_body.py tests/test_0_3_resource_manager.py tests/test_0_3_integration.py -q -o addopts=`; фрагмент кода `BodyStub`/точек входа; вывод сравнения `BodyStub` vs `ResourceManager`; `NotImplementedError`-выводы.

---

## ТС-08. `scope`/`origin` при создании новых узлов и рёбер (все точки) + 0.2 не сломан

**Проверить (на `MemoryStorage`; запись в рабочую БД — только временным пользователем с очисткой; графы Даши/пользователя не трогать):**
1. Инвариант: после каждого из сценариев — **у всех** созданных/существующих узлов и рёбер `scope` и `origin` не `None` и в допустимых множествах (узлы `global/user/self/quarantine`; рёбра `global/user/session/self/quarantine`; `origin` `system/legacy/user/promoted/inferred`):
   - пользовательский диалог (`owner_id=U`, `session_id=s`, личные факты + мировое → quarantine);
   - `apply_parse(..., owner_id=None)` — legacy ingest без сессии (узлы `global/legacy`, рёбра `global/legacy`);
   - `save_episode` (узел эпизода: `user/inferred` при owner; `global/inferred` без owner);
   - узел рефлексии (`user/inferred` / `global/inferred`);
   - `UserDirectory.ensure`/`_ensure_user_node` (USER-узел: `user/system`), `_merge_node` (копия ребра сохраняет `scope/origin`);
   - `load_azbuka` (узлы `global/system`, рёбра `global/system`);
   - self-сид (`global/system`) — без изменений.
2. `KnowledgeGraph.add_node/add_edge` для объекта без явного слоя: после вызова `scope`/`origin` заполнены дефолтом (`user`/`user` при owner, `global`/`legacy`/`system` по предикату); ACL-проверка ведёт себя как раньше: `ScopeViolationError` на явную запись `global` с `origin='user'` в пользовательском контексте (ACL-03) сохраняется; `origin='system'`/`'promoted'` разрешены; `shared` по-прежнему не пишется (ACL-07).
3. 0.2-инварианты: `tests/test_0_2_acl.py`, `test_0_2_scope_origin.py`, `test_0_2_canon_mirror.py`, `test_0_2_promotion.py`, `test_0_2_self_path.py`, `test_0_2_migration.py` — зелёные; карантин не виден в обычном срезе; зеркала не дублируют факты; self-путь не затронут.
4. `[pg]` (если БД доступна): создать временного пользователя + узел/ребро в пользовательской сессии через `add_node`/`add_edge`/materialize → SQL-выборка `scope/origin IS NOT NULL` и допустимые значения; удалить временные данные; при недоступной БД — `skip` с фиксацией (не PASS). `tests/test_0_4_pg_acl.py` (D-04 0.2): CHECK/индексы/фильтры/ACL — PASS или явный skip.
5. `scripts/migrate_0_2.py --check` на рабочей БД → **CHECK OK** (NULL 0/0, `dasha: 18/6`, violations пусто); после всех прогонов Даша = 18/6 (5 user/1 session), «пользователь» = 200/258.

**Доказательство:** `pytest tests/test_0_4_scope_origin.py tests/test_0_2_*.py -q -o addopts=` (+ `-m pg` если доступна); вывод `migrate_0_2.py --check`; SQL-сверка Даша/пользователь до/после; таблица «точка → ожидаемый слой → факт» в `22-dasha-report.md`.

---

## ТС-09. Тесты 0.4 (перечень обязательных проверок в pytest)

**Проверить, что фактически есть и зелёные:**
1. CLI: диалог/команды/состояние/история/сохранение сессии/возврат — `tests/test_0_4_cli_dialog.py`.
2. Визуализация: live-срез/подсветка/лимит/статика — `tests/test_0_4_visualization_live.py` (+ старые `test_visualization.py`, `test_m28_admin_visualization.py`).
3. Relative time: «вчера/через час/в субботу», `FakeTimeProvider`, концерт «26 декабря, суббота, 21:00», интеграция парсера — `tests/test_0_4_relative_time.py` (+ `test_m19_timeline.py`).
4. Логи: JSONL пишется, схема/тайминги/вердикты, без сырых текстов по умолчанию, не в граф — `tests/test_0_4_logs.py` (+ `test_m30_2_trace_logger.py`).
5. `Environment`/`BackgroundLoop` — `tests/test_0_4_environment.py`.
6. `Body` — `tests/test_0_4_body.py`.
7. `scope`/`origin` — `tests/test_0_4_scope_origin.py` (+ `[pg]`, `test_0_4_pg_acl.py`).
8. Сканер `test_0_3_no_direct.py` дополнен (обратные импорты новых пакетов, runtime-mock), **allowlist не расширен**; новые модули не читают время/диск/канал напрямую.
9. `Dialogue` без `session_meta` работает (легаси) — есть тест; `resume_episode` mismatch → `ValueError` — есть тест.
10. Все новые тесты — в `tests/`, не в `scripts/`; старые тесты не удалены/не ослаблены (если правился `test_0_3_integration.py` — обоснование в отчёте).

**Доказательство:** `pytest tests/test_0_4_*.py -q -o addopts=` (0 failed; указать passed/skipped); таблица «ID DoD 0.4 → файл → имя теста → PASS»; вывод сканера; `git diff --stat tests/`.

---

## ТС-10. ADR-вход и документы блока

**Проверить:**
1. `bug-reports/phase0-04/12-adr-input.md` заполнен: контекст; решения по CLI-диалогу, D3 live-срезу, relative time, логам (JSONL/приватность/не в граф), `Environment`/`BackgroundLoop`, `Body` vs `ResourceManager`, `scope`/`origin`; таблица «кто заполняет/читает/при отсутствии»; альтернативы; ограничения; каркас ADR.
2. Явно зафиксировано: **рекомендация — ADR пишет пользователь** (вход/проект готов; 0.4 не блокируется отсутствием текста ADR; подмена ADR текстом архитектора/Даши не допускается); ADR по ACL (0.2) и контракту сессии (0.3) — также пользователь, не блокируют 0.4.
3. Документы блока на месте: `10-stepa-plan.md`, `11-0-4-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; `20-anton-report.md` содержит файлы/изменения, результаты проверок, план коммитов, ограничения (DEBT-101 resume, парсер future-tense, DEBT-015/014 вне 0.4, `[pg]` skip если был); `21/22` заполнены Дашей.
4. Зафиксированы открытые вопросы из `10-stepa-plan.md` §16 как известные, не блокирующие приёмку (авторство ADR, флаги возврата, семантика «в субботу», `max_nodes`, `include_text`, DEBT-015/014, live-`/graph`).

**Доказательство:** ссылки на файлы `bug-reports/phase0-04/`; выдержки из `12-adr-input.md` (решения/таблица/альтернативы/ограничения); отметка о рекомендации по автору ADR; список файлов блока.

---

## ТС-11. Регрессия и гигиена (обязательно)

**Проверить:**
1. Полный `pytest -q -o addopts=` → **0 failed**; зафиксировать фактические passed/skipped (базово до 0.4: **1281 passed, 6 skipped**; новые `test_0_4_*` добавляют passed; если старые тесты менялись — перечислить с обоснованием).
2. 25 реплик: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; `allowed=True` ×25; `scripts/capture_regression_baseline.py --check` → **CHECK OK**; baseline JSON/MD не перезаписан (sha256/`created_at` не изменились).
3. `pyflakes griga scripts` — без новых ошибок (сверить с известными 4 `imported but unused`: `forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`, `scripts/demo_validation.py RelationType`; привести вывод).
4. Все `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) → OK; `scripts/migrate_0_2.py --check` → **CHECK OK**.
5. `[pg]`-тесты 0.4: PASS или явный `skip` при недоступной БД с фиксацией (не PASS по умолчанию); существующие `[pg]`-тесты 0.3 не сломаны (или skip).
6. Подграфы (SQL-сверка до и после всех прогонов): **Даша = 18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`, `origin=user`), NULL scope/origin 0/0; **«пользователь» = 200 узлов / 258 рёбер** не изменён; `python -m griga users` → три профиля (`пользователь`, `Саша`, `Даша`); временные пользователи/сессии, созданные для проверок, удалены; в графы Даши/пользователя тестовых записей не попало.
7. Гигиена репозитория: `git status --porcelain`/`git diff --stat` — только утверждённые изменения 0.4 + артефакты `bug-reports/phase0-04/`; 17 удалённых `bug-reports/*.md` остаются ` D` и не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не цитировался; `main` и `origin/main` = `985463a`; тег `v0.10.1` → `518569c` не тронут; коммитов/тегов/ветки Даша не создавала (у Антона — план коммитов; фактический коммит/пуш — лид после приёмки).
8. Отчёты: `20-anton-report.md` заполнен; `21-dasha-scenarios.md` (ТС-01…ТС-11) и `22-dasha-report.md` (таблица `ТС | PASS/FAIL | факт | доказательство`) заполнены; `99-final-report.md` — лид.

**Доказательство:** выводы команд, `git status --porcelain`/`git diff --stat`, `git rev-parse main origin/main`/`git rev-parse HEAD`, список файлов `bug-reports/phase0-04/`, SQL-сверка Даша 18/6 и «пользователь» 200/258 (включая состав scope), вывод `python -m griga users`, подтверждение отсутствия коммитов исполнителей.
