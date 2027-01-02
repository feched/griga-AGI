# Подробное руководство Griga AGI

Практическое руководство по запуску и текущим возможностям Griga AGI
(версия пакета `0.10.1`; состояние на 02.01.2027). Текущая реализация —
символическое ядро без LLM: граф знаний, волна активации, декларативный
парсер (202 паттерна), realizer v0 с `ResponsePlan` и эпистемикой
`know`/`suppose`/`unknown`, Верификатор, `answer_trace` и объяснение без
LLM, рефлексия v0/v1, доверие-минимум, ACL/сессии/логи и скрипты
обслуживания.

**Статус:** Phase 0 (блоки 0.1–0.9) закрыта; pre-Phase 1 cleanups (пункты
2/4/5) приняты и закоммичены (ветка `foundation`, HEAD `6a25a01` =
`origin/foundation`); следующая — Phase 1. Новый релиз не присвоен, версия
пакета — `0.10.1`, итоги — в [`CHANGELOG.md`](../CHANGELOG.md)
(`[Unreleased]`). Только русский MVP: `en`/`zh`-контент, полная
trust-модель, Telegram и др. — Phase 2/4. `main`/`origin/main` = `985463a`,
тег `v0.10.1` → `518569c` не тронуты.

## Документы

- [`VISION.md`](VISION.md) — что и зачем.
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — устройство графа, активации и модулей.
- [`GLOSSARY.md`](GLOSSARY.md) — термины.
- [`ROADMAP.md`](ROADMAP.md) — Phase 0 / pre-Phase 1 / Phase 1 / история.
- [`DEBT.md`](DEBT.md) — реестр долгов и открытых вопросов.
- [`adr/README.md`](adr/README.md) — журнал архитектурных решений.
- ADR Phase 0 (созданы 02.01.2027):
  [`0052-scope-origin-acl.md`](adr/0052-scope-origin-acl.md),
  [`0053-session-metadata.md`](adr/0053-session-metadata.md),
  [`0054-body-v0.md`](adr/0054-body-v0.md),
  [`0055-realizer-no-llm.md`](adr/0055-realizer-no-llm.md),
  [`0056-answer-trace.md`](adr/0056-answer-trace.md),
  [`0057-reflection-v1.md`](adr/0057-reflection-v1.md),
  [`0058-trust-minimum.md`](adr/0058-trust-minimum.md),
  [`0059-phase0-tail-cleanup.md`](adr/0059-phase0-tail-cleanup.md).
- [`CHANGELOG.md`](../CHANGELOG.md) — история и фактические итоги.

## Scope и текущие границы

- Локальный CLI и agent CLI; PostgreSQL — рабочее хранилище. В памяти
  процесса (`MemoryStorage`) работают тесты, eval и часть служебных
  проверок.
- Только русский MVP: парсер, 202 паттерна, 175 конструкций (36 интентов)
  и шаблоны — русские. Коды языка профиля `ru`/`en`/`zh` сохраняются как
  параметр сессии/профиля, но `en`/`zh`-контент и полная мультиязычность —
  Phase 2 (`DEBT-205`, `DEBT-328`).
- Граф знаний — единственный источник фактов; генеративная модель не
  используется. Ответ realizer'а проверяется Верификатором.
- Слои `scope`: `global`, `user`, `session`, `self`, `quarantine`;
  `origin`: `system`, `legacy`, `user`, `promoted`, `inferred`. Новые
  записи `shared` не пишутся (старые переведены миграцией 0.2 в
  `global`/`quarantine`); полноценный общий доступ — `DEBT-331`.
- Внешние мессенджеры (Telegram/VK/Discord/web) — вне текущего scope
  (`DEBT-204`, Phase 2/4). Веб-поиск, исполнение кода и самоизменение кода
  не реализованы.
- Внешние API и платные сервисы не используются. Для `chat`/`agent`/
  `visualize` нужен PostgreSQL; автономные тесты, многоходовые сценарии
  (`run_multi_turn`) и `scripts/check_all.py --no-db` работают без внешней
  БД.

## Быстрый старт

```powershell
cd H:\GRISHA\griga-v01
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m griga --version
```

### PostgreSQL и `.env`

```powershell
# 1. Создать рабочую и тестовую базы (путь к psql зависит от установки):
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE griga_v01;"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE griga_v01_test;"

# 2. Скопировать .env.example в .env и указать DSN:
Copy-Item .env.example .env
# GRIGA_DATABASE_URL=postgresql://postgres:password@127.0.0.1:5432/griga_v01
# GRIGA_TEST_DATABASE_URL=postgresql://postgres:password@127.0.0.1:5432/griga_v01_test

# 3. Создать таблицы (идемпотентно):
.\.venv\Scripts\python.exe -m scripts.init_db

# 4. Тесты (используют GRIGA_TEST_DATABASE_URL и тестовую БД):
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
```

Схема — в [`griga/storage/schema.sql`](../griga/storage/schema.sql). В рабочей
БД 8 таблиц: `users`, `nodes`, `edges`, `graph_events`, `sessions`,
`user_quotas`, `resource_pool`, `trust_sources`.

Для установки без локальной PostgreSQL доступны `scripts/check_all.py
--no-db` (UNIT-проверки и baseline; `[pg]`-тесты пропускаются с явной
пометкой) и in-memory eval-скрипты; интерактивные `chat`/`agent` требуют
PostgreSQL.

### Единая проверка

```powershell
.\.venv\Scripts\python.exe scripts/check_all.py
.\.venv\Scripts\python.exe scripts/check_all.py --no-db
.\.venv\Scripts\python.exe scripts/check_all.py --json
```

`check_all.py` запускает: полный `pytest -q -o addopts=`, `pytest -m pg`
(кроме `--no-db`), `pyflakes griga scripts` (должен быть 0; `tests`
информационно), регрессию 25 (`capture_regression_baseline.py --check`),
`migrate_0_2.py --check`, `migrate_0_8.py --check`, SHA трёх
baseline-файлов и информационный `git status`. Подпроцессам принудительно
выставляется `TZ=UTC`; для `-m pg` и `migrate --check` при отсутствии
`GRIGA_DATABASE_URL` подставляется `GRIGA_TEST_DATABASE_URL`. Критерий
зелёного — сценарий: полный прогон без `failed`/`error` и без `skipped`
(в полном режиме), `-m pg` без `skipped`/`failed`, `pyflakes griga scripts`
= 0, `CHECK OK` у baseline и миграций.

## CLI `python -m griga`

Команды (по умолчанию — `status`):

