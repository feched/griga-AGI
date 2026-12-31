# 12-adr-input.md — Вход для ADR блока 0.4 «Тело v0»

**Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `64d1772`. **Блок:** 0.4. **Статус входа:** готов.

**Кто пишет ADR (рекомендация архитектора):** по общему правилу фазы (0.2 ACL, 0.3 контракт сессии) ADR пишет **пользователь**; этот файл — вход/проект, не ADR. Реализация 0.4 и приёмка Даши идут по контракту `11-0-4-contract.md` и **не блокируются** отсутствием текста ADR (как в 0.2/0.3). Если пользователь решит делегировать текст — материал ниже готов к переносу; решение об авторстве остаётся за пользователем/лидом. Рекомендуемый формат: **один ADR на блок** (следующий номер после `051` — `052`, проверить `docs/adr/README.md`) с 7 разделами решений; допустимо разбить на 4 коротких ADR (Body, Environment/BackgroundLoop, логи, relative time).

ADR по ACL (`phase0-02/12-acl-input.md`) и по контракту сессии (`phase0-03/12-adr-input.md`) — также пишет пользователь; их отсутствие 0.4 не блокирует и 0.4 их не переписывает.

---

## 1. Контекст

- После 0.2/0.3 есть слои `scope/origin`, `SessionMeta`/`SessionBudget`/`Channel`, `TimeProvider`, `SessionRegistry` (таблица `sessions`), `ResourceManager` (`user_quotas`/`resource_pool`), но:
  - CLI `chat` — цикл уже есть, но нет команд состояния/истории/возврата сессии, история не восстанавливается после перезапуска;
  - D3-визуализатор уже работает как отдельный процесс (`visualizer`), но не показывает активный срез и активацию текущего диалога;
  - относительное время понимается только как даты «сегодня/вчера/позавчера/завтра/послезавтра» (`perception/timeutil.py`), нет «через час», «в субботу», обратного форматирования;
  - есть текстовый трейс `logs/session_*.txt` (`TraceLogger`), нет машиночитаемого структурированного лога;
  - нет места под `Environment`/`BackgroundLoop` (Phase 1/3) и `Body` (потоки/диск — Phase 4);
  - новые узлы/рёбра вне штатной миграции 0.2 могут получать `scope/origin = NULL` (хвост 0.3).
- 0.5 (realizer без LLM) должен работать в диалоговом окне, с историей, временем и логами; 0.6 (`answer_trace`) опирается на логи и окно. 0.4 разблокирует 0.5/0.6.
- Принципы фазы: не сносить — надстраивать; без нового хардкода (конфиг); `SessionMeta`/`TimeProvider` — параметры; логи не в граф (DEBT-104); бюджет 8 GB VRAM / 32 GB RAM; регрессия 25 реплик не хуже baseline; Даша 18/6 и «пользователь» 200/258 не меняются.

## 2. Решение (что фиксировать в ADR)

1. **CLI как диалоговое окно.**
   - `griga chat` — цикл «реплика → ответ → повтор»; выход по словам/`/exit`; `--text` — один ход с прежним выводом (только `Гриша: …`).
   - Команды `chat`: `/help`, `/status`, `/history [N]`, `/sessions`, `/graph`, `/exit`; после хода в интерактивном режиме — компактная строка состояния (ход, короткий id сессии, слоты, top-3 активных узла).
   - Сохранение сессии — через `SessionRegistry` 0.3 (`register` при старте/возврате, `touch` на каждом ходе в `Dialogue.turn`, `close` при выходе; `release` слота — точкой входа один раз).
   - Возврат: `griga chat --resume` (последняя открытая CLI-сессия пользователя) и `--session <id>` (конкретная открытая); при возврате квота не запрашивается повторно, история восстанавливается из сохранённого эпизода (`load_episode` → `Dialogue(resume_episode=...)`): `history`, `turn_index`, `last_response`; активация прошлых ходов не восстанавливается (M50); закрытие сохраняет объединённый эпизод (рефлексия идемпотентна по `episode_id`).
   - Легаси `Dialogue(graph, cfg)` без `session_meta`/`resume_episode` работает как раньше.
2. **Визуализация D3 (доработка существующей, не переписывание).**
   - D3 в браузере, статика локальная (`griga/visualization/static/vendor/d3.min.js`), сервер — stdlib `ThreadingHTTPServer` на `127.0.0.1`, без новых зависимостей и без сети.
   - Live-срез `owner_id=live` — видимый срез `KnowledgeGraph` текущей сессии (global + user + session); `VisualizerServer.set_memory(memory)` подсвечивает активные узлы/рёбра `Spreader`; `/graph` в `chat`/`agent` поднимает фоновый сервер в том же процессе с тем же объектом графа (второй граф не грузится) и обновляет память после каждого хода; `griga visualize` остаётся отдельным процессом.
   - Ограничение снимка `[visualization] max_nodes = 500` (конфиг), в meta — `truncated`, `total_node_count/edge_count`.
