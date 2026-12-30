# Архитектурный план блока 0.4 «Тело v0» — Стёпа

- **Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `64d1772` (`docs(phase0): overall summary report`; кодовых изменений относительно `17bd152` нет). `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Роль:** Стёпа, архитектор. Код не правлю, коммитов нет; пишу только в `bug-reports/phase0-04/`.
- **Вход прочитан:** `00-source-plan-0.4.md`, `01-brief-stepa.md`; `phase0-03/{00,01,10,11,12,13,20,99}`, `phase0-02/{00,10,12-acl-input,13,14-known-limitations}`, `phase0-01/{10,11,13-debt-triage,14-regression-baseline.json}`; код на HEAD `64d1772`: `griga/interfaces/{cli,agent}.py`, `griga/dialogue.py`, `griga/logger.py`, `griga/config.py`, `config.toml`, `griga/session/{models,time_provider,registry,resources}.py`, `griga/storage/{schema.sql,memory.py,postgres.py}`, `griga/graph/{graph,node,edge,edge_service,azbuka}.py`, `griga/perception/{materialize,timeutil,parser}.py`, `griga/learning/{episode,reflection}.py`, `griga/memory/users.py`, `griga/thinking/spreader.py`, `griga/visualization/{server,snapshot}.py` и `static/*`, `tests/test_0_3_*.py`, `tests/test_cli.py`, `tests/test_visualization.py`, `tests/test_m30_2_trace_logger.py`, `tests/test_m19_timeline.py`, `scripts/migrate_0_2.py`, `bug-reports/phase0-01/tools/capture_regression_baseline.py`, `.gitignore`.
- **Статус:** решения по 16 вопросам приняты. Антон реализует P1–P8, коммиты — только лид после приёмки Даши. ADR — рекомендация в §5: пишет пользователь на основе `12-adr-input.md` (вход готов; реализацию не блокирует).

**Артефакты блока (Стёпа — 4; исполнители — 4):**
- `10-stepa-plan.md` — этот план (16 ответов, задачи Антону, риски, DoD).
- `11-0-4-contract.md` — канонический контракт: CLI-диалог/история/возврат, D3 live-срез, relative time, JSONL-логи, `Environment`/`BackgroundLoop`, `Body`, `scope`/`origin`, конфиг, тесты, карта файлов.
- `12-adr-input.md` — вход/проект ADR для пользователя (Body, Environment/BackgroundLoop, логи, relative time + CLI/D3/scope-origin).
- `13-dasha-requirements.md` — требования к сценариям Даши (ТС-01…ТС-11).
- `20-anton-report.md` (Антон), `21-dasha-scenarios.md`, `22-dasha-report.md` (Даша), при фиксах — `23-anton-fix-report.md`, `24-dasha-recheck-report.md`, `99-final-report.md` (лид после приёмки).

---

## 0. Сводка решений по 16 вопросам

| № | Вопрос | Решение (кратко) | Подробно |
|---|---|---|---|
| 1 | Формат/место артефактов | Только `bug-reports/phase0-04/`, Markdown: `10`, `11-0-4-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; машинных JSON/CSV в 0.4 не заводим (нет массовых данных); отчёты `20…24`, `99`. | §1, `11` §10 |
| 2 | CLI-диалог | Сохраняем текущий `_run_chat` как основу (цикл, `SessionMeta`/`SessionRegistry`/`ResourceManager` уже прокинуты). Добавляем: слэш-команды `/help`, `/status`, `/history [N]`, `/sessions`, `/graph`, `/exit`; компактную строку состояния после хода (только интерактивно; `--text` без изменений); возобновление сессии `--resume` / `--session <id>` с восстановлением истории из эпизода (`Dialogue(..., resume_episode=...)` + `EpisodeJournal.from_episode`); состояние — сессия/ход/слоты/активные top-k/интент/статусы логов. Легаси `Dialogue` без меты не трогаем. | §2, `11` §1 |
| 3 | Визуализация D3 | **Уже есть рабочая** (`server.py` + `static/app.js` + локальный `vendor/d3.min.js`, тесты `test_visualization.py`, `test_m28_admin_visualization.py`). Не переписываем. Добавляем: live-срез (`owner_id=live` — видимый срез графа диалога), `VisualizerServer.set_memory(memory)` для подсветки активации текущего диалога, `/graph` в `cli.py` (фоновый сервер в том же процессе, обновляется после каждого `turn`), лимит `[visualization] max_nodes=500` (защита браузера/JSON), кнопку «Активный срез» в UI. | §3, `11` §2 |
| 4 | Relative time | Новый модуль `griga/session/relative_time.py` (стандартная библиотека, без обратных импортов): `resolve_relative(text, now)`, `describe_relative(moment, now)`, `format_moment(moment, now)`, класс `RelativeTimeResolver(clock)`. Правила: «вчера/сегодня/завтра/…», «через N минут/часов/дней/недель», «в субботу» (ближайшая будущая, включая сегодня), «в прошлую/следующую субботу»; формат «26 декабря, суббота, 21:00». Интеграция: `perception/timeutil.find_date_expression` делегирует даты в модуль (парсер уже передаёт `self.clock()` — `SystemTimeProvider().now` после 0.3); тесты с `FakeTimeProvider`; сценарий с концертом (см. `11` §3). Прямых часов нет. | §4, `11` §3 |
| 5 | Логи | Текстовый `TraceLogger` в `logs/` оставляем как есть (полные тексты, git-ignore). Добавляем `StructuredLogger` (JSON Lines, `logs/session_<ts>.jsonl`) и композит `SessionLogger` (пишет оба файла через один `.log(step, data)`), JSONL-schema v1: `schema/seq/ts/session_id/channel/turn/event/dt_ms/data`; тайминги — через переданный `TimeProvider` (без новых прямых чтений часов); в `data` по умолчанию только метаданные/вердикты/счётчики/хэши текстов (`include_text=false` из `[logging]`); тексты — в текстовом трейсе. Логи **не в граф** (DEBT-104). `Dialogue(trace=True)` создаёт `SessionLogger`. | §5, `11` §4 |
| 6 | Environment/BackgroundLoop | Новый пакет `griga/environment/`: `protocols.py` (`Environment`, `BackgroundLoop`, `EnvironmentEvent`, `LoopReport`), `stubs.py` (`ManualEnvironment`, `NoopBackgroundLoop`). Заглушки без потоков, таймеров, сна и сети; `NoopBackgroundLoop.tick()` возвращает нулевой `LoopReport`, `run_forever()` → `NotImplementedError`. Точка встройки: CLI/agent создают `ManualEnvironment(clock)` и `NoopBackgroundLoop`; `/status` показывает «фон: выкл (Phase 1/3)». | §6, `11` §5 |
| 7 | Body | Новый пакет `griga/body/`: `Body` (Protocol) и `BodyStub` — **фасад над `ResourceManager`**, без своей БД/таблиц/состояния: `acquire/release/available/pool` делегируют; `supports_threads=False`, `supports_disk=False`; `spawn_thread()/allocate_disk()` → `NotImplementedError` («Phase 4»). Точки входа (`cli.py`, `agent.py`) используют `BodyStub(resources, environment)` вместо прямого `ResourceManager` — стаб не мёртвый, `ResourceManager` не дублируется. | §7, `11` §6 |
| 8 | `scope`/`origin` | Текущие дыры: `materialize._ensure_node` ставит `scope` только для quarantine, origin — только там; `_new_edge` при `session_id=None` даёт `scope=None`; `KnowledgeGraph.add_node/add_edge` только проверяют ACL, но не заполняют; `episode.save_episode`, `reflection` (узел рефлексии), `memory/users` (`_create_user_node`, `_ensure_user_node`, `_merge_node`), `graph/azbuka` создают узлы/рёбра без слоя. Закрываем во всех точках (таблица в `11` §7), дефолты — в `graph.add_node/add_edge` после ACL-проверки (поведение ACL не меняем), проверка инварианта тестом + `[pg]`. 0.2 (ACL/карантин/канон+зеркало) не ломаем. | §8, `11` §7 |
| 9 | Тесты | Новые `tests/test_0_4_*.py`: `cli_dialog`, `relative_time`, `logs`, `environment`, `body`, `scope_origin`, `visualization_live` (+ `[pg]` smoke и закрытие D-04 0.2: `[pg]` на CHECK/индексы/фильтры слоёв). Сканер `test_0_3_no_direct.py` уже сканирует все `griga/**/*.py`, поэтому новые модули покрыты; расширяем: запрет обратных импортов для `griga/environment`, `griga/body`, `griga/session/relative_time`; runtime-mock на новый путь (лог/CLI-хелперы). Allowlist сканера не расширяем (StructuredLogger берёт `clock`). | §9, `11` §8 |
| 10 | Срок 3–5 дней | **Реален: 4 полных дня Антона + 1 день Даши параллельно.** Урезаем при затягивании: live-`/graph` и кнопку в UI (остаётся `visualize --node` + `build_snapshot` с активацией), расширенные слэш-команды (`/sessions`, `/help`), `max_nodes`-лимит, `[pg]`-расширение D-04, подавление слов дат в парсере. **Не урезаем:** все 7 результатов и DoD §6, resume/history, JSONL-лог, заглушки, `scope/origin` во всех точках, тесты, регрессию 25 реплик, baseline `--check`, Даша 18/6 и «пользователь» 200/258, git-гигиену. | §10 |
| 11 | Синхронизация с 0.5 | До 0.5 должны быть готовы: диалоговое окно (цикл + `--text`), история и возврат, relative time (модуль + даты событий), структурный JSONL-лог, `Dialogue.turn` без изменения контракта, легаси-режим. `Body`/`Environment` — только интерфейсы, 0.5 их не требует. | §11 |
| 12 | ADR ACL/сессии | Не блокируют 0.4: входы `phase0-02/12-acl-input.md` и `phase0-03/12-adr-input.md` готовы, 0.4 их не переписывает и не зависит от текста ADR. **Рекомендация:** ADR 0.4 пишет пользователь (как в 0.2/0.3) на основе `12-adr-input.md`; реализация идёт по контракту `11-0-4-contract.md` до появления текста ADR, ADR не блокер приёмки. | §5, `12` |
| 13 | Синхронизация с 0.2 | `EdgeService` нормализует **рёбра** (`_normalize_layer`: scope/origin/карантин, `_contribute`), но **узлы** не нормализуются; прямые `graph.add_node/add_edge` (легаси-путь `apply_parse` без service/session, `save_episode`, рефлексия, users, azbuka) и копия ребра в `users._merge_node` дают NULL. Добавляем: нормализацию в `graph.add_node/add_edge` (после ACL-проверки, без изменения её условий) + явные `scope/origin` в перечисленных точках. ACL/карантин/канон+зеркало/self-путь не меняем. | §8, `11` §7 |
| 14 | Body vs ResourceManager | `ResourceManager` — механизм учёта (таблицы `user_quotas`/`resource_pool`, атомарные UPDATE). `Body` — интерфейс «тела» (сейчас `BodyStub` — фасад), единственная точка получения ресурсов для точек входа; потоков/диска нет (`NotImplementedError`), в Phase 4 `Body` получит реализации, `ResourceManager` останется под капотом. Дублирования нет: у `BodyStub` нет состояния и SQL. | §7, `11` §6 |
| 15 | Визуализация и бюджет | D3 в браузере, статика локальная (`vendor/d3.min.js`, без CDN/сети), сервер — stdlib `ThreadingHTTPServer` на `127.0.0.1`. `visualize` — отдельный процесс; `/graph` в чате — фоновый сервер в том же процессе с тем же объектом `KnowledgeGraph` (второй граф не грузим). JSON-снимок ограничен `[visualization] max_nodes=500` (по умолчанию) + meta `truncated`; 8 GB VRAM не используется, 32 GB RAM — без роста (снимок = выбранный срез, как в 0.2). | §3, `11` §2 |
| 16 | Логи и приватность | `logs/` в `.gitignore` (`logs/`, `*.jsonl`, `*.log`); текстовый трейс содержит реплики (локально, не в git); JSONL по умолчанию **без сырых текстов** — только длины/хэши, коды, счётчики, вердикты, тайминги; `include_text=true` — только через `[logging]` (осознанно, локально). В граф логи не пишутся (тест: размер графа не меняется; `logger` не импортирует storage). **DEBT-015 (TTL/удаление/экспорт личных данных) — не в 0.4**, хотя триаж 0.1 отнёс его к 0.4: в DoD 0.4 его нет; фиксируем как отложенный (0.9/приватность), не закрываем. | §5, `11` §4 |

---

## 1. Формат и место артефактов (вопрос 1)

- Всё пишется только в `bug-reports/phase0-04/`. Формат — Markdown (DDL/сигнатуры — в блоках кода). Машинных JSON/CSV не вводим: массовых данных нет (в отличие от миграции 0.2); JSONL-логи — продуктовые локальные файлы в `logs/`, в артефакты не копируются.
- Существующие `00-source-plan-0.4.md` и `01-brief-stepa.md` не перезаписываются.
- **Не трогаем:** `main`/`origin/main` (`985463a`), 17 удалённых `bug-reports/*.md` (не восстанавливать, не стейджить), личный untracked txt в `docs/` (не открывать, не индексировать), `.env` (не читать и не цитировать). Коммиты/пуш — только лид после зелёной приёмки Даши.
- Отчёты исполнителей: Антон — `20-anton-report.md` (файлы, изменения, проверки с фактическим выводом, план коммитов `feat(0.4)`/`test(0.4)`/`docs(0.4)`, ограничения); Даша — `21-dasha-scenarios.md` (ТС-01…ТС-11) и `22-dasha-report.md` (таблица `ТС | PASS/FAIL | факт | доказательство`, дефекты с шагами, сама не чинит); лид — `99-final-report.md`.
- Профиль «Даша» — только её граф; сценарии — в `13-dasha-requirements.md`.

---

## 2. CLI как диалоговое окно (вопрос 2)

### 2.1 Что уже есть (HEAD `64d1772`)

- `griga/interfaces/cli.py:166–299` — `_run_chat`: подключает PostgreSQL, поднимает `SystemTimeProvider`, `SessionRegistry`, `ResourceManager`, делает `acquire(Channel.CLI, slots=1)`, создаёт `SessionMeta` → `register` → `KnowledgeGraph(owner_id=user.id, session_meta=meta)` → `Dialogue(..., session_meta=meta, registry=registry, trace=True)`; цикл `input("Вы: ")` с выходами «выход/exit/quit/пока/спать»; `once_text` (`--text`) — один ход; `close_session()` вызывает только если `dialogue.episode.turns` (в `--text` — всегда, строки 248–253); в `finally` — `registry.close(meta.session_id)` и `resources.release(user.id, slots=1, disk_mb=0.0)`.
- `griga/dialogue.py`: `Dialogue` хранит `history: list[tuple[str, str]]` (строка 527), `session_history: list[TurnSnapshot]` (531), `episode_journal`/`episode` (`TurnRecord`: `turn_id`, `user_text`, `assistant_text`, `intent`, `created_edge_ids`, `updated_edges`; `learning/episode.py:63–134`), `last_response`, `turn_index`. `Dialogue.turn()` уже делает `_touch_session()` до/после хода (`dialogue.py:798–817`), `close_session()` закрывает реестр и запускает рефлексию (`2177–2213`).
- **Чего нет:** слэш-команд и отображения состояния в `chat` (только баннер с пользователем/сессией и путь трейса); отображения истории (`/history`); возобновления сессии после перезапуска (каждый запуск — новый `uuid4().hex`; `SessionRegistry.list(owner_id, status="open")` есть, но CLI его не использует); загрузки истории из сохранённого эпизода (`load_episode`/`load_latest_episode` в `episode.py:257–300` есть); `Dialogue` не умеет принять готовый эпизод для продолжения.
- `griga/interfaces/agent.py` уже имеет слэш-команды (`/status`, `/history` — аудит, `/graph`, `/export`, `/user`, `/language`, `/verbose`, `/clear`, `/quit`), включая фоновый визуализатор (`_open_visualizer`, строки 197–221). Его публичные функции покрыты `tests/test_agent_cli.py` — их сигнатуры не ломаем.

### 2.2 Решение

**Не переписывать `Dialogue` и не ломать легаси.** Диалоговое окно = доработка `cli.py` + минимальные аддитивные методы `Dialogue`/`EpisodeJournal`:

1. **Флаги `chat`:** `--resume` (возобновить последнюю открытую CLI-сессию пользователя) и уже существующий `--session <id>` (возобновить конкретную открытую сессию; для `reflect` поведение не меняется — `--session` уже там). Без флагов — поведение как сейчас (новая сессия). `--text` с `--resume`/`--session` работает так же (один ход в возобновлённой сессии, затем закрытие).
2. **Выбор сессии для возврата** — чистая функция `select_resume_session(registry, owner_id, *, channel=Channel.CLI, session_id=None) -> SessionMeta | None` в `cli.py` (используется и в тестах): берёт `registry.list(owner_id=user.id, status="open", limit=200, refresh=True)`, фильтрует `channel == Channel.CLI` (для конкретного id — ищет в открытых), сортирует по `last_activity_at`/`timestamp` по убыванию. Не найдено/закрыто/чужое — сообщение и `rc=2`, диалог не создаётся.
3. **Возврат без двойного списания:** при resume новая квота **не** запрашивается (сессия уже держит слот; `SessionMeta` из реестра несёт `budget` из `sessions.metadata["budget"]`, восстановленный storage-слоем 0.3). При закрытии в `finally` слот освобождается ровно один раз (`resources.release(user.id, slots=1, disk_mb=0.0)`); `GREATEST(0, …)` защищает от расхождения. Ограничение DEBT-101 (слот мог «подвиснуть» при аварийном завершении) фиксируем в ADR-входе; reconcile — не в 0.4.
4. **Восстановление истории и эпизода:**
   - `Dialogue.__init__(..., resume_episode: SessionEpisode | None = None)` (опционально, дефолт `None` — легаси не меняется). Если передан эпизод с тем же `session_id`: `EpisodeJournal(..., episode=resume_episode)` (новый опциональный параметр `EpisodeJournal.__init__`; `episode.ended_at = None`, чтобы закрытие перезаписало время), `history = [(t.user_text, t.assistant_text) for t in episode.turns]`, `turn_index = len(episode.turns)`, `last_response` = последний `assistant_text`; `session_history` не восстанавливаем (активация прошлых ходов не воскрешается — соответствует M50; отображение истории берёт `history`/эпизод).
   - В CLI: `episode = load_episode(graph, meta.session_id)` (может быть `None`, если процесс упал до закрытия) → передаётся в `Dialogue`.
   - Закрытие возобновлённой сессии: `close_session()` сохраняет эпизод со старыми+новыми ходами; `Reflection.run` для того же `episode_id` уже идемпотентен (`_existing_report`, `reflection.py:750+`), повторный запуск не создаёт второй узел рефлексии.
5. **Отображение состояния (минимально):**
   - После каждого хода в **интерактивном** режиме — одна компактная строка: `[ход N · сессия <8 симв.> · слоты used/limit · активные: X, Y, Z]` (top-3 активных узла текущей рабочей памяти; при пустой — `—`). В `--text` строку **не** печатаем (сохраняем стабильный вывод smoke/тестов).
   - `/status` — расширенная карточка: пользователь, язык, `session_id`, канал `cli`, статус `open`, время старта (`format_moment`/`describe_relative` по `clock`), ходов в сессии, бюджет (слоты: лимит/использовано/свободно; диск MB), последний интент, активные top-k (имя + активация) последнего хода, путь текстового и JSONL-логов, «фон: выкл (Phase 1/3)».
   - `/history [N]` — последние N реплик из `dialogue.history` (после resume — из эпизода), формат `Вы: …` / `Гриша: …`; не меняет состояние сессии.
   - `/sessions` — открытые сессии пользователя (короткий id, канал, статус, относительное время последней активности) из реестра.
   - `/graph` — запускает/переиспользует фоновый D3-сервер в том же процессе на `127.0.0.1` (порт из `[visualization]` или свободный), открывает `?owner_id=live`; после каждого хода сервер получает `set_memory(turn.memory)` (см. §3). Не блокирует чат.
   - `/help`, `/exit` (и прежние русские слова выхода); неизвестная команда — подсказка, без хода.
   - Разбор команд — общий `AgentCommand`/`parse_command` выносим в новый `griga/interfaces/commands.py`, в `agent.py` оставляем реэкспорт (тесты `test_agent_cli.py` не ломаются).
6. **Сохранение сессии:** как в 0.3 — `register` при старте/возврате, `touch` на каждом ходе делает `Dialogue`, `close` при выходе (`dialogue.close_session()` при наличии ходов; для resume — всегда, чтобы сохранить эпизод; в `finally` — идемпотентный `registry.close` и `release`). `once_text` закрывает сессию как сейчас.
7. **Тестируемость:** `_run_chat(..., storage=None)` — опциональная инъекция storage (как у `_run_ingest`/`_run_reflect`); при `None` — `PostgresStorage` как сейчас; `MemoryStorage` не имеет `__enter__/__exit__`, поэтому обёртку `with storage:` заменяем на `try/finally` (для PG — `storage.close()`). Это позволяет прогнать интерактивный цикл в pytest через `monkeypatch` `builtins.input`.
8. **Совместимость:** новые параметры `_run_chat`/`Dialogue`/`EpisodeJournal` — опциональные; вывод `--text` не меняется; существующие `test_cli.py`, `test_agent_cli.py`, 1281 тест и 25 реплик остаются зелёными. `agent.py`: в `/status` добавляем опциональные строки «сессия/бюджет» (сигнатура `format_status` расширяется параметрами со значениями по умолчанию — существующие тесты не ломаются).

---

## 3. Визуализация D3 (вопросы 3, 15)

### 3.1 Что уже есть (факт)

- `griga/visualization/server.py`: `VisualizerServer` (stdlib `ThreadingHTTPServer`, `127.0.0.1:8765`, `live=True` — перечитывает граф на запрос), эндпоинты `/api/graph`, `/api/activate?node=…`, `/api/reset`, `/api/users`, `/api/health`; срезы `global`/`self`/`owner_id` (UUID) через `_scope_data` (`server.py:145–174`); `start_background()`, `serve_forever()`.
- `griga/visualization/snapshot.py`: `NodeView`/`EdgeView`/`GraphSnapshot`, `build_snapshot(graph, memory)` — подсветка активных узлов/рёбер по `WorkingMemory` (`active`, `activation`), `generated_at` (исключение allowlist 0.3).
- `griga/visualization/static/`: `index.html`, `app.js` (D3 force layout, опрос каждые 2.5 с, зум/драг, клик — активация, админ-панель `?admin=true`, переключение срезов), `vendor/d3.min.js` (локально, без сети). Тесты: `tests/test_visualization.py` (snapshot, HTTP, live-reload, статика), `tests/test_m28_admin_visualization.py`.
- CLI: `griga visualize [--user] [--host] [--port] [--no-browser] [--admin] [--node]` (`cli.py:378–408`); `agent.py` `/graph` — фоновый сервер в процессе чата (`_open_visualizer`, строки 197–221).

**Вывод:** визуализатор рабочий; «нет визуализации» из мотивации плана устарело. 0.4 = минимальные доработки под активный срез диалога и защита бюджета, без переписывания.

### 3.2 Решение

1. **Live-срез (`owner_id=live`):** `VisualizerServer._scope_data("live")` возвращает `list(self.graph.nodes.values())`, `list(self.graph.edges.values())` — тот самый видимый срез `KnowledgeGraph` (global + user + session текущей сессии), без повторной фильтрации `_all_graph()`. `_scope` в handler пропускает `"live"` (не пытается парсить UUID). `snapshot(scope="live")` кладёт `meta["scope"]="live"`, `meta["session_id"]` (если есть). Для `griga visualize` live = срез графа пользователя (`owner_id=user.id`).
2. **Подсветка активации диалога:** `VisualizerServer.set_memory(memory: WorkingMemory | None)` (потокобезопасно: достаточно присваивания ссылки; HTTP-поток читает `self.memory`) и `meta["source"]="dialogue"` при наличии памяти. В `cli.py` после каждого `dialogue.turn` при запущенном `/graph`-сервере вызывается `server.set_memory(turn.memory)`; `/graph` при повторном вызове — открывает уже запущенный сервер (`/api/health`), как в `agent._open_visualizer`.
3. **UI:** в `index.html` добавляем кнопку `Активный срез` (`data-scope="live"`), в `app.js` — обработку `scope="live"` (запрос `?owner_id=live`), чтение `owner_id` из URL при старте (чтобы `/graph` открывал сразу live) и отображение источника в статистике. Существующие кнопки/тесты не ломаются (`test_visualization.py` проверяет `forceSimulation` и `/api/graph` без scope).
4. **Бюджет памяти:** `VisualizationConfig(max_nodes: int = 500)` в `griga/config.py`, секция `[visualization]` в `config.toml`; валидация `max_nodes >= 1`. `VisualizerServer` обрезает срез до `max_nodes` узлов (сортировка по имени, как в `build_snapshot_from`), рёбра фильтруются по оставшимся узлам; в `meta`: `total_node_count`, `total_edge_count`, `truncated`. Для малых графов (200–300 узлов) поведение идентично, `node_count` = число показанных. Сервер не грузит второй граф: `/graph` в чате использует существующий объект `graph`; отдельный `visualize` — как раньше (один процесс на пользователя). D3 работает в браузере; Python-память — только срез и JSON; GPU/VRAM не используется.
5. **Отдельный процесс или встроено:** оба режима: `griga visualize` — отдельный процесс (как сейчас); `/graph` внутри `chat`/`agent` — фоновый HTTP-сервер в процессе диалога (как уже сделано в `agent.py`), чтобы показывать живую активацию текущего диалога. Никаких новых зависимостей.

---

## 4. Relative time (вопрос 4)

### 4.1 Что уже есть

- `griga/session/time_provider.py`: `TimeProvider`, `SystemTimeProvider`, `FakeTimeProvider` (0.3).
- `griga/perception/timeutil.py`: только `RELATIVE_DAYS = {сегодня:0, вчера:-1, позавчера:-2, завтра:1, послезавтра:2}`; `find_date_expression(text, now)` возвращает `(ISO-дата, подпись)`; `event_date(text, now)` — дата события или сегодня. Дефолт часов — `SystemTimeProvider().now` (0.3). «Через час» и «в субботу» не понимаются; обратного форматирования («вчера», «через час», «26 декабря, суббота, 21:00») нет.
- `griga/perception/parser.py:1139`: `self.clock = clock or SystemTimeProvider().now`; даты событий/вопросов берутся через `find_date_expression(..., self.clock())` (`parser.py:1711, 2683, 2734, 2755, 3670, 4853, 4930, 5339, 5449`). Парсер понимает события в прошедшем времени первого лица: «я вчера ходил на концерт в 21:00» → событие `ходить`, `date=2026-12-23`, `time=21:00`, `date_label=вчера` (проверено на HEAD). Фразы вида «в субботу концерт в 21:00», «через час встреча», «встреча в субботу» текущий парсер фактами не считает (statements пусты) — это ограничение парсера, доработка в Phase 1.

### 4.2 Решение

- **Модуль:** `griga/session/relative_time.py` (рядом с `TimeProvider`; зависит только от stdlib и `griga.session.time_provider`; обратных импортов нет). Прямых `datetime.now()`/`time.time()` нет — `now` передаётся аргументом или берётся из `TimeProvider`.
- **API:** `resolve_relative(text, now) -> RelativeTimeResult`, `describe_relative(moment, now, *, language="ru") -> str`, `format_moment(moment, now, *, language="ru") -> str`, `class RelativeTimeResolver(clock: TimeProvider)` с методами `now()/resolve()/describe()/format_moment()`. `now`/`moment` — aware UTC (`ValueError` на naive).
- **Правила `resolve_relative`:**
  - «сегодня/вчера/позавчера/завтра/послезавтра» → дата относительно календарного дня `now` (в tz `now`; `SystemTimeProvider` даёт UTC) + подпись слова;
  - «через N секунд/минут/час(а/ов)/день/дня/дней/неделю/недели/недель», «через час», «через полчаса» → aware datetime `now + Δ`, `kind="datetime"`, `label` нормализованный;
  - «в понедельник/вторник/среду/четверг/пятницу/субботу/воскресенье» → ближайший такой день недели в будущем, включая сегодня (Δ = 0..6 дней), `kind="date"`; «в прошлую/прошлый <день>» → последний прошедший (Δ = 1..7 дней назад); «в следующую/следующий <день>» → строго после сегодня (Δ = 1..7);
  - явная ISO-дата (`YYYY-MM-DD`) сохраняет приоритет (как сейчас в `timeutil`);
  - возвращаем первое совпадение в порядке: ISO-дата → относительный день → длительность → день недели.
  - **Семантика дня недели по умолчанию:** «в субботу» = ближайшая будущая суббота (включая сегодня); для прошедшего события пишут «в прошлую субботу». Теневая неоднозначность «я в субботу поел» (прошедшее) — известное ограничение до Phase 1 (парсер не определяет время для относительных слов); фиксируем в ADR-входе.
- **Правила `describe_relative`:** |Δ| < 24 ч → «сейчас» / «через N минут» / «N минут назад» / «через час» / «час назад» / «через N часов» / «N часов назад»; иначе по календарным дням: 0 «сегодня», −1 «вчера», +1 «завтра», −2 «позавчера», +2 «послезавтра», ±3…±6 → «в субботу» / «в прошлую субботу»; дальше — дата «26 декабря» («26 декабря 2025», если год другой).
- **`format_moment`:** «26 декабря, суббота, 21:00» (месяцы в родительном падеже, дни недели, `HH:MM`; год добавляется при отличии от года `now`).
- **Интеграция:**
  - `perception/timeutil.find_date_expression` делегирует относительные выражения в `resolve_relative` (сигнатура сохраняется; `RELATIVE_DAYS` оставляем для совместимости; поведение «вчера/сегодня/позавчера» не меняется, тесты `test_m19_timeline.py` зелёные). Для `kind="datetime"` возвращается дата из результата (время события парсер по-прежнему берёт своим путём).
  - Парсер: через `self.clock()` (уже `SystemTimeProvider().now`, в тестах — `PerceptionParser(cfg, clock=fake.now)` / `FakeTimeProvider`) даты событий/вопросов получают новые выражения; прямых часов нет.
  - **Базовое использование в диалоге/CLI:** (а) события «я вчера ходил на концерт в 21:00» и «я в прошлую субботу …» получают корректные `date`/`time`/`date_label`; (б) `/status` показывает время старта сессии через `format_moment`/`describe_relative` по `clock`; (в) `SessionMeta.timestamp` (из `TimeProvider` 0.3) остаётся «временем сессии», relative-формат доступен генератору/реализатору 0.5 через `RelativeTimeResolver`; (г) опционально (не блокер): подавить в парсере слова, вошедшие в распознанное относительное выражение («суббота», «час»), чтобы не плодить узлы-мусор — только если полный pytest зелёный.
  - **Сценарий с концертом** (в `11` §3, ТС-04): `FakeTimeProvider` = 2026-12-27 10:00 UTC (воскресенье); «я вчера ходил на концерт в 21:00» → событие с `date=2026-12-26`, `time=21:00`, `date_label="вчера"`; `format_moment(2026-12-26T21:00Z, now)` → **«26 декабря, суббота, 21:00»**; `describe_relative` → «вчера»; вопрос «Что я делал вчера?» фильтрует событие по дате 2026-12-26 (существующая механика M19). Отдельно: `resolve_relative("через час", 2026-12-30T12:00Z)` → 13:00; `resolve_relative("в субботу", 2026-12-30T12:00Z)` → 2027-01-02 (суббота).
  - **Ограничение:** генерация текстовых ответов про будущие события («концерт в субботу») остаётся за Phase 1 (парсер/генератор); в 0.4 — механизм + даты существующих событий + форматирование. Явно фиксируем, чтобы Даша не требовала невозможного от парсера.

---

## 5. Логи: структурный лог и приватность (вопросы 5, 16)

### 5.1 Что уже есть

- `griga/logger.py:26–68` — `TraceLogger`: пишет `logs/session_<YYYY-MM-DD_HH-MM-SS>.txt` (при коллизии `_2`), шаги `Dialogue._trace(step, data)` — текст/JSON с отступами. Каталог `logs/` в `.gitignore` (как и `*.jsonl`, `*.log`). `Dialogue.trace=True` создаёт `TraceLogger`; CLI/agent включают `trace=True`.
- Шаги `_trace` в `Dialogue`: `USER_INPUT`, `TURN_MODE`, `PARSER_NODES`, `PARSER_STATEMENTS`, `PARSER_MARKERS`, `PARSER_ERROR`, `GRAPH_APPLIED`, `ACTIVATION`, `INTENT`, `SYMBOLIC_RESPONSE`, `LLM_PROMPT`, `LLM_MODEL`, `LLM_RAW_OUTPUT`, `VERIFIER_RESULT`, `LLM_RETRY`, `LLM_RETRY_OUTPUT`, `LLM_REJECTED`, `VERIFIER_DROP`, `ARBITER`, `FINAL_RESPONSE`, `REFLECTION`, `DEEP_PARSE` (см. `dialogue.py`).
- В `test_0_3_no_direct.py` `griga/logger.py` — allowlist для `datetime.now()` (логирование). Тесты `test_m30_2_trace_logger.py` закрепляют текстовый формат и имя файла — его не меняем.

### 5.2 Решение

- **Не дублировать:** текстовый `TraceLogger` остаётся «полной прозрачностью» (все шаги и сырые тексты, локально, git-ignore). Рядом пишется **структурированный JSONL** для разбора/анализа (машинный формат, без сырых текстов по умолчанию).
- **Классы в `griga/logger.py`:**
  - `StructuredLogger(log_dir=DEFAULT_LOG_DIR, *, clock: TimeProvider | None = None, session_id: str | None = None, channel: str | None = None, include_text: bool = False, max_event_chars: int = 8192, base_name: str | None = None)` — пишет `logs/session_<ts>.jsonl` (одна JSON-строка на событие, UTF-8, `ensure_ascii=False`). `clock` по умолчанию `SystemTimeProvider()`; **не читает `datetime.now()`/`time.time()` напрямую** — только `clock.now()`. `dt_ms` = миллисекунды между текущим и предыдущим событием по часам провайдера (с `FakeTimeProvider` — 0). `turn` — счётчик, увеличивается при `event == "USER_INPUT"` (старт с 0).
  - `SessionLogger(log_dir=DEFAULT_LOG_DIR, *, clock=None, session_id=None, channel=None, include_text=False, max_event_chars=8192)` — композит: создаёт `TraceLogger` (текст) и `StructuredLogger` с тем же stem (`session_<ts>`), `log(step, data)` пишет в оба; свойства `filepath` (текстовый — для совместимости с `dialogue.logger.filepath`), `jsonl_path`.
  - `Dialogue(trace=True)` без явного логгера создаёт `SessionLogger(clock=SystemTimeProvider(), ...)` (поведение trace сохраняется); CLI/agent передают `trace_logger=SessionLogger(clock=clock, session_id=meta.session_id, channel=meta.channel.value, include_text=cfg.logging.include_text, max_event_chars=cfg.logging.max_event_chars)`.
- **Схема JSONL v1 (одна строка = один объект):**
  ```json
  {"schema":"griga.trace.v1","seq":1,"ts":"2026-12-30T12:00:00+00:00","session_id":"…","channel":"cli","turn":1,"event":"USER_INPUT","dt_ms":0,"data":{"text_len":5,"text_sha256":"…"}}
  ```
  - `data` по умолчанию (`include_text=false`) — только безопасные метаданные: для текстовых шагов (`USER_INPUT`, `SYMBOLIC_RESPONSE`, `FINAL_RESPONSE`, `LLM_RAW_OUTPUT`, `LLM_RETRY_OUTPUT`, `LLM_REJECTED.fallback`, `VERIFIER_DROP.text`, `LLM_PROMPT.user/system`) — `text_len` + `text_sha256`; для парсера — счётчики/типы/связи без лемм; для `ACTIVATION` — количество + типы/активации без имён; для `VERIFIER_RESULT` — `allowed`, `reason`, `message_len/message_sha256`, число и коды нарушений; `ARBITER` — `winner`, `coverage_symbolic/llm`, `reason`; `INTENT`/`TURN_MODE`/`GRAPH_APPLIED`/`REFLECTION`/`DEEP_PARSE`/`LLM_MODEL` — как есть (безличные коды/числа); прочие шаги — рекурсивная санитизация (скаляры/короткие коды оставляем, длинные строки → len+sha256, списки/словари — с ограничением `max_event_chars`). При `include_text=true` пишется полный `data` (как в текстовом трейсе), размер строки ограничен `max_event_chars` (усечение с пометкой `truncated: true`).
  - `ts` — ISO aware UTC; `seq` — монотонный номер; `dt_ms` — целое ≥ 0; `session_id`/`channel` — из конструктора (могут быть `null` в легаси).
- **Конфиг `[logging]`:** `LoggingConfig(include_text: bool = False, max_event_chars: int = 8192)` в `griga/config.py`, секция `[logging]` в `config.toml`, валидация `max_event_chars >= 256`. Старые конфиги без секции → дефолты.
- **Приватность и DEBT:** `logs/` уже в `.gitignore`; JSONL тоже (`*.jsonl`, `logs/`). Логи **не пишутся в граф** (тест: число узлов/рёбер до/после ходов с логом не меняется; `logger.py` не импортирует storage/graph). `DEBT-107` закрывается частично (структурные логи; метрики — 0.9). **`DEBT-015` (TTL/удаление/экспорт личных данных) в 0.4 не входит** и не закрывается: явно фиксируем в отчёте/ADR-входе, несмотря на маршрутизацию триажа 0.1 в 0.4 (в плане 0.4 и DoD его нет); ротация/ретеншн логов — 0.9/приватность. `DEBT-014` (критерий перехода рабочая→долговечная память) также не входит в 0.4.
- **Тайминги:** без новых прямых чтений часов — `StructuredLogger` использует переданный `TimeProvider`; allowlist `test_0_3_no_direct.py` не расширяем.

---

## 6. Environment / BackgroundLoop (вопрос 6)

- **Пакет:** `griga/environment/` (`__init__.py`, `protocols.py`, `stubs.py`); только stdlib + `griga.session.time_provider`; обратных импортов в `dialogue/graph/storage/...` нет.
- **`protocols.py`:**
  ```python
  @dataclass(frozen=True)
  class EnvironmentEvent:
      kind: str                         # "message" | "timer" | "signal" | …
      payload: dict[str, Any] = field(default_factory=dict)
      at: datetime | None = None        # aware UTC; None — «сейчас среды»

  class Environment(Protocol):
      @property
      def clock(self) -> TimeProvider: ...
      def now(self) -> datetime: ...            # clock.now()
      def submit(self, event: EnvironmentEvent) -> None: ...
      def poll(self, *, limit: int = 0) -> list[EnvironmentEvent]: ...  # 0 = все
      def is_stopping(self) -> bool: ...
      def request_stop(self) -> None: ...

  @dataclass(frozen=True)
  class LoopReport:
      ticks: int = 0
      processed_events: int = 0
      actions: tuple[str, ...] = ()
      stopped: bool = False

  class BackgroundLoop(Protocol):
      @property
      def environment(self) -> Environment: ...
      @property
      def is_running(self) -> bool: ...
      def tick(self, *, now: datetime | None = None) -> LoopReport: ...
      def run_forever(self, *, max_ticks: int | None = None) -> LoopReport: ...
      def request_stop(self) -> None: ...
  ```
- **`stubs.py`:** `ManualEnvironment(clock)` — очередь `collections.deque` в памяти: `submit` добавляет, `poll` отдаёт и очищает (с `limit`), `now()` = `clock.now()`, стоп-флаг; **без потоков, таймеров, сна, сети**. `NoopBackgroundLoop(environment)`: `is_running = False`, `tick()` возвращает `LoopReport(ticks=0, processed_events=0, actions=(), stopped=False)` и ничего не делает (не вызывает `poll`, не пишет в граф), `run_forever()` → `NotImplementedError("background loop is deferred to Phase 1/3")`, `request_stop()` — no-op.
- **Встройка:** CLI/agent создают `environment = ManualEnvironment(clock)`, `background_loop = NoopBackgroundLoop(environment)`; ничего не запускается; `/status` печатает «фон: выкл (Phase 1/3)»; `BodyStub(resources, environment)` получает `environment` (см. §7). Реализация цикла/когнитивных функций — Phase 1/3, в 0.4 не делаем.

---

## 7. Body и ResourceManager (вопросы 7, 14)

- **Пакет:** `griga/body/` (`__init__.py`, `body.py`); зависит от `griga.session` (`ResourceManager`, `SessionBudget`, `QuotaExceededError`) и `griga.environment` (тип `Environment`); обратных импортов нет.
- **`Body` (Protocol):** ресурсный фасад «тела»: `acquire(owner_id, channel, *, slots=1, disk_mb=0.0) -> SessionBudget`, `release(owner_id, *, slots=None, disk_mb=None, budget=None) -> SessionBudget`, `available(owner_id) -> SessionBudget`, `pool() -> SessionBudget`; свойства `supports_threads: bool`, `supports_disk: bool`, `environment: Environment | None`; будущие операции `spawn_thread(owner_id, *, name="") -> ThreadHandle`, `allocate_disk(owner_id, *, mb: float) -> DiskAllocation` (протоколы-типы-заглушки `ThreadHandle`/`DiskAllocation` можно определить как `Protocol`/`Any` в `body.py`).
- **`BodyStub`:** единственная реализация 0.4 — **обёртка/фасад над `ResourceManager`**, без собственных таблиц, кэша, SQL и без дублирования логики квот: `self.resources = resources`; все 4 метода делегируют `ResourceManager`; `supports_threads = False`, `supports_disk = False`; `spawn_thread(...)` и `allocate_disk(...)` бросают `NotImplementedError("threads are deferred to Phase 4")` / `("disk is deferred to Phase 4")`. Потоки и диск не реализуются (Phase 4).
- **Точки входа:** `cli.py._run_chat` и `agent.py.main` вместо прямого `ResourceManager.acquire/release` используют `BodyStub(resources, environment)` → `body.acquire(...)` / `body.release(...)`; `ResourceManager` по-прежнему создаётся и передаётся в `BodyStub` (и в `ResourceManager` — тесты 0.3 не меняются). `Dialogue` ресурсы не трогает (0.3). Так заглушка — реальный путь, а не мёртвый код; `ResourceManager` не дублируется.

---

## 8. `scope`/`origin` при создании новых узлов (вопросы 8, 13)

**Фактический аудит точек создания на HEAD `64d1772`:**

| Точка | Что сейчас | Проблема | 0.4 |
|---|---|---|---|
| `griga/perception/materialize.py::_ensure_node` (144–216) | `scope=node_scope` (только `quarantine`), `origin=node_origin if quarantine else None` | обычные новые узлы получают `scope=NULL`, `origin=NULL` | вычислять слой/происхождение узла по тем же правилам, что ребро: quarantine → `quarantine/user`; личный (user-контекст) → `user/user`; ingest/legacy → `global/legacy`; писать и в колонки, и в `metadata` (как для рёбер) |
| `materialize.py::_new_edge` (392–415) | `scope=metadata.get("scope")`; при `session_id=None` `_apply_scope` выходит рано → `scope=None`; `origin=metadata.get("origin")` | legacy ingest (`cli.ingest`, `apply_parse` без session) даёт рёбра с `scope=NULL` | дефолт `scope`: `user` если `owner_id` (кроме quarantine) иначе `global`; `origin`: из metadata или `user`/`legacy`; для quarantine — `quarantine`/`user` |
| `materialize.py::_apply_statement` (467–541) | повтор/создание через `_new_edge`; при `service=None` (легаси/без owner) — `graph.add_edge` | та же дыра scope для `session_id=None` | закрывается `_new_edge` + нормализацией `graph.add_edge` |
| `graph/graph.py::add_node` (405–434) | ACL-проверка только если `scope` непустой; сохраняет как есть | прямые вызовы (azbuka, users, episode, рефлексия, тесты) дают NULL | после ACL-проверки (её условия не меняем!) при `node.scope is None`/`node.origin is None` заполнять дефолт: `scope = metadata.get("scope") or ("global" if owner_id is None else "user")` (quarantine/self не перетираем); `origin = metadata.get("origin") or` системный предикат (`seed=="self_model"`, `azbuka`, `source/seed` ∈ `system_sources`-подобные: `self_model/azbuka/synonyms/seed`) → `system`, иначе `user` при `owner_id` / `legacy`; `metadata` не переписывать, кроме уже существующего поведения |
| `graph/graph.py::add_edge` (436–527) | ACL только при явном scope; при пустом — пропуск; сохраняет как есть | прямые `add_edge` без слоя дают NULL | после ACL-проверки и разрешения `owner_id` из узлов: если `edge.scope is None` → `user` при `owner_id` иначе `global`; `origin` — из metadata/`origin` или `system`-предикат/`user`/`legacy`; условия ACL не менять (чтобы не сломать легаси-тесты) |
| `learning/episode.py::save_episode` (238–254) | `Node(..., owner_id=episode.owner_id)` без scope/origin | узел эпизода NULL (как 4 узла Даши в 0.3) | `scope = SCOPE_USER` если owner иначе `SCOPE_GLOBAL`; `origin = ORIGIN_INFERRED` |
| `learning/reflection.py::_create_reflection_node` (737–743) | `Node(...)` без scope/origin | узел рефлексии NULL | `scope = user` если `episode.owner_id` иначе `global`; `origin = inferred` |
| `memory/users.py::_create_user_node` (204–217), `_ensure_user_node` (257–267) | `Node(USER, owner_id=...)` без scope/origin | USER-узел профиля NULL | `scope = user` если owner иначе `global`; `origin = system` (профиль создан системой) |
| `memory/users.py::_merge_node` (218–255) | копия `Edge(...)` без scope/origin | копия ребра при слиянии дублей NULL | копировать `scope=edge.scope, origin=edge.origin` (если пусто — нормализация `graph.add_edge` не участвует, `save_edge` напрямую) |
| `graph/azbuka.py::_ensure_global_node` (219–248), `_ensure_azbuka_edge` (251–277) | `Node`/`Edge` без scope/origin | азбука создаёт NULL | `scope = global`, `origin = system` |
| `graph/edge_service.py::_normalize_layer` (182–221), `_contribute` (223–245), `ensure_mirror` (325–369) | рёбра нормализует (scope/origin/quarantine/зеркала) | **узлы не нормализует**; `sync_batch` рёбер — ок | оставляем как есть; при промоушене узлы уже с миграции 0.2; новых узлов сервис не создаёт |
| `dialogue.py::_ensure_self_node/_seed_self_model` (553–670) | явные `scope=global`, `origin=system` | ок | не меняем |

**Правила значений:** `scope` узлов ∈ {`global`, `user`, `self`, `quarantine`}, рёбер ∈ {`global`, `user`, `session`, `self`, `quarantine`} (CHECK 0.2); `origin` ∈ {`system`, `legacy`, `user`, `promoted`, `inferred`}. `NULL` после 0.2 — только «до миграции/неизвестно»; новые записи не NULL.

**Проверка:** тест-инвариант (`tests/test_0_4_scope_origin.py`) прогоняет репрезентативные сценарии на `MemoryStorage` (диалог пользователя, quarantine, `apply_parse(owner_id=None)` как ingest, `save_episode`, узел рефлексии, `UserDirectory.ensure`, `load_azbuka`, `_merge_node` при дублях) и проверяет у всех узлов/рёбер `scope`/`origin` не `None` и в допустимых множествах + ACL/карантин/канон+зеркало 0.2 не сломаны (существующие тесты `test_0_2_*` зелёные); `[pg]`-smoke: создать узел/ребро в пользовательской сессии временного пользователя → колонки не NULL, затем очистка. `scripts/migrate_0_2.py --check` на рабочей БД остаётся `CHECK OK`.

**Синхронизация с 0.2:** правила ACL (`_check_acl_write`, `enforce_acl`), карантин (`_apply_scope` для мировых утверждений), канон+зеркало (`EdgeService`), self-путь (`SelfFactsProvider`, `include_self`), `shared`-запрет — не меняются. Добавляем только заполнение колонок по умолчанию (для уже явно заданных слоёв поведение идентично). `12-acl-input.md` §5a («постоянные факты → user») сохраняется: `_apply_scope` уже пишет `user` для personal; новые узлы получают `user`.

---

## 9. Тесты (вопрос 9)

**Новые файлы (Антон):**
- `tests/test_0_4_cli_dialog.py`: `format_state_line`/`format_chat_status`/`format_dialogue_history`/`select_resume_session`; `Dialogue` с `resume_episode` восстанавливает `history`/`turn_index`/`last_response`, не воскрешает активацию; `EpisodeJournal` с готовым эпизодом сохраняет старые+новые ходы и не создаёт дубль рефлексии; `_run_chat` с `storage=MemoryStorage()` и подменённым `input` (последовательность: реплика → `/status` → `/history` → «пока») — сессия зарегистрирована/закрыта, ход записан, `--text` вывод не изменился (только `Гриша: …`), `--resume`/`--session` парсятся, неверный/чужой/закрытый id → rc=2; `--resume` находит последнюю открытую CLI-сессию; две сессии пользователя не смешиваются; легаси `Dialogue(graph, cfg)` работает.
- `tests/test_0_4_relative_time.py`: `resolve_relative` — «вчера/сегодня/завтра/позавчера/послезавтра», «через час/2 часа/30 минут/полчаса/3 дня/неделю», «в субботу» (четверг 24.12.2026 → 26.12.2026), «в прошлую субботу» (24.12 → 19.12), «в следующую субботу» (24.12 → 26.12 или 02.01 по правилу «строго после»), naивный `now` → `ValueError`; `describe_relative` («вчера», «через час», «в субботу», «сегодня»); `format_moment` с концертом: `2026-12-26 21:00 UTC` при `now=2026-12-27 10:00 UTC` → «26 декабря, суббота, 21:00»; `RelativeTimeResolver(FakeTimeProvider)`; интеграция: `PerceptionParser(cfg, clock=fake.now)` на «я вчера ходил на концерт в 21:00» → событие `date=2026-12-26`, `time=21:00`, `date_label=вчера`; вопрос «Что я ел вчера?» (`test_m19_timeline.py`) не сломан; отсутствие прямых `datetime.now/time.time` в `relative_time.py` (общий сканер 0.3).
- `tests/test_0_4_logs.py`: `StructuredLogger`/`SessionLogger` создают `.txt` и `.jsonl` в `tmp_path`; каждая строка JSONL — валидный JSON, поля `schema/seq/ts/session_id/channel/turn/event/dt_ms/data`; `seq` растёт, `turn` растёт на `USER_INPUT`; с `FakeTimeProvider` `ts` из fake, `dt_ms` считается; `Dialogue` пишет шаги (USER_INPUT, INTENT, FINAL_RESPONSE, при стилисте — VERIFIER_RESULT/ARBITER); по умолчанию в JSONL нет сырого текста реплики/ответа (проверка подстроки), есть `text_len`/`text_sha256`; `include_text=true` содержит текст; выключение `trace=False` не создаёт файлов; граф не меняется (узлы/рёбра до/после); `logger.py` не импортирует storage/graph; `.gitignore` содержит `logs/` и `*.jsonl`.
- `tests/test_0_4_environment.py`: `isinstance`/`runtime_checkable` для `ManualEnvironment`/`NoopBackgroundLoop`; `submit/poll/limit/стоп`; `tick()` → нулевой `LoopReport`; `run_forever()` → `NotImplementedError`; `threading.active_count()` не растёт; пакет не импортирует `dialogue/graph/storage`.
- `tests/test_0_4_body.py`: `BodyStub` делегирует `acquire/release/available/pool` (равный результат `ResourceManager` с `FakeTimeProvider`/`MemoryStorage`); `supports_threads/supports_disk` False; `spawn_thread`/`allocate_disk` → `NotImplementedError`; в исходниках `cli.py`/`agent.py` есть `BodyStub`; `BodyStub` не создаёт таблиц/состояния.
- `tests/test_0_4_scope_origin.py`: инвариант «нет NULL» по всем точкам (см. §8), допустимые значения, 0.2-инварианты (ACL-03/06/07/08, `mirror_of`), `save_episode`/рефлексия/`UserDirectory`/`azbuka`/ingest; `[pg]`-smoke (маркер `pg`, skip без БД): `add_node`/`add_edge` в пользовательской сессии временного пользователя → колонки не NULL; очистка.
- `tests/test_0_4_visualization_live.py`: `snapshot(scope="live")` возвращает видимый срез графа (global+user+session), `set_memory` подсвечивает активные; HTTP `/api/graph?owner_id=live` 200 и содержит мета `scope=live`; `max_nodes` обрезает срез и ставит `truncated=true` (малый лимит в тестовом конфиге); `index.html` содержит кнопку `data-scope="live"`; старые тесты визуализации зелёные.
- `[pg]`-тесты 0.2 (закрытие D-04 из `phase0-02/14-known-limitations.md`): 4 коротких теста в `tests/test_0_4_pg_acl.py` (CHECK `scope`/`origin` на nodes/edges, частичные уникальные индексы/дубли в слое, фильтры `include_self/include_quarantine` в SQL, ACL-запрет записи в general через `[pg]`); skip при недоступной БД с фиксацией в отчёте.

**Расширение сканера (`test_0_3_no_direct.py`):** основные паттерны (`time.time(`, `datetime.now(`, …) уже проверяют все файлы `griga/**` — новые модули покрыты автоматически; allowlist не расширяем (StructuredLogger — через `clock.now()`). Добавляем в `test_0_4_*` (или в `test_0_3_no_direct.py` без изменения allowlist) проверку «нет обратных импортов» для `griga/environment/`, `griga/body/` и `griga/session/relative_time.py`; runtime-mock `os.statvfs`/`shutil.disk_usage` уже покрывает `ResourceManager` — добавляем в тот же тест вызов через `BodyStub`/`ManualEnvironment.tick()` (не читают диск/время).

**Критерий «зелёного»:** `pytest -q -o addopts=` → 0 failed; базово **1281 passed / 6 skipped** + новые passed (зафиксировать фактические числа); `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed, `allowed=True` ×25; `capture_regression_baseline.py --check` → `CHECK OK` (baseline не перезаписывать; заморозка даты из 0.3 работает); `pyflakes griga scripts` без новых ошибок (известные 4 `imported but unused`, включая `scripts/demo_validation.py RelationType`); `scripts/migrate_0_2.py --check` → `CHECK OK`; `[pg]`-тесты — PASS или явный skip (не выдавать skip за PASS); Даша 18/6 и «пользователь» 200/258 неизменны; три профиля.

---

## 10. Сроки и урезание (вопрос 10)

**Реалистичный срок:** 4 полных дня Антона (P1–P8) + 1 день Даши параллельно/после; запас 1 день на фиксы. Исходные 3–5 дней — **реальны**, если не расширять объём сверх контракта.

**План при затягивании (в порядке отказа от вспомогательного):**
1. `/sessions`, `/help`, `/graph` live-режим и кнопка «Активный срез» (оставить существующий `visualize --node` и `build_snapshot` с активацией — DoD визуализации выполняется «открывается и показывает активный срез: узлы, рёбра, подсветка активных»; live-режим — приоритет №1 после базовых).
2. `[visualization] max_nodes`-лимит (оставить как есть, графы 200–300 узлов безопасны).
3. Расширенные поля JSONL (оставить минимальный набор: `event/seq/ts/turn/dt_ms/allowed/reason/intent/winner/counts`).
4. `[pg]`-тесты D-04 0.2 (перенести в 0.5/0.9 с записью в отчёт; skip фиксировать).
5. Подавление слов относительных дат в парсере (оставить как ограничение Phase 1).
6. `agent.py` `/status` расширение.
7. Возврат с выбором из списка сессий (оставить только `--resume`/`--session`).

**Не урезаем (DoD):** цикл диалога + история + сохранение сессии + возврат; D3 открывается и показывает активный срез (в т.ч. подсветку активных); relative time через `TimeProvider` («вчера», «через час», «в субботу», концерт); структурированный лог JSONL + текстовый, не в граф; `Environment`/`BackgroundLoop` заглушки; `Body`-заглушка (фасад над `ResourceManager`); `scope`/`origin` не NULL во всех точках создания; новые тесты; ADR-вход; регрессия 25 реплик/baseline `--check`; 1281+ тесты; `pyflakes`; `migrate_0_2.py --check`; Даша 18/6 и «пользователь» 200/258; легаси `Dialogue`; git-гигиена; `main` не тронут.

---

## 11. Синхронизация с 0.5 и ADR (вопросы 11, 12)

- **Что должно быть готово до 0.5 (realizer без LLM):** CLI-диалог (`chat`, цикл, `--text`), история и возврат сессии (`--resume`/`--session`, эпизод), relative time (`griga/session/relative_time.py` + даты событий в парсере), JSONL-логи для отладки, `Dialogue.turn`/`TurnResult` без изменения контракта, легаси `Dialogue` без меты, baseline `--check`. Всё это входит в 0.4; `Body`/`Environment` 0.5 не требуют (но интерфейсы есть).
- **Зависимость от 0.6 (`answer_trace`):** JSONL-лог даёт машиночитаемые шаги/вердикты/тайминги; 0.6 сможет строить трассировку поверх него, не меняя формат (расширение полей — обратно совместимо по `schema`).
- **ADR (вопрос 12):** ADR по ACL (0.2) и контракту сессии (0.3) пишет пользователь; их отсутствие не блокирует 0.4. **Рекомендация по 0.4:** пользователь пишет ADR на основе `12-adr-input.md` (как в 0.2/0.3); если пользователь предпочтёт поручить текст — `12-adr-input.md` содержит готовый проект, но решение об авторстве фиксирует пользователь/лид, а не архитектор. Реализация и приёмка идут по `11-0-4-contract.md`; ADR-текст не блокер, но должен быть создан до закрытия фазы (как и ADR 0.2/0.3).
- **Не в 0.4:** LLM/realizer (0.5), `answer_trace` (0.6), рефлексия/гештальты (0.7), trust (0.8), хвосты/DEBT-015/DEBT-014/шифрование (DEBT-016)/мёртвый код (0.9), потоки/диск (Phase 4), гормоны (Phase 2), фоновый цикл (Phase 1/3), Telegram/API-адаптеры. `DEBT-101` остаётся открытым (резюме не пересписывает слот; reconcile — 0.9).

---

## 12. Задачи Антону (порядок по зависимостям)

> Пути — от корня `H:\GRISHA\griga-v01`. Коммиты не делать; в `20-anton-report.md` — план коммитов `feat(0.4)`/`test(0.4)`/`docs(0.4)`; фактический коммит/пуш — лид после приёмки Даши. Перед работой — `git status --porcelain`, `git rev-parse HEAD` (ожидается `64d1772`), `main`/`origin/main` = `985463a`; `.env` не читать/не цитировать; 17 удалённых и личный txt не трогать.

**P1. Relative time (0.5 дня, независим)**
- Новый `griga/session/relative_time.py`: `RelativeTimeResult`, `resolve_relative`, `describe_relative`, `format_moment`, `RelativeTimeResolver`; stdlib + `griga.session.time_provider`; валидация aware; без прямых часов.
- `griga/perception/timeutil.py`: делегировать относительные даты в модуль (сигнатура `find_date_expression(text, now=None)` сохраняется; `RELATIVE_DAYS` оставить).
- Тесты: `tests/test_0_4_relative_time.py` (включая концерт 26.12.2026, суббота, 21:00; `test_m19_timeline.py` зелёный).
- Предлагаемый коммит: `feat(0.4): relative time resolver and formatter in session package`.

**P2. Конфиг `[logging]`/`[visualization]` и structured logs (0.5 дня, зависит от P1 по стилю/тестам)**
- `griga/config.py`: `LoggingConfig(include_text=False, max_event_chars=8192)`, `VisualizationConfig(max_nodes=500)`, поля `Config.logging`/`Config.visualization`, парсинг/валидация; `config.toml` — секции `[logging]`, `[visualization]` с комментариями.
- `griga/logger.py`: `StructuredLogger`, `SessionLogger` (текст+JSONL, общий stem), схема v1 `schema/seq/ts/session_id/channel/turn/event/dt_ms/data`, редактирование `data` по таблице `11-0-4-contract.md` §4; `TraceLogger` API не менять; `Dialogue(trace=True)` → `SessionLogger`; `cli.py`/`agent.py` передают `SessionLogger(clock=clock, session_id=meta.session_id, channel=..., include_text=cfg.logging.include_text, max_event_chars=cfg.logging.max_event_chars)` и печатают оба пути.
- Тесты: `tests/test_0_4_logs.py`; существующие `test_m30_2_trace_logger.py` зелёные.
- Коммит: `feat(0.4): structured JSONL dialogue logs and logging/visualization config`.

**P3. `Environment`/`BackgroundLoop` и `Body` (0.5 дня, зависит от P2 для конфиг-паттернов)**
- `griga/environment/{__init__,protocols,stubs}.py`; `griga/body/{__init__,body}.py` (`Body` Protocol, `BodyStub` фасад).
- Встройка в `cli.py`/`agent.py`: `environment = ManualEnvironment(clock)`, `background_loop = NoopBackgroundLoop(environment)`, `body = BodyStub(resources, environment)`; `acquire`/`release` через `body`; `/status` — «фон: выкл (Phase 1/3)». Поведение/rc существенно не меняются.
- Тесты: `tests/test_0_4_environment.py`, `tests/test_0_4_body.py`; `test_0_3_integration.py` (проверки исходников про `resources.release`) — при необходимости обновить проверку на `body.release` (сохранив смысл: точка входа освобождает слот).
- Коммит: `feat(0.4): Environment/BackgroundLoop stubs and Body facade over ResourceManager`.

**P4. `scope`/`origin` во всех точках создания (0.5–1 день, независим)**
- Правки по таблице `11-0-4-contract.md` §7: `materialize.py` (`_ensure_node`, `_new_edge`), `graph/graph.py` (`add_node`, `add_edge` — дефолты после ACL-проверки), `learning/episode.py` (`save_episode`), `learning/reflection.py` (узел рефлексии), `memory/users.py` (`_create_user_node`, `_ensure_user_node`, `_merge_node`), `graph/azbuka.py` (узлы/рёбра). `EdgeService` не дублировать.
- Тесты: `tests/test_0_4_scope_origin.py` (инвариант + 0.2-регрессия), `tests/test_0_4_pg_acl.py` (`[pg]`, закрытие D-04; skip без БД).
- Проверки: все `test_0_2_*.py` зелёные; `scripts/migrate_0_2.py --check` → `CHECK OK`; SQL-сверка Даши/пользователя — без изменений.
- Коммит: `fix(0.4): fill scope/origin on every node/edge creation path`.

**P5. CLI-диалог: команды, состояние, история, возврат (1–1.5 дня, зависит от P1, P2, P4)**
- `griga/interfaces/commands.py` (`AgentCommand`, `parse_command`; `agent.py` реэкспортирует).
- `griga/learning/episode.py`: `EpisodeJournal(..., episode: SessionEpisode | None = None)` (при переданном — использовать его, `ended_at=None`); `griga/dialogue.py`: `Dialogue(..., resume_episode: SessionEpisode | None = None)` — восстановление `history`/`turn_index`/`last_response`, без активации; `close_session` не меняем (идемпотентность рефлексии уже есть).
- `griga/interfaces/cli.py`: `--resume` в `build_parser`; `_run_chat(..., resume=False, session_id=None, storage=None)`; `try/finally` вместо `with storage:`; `select_resume_session`, `format_state_line`, `format_chat_status`, `format_dialogue_history`, `format_sessions`; команды `/help`, `/status`, `/history [N]`, `/sessions`, `/graph`, `/exit` (+ прежние слова выхода); загрузка эпизода при resume; печать строки состояния после хода только в интерактивном режиме; `--text` без строки состояния; `/graph` поднимает фоновый `VisualizerServer` на живом графе (см. P6) и обновляет `set_memory(turn.memory)`.
- `agent.py`: опционально расширить `format_status` (сессия/бюджет, параметры по умолчанию) и использовать общий `commands.py`; `/history` не менять.
- Тесты: `tests/test_0_4_cli_dialog.py`; существующие `test_cli.py`, `test_agent_cli.py` зелёные; smoke `chat --text` (временный пользователь, очистка) и интерактивный сценарий с `--resume` (MemoryStorage в тестах; `[pg]` smoke — временный пользователь с очисткой).
- Коммит: `feat(0.4): CLI dialog commands, state, history restore and session resume`.

**P6. Визуализация: live-срез, память диалога, лимит (0.5 дня, зависит от P2/P5)**
- `griga/visualization/server.py`: `_scope_data("live")`, пропуск `"live"` в `_scope`, `set_memory(memory)`, лимит `max_nodes` из `cfg.visualization.max_nodes`, meta `total_node_count/total_edge_count/truncated/source/session_id`; `snapshot.py` не ломать.
- `griga/visualization/static/index.html` (кнопка `data-scope="live"`), `app.js` (scope live, чтение `owner_id` из URL, отображение источника); `agent._open_visualizer`/`cli` `/graph` — используют один код (например, вынести в `griga/interfaces/graph_view.py` или метод сервера).
- Тесты: `tests/test_0_4_visualization_live.py`; старые `test_visualization.py`, `test_m28_admin_visualization.py` зелёные.
- Коммит: `feat(0.4): live dialogue slice and working-memory highlight in D3 visualizer`.

**P7. Тесты-инварианты, сканер, гигиена (0.5 дня, по мере готовности P1–P6)**
- Дополнить сканер (`test_0_3_no_direct.py`) проверками обратных импортов новых пакетов и runtime-mock через `BodyStub`/`ManualEnvironment` (allowlist не расширять); убедиться, что все новые тесты зелёные; полный прогон; регрессия 25 реплик; `capture_regression_baseline.py --check`; `pyflakes`; `migrate_0_2.py --check`; 0.1 `--check`; `pytest -m pg`; SQL-сверка Даша/пользователь; `git status`/`git diff --stat`.
- Коммит: `test(0.4): contract invariants, scanner coverage and regression checks`.

**P8. Отчёт и документы (0.5 дня)**
- `bug-reports/phase0-04/20-anton-report.md`: файлы/строки, изменения конфига (без новых таблиц), результаты всех проверок с фактическим выводом, план коммитов, ограничения (DEBT-101 resume, парсер future-tense, DEBT-015/014 вне 0.4, `[pg]`-skip если был).
- Коммит (после приёмки): `docs(0.4): Anton implementation report`; сам ADR — пользователь.

**Обязательные проверки Антона (фактический вывод в отчёт):**
1. `pytest -q -o addopts=` → 0 failed; базово **1281 passed / 6 skipped**; новые `test_0_4_*` зелёные (passed = 1281 + новые).
2. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; 25 реплик `allowed=True` ×25; `capture_regression_baseline.py --check` → **CHECK OK**; baseline не перезаписывать.
3. `pyflakes griga scripts` — без новых ошибок (известные 4 `imported but unused`).
4. `scripts/migrate_0_2.py --check` → **CHECK OK**; `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) → OK.
5. `pytest -q -o addopts= -m pg` — новые `[pg]` PASS или явный skip (D-04: фиксировать, не выдавать skip за PASS).
6. Даша = **18 узлов / 6 рёбер** (фактически 5 `scope=user`, 1 `scope=session`), «пользователь» = **200 / 258**, `python -m griga users` — три профиля (`пользователь`, `Саша`, `Даша`), без изменений состава/чисел.
7. `git status --porcelain`/`git diff --stat`: только ожидаемые файлы + `bug-reports/phase0-04/`; 17 удалённых `bug-reports/*.md` в рабочем дереве (` D`), не в индексе; личный txt в `docs/` не в индексе; `main`/`origin/main` = `985463a`; коммитов/пуша нет; `.env` не читался.

---

## 13. Требования к Даше (вопрос 3 задачи; полный текст — `13-dasha-requirements.md`)

- Даша пишет `21-dasha-scenarios.md` (ТС-01…ТС-11) и `22-dasha-report.md` (`ТС | PASS/FAIL | факт | доказательство`); дефекты — Антону с шагами воспроизведения; сама не чинит.
- **Только её граф:** профиль «Даша» `id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, эталон на входе и выходе — **18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`, `origin=user`) и **0 узлов с NULL scope/origin**; «пользователь» — **200 / 258**; три профиля. Проверки записи/сессий/квот — на `MemoryStorage` или временных пользователях с очисткой; CLI smoke — временный пользователь; её подграф не засорять (никаких тестовых фактов в него); после прогона — SQL-сверка 18/6 и 200/258.
- Сценарии покрывают: CLI-диалог (цикл, история, состояние, сохранение сессии, возврат `--resume`/`--session`, легаси `--text`), D3 live-срез/активацию/`max_nodes`/статику без сети, relative time (`вчера`, `через час`, `в субботу`, концерт, `FakeTimeProvider`), JSONL-логи (схема, тайминги, вердикты, без текстов, не в граф, git-ignore), `Environment`/`BackgroundLoop`, `Body`, `scope`/`origin` (инвариант, 0.2 не сломан, `migrate --check`), тесты, ADR-вход, регрессию/baseline/гигиену.
- «Зелёный» ТС — только полное выполнение с воспроизводимым доказательством; частичное = FAIL (никаких «условных PASS»; `[pg]` skip фиксируется как непроверенное, не PASS).

---

## 14. Риски и ограничения (сводно)

| Риск | Мера / граница |
|---|---|
| D3/память: большой граф → тяжёлый JSON/браузер | Снимок только выбранного среза; `[visualization] max_nodes=500` + `truncated`; D3 в браузере; сервер stdlib; `/graph` в чате не создаёт второй граф. 32 GB RAM не превышаем (граф и так один в памяти, DEBT-104). |
| CLI ломает 1281 тест / 25 реплик | Все новые параметры опциональны; `--text` вывод не меняется; строки состояния только интерактивно; `Dialogue` без меты работает; `agent`-функции с дефолтными параметрами; полный pytest + baseline `--check`. |
| Relative time плавает в тестах | Только `FakeTimeProvider`/`now` аргументом; прямых `datetime.now()`/`time.time()` нет; сканер 0.3. |
| Парсер не понимает будущие события («в субботу концерт») | В 0.4 механизм + даты существующих событий + форматирование; «концерт» проверяется через `FakeTimeProvider` («вчера» → 26.12.2026, суббота, 21:00) и unit-тесты `resolve/format`; полный NLU — Phase 1 (зафиксировать в ADR-входе и 13, чтобы не было ложного FAIL). |
| `scope`/`origin` ломает ACL 0.2/легаси-тесты | Дефолты в `graph.add_node/add_edge` — после существующей ACL-проверки (её условия не меняются); явные слои не перетираются; полный pytest 0.2-тестов + `migrate --check`. |
| Логи приватность | `logs/` git-ignore; JSONL без сырых текстов по умолчанию (`include_text` в `[logging]`); логи не в граф; `DEBT-015` вне 0.4 — не выдавать за закрытый. |
| Resume и квоты (DEBT-101) | Возврат не берёт второй слот; `release` с `GREATEST(0)`; «подвисший» слот при аварии — известное ограничение до 0.9; не блокер DoD. |
| Save-процесс: логи пишутся в `logs/` (не в git) | Проверка `git status` в отчёте; `*.jsonl`/`logs/` в `.gitignore` уже есть. |
| Срок | 4 дня Антона + 1 день Даши; план урезания §10; DoD не урезаем. |
| `main`/грязное дерево | `main`/`origin/main` = `985463a`; 17 удалённых и личный txt не в индексе; коммиты только лид. |

---

## 15. DoD 0.4 (чек-лист приёмки; не урезать)

- [ ] **CLI-диалог:** цикл «реплика → ответ → повтор», `--text` без изменений; `/status`, `/history [N]`, `/help`, `/exit` (и русские слова выхода); строка состояния после хода в интерактивном режиме; сохранение сессии через `SessionRegistry` (`register` при старте, `touch` на ходе, `close` при выходе); возврат `--resume`/`--session` с восстановлением истории из эпизода; `Dialogue` без `session_meta` работает (легаси).
- [ ] **Визуализация D3:** открывается (`griga visualize` и `/graph` в чате), показывает активный срез (узлы, рёбра, подсветка активных), live-срез `owner_id=live`, `set_memory` обновляет активацию, `max_nodes`/`truncated`; старые тесты визуализации зелёные; без сети/новых зависимостей.
- [ ] **Relative time через `TimeProvider`:** `resolve/describe/format` работают для «вчера», «через час», «в субботу»; сценарий с концертом «26 декабря, суббота, 21:00» с `FakeTimeProvider`; интеграция с `timeutil`/парсером; прямых часов нет; `test_m19_timeline.py` зелёный.
- [ ] **Логи:** текстовый трейс в `logs/` + JSONL `logs/session_*.jsonl` (схема v1, шаги, тайминги через `clock`, вердикты, счётчики); по умолчанию без сырых текстов (`include_text` в `[logging]`); в граф не пишутся; `logs/`/`*.jsonl` в `.gitignore`.
- [ ] **`Environment`/`BackgroundLoop`:** интерфейсы + `ManualEnvironment`/`NoopBackgroundLoop`; без потоков/таймеров/сна; встроены в создание CLI/agent; `/status` показывает «фон: выкл»; `run_forever` → `NotImplementedError`.
- [ ] **`Body`:** `Body` Protocol + `BodyStub` — фасад над `ResourceManager`, без дублирования/собственного состояния; `acquire/release` делегируют; `spawn_thread/allocate_disk` → `NotImplementedError`; точки входа используют `BodyStub`.
- [ ] **`scope`/`origin`:** новые узлы/рёбра получают не-NULL `scope`/`origin` во всех точках (materialize/узлы, `graph.add_node/add_edge`, episode, рефлексия, users, azbuka, `_merge_node`, legacy ingest); 0.2 ACL/карантин/канон+зеркало/self не сломаны; `migrate_0_2.py --check` OK.
- [ ] **Тесты:** новые `tests/test_0_4_*.py` (CLI, relative time, логи, environment, body, scope/origin, visualization live, `[pg]` D-04) зелёные; сканер покрывает новые модули (обратные импорты, runtime-mock); 0 старых падений.
- [ ] **Регрессия:** `pytest -q -o addopts=` 0 failed (базово 1281 passed / 6 skipped + новые); 25 реплик — 9 passed, `allowed=True` ×25; `capture_regression_baseline.py --check` → `CHECK OK` (baseline не перезаписан); `pyflakes griga scripts` без новых ошибок; все `--check` 0.1 → OK; `[pg]` — PASS или явный skip.
- [ ] **Даша 18/6, «пользователь» 200/258, три профиля** — не изменены; тестовые записи не попали в их графы; SQL-сверка до/после.
- [ ] **ADR:** `12-adr-input.md` готов (Body, Environment/BackgroundLoop, логи, relative time, CLI/D3/scope-origin, альтернативы, ограничения); рекомендация об авторстве зафиксирована; ADR-текст пользователя не подменяется текстом архитектора/Даши.
- [ ] **Гигиена:** только `foundation`; `main`/`origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался; коммитов/пуша исполнителями нет; отчёты `20/21/22` заполнены; `99-final-report.md` — лид.

---

## 16. Открытые вопросы («доуточнить», с рабочим решением по умолчанию)

1. **Авторство ADR 0.4** — по умолчанию: пишет пользователь на основе `12-adr-input.md` (как 0.2/0.3); если пользователь делегирует — текст в `12-adr-input.md` готов; не блокер реализации. Решение фиксирует пользователь/лид.
2. **Флаг возврата:** `--resume` (последняя открытая CLI-сессия) + `--session <id>` (конкретная) — по умолчанию так; выбрать из списка в интерактиве — вспомогательное, можно урезать.
3. **Семантика «в субботу» для прошедшего времени** — по умолчанию ближайшая будущая (включая сегодня), «в прошлую субботу» — явно; авто-определение времени глагола — Phase 1.
4. **`[visualization] max_nodes=500`** — значение по умолчанию; при желании лида изменить в конфиге без правки кода.
5. **`[logging] include_text=false`** — по умолчанию; включение — осознанно локально, в git не коммитится (logs/).
6. **DEBT-015/014** — триаж 0.1 отнёс их к 0.4, но в плане/DoD 0.4 их нет: не закрываем, фиксируем как отложенные (0.9/приватность); подтвердить у лида.
7. **`/graph` live-режим** — приоритет после базовых доработок; при затягивании — оставить существующий `visualize --node` (см. §10).