| Команда | Назначение |
|---|---|
| `chat` | интерактивный диалог или один ход (`--text`) |
| `ingest` | прочитать текстовый файл (`--file`) в граф |
| `status` | состояние проекта |
| `visualize` | локальный D3-визуализатор графа |
| `users` | список пользователей и их язык |
| `history` | события audit-log (`--limit`, по умолчанию 20) |
| `safety` | политика и пороги safety shell |
| `language` | сменить язык профиля (`ru|en|zh`) |
| `reflect` | пост-сессионная рефлексия по эпизоду (`--session`) |
| `promote` / `unpromote` | ручной промоушен/возврат ребра карантина (`--user`, `--admin`, `--reason`, `<edge_id>`) |

Общие флаги: `--config`, `--version`, `--user`, `--language`,
`--text`, `--file`, `--limit`, `--session`, `--resume`, `--reason`,
`--host`, `--port`, `--no-browser`, `--admin`, `--node`.

### Интерактивный `chat`

```powershell
.\.venv\Scripts\python.exe -m griga chat
.\.venv\Scripts\python.exe -m griga chat --user "Алиса"
.\.venv\Scripts\python.exe -m griga chat --language ru
.\.venv\Scripts\python.exe -m griga chat --resume
.\.venv\Scripts\python.exe -m griga chat --session <session_id>
.\.venv\Scripts\python.exe -m griga chat --text "Что такое трава?"
```

При старте печатаются пользователь, `session_id`, язык, слоты и пути
текстового и JSONL-логов. После каждого хода — компактная строка состояния
(ход, короткий id сессии, слоты, top-3 активных узла). `--text` выполняет
один ход и закрывает сессию (эпизод + рефлексия).

Выход: слова «выход», «exit», «quit», «пока», «спать», команды
`/exit`, `/quit` или `Ctrl+C`. При закрытии сохраняется эпизод, запускается
пост-сессионная рефлексия (M51 + блок 0.7) и очищаются трассы ответов
сессии.

Команды `chat`:

| Команда | Что делает |
|---|---|
| `/help`, `/?` | справка по командам |
| `/status` | состояние сессии: пользователь, язык, `session_id`, канал, старт (абсолютное и относительное время), ходы, бюджет слотов/диска, последнее намерение, активные узлы, пути логов, «фон: выкл (Phase 1/3)», признак возобновления |
| `/why` | объяснить последний ответ по `answer_trace` |
| `/history [N]` | последние `N` пар «Вы / Гриша» (по умолчанию 10) |
| `/sessions` | последние сессии пользователя (до 20): короткий id, канал, `open`/`closed`, относительная активность |
| `/graph` | поднять живой D3-визуализатор в том же процессе (тот же граф, подсветка рабочей памяти) |
| `/reflect [подкоманда]` | рефлексия 0.7: сводка, сон-реплей, фон, агрегат, общая |
| `/exit`, `/quit` | выйти и закрыть сессию |

Возобновление сессии (`--resume` / `--session <id>`):

- `--resume` выбирает последнюю открытую CLI-сессию пользователя;
  `--session <id>` — конкретную открытую CLI-сессию.
- Квота при возобновлении повторно не запрашивается; из сохранённого
  эпизода восстанавливаются история, `turn_index` и последний ответ;
  активация прошлых ходов не восстанавливается (M50).
- Неверный, закрытый или чужой `session_id` завершает команду с кодом 2.
- Закрытие сохраняет объединённый эпизод; рефлексия идемпотентна по
  `episode_id`.

### Agent CLI `python -m griga.interfaces.agent`

```powershell
.\.venv\Scripts\python.exe -m griga.interfaces.agent
.\.venv\Scripts\python.exe -m griga.interfaces.agent --user "Алиса"
.\.venv\Scripts\python.exe -m griga.interfaces.agent --user Ann --language ru
.\.venv\Scripts\python.exe -m griga.interfaces.agent --no-learning
```

Флаги: `--user`, `--language` (`ru|en|zh`, обновляет профиль),
`--no-learning` (отключить Хебба и забывание в сессии). Каждый запуск и
ветка `/user` создают явный `session_id` и новую сессию с бюджетом.

Команды agent CLI:

| Команда | Что делает |
|---|---|
| `/help` | справка |
| `/status` | узлы, рёбра, ходы, последнее намерение, обучение, конфликты/аномалии, язык, `session_id`, слоты, «фон: выкл (Phase 1/3)» |
| `/history [N]` | последние `N` событий audit-log (по умолчанию 10) |
| `/graph` | открыть живой D3-визуализатор (не блокирует чат) |
| `/export [путь]` | сохранить снимок графа в JSON (по умолчанию `interfaces/graph_snapshot.json`) |
| `/user <имя>` | переключиться на личный подграф: завершить текущую сессию (рефлексия), закрыть её слот, создать новую сессию и граф |
| `/language [код]` | показать или сменить язык профиля (`ru`/`en`/`zh`); смена сразу обновляет `Dialogue.language` |
| `/reflect [подкоманда]` | рефлексия 0.7: сводка, сон-реплей, фон, агрегат, общая |
| `/verbose on|off` | показывать/скрывать строку трассы ответа |
| `/clear` | очистить экран |
| `/quit` | выйти (сессия закрывается, печатается итог рефлексии) |

Отдельной команды `/why` в agent CLI нет: объяснение доступно через
свободную фразу в реплике (см. ниже) или через API
`Dialogue.explain_last_answer()`.

## Объяснение ответа (`/why` и «объясни, почему…»)

После содержательного ответа `Dialogue` строит семантическую трассу
`AnswerTrace` и сохраняет её в сессии и (для пользовательского контекста)
в сжатом узле графа. Объяснение собирается из неё детерминированно, без
генеративной модели, сети и часов, по шаблонам
`griga/tracing/explain_templates.json`.

Способы запросить:

- в `chat` — команда `/why`;
- в любой реплике `Dialogue.turn` — узкая фраза вида «Объясни, почему ты
  так сказал?», «Почему ты так ответил?», «Объясни, почему ты это
  говорил…» (обязательны «ты» и глагол речи; фразы вроде «Объясни, почему
  небо голубое» и «Из-за чего я пошёл в военкомат?» не перехватываются);
- программно — `Dialogue.explain_last_answer(turn_id=None)`.

Что показывает объяснение:

- шапку с `turn_id`;
- использованные рёбра графа: субъект, метку/отношение, объект, вес
  (или пометку об отсутствующем ребре);
- claims: имена/отношение и эпистемический ярлык (`знаю точно` /
  `предполагаю` / `не знаю точно`), вердикты Верификатора
  (`unsupported`/`contradicted`/`dropped` помечаются);
- агрегаты: число claims, `supported`, `unsupported`, счётчики
  `know`/`suppose`/`unknown`, источник ответа;
- при отсутствии трассы — сообщение «трассы нет».

Объяснение не пишет в граф, не создаёт `answer_trace`, не запускает
realizer/Верификатор и не меняет банк интентов/конструкций (используются
служебные `explain_answer` и `explain_answer_trace`).

## `/reflect` и рефлексия

### Reflection v0 (M51, ADR-051)