3. **Relative time.**
   - Новый модуль `griga/session/relative_time.py` (stdlib + `TimeProvider`, без обратных импортов): `resolve_relative(text, now)`, `describe_relative(moment, now)`, `format_moment(moment, now)`, `RelativeTimeResolver(clock)`.
   - Правила: «сегодня/вчера/позавчера/завтра/послезавтра»; длительности «через N минут/часов/дней/недель», «через час», «полчаса»; дни недели «в субботу» (ближайшая будущая, включая сегодня), «в прошлую/следующую субботу»; ISO-дата сохраняет приоритет. Формат `format_moment`: «26 декабря, суббота, 21:00» (месяцы в родительном падеже, день недели, `HH:MM`, год при отличии от года `now`).
   - Все вычисления — от переданного aware `now` (в продакшне `TimeProvider.now()`, в тестах `FakeTimeProvider`); прямых `datetime.now()` нет.
   - Интеграция: `perception/timeutil.find_date_expression` делегирует относительные выражения в модуль (поведение «вчера/сегодня/позавчера» сохранено; `test_m19_timeline.py` зелёный); парсер передаёт `self.clock` (уже `SystemTimeProvider().now`); `/status` использует `format_moment`/`describe_relative`; модуль готов для генератора/реализатора 0.5.
   - **Ограничение:** парсер 0.4 понимает относительные даты в уже поддерживаемых конструкциях (прошедшие события первого лица, вопросы о датах); фразы вида «концерт в субботу»/«через час встреча» как будущие факты не разбираются — доработка парсера/генератора Phase 1. Сценарий «концерт» проверяется через `FakeTimeProvider` (2026-12-26 — суббота, 21:00) и форматирование.
4. **Логи.**
   - Текстовый `TraceLogger` (`logs/session_<ts>.txt`, полные тексты, `.gitignore`) остаётся без изменений.
   - Добавляется `StructuredLogger` (JSON Lines, `logs/session_<ts>.jsonl`) и композит `SessionLogger` (единый `.log(step, data)` пишет оба файла с общим stem); `Dialogue(trace=True)` создаёт `SessionLogger`.
   - JSONL schema v1: `schema="griga.trace.v1"`, `seq`, `ts` (через `TimeProvider`), `session_id`, `channel`, `turn`, `event`, `dt_ms` (Δ по часам провайдера), `data`.
   - Приватность: по умолчанию `include_text=false` — в `data` только метаданные/коды/счётчики/вердикты/длины и sha256 текстов (без сырых реплик/лемм); `include_text=true` — только осознанно через `[logging]` (локально, `logs/` в `.gitignore`). `[logging] max_event_chars = 8192`.
   - Логи **не пишутся в граф** (DEBT-104); `logger.py` не зависит от storage/graph. DEBT-107 закрывается частично (структурные логи; метрики — 0.9). **DEBT-015** (TTL/удаление/экспорт личных данных) и **DEBT-014** (критерий перехода рабочая→долговечная память) **не входят в 0.4** и не закрываются, несмотря на маршрутизацию триажа 0.1; выносятся на 0.9/отдельный блок приватности.
5. **`Environment` / `BackgroundLoop` (только интерфейсы/заглушки, Phase 1/3).**
   - Пакет `griga/environment/`: `Environment` Protocol (`clock`, `now()`, `submit(EnvironmentEvent)`, `poll(limit=0)`, `is_stopping()`, `request_stop()`), `BackgroundLoop` Protocol (`environment`, `is_running`, `tick(now=None) -> LoopReport`, `run_forever(max_ticks=None)`, `request_stop()`), `EnvironmentEvent`, `LoopReport`.
   - Заглушки: `ManualEnvironment(clock)` — очередь событий в памяти; `NoopBackgroundLoop` — `is_running=False`, `tick()` → нулевой `LoopReport`, `run_forever()` → `NotImplementedError("background loop is deferred to Phase 1/3")`; без потоков/таймеров/сна/сети.
   - Встройка: CLI/agent создают `ManualEnvironment(clock)` и `NoopBackgroundLoop`; цикл не запускается; `/status` показывает «фон: выкл (Phase 1/3)». Реализация фонового цикла/когнитивных функций — Phase 1/3.