Пост-сессионная рефлексия работает без LLM по журналу эпизода
(`session_episode`) и меняет только вес/статус существующих рёбер плюс
создаёт `inferred`-рёбра `is_a`:

- `repeat` — повтор в эпизоде: вес ×1.10, `asserted → confirmed`;
- `conflict_triple` — тот же слот с другим объектом: `validation="conflict"`
  и вес ×0.95 у обоих;
- `conflict_slot` — функциональный слот идентичности: старое значение
  `stale`, новое `asserted`;
- `reaction` — негативная реакция в следующей реплике: рёбра хода
  ослабляются ×0.90;
- `is_a_closure` — замыкание активных `is_a` до глубины 2.

Аудит-узел `kind="reflection"` хранит отчёт; следующая сессия одноразово
поднимает изменённые/созданные активные рёбра в `WorkingMemory`. Повторный
`run(episode)` идемпотентен.

```powershell
# Повторный/отдельный прогон рефлексии по сохранённому эпизоду:
.\.venv\Scripts\python.exe -m griga reflect --session <session_id>
```

Команда печатает `ReflectionReport`: эпизод, событие, счётчики операций,
число изменённых/созданных рёбер и изменения веса/статуса. Коды возврата:
0 — успех, 1 — эпизод не найден/ошибка, 2 — не указана сессия.

### Рефлексия v1 (блок 0.7, ADR-057)

- **Гештальты:** узлы `NodeType.EVENT` с `kind="gestalt"`,
  `scope="user"`, `origin="inferred"`, `service=False`; статусы
  `open`/`closed`, причины закрытия `resolved`/`confirmed`; лимит
  `max_open_gestalts = 200`; дедупликация по opaque-ключу; закрытие — по
  вердиктам `supported`/`soft` или подтверждению M51.
- **«Зуд» и приоритет:** `itch = tension*1.0 + min(occurrences,12)*0.5 +
  min(age_hours,168)*0.1` (веса — `[reflection]`); «зуд» не пишется в
  граф и не влияет на активацию; приоритет — сортировка по
  `(-itch, opened_at, gestalt_id)`, порог `priority_threshold = 1.0`.
- **Фон по `is_idle`:** источник — `SessionMeta.is_idle_at(now)` /
  `SessionRegistry.idle(now)`, порог `[sessions] idle_threshold_seconds =
  1800`; проверка только явным вызовом
  `Dialogue.maybe_background_reflection()` / `/reflect background` — без
  потоков, таймеров и фонового цикла (`NoopBackgroundLoop` остаётся
  заглушкой; фоновый цикл — Phase 1/3).
- **Сон-реплей:** `DreamReplay.run(...)` читает `answer_trace` до purge,
  выполняет `gestalt_review`, `reinforce_supported` (вес ×1.05, при ≥2
  упоминаниях `asserted → confirmed`) и `soften_contradicted` (вес ×0.95),
  лимит `dream_max_ops = 50`, исключает рёбра, затронутые M51; пишет
  событие `kind="dream_replay"`, `service=True`, `scope="user"`;
  идемпотентно по `(owner_id, session_id)`.
- **Частная и общая рефлексия:** частная работает в графе владельца и
  пишет только `scope="user"`; общая — чистая
  `GeneralReflection.run(AggregateSnapshot)` по глобальным анонимным
  бакетам (`kind="reflection_aggregate"`, `scope="global"`,
  `owner_id=None`, `service=True`) без UUID/имён/текста/`claim_hash`;
  результат — `kind="general_reflection"`, `service=True`,
  `owner_id=None`, только производные числа/коды.
- **Двухфазность:** в моменте — `MomentReflection.observe(trace)` в ходе
  (открытие/закрытие гештальтов); после сессии — M51, сверка гештальтов и
  сон-реплей по решению до purge трасс 0.6.

### Интерактивная команда `/reflect`

Доступна в `chat` и `agent` для сессий с `SessionMeta`/`SessionRegistry`
(не легаси). Выводит только счётчики, коды и короткие id; сырые реплики,
имена узлов, `owner_id`, полные UUID и тексты исключений не печатает.
Ошибки не роняют чат (в выводе только класс ошибки, подробности — в
debug-лог).

| Команда | Действие |
|---|---|
| `/reflect` | read-only сводка по сессии: ходы, claims по вердиктам, гештальты, сон-реплеи, рёбра, распределения вердиктов/отношений |
| `/reflect sleep` | сон-реплей; один раз на сессию (повтор — guard-сообщение); `None` → сообщение, что не выполнен |
| `/reflect background` | проверка простоя/фона по `is_idle`; только счётчики и коды причин (`disabled`, `no_source`, `no_owner`, `no_gestalts`, `below_threshold`, `already_replayed`, `not_run`) |
| `/reflect aggregate` | записать анонимный агрегат сессии (`reflection_aggregate_global`); один раз на сессию |
| `/reflect general` | общая рефлексия по глобальным агрегатам (`general_reflection_global`); при `general_enabled=false` запись не создаётся |
| `/reflect help` / неизвестный аргумент | справка по подкомандам, без действий |

Глобальные защиты: при `config.reflection.enabled = false` — сообщение
«Рефлексия выключена», без изменений; легаси-сессия без
`SessionMeta`/`SessionRegistry` — сообщение о недоступности, без изменений.

## Трассировка и логи

В проекте два вида трассировки:

- **Техническая:** текстовый `logs/session_<дата>_<время>.txt` (полные
  шаги хода) и JSONL `logs/session_<дата>_<время>.jsonl` (`schema =
  "griga.trace.v1"`, `seq`, `ts` через `TimeProvider`, `session_id`,
  `channel`, `turn`, `event`, `dt_ms`, `data`). По умолчанию `[logging]
  include_text = false` — в JSONL только метаданные/коды/счётчики/длины и
  sha256, без сырых реплик и лемм; `include_text = true` включает тексты
  осознанно. `max_event_chars = 8192`. Каталог `logs/` в `.gitignore`;
  логи не пишутся в граф.
- **Семантическая (`answer_trace`):** `AnswerTrace` в сессии
  (`Dialogue.answer_traces`, `last_answer_trace`,
  `TurnResult.answer_trace`) и сжатый узел графа `NodeType.EVENT`,
  `kind="answer_trace"`, `service=True`, `scope="user"`,
  `origin="inferred"`, только для пользовательского контекста
  (`owner_id != None`) и значимых ответов (с claims или `unsupported`);
  служебная болтовня и пустой `CLARIFY` не трассируются. В трассе только
  id/коды/хеши/вердикты/эпистемика, без текста и лемм;
  `claim_hash` — `sha256` от id/кода, для безопорных claims — случайный
  opaque-токен. Лимит подробных claims — `[tracing] max_trace_claims = 8`
  (остальные — хэши); агрегаты хранятся всегда.

Параметры `[tracing]`: `enabled = true`, `max_trace_claims = 8`,
`retention_days = 7` (валидация `>= 1`). В `close_session` трассы сессии
удаляются после рефлексии 0.7; `purge_expired_answer_traces` — верхняя
граница для незакрытых сессий, запускается только явно
(`scripts/sweep_retention.py`), автосвипа нет.

## Граф, парсер и память

### Граф и ACL

- `Node` (`griga/graph/node.py`): `name`, `node_type`, `metadata`, `id`,
  `owner_id`, `confidence`, `created_at`, `updated_at`. Типы:
  `concept`, `relation`, `property`, `intent`, `construction`, `user`,
  `self`, `event`, `pattern`.
- `Edge` (`griga/graph/edge.py`): `source_id`, `target_id`,
  `relation_type`, `weight` (`0.05…1.0`), `owner_id`, `metadata`.
  Отношения: `is_a`, `part_of`, `has_property`, `related_to`,
  `synonym_of`, `causes`, `can`, `cannot`, `works_as`, `works_in`,
  `includes`, `excludes`.
- Активны только статусы `asserted`/`confirmed`; `negated`/`retracted`/
  `strange`/`stale` — история и не попадают в ответы, белый список
  Верификатора и волну. Повтор поднимает `asserted → confirmed`;
  коррекция/ретракция гасят ребро.
- **ACL по умолчанию (блок 0.9):** `KnowledgeGraph(enforce_acl=True)`
  проверяет запись всегда; `scope="global"` без владельца разрешён только
  при `origin in {"system", "promoted"}` или явном
  `system_context=True`; `system_context=True` с `owner_id` даёт
  `ValueError("system_context requires owner_id=None")`; иначе
  `ScopeViolationError`. `enforce_acl=False` в `griga/` и `tests/` не
  используется.
- **Канон и зеркало:** `EdgeService` (`griga/graph/edge_service.py`)
  ведёт каноническое ребро и `mirror_of`-зеркало, синхронизацию, аудит
  `create`/`promote`/`unpromote`/`trust_change`; зеркало не считается
  отдельным фактом. `promote`/`unpromote` доступны из CLI; системные
  рёбра не промоутятся.
- **Self-model:** идемпотентный глобальный сид из 10 фактов о Грише
  (`seed=self_model`); динамические self-факты — `scope="self"`.
- **Азбука:** `data/azbuka.json` (~100 фактов: типы, определения,
  несовместимости, служебные слова, мета-лексемы, контекст
  `INCLUDES`/`EXCLUDES`) загружается `scripts/load_azbuka.py`
  (`asserted_by="azbuka"`, `confirmed`, вес 1.0); факты пользователя
  приоритетнее фоновых. Синонимы — `data/synonyms.json`,
  `scripts/load_synonyms.py`; автоматически парсером или `pymorphy2` они
  не генерируются.
- **Граф в памяти:** `KnowledgeGraph` держит узлы/рёбра в dict-индексах и
  фильтрует видимость по `owner_id`, `scope`, `session_id`
  (`for_session`, `find_visible_node`). Рабочая память — top-K активных
  узлов (`[memory] top_k = 5`).

### Декларативный парсер (блок 0.9, DEBT-328)

Два парсера в `griga/perception/`:

- **FastParser** (`parser.py`) — основной ход диалога: UDPipe
  (`data/models/russian-syntagrus-ud-2.5-191206.udpipe`; при отсутствии
  модели — эвристический fallback на `pymorphy2`) + `pymorphy2` +
  правила из pattern-банка для вопросов, маркеров, определений, личных
  фактов, контекстных глаголов и т. д.
- **DeepParser** (`deep_parser.py`) — ingest и длинные реплики чата:
  придаточные, пассив, причины (`CAUSES`), кореференция, составные
  термины («оксид железа»), владение «у X есть Y», события, ФИО и т. п.

Правила и таблицы вынесены в декларативные данные:

- `griga/perception/parser_patterns.json` — **202 паттерна**:
  `lexicon` 139, `regex` 43, `ontology` 15, `frame` 5; все `language="ru"`,
  из них 76 `lexicon.runtime_*`. Схема банка
  `griga.parser_patterns.v1` (`kind`, `language`, `priority`, `enabled`,
  `match`, `emit`, `order`, …).
- `pattern_nodes.py` (`load_pattern_graph`, `sync_pattern_nodes`,
  `pattern_from_node`), `pattern_bank.py` (кэш по path+mtime+size,
  компиляция regex, `clear_pattern_bank_cache`), `pattern_engine.py`
  (языконезависимые `PatternContext`/матчеры/`emit`).
- Pattern-узлы `NodeType.PATTERN` живут **только** в системном
  in-memory графе (`MemoryStorage`, `system_context=True`,
  `scope="global"`, `origin="system"`, `service=True`, `owner_id=None`);
  в рабочей БД их 0. `enabled=false` отключает правило; изменение
  pattern-узла меняет разбор без правки кода.
- `parser.py` и `deep_parser.py` не содержат русских не-docstring
  литералов и `re.compile`; это проверяет строгий AST-тест
  (`tests/test_0_9_parser_patterns.py`). `data/azbuka.json` остаётся
  отдельным декларативным источником.

### Чтение длинных текстов и обучение в чате

```powershell
# Символьный Deep Parser: только UDPipe и pymorphy2
.\.venv\Scripts\python.exe -m griga ingest --file wiki_sun.txt
```

`DeepParser` разбирает текст по предложениям, извлекает факты и пишет их
в общий граф (`owner_id=None`, системный контекст `system_context=True`);
повторный ingest не удваивает рёбра. `source="ingest"` учитывается
правилами source-aware восприятия (текст от первого лица не создаёт
фактов о пользователе).

В обычном `chat` длинный текст тоже уходит в обучение: `Dialogue.turn`
сначала проверяет явный диалоговый запрос, эмоции и мета-разговор (они
всегда остаются диалогом), затем длину: ingest при `> 3` предложений или
`> 200` символов либо при `>= 2` предложений и `>= 100` символов; иначе —
диалог. Режим пишется в trace (`TURN_MODE: dialogue` / `ingest`),
`TurnResult.mode` — `chat` / `ingest`. Длинная эмоциональная реплика
остаётся диалогом.

### Память, пользователи и язык

- Общий слой (`owner_id = NULL`) и личные подграфы (`owner_id = UUID`);
  `UserDirectory.ensure(name)` создаёт запись в `users` и личный узел
  `[пользователь <имя>]`. `griga chat`/`agent`/`visualize`/`promote`
  принимают `--user`; имя по умолчанию — `GRIGA_USER_NAME` или
  «пользователь».
- `scope`: `global`, `user`, `session`, `self`, `quarantine`. Постоянные
  факты о пользователе пишутся в `scope="user"`, временные — в `session`;
  `session_id` изолирует сессионные факты.