6. **`Body` (заглушка-фасад над `ResourceManager`, Phase 4 — потоки/диск).**
   - Пакет `griga/body/`: `Body` Protocol (`resources`, `supports_threads`, `supports_disk`, `environment`, `acquire/release/available/pool`, `spawn_thread`, `allocate_disk`) и `BodyStub` — фасад над `ResourceManager` 0.3.
   - `BodyStub` не имеет собственной БД/таблиц/кэша/логики квот: `acquire/release/available/pool` делегируют `ResourceManager`; `supports_threads=False`, `supports_disk=False`; `spawn_thread`/`allocate_disk` → `NotImplementedError` («Phase 4»).
   - Точки входа (`cli.py`, `agent.py`) получают ресурсы через `BodyStub(resources, environment)`, а не напрямую через `ResourceManager`; `ResourceManager` остаётся механизмом учёта (таблицы `user_quotas`/`resource_pool` не меняются). `Dialogue` ресурсы не списывает (0.3).
7. **`scope`/`origin` при создании новых узлов/рёбер.**
   - Новые записи (узлы и рёбра) **никогда** не получают `NULL` в колонках `scope`/`origin`: значения вычисляются во всех точках создания — `materialize._ensure_node`/`_new_edge` (включая legacy ingest без сессии), `KnowledgeGraph.add_node/add_edge` (дефолт после существующей ACL-проверки, её условия не меняются), `save_episode` (`user/global` + `inferred`), узел рефлексии (`user/global` + `inferred`), `UserDirectory` (`user/global` + `system`, копия ребра в `_merge_node` сохраняет слой), `azbuka` (`global` + `system`). `EdgeService.__normalize_layer` уже нормализует рёбра — не дублируется.
   - Допустимые значения — CHECK 0.2: узлы `global/user/self/quarantine`, рёбра `global/user/session/self/quarantine`, `origin` `system/legacy/user/promoted/inferred`. Правила ACL/карантина/канон+зеркало/self-пути 0.2 не меняются. Проверка — тест-инвариант + `scripts/migrate_0_2.py --check` → `CHECK OK`.
8. **Конфиг и совместимость.**
   - Новые секции `config.toml`: `[visualization] max_nodes=500`, `[logging] include_text=false, max_event_chars=8192`; `VisualizationConfig`/`LoggingConfig` в `griga/config.py`; новых таблиц/DDL нет; старые конфиги без секций → дефолты.
   - Все изменения аддитивны: легаси `Dialogue` без `session_meta`/`resume_episode`, `--text` без строки состояния, существующие тесты/регрессия 25 реплик/`baseline --check` сохраняются; `test_0_3_no_direct` не расширяет allowlist.

## 3. Кто заполняет / кто читает / что при отсутствии

| Объект/поле | Кто заполняет | Кто читает | При отсутствии / дефолт |
|---|---|---|---|
| `chat --resume/--session` | пользователь CLI | `cli._run_chat`, `select_resume_session` | без флагов — новая сессия; неверный/закрытый/чужой id → rc=2 |
| `Dialogue.resume_episode` | CLI (из `load_episode`) | `Dialogue`, `EpisodeJournal` | `None` — легаси/новая сессия; mismatch → `ValueError` |
| строка состояния/`/status` | `cli.py` (`format_state_line/format_chat_status`) | пользователь (консоль) | `budget=None`/нет памяти → прочерки; `--text` не печатает |
| `owner_id=live` в D3 | UI/`/graph`/URL | `VisualizerServer._scope_data` | без `live` — прежние срезы global/self/user |
| `VisualizerServer.memory` | `cli`/`agent` после хода (`set_memory`) | `snapshot()` | `None` — активация не подсвечена (как раньше) |
| `[visualization] max_nodes` | `config.toml` | `VisualizerServer`, `_validate` | 500; `< 1` → `ValueError` |
| `RelativeTimeResolver`/`resolve_relative` | парсер (`self.clock`), CLI, будущий 0.5 | `timeutil`, CLI, генератор | `resolve_relative` без совпадений → `kind="none"`; naive `now` → `ValueError` |
| JSONL-лог | `SessionLogger`/`StructuredLogger` | пользователь/разбор/0.6 | при `trace=False` не создаётся; `logs/` git-ignore |
| `[logging] include_text` | `config.toml` | `SessionLogger`/`StructuredLogger` | `false` (без сырых текстов); `max_event_chars` 8192 |
| `Environment`/`BackgroundLoop` | CLI/agent (`ManualEnvironment`, `NoopBackgroundLoop`) | `/status`, `BodyStub`, будущие Phase 1/3 | клиенты могут не передавать; `run_forever` → `NotImplementedError` |
| `Body`/`BodyStub` | CLI/agent (`BodyStub(resources, env)`) | точки входа (`acquire/release`) | `spawn_thread`/`allocate_disk` → `NotImplementedError`; `supports_* = False` |
| `scope`/`origin` новых записей | `materialize`, `graph.add_node/add_edge`, episode, reflection, users, azbuka, `EdgeService` | загрузка слоёв 0.2, ACL, миграция `--check` | `NULL` запрещён для новых записей; чтение легаси — `effective_scope` |