- Язык профиля: `ru`, `en`, `zh` (алиасы BCP-47 и названия
  нормализуются). Команды:

```powershell
.\.venv\Scripts\python.exe -m griga language ru --user "Алиса"
.\.venv\Scripts\python.exe -m griga chat --user "Алиса" --language ru
# agent CLI: /language ru (без аргумента — показать текущий)
```

Язык хранится в `metadata["language"]` профиля; неверный код завершает
CLI с кодом 2. Парсер, паттерны и шаблоны остаются русскими; `en`/`zh` —
Phase 2.

### Realizer v0 и Верификатор (блок 0.5)

Поток хода:

1. `PerceptionParser` разбирает реплику; `apply_parse` пишет только
   утверждённые факты с учётом `scope`/`origin`/`source`.
2. `Spreader` считает рабочую память top-K с остаточной активацией между
   ходами (`lingering_decay = 0.5`, `lingering_threshold = 0.02`,
   `lingering_max_depth = 8`; `EXCLUDES` и self-model-сид не проводят
   волну).
3. `Generator` выбирает намерение и конструкцию; `Realizer`
   (`griga/speech/realizer.py`) строит `ResponsePlan` (`griga/speech/plan.py`):
   `PlanClaim` с субъектом/отношением/объектом, `epistemic`
   (`know` / `suppose` / `unknown`), статусом/происхождением/слоем/
   уверенностью, id источника, `in_text`, `dropped_by_verifier`; `tone`,
   `effort`, `fallback` (`None` / `node_template` / `unknown`).
4. Эпистемика: пороги `[epistemic]` `know_threshold = 0.7`,
   `suppose_threshold = 0.3`; `unknown` — нет активного опорного ребра или
   уверенность ниже `suppose_threshold`; `know` — подтверждённое ребро или
   системное/промоутнутое происхождение, либо asserted-факт пользователя с
   достаточно высокой уверенностью; остальные активные claims —
   `suppose`. `unknown`/relation «—» не входят в белый список
   Верификатора.
5. Верификатор проверяет текст realizer'а в строгом режиме (safety →
   язык → claims/числа/stale/retracted/self), при `partial_drop`
   вырезает нарушившие предложения и помечает claims; при отказе/пустом
   тексте realizer берёт fallback из конструкции признания незнания.
6. `[generator] backend = "realizer"` — единственный допустимый backend;
   любое другое значение даёт `ValueError` при `load_config`.

Банк конструкций — данные: `griga/speech/constructions.json` (175
конструкций, 36 интентов); `construction`-узлы живут в отдельном системном
in-memory графе (`griga/speech/construction_nodes.py`), не в рабочей БД.
Числа и пороги — в `config.toml`; строк-шаблонов ответов в
`realizer.py` нет. `TurnResult.plan` и `TurnSnapshot.plan` содержат план;
в JSONL пишутся события `RESPONSE_PLAN` и `REALIZER_FALLBACK`.

### Обучение, убеждения, контекст и азбука

- **Хебб** (`griga/learning/hebb.py`): после хода рёбра между узлами
  рабочей памяти усиливаются по `Δw = η * A_A * A_B`, `η = 0.05`; новые
  рёбра не создаются. **Коррекция** (`supervised.py`):
  `supervised_delta = 0.2`, вес в `[0.05, 1.0]`. **Забывание**
  (`forgetting.py`): раз в `forgetting_every_turns = 1000` ходов все веса
  ×0.99, не ниже `min_weight = 0.05`.
- **Убеждения:** статусы в `Edge.metadata`; повтор в другом ходу поднимает
  `asserted → confirmed`; Верификатор фильтрует белый список по активным
  статусам; коррекция и «я не X» гасят/ретрактируют рёбра; `restore_edge`
  возвращает ребро.
- **Контекст M50:** `Dialogue.activation_state`, `TurnSnapshot`,
  `session_history`, восстановление «Все те же» / «Всё те же» / «Те же»
  из снимка без realizer'а; персональный подграф активного события;
  хук `Spreader.on_activate(node, context)` — no-op по умолчанию.
- **Азбука и типы:** type-check M48 пишет несовместимые `is_a` как
  `status="strange"`; служебные слова и мета-лексика не становятся
  фактами; иерархия типов — рёбра `is_a`.
- **События и время:** события — узлы `NodeType.EVENT` с метаданными
  `date`/`date_label`/`time`, имя включает абсолютную дату; относительное
  время — `griga/session/relative_time.py` (`resolve_relative`,
  `describe_relative`, `format_moment`); будущие события как факты парсер
  пока не разбирает (Phase 1).

## Доверие-минимум (блок 0.8)

- **На ребре:** `edges.metadata["trust"]` — число `[0, 1]`; отдельной
  колонки нет.
- **Агрегат источника:** таблица `trust_sources` (`source_key TEXT PK`,
  `trust REAL CHECK 0..1`, `confirmation_count`, `conflict_count`,
  `updated_at`); ключи `origin:<origin>` (5 классов) и `user:<uuid>`.
  Зеркала trust отдельно не считают.
- **Начальные значения `[trust]`:** `initial_system = 1.0`,
  `initial_user = 0.5`, `initial_legacy = 0.5`, `initial_promoted = 0.8`,
  `initial_inferred = 0.5`; `trust_threshold = 0.7`,
  `min_distinct_owners = 2`, `distinct_owner_weight = 0.5`,
  `conflict_penalty = 0.5`.
- **Писатель:** `TrustManager` (`griga/graph/trust.py`) в `EdgeService` —
  единственный, кто пишет `metadata["trust"]` в рантайме. Формулы:
  `base = min(1.0, distinct_owner_weight * distinct_owners)`, конфликт —
  умножение на `conflict_penalty` (идемпотентно на активный конфликт),
  `system` = 1.0, `promoted` = 0.8; `on_confirmation` — только новый
  валидный `owner_id` (не сессия, не повтор, не зеркало). `trust` не равен
  `weight`; `TrustManager` не трогает `Edge.weight`.
- **Промоушен:** авто — при `auto_promote = true`,
  `require_manual_confirm = false`, `trust >= trust_threshold`,
  `distinct_owners >= min_distinct_owners`, отсутствии конфликта/
  ретракции и согласии; `consent` tri-state (`True` — да, `False` — отказ,
  отсутствие — согласие по утверждениям ≥ `min_distinct_owners`
  владельцев для совместимости 0.2); системные рёбра не промоутятся.
  Ручной `promote` даёт `origin="promoted"`, `scope="global"`,
  `owner_id=None`, `trust=0.8`; `unpromote` — `trust=0.5`.
- **Аудит:** `graph_events action="trust_change"` (before/after trust,
  конфликт, distinct owners, source-агрегат), плюс существующие
  `promote`/`unpromote`/`trust_penalty`.
- **Миграция:** `scripts/migrate_0_8.py`; `--check` проверяет инварианты
  (8 таблиц, trust у рёбер, origin/user-ключи), `--apply` требует бэкап и
  меняет только `edges.metadata->'trust'` и `trust_sources`.
- **Ограничения:** полная trust-модель (история конфликтов,
  восстановление trust, «скептичность по умолчанию», влияние
  `answer_trace`/Верификатора, кросс-пользовательские конфликты) —
  Phase 2.

## Сессии, ресурсы, среда и тело

- **Сессии (`griga/session/`):** `Channel` (`cli`, `agent`, `api`,
  `telegram`, `test`; реальные адаптеры есть для `cli`/`agent`, остальные —
  значения контракта/CHECK), `SessionBudget` (`slots_free`,
  `disk_free_mb`), `SessionMeta` (`is_idle`, `is_idle_at`, `touched`,
  `legacy`), `SessionRegistry` (`register/touch/get/list/idle/close`,
  таблица `sessions`), `ResourceManager` (`acquire`/`release`,
  `QuotaExceededError`, персональная квота → глобальный пул, атомарный
  `UPDATE … WHERE used + cost <= limit`, таблицы `user_quotas`,
  `resource_pool`).
- **Конфиг `[sessions]`:** `idle_threshold_seconds = 1800.0`,
  `idle_check_interval_seconds = 60.0` (параметр контракта; фонового
  планировщика нет), `default_slots_limit = 4`,
  `default_disk_limit_mb = 512.0`, `global_slots_limit = 16`,
  `global_disk_limit_mb = 4096.0`.
- **Время:** `TimeProvider`, `SystemTimeProvider`, `FakeTimeProvider`;
  `parser.py`, `timeutil.py`, `episode.py` и `relative_time.py` не вызывают
  прямые часы; `tests/test_0_3_no_direct.py` — статический сканер и
  runtime-mock.
- **Среда и тело (заглушки):** `griga/environment/` — `Environment`,
  `BackgroundLoop`, `ManualEnvironment`, `NoopBackgroundLoop` (без
  потоков/таймеров/сна; `run_forever` → `NotImplementedError("background
  loop is deferred to Phase 1/3")`); `griga/body/` — `Body`, `BodyStub`
  (фасад над `ResourceManager`, без своих таблиц; `supports_threads =
  False`, `supports_disk = False`, `spawn_thread`/`allocate_disk` →
  `NotImplementedError` Phase 4).
- **Safety shell (`griga/shell/`, ADR-010):** классы действий `safe` /
  `guarded` / `approval` / `forbidden`, пороги аномалий хода
  (`max_new_nodes_per_turn = 40`, `max_new_edges_per_turn = 20`,
  `max_conflicts_per_turn = 1`), блокировка после
  `max_forbidden_attempts = 3`, запись решений в `graph_events`
  (`entity_type="safety"`). В CLI approver'а нет — `approval`-действия
  запрещены.

## Визуализатор

```powershell
# Граф из PostgreSQL в браузере (откроется автоматически)
.\.venv\Scripts\python.exe -m griga visualize

# Другая стартовая активация, порт и без автозапуска браузера
.\.venv\Scripts\python.exe -m griga visualize --node "трава" --port 9000 --no-browser

# С админ-панелью: список пользователей и переключение миров
.\.venv\Scripts\python.exe -m griga visualize --admin

# Демо на данных в памяти процесса
.\.venv\Scripts\python.exe -m scripts.demo_visualize --no-browser
```

Сервер — стандартная библиотека Python (`http.server`), слушает
`127.0.0.1`, D3 лежит локально (`griga/visualization/static/vendor/`),
интернет не нужен. Страница показывает узлы, рёбра и рабочую память:
размер/яркость узла — активация, толщина ребра — вес; клик/поиск запускает
волну `Spreader`; «Сбросить» очищает рабочую память, «Обновить»
перечитывает граф. В `chat`/`agent` команда `/graph` поднимает живой срез
`owner_id=live` в том же процессе (видимый срез сессии и подсветка рабочей
памяти после ходов); `[visualization] max_nodes = 500` ограничивает
снимок (`truncated`/`total_node_count` в meta). `--admin` открывает ту же
страницу с `?admin=true` (список пользователей и переключение миров).

## Скрипты обслуживания

### `scripts/check_all.py`

См. раздел «Единая проверка» выше. Флаги: `--no-db`/`--quick`, `--json`.

### `scripts/delete_user.py` (DEBT-015)

```powershell
# Посмотреть план (dry-run — режим по умолчанию):
.\.venv\Scripts\python.exe -m scripts.delete_user --user "Алиса"
# Применить (только осознанно; на рабочей БД — с бэкапом):
.\.venv\Scripts\python.exe -m scripts.delete_user --user "Алиса" --apply
# Явный dry-run приоритетнее --apply:
.\.venv\Scripts\python.exe -m scripts.delete_user --user "Алиса" --apply --dry-run
# JSON-отчёт:
.\.venv\Scripts\python.exe -m scripts.delete_user --user <uuid|имя> --json --dsn <DSN>
```

Флаги: `--user` (обязателен, имя или UUID), `--apply`, `--dry-run`,
`--json`, `--dsn`. По умолчанию выполняется dry-run; `--dry-run` вместе с
`--apply` всё равно даёт dry-run.

Полный каскад (`griga/memory/retention.py::delete_user_data`): все
узлы/рёбра владельца (включая гештальты, `answer_trace`, `dream_replay`,
эпизоды, рефлексии M51, USER-узел); `graph_events` по `owner_id`/
`entity_id`/`session_id` (включая старые create-события 0.2);
`trust_sources user:<id>`; сессии; `user_quotas`; освобождение фактически
занятых слотов/диска в `resource_pool`; строка `users` — последней; для
PostgreSQL — одна транзакция. Сохраняются `origin:*` в `trust_sources`,
анонимные глобальные агрегаты (`reflection_aggregate_global`,
`general_reflection_global`), чужие данные и системные узлы без владельца.
Сирот нет (`remaining_orphans = 0`), повтор идемпотентен; dry-run ничего
не меняет. В блоке 0.9 на рабочей БД `--apply` не запускался.

### `scripts/sweep_retention.py`

```powershell
# Посчитать просроченные answer_trace (dry-run по умолчанию):
.\.venv\Scripts\python.exe -m scripts.sweep_retention
# Удалить (явное применение):
.\.venv\Scripts\python.exe -m scripts.sweep_retention --apply
# Проверка на память/фиксированный момент:
.\.venv\Scripts\python.exe -m scripts.sweep_retention --storage memory --now 2027-01-02T00:00:00+00:00 --json
```