## 4. Рассмотренные альтернативы и почему отклонены

- **Переписать CLI на новый фреймворк/`prompt_toolkit`** — новая зависимость, риск для 1281 теста; выбран минимальный слой поверх существующего `input()`. Отклонено.
- **Восстанавливать активацию прошлых ходов при resume** — противоречит M50 (остаточная активация не должна воскрешать прошлые ходы); восстанавливаем только историю/эпизод. Отклонено.
- **Второй `KnowledgeGraph` для live-визуализации** — удвоение памяти (DEBT-104); используется тот же объект графа. Отклонено.
- **D3 через CDN/новый сервер (FastAPI/Flask)** — сеть/зависимости; оставляем stdlib-сервер и локальный `d3.min.js`. Отклонено.
- **Писать сырые тексты в JSONL по умолчанию** — дублирование приватных текстов; выбран metadata-only + `include_text` по конфигу. Отклонено.
- **Хранить логи в графе** — DEBT-104 (граф целиком в памяти, логи — шум/ПДн); запрещено. Отклонено.
- **`Body` как отдельная таблица/менеджер квот** — дублирование `ResourceManager`/DDL 0.3; выбран фасад `BodyStub` без состояния. Отклонено.
- **Реализовать потоки/диск или фоновый цикл в 0.4** — вне границ (Phase 4 / Phase 1/3); только интерфейсы и заглушки. Отклонено.
- **`Environment`/`BackgroundLoop` в `griga/session/`** — смешение контракта сессии и среды; отдельный пакет `griga/environment/` без обратных импортов. Отклонено.
- **`relative_time` в `perception/`** — тогда недоступен из `session`/CLI без обратного импорта; размещён в `griga/session/relative_time.py` (только stdlib + `TimeProvider`). Отклонено.
- **Менять ACL-проверку `graph.add_*` при нормализации слоя** — могло бы сломать легаси-тесты/0.2; дефолты ставятся после существующей проверки. Отклонено.
- **`NULL` в `scope/origin` для «легаси-новых» записей** — нарушает инвариант 0.2 и ломает `migrate --check`; все точки заполняют слой. Отклонено.

## 5. Последствия и ограничения (для раздела ADR)

- Новых таблиц/DDL нет; `sessions`/`user_quotas`/`resource_pool` (0.3) переиспользуются; граф/узлы/рёбра/ACL не меняются, Даша 18/6 (5 `user`, 1 `session`) и «пользователь» 200/258 сохраняются.
- DEBT-101 остаётся открытым: resume не запрашивает второй слот, но при аварийном завершении процесса слот может «подвиснуть» до сверки/0.9; reconcile не в 0.4.
- `relative time` понимает «вчера/через час/в субботу» на уровне механизма и дат существующих событий; будущие события («концерт в субботу») как факты парсером 0.4 не разбираются — Phase 1; неоднозначность «я в субботу поел» (прошедшее) решается формулировкой «в прошлую субботу» до Phase 1.
- `Environment`/`BackgroundLoop` — только заглушки; фоновый цикл не запускается; `Body` — только фасад, потоки/диск не реализованы (Phase 4).
- JSONL-логи по умолчанию без сырых текстов; полные тексты — только в локальном `logs/*.txt` (git-ignore); DEBT-015/014 не закрываются в 0.4 (отложены), DEBT-107 закрывается частично (структурные логи; метрики — 0.9).
- `logs/` не в git; личные данные не покидают машину; `include_text=true` — осознанный локальный выбор в `config.toml`.
- `visualization max_nodes=500` ограничивает снимок; полный граф в памяти процесса — существующее ограничение DEBT-104 (не worsened).
- Регрессия 25 реплик не хуже baseline; `baseline --check` OK; новые тесты `tests/test_0_4_*.py`; `[pg]` — PASS или явный skip.
- Легаси-путь `Dialogue` без `session_meta`/`resume_episode` сохраняется для тестов/eval до 0.5/0.9.

## 6. Что пользователю перенести в ADR (минимальный каркас)

1. Заголовок/дата/статус (принято) и контекст (из §1).
2. Решение (§2, пункты 1–8) — можно дословно/сжато; для 7 тем при желании — отдельные подразделы.
3. Таблица «кто заполняет/кто читает/что при отсутствии» (§3) — как приложение.
4. Альтернативы (§4) кратко.
5. Последствия/ограничения (§5).
6. Ссылки: `11-0-4-contract.md`, `10-stepa-plan.md`, `13-dasha-requirements.md`, `phase0-03/11-session-contract.md`, `phase0-02/12-acl-input.md`.