Флаги: `--apply`, `--dry-run`, `--now` (ISO8601), `--retention-days`
(по умолчанию из `[tracing] retention_days = 7`, валидация `>= 1`),
`--owner-id` (UUID), `--json`, `--dsn`, `--storage postgres|memory`
(`memory` — для внутренних проверок). Автосвипа нет: `Dialogue` не
вызывает `purge_expired_answer_traces` в `__init__`/`turn`/`close_session`
(в `close_session` удаляются только трассы своей сессии после рефлексии).
`--dry-run` приоритетнее `--apply`.

### `scripts/reconcile_slots.py` (DEBT-101)

```powershell
# Отчёт и план (dry-run по умолчанию):
.\.venv\Scripts\python.exe -m scripts.reconcile_slots
# Применить исправления:
.\.venv\Scripts\python.exe -m scripts.reconcile_slots --apply
# JSON:
.\.venv\Scripts\python.exe -m scripts.reconcile_slots --json --dsn <DSN>
```

Флаги: `--apply`, `--dry-run`, `--json`, `--dsn`, `--storage
postgres|memory`. Вызывает `ResourceManager.reconcile(dry_run=...)`:
сверяет `user_quotas` с фактическим использованием открытых сессий,
освобождает подвисшие слоты/диск, пересчитывает пул по целевым квотам, не
уводит в минус, идемпотентен. Транзакционная атомарность графа и аудита не
вводилась — принято ограничение single-process (идемпотентность/
компенсация); `--dry-run` приоритетнее `--apply`.

### Миграции `scripts/migrate_0_2.py` и `scripts/migrate_0_8.py`

Оба скрипта: `--dry-run` (по умолчанию, только SELECT/план), `--backup`
(pg_dump или JSON-fallback в `%TEMP%\griga\backup-0.2/` или
`backup-0.8/`), `--apply` (требует `--backup` или `--backup-file`),
`--check` (только проверка инвариантов, код 0/1), `--backup-file`.

```powershell
# Только проверка (read-only, ничего не меняет):
.\.venv\Scripts\python.exe -m scripts.migrate_0_2 --check
.\.venv\Scripts\python.exe -m scripts.migrate_0_8 --check
```

- `migrate_0_2.py` — `scope`/`origin` на существующих записях,
  `graph_events.owner_id/scope`, backfill; проверяет в т. ч. граф Даши
  (18/6) и отсутствие `NULL scope/origin`.
- `migrate_0_8.py` — проставляет `edges.metadata["trust"]` по `origin` и
  строки `trust_sources`; `--apply` не запускать повторно после живых
  изменений 0.8 (сбросит живые значения к начальным); `--check`
  проверяет 8 таблиц, trust у рёбер, origin/user-ключи.
- В 0.9 и pre-Phase 1 на рабочей БД выполнялись только `--check`; оба
  дают `CHECK OK`.

### Данные и демо

```powershell
.\.venv\Scripts\python.exe -m scripts.init_db
.\.venv\Scripts\python.exe -m scripts.load_azbuka
.\.venv\Scripts\python.exe -m scripts.load_synonyms
.\.venv\Scripts\python.exe -m scripts.demo_spread
.\.venv\Scripts\python.exe -m scripts.demo_perception "Трава растёт на газоне."
.\.venv\Scripts\python.exe -m scripts.demo_dialogue
.\.venv\Scripts\python.exe -m scripts.demo_learning
.\.venv\Scripts\python.exe -m scripts.demo_validation
.\.venv\Scripts\python.exe -m scripts.demo_safety
```

## Конфигурация `config.toml`

Неизвестная секция — `ValueError`. Значения по умолчанию совпадают с
`config.toml` и `griga/config.py`; пороги и веса не захардкожены в коде.
Основные секции:

| Секция | Ключи и значения (по умолчанию) | Назначение |
|---|---|---|
| `[activation]` | `decay = 0.85`, `threshold = 0.1`, `max_depth = 3`, `clamp = 1.0`, `fan_effect = true`, `lingering_decay = 0.5`, `lingering_threshold = 0.02`, `lingering_max_depth = 8` | волна активации и остаточная активация M50 |
| `[learning]` | `eta = 0.05`, `min_weight = 0.05`, `max_weight = 1.0`, `supervised_delta = 0.2`, `forgetting_factor = 0.99`, `forgetting_every_turns = 1000` | Хебб, коррекция, забывание |
| `[generation]` | `max_attempts = 3` | попытки подбора намерения/конструкции |
| `[generator]` | `backend = "realizer"` | backend ответа; допустим только `"realizer"` |
| `[epistemic]` | `know_threshold = 0.7`, `suppose_threshold = 0.3` | пороги `know`/`suppose`/`unknown` (валидация `0 <= suppose <= know <= 1`) |
| `[storage]` | `backend = "postgres"`, `database_url_env = "GRIGA_DATABASE_URL"` | хранилище; допустим только PostgreSQL |
| `[memory]` | `top_k = 5` | размер рабочей памяти |
| `[perception]` | `use_syntax = true`, `udpipe_model = "data/models/russian-syntagrus-ud-2.5-191206.udpipe"` | локальный UDPipe; при отсутствии модели — fallback |
| `[safety]` | `max_new_nodes_per_turn = 40`, `max_new_edges_per_turn = 20`, `max_conflicts_per_turn = 1`, `max_forbidden_attempts = 3` | пороги safety shell |
| `[trust]` | `trust_threshold = 0.7`, `min_distinct_owners = 2`, `distinct_owner_weight = 0.5`, `conflict_penalty = 0.5`, `initial_system = 1.0`, `initial_user = 0.5`, `initial_legacy = 0.5`, `initial_promoted = 0.8`, `initial_inferred = 0.5` | доверие и промоушен |
| `[promotion]` | `auto_promote = true`, `require_manual_confirm = false`, `system_sources = ["self_model", "azbuka", "synonyms", "seed"]` | авто-промоушен карантина и системные источники |
| `[sessions]` | `idle_threshold_seconds = 1800.0`, `idle_check_interval_seconds = 60.0`, `default_slots_limit = 4`, `default_disk_limit_mb = 512.0`, `global_slots_limit = 16`, `global_disk_limit_mb = 4096.0` | сессии, простой, квоты, пул |
| `[visualization]` | `max_nodes = 500` | предел узлов в снимке D3 |
| `[logging]` | `include_text = false`, `max_event_chars = 8192` | JSONL-лог: тексты только осознанно |
| `[tracing]` | `enabled = true`, `max_trace_claims = 8`, `retention_days = 7` | `answer_trace`, лимит подробных claims, retention |
| `[reflection]` | `enabled = true`, `max_open_gestalts = 200`, `itch_tension_weight = 1.0`, `itch_occurrence_weight = 0.5`, `itch_age_weight = 0.1`, `itch_age_cap_hours = 168.0`, `priority_threshold = 1.0`, `dream_enabled = true`, `dream_min_open_gestalts = 1`, `dream_supported_boost = 1.05`, `dream_contradiction_penalty = 0.95`, `dream_min_supported_mentions = 2`, `dream_max_ops = 50`, `background_enabled = true`, `background_min_itch = 1.0`, `general_enabled = true` | рефлексия v1: гештальты, сон, фон, общая рефлексия |

## Тесты, регрессия и фактические числа

```powershell
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
.\.venv\Scripts\python.exe -m scripts.run_eval
.\.venv\Scripts\python.exe -m scripts.run_multi_turn
.\.venv\Scripts\python.exe bug-reports/phase0-01/tools/capture_regression_baseline.py --check
.\.venv\Scripts\python.exe scripts/check_all.py
```

Фактические результаты на 02.01.2027:

- **Полный pytest:** `1530 passed, 0 failed, 0 skipped` (база 1518 +
  12 новых pre-Phase 1); при `TZ=UTC` и `TZ=Europe/Moscow` — 1530 passed.
- **`-m pg`:** `8 passed, 1522 deselected, 0 skipped` при заданной
  тестовой БД `GRIGA_TEST_DATABASE_URL` (7 старых + 1 новый
  `test_pre1_pg_delete_events.py`); без DSN `[pg]`-тесты пропускаются.
- **Регрессия 25 реплик:** `tests/test_0_5_realizer_regression.py` +
  `tests/test_m45_dialog_regression.py` — `12 passed`;
  `capture_regression_baseline.py --check` → `CHECK OK`,
  `total=25 allowed=25 failed=0`,
  `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`;
  baseline-файлы (`14-regression-baseline.json`/`.md`,
  `30-regression-realizer.json`) не перезаписаны (SHA совпали).
- **Блоки Phase 0:** 0.2 — 51, 0.4 — 65, 0.5 — 18 (6/5/7), 0.6 — 48,
  0.7 — 74, 0.8 — 59, 0.9 — 52; pre-Phase 1 — 12 новых (11 + 1).
- **Рабочая БД (снимок не менялся, `core_sha256=f4c2e980…`):** 8 таблиц;
  Даша — `18/6`; «пользователь» — `203/258` с оговоркой: pre-existing
  открытая сессия `d9bc30c6…` не тронута (`status=open`, 3 `answer_trace`,
  `sessions=1`, `user_quotas=1` (1/4), пул 1/16, 10 событий 2973–2982,
  карантин 1 ребро / 0 узлов); третий профиль — `5/4`; `trust_sources=8`;
  `temp_users=0`; `NULL scope/origin` — 0/0.
- **`scripts/check_all.py`:** `ИТОГ: OK` без TZ и при
  `TZ=Europe/Moscow`; `pyflakes griga scripts` — 0; `migrate_0_2/0_8
  --check` — `CHECK OK`; все `--check` 0.1 — OK; LLM whitelist — 3
  строки / 0 вне whitelist (`test_0_5_no_llm.py` 6 passed).
- `run_multi_turn` использует in-memory граф и не требует PostgreSQL:
  **5/5 сценариев, 64/64 хода, инварианты графа 2/2** (проверено
  02.01.2027). `scripts.run_eval` также рассчитан на in-memory граф, но на
  HEAD `6a25a01` падает с `ScopeViolationError` (eval-раннер не переведён
  на ACL по умолчанию блока 0.9); в зачётные проверки 0.9/pre-Phase 1 он не
  входил. Eval-наборы — в `eval/` и `eval/multi_turn/`, подробности — в их
  README.

## Структура проекта

```text
griga/
  config.py        загрузка config.toml (параметры не в коде)
  graph/           узлы, рёбра, онтология, trust.py, edge_service.py
  validation/      проверка противоречий перед записью (ADR-008)
  storage/         PostgreSQL, MemoryStorage, schema.sql (8 таблиц)
  perception/      FastParser, DeepParser, materialize, parser_patterns.json,
                   pattern_nodes.py / pattern_bank.py / pattern_engine.py
  thinking/        Spreader, рабочая память, остаточная активация
  learning/        Хебб, обучение с учителем, забывание, episode.py, reflection.py
  speech/          интенты, конструкции, generator, plan.py, realizer.py,
                   verifier.py, language.py
  tracing/         answer_trace builder/service/marks, explain.py, шаблоны
  reflection/      рефлексия v1: models, gestalt, moment, dream, background, aggregates
  session/         SessionMeta/Registry/ResourceManager/TimeProvider, relative_time
  memory/          пользователи, удаление пользователя (retention.py)
  environment/     Environment/BackgroundLoop (заглушки)
  body/            Body/BodyStub (фасад над ресурсами)
  shell/           safety shell (approval, audit, пороги)
  visualization/   снимок графа, HTTP-сервер и D3-страница
  evaluation/      eval-раннер: вопросы и многоходовые сценарии
  interfaces/      CLI, agent CLI, reflect_cli.py, graph_view.py
interfaces/        agent-style CLI, лаунчеры и ярлыки
docs/              спецификация, ADR и отчёты (Obsidian-vault)
eval/              eval-наборы: corpus/questions и multi_turn/
scripts/           init_db, check_all, delete_user, sweep_retention,
                   reconcile_slots, migrate_0_2, migrate_0_8, load_*, demo_*
tests/             юнит- и интеграционные тесты (включая test_0_2…0_9, test_pre1)
```

## Историческая справка

Материалы прежних версий (≤ `0.10.1`) о локальной LLM-стилизации,
Ollama, Saiga, Qwen, `[llm]`, `--llm-stylist`, моделях-роутерах и
«гибриде с LLM» относятся к историческому этапу и не описывают текущий
код: LLM полностью удалена в блоке 0.5 Phase 0 (ADR-055,
[`adr/0055-realizer-no-llm.md`](adr/0055-realizer-no-llm.md)). Актуальный
режим — символический realizer без LLM; краткая история вех M11–M51 и
блоков 0.1–0.9 — в [`ROADMAP.md`](ROADMAP.md) и
[`CHANGELOG.md`](../CHANGELOG.md).

## Принципы

- Знания — только в графе. Ответы — только из графа (grounded generation).
- Генеративная модель не источник знаний и не используется; realizer и
  Верификатор детерминированы, шаблоны и паттерны — данные.
- Параметры активации, обучения, эпистемики, рефлексии и доверия — в
  `config.toml`, не в коде.
- Хебб меняет только существующие рёбра; новые рёбра создаёт парсер.
- Личные данные изолированы `owner_id`, `scope` и `session_id`; ACL по
  умолчанию проверяет запись, `delete_user` удаляет персональные данные
  каскадом.
- Каждое изменение графа проходит audit-log (`graph_events`); сырые
  тексты не попадают в новые create-события (`redacted`/whitelist);
  версионирование/rollback пока в планах (`DEBT-102`).
- Регрессия 25 реплик и baseline `09b0c2a9…` не перезаписываются; все
  проверки — через `scripts/check_all.py` и `--check`-миграции.
