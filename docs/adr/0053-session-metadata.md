# ADR-053: Контракт метаданных сессии (блок 0.3)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-014, ADR-041, ADR-051, ADR-052, ADR-054, ADR-058, ADR-059;
блок 0.3 — `bug-reports/phase0-03/12-adr-input.md`, `11-session-contract.md`, `99-final-report.md`;
код — `griga/session/{models,time_provider,registry,resources}.py`, `griga/config.py`, `config.toml`, `griga/storage/{schema.sql,postgres.py,memory.py}`, `griga/dialogue.py`, `griga/interfaces/{cli,agent}.py`;
тесты — `tests/test_0_3_{session_meta,time_provider,config,session_registry,resource_manager,integration,no_direct}.py`

## Контекст

После блока 0.2 появились слои `scope`/`origin`, ACL, аудит `graph_events.owner_id/scope`, но жизненный цикл сессии оставался эфемерным и неформализованным: время читалось напрямую (`datetime.now()` в парсере, `timeutil`, эпизоде, аудите), канал не передавался, бюджет пользователя не был формализован, квота хранилась только в `users.metadata` JSONB (атомарно не списать), сессия не переживала перезапуск процесса, `is_idle` не вычислялся.

Блоку 0.4 нужны были история/возврат сессии, время через единый источник, логи и заглушки тела; Phase 4 (Telegram) — канал и квоты. Требовался единый контракт метаданных сессии без глобальных переменных и без нового хардкода, совместимый со 1223 существовавшими тестами и регрессией 25 реплик.

## Решение

### 1. `SessionMeta` — параметр, а не глобальная переменная

Единый внешний по отношению к графу объект метаданных сессии (`griga/session/models.py`), передаваемый **параметром** в каждый вызов (не глобал, не `ContextVar`, не синглтон). Модель — `frozen=True` dataclass из stdlib, без pydantic.

Поля:

- `user_id: UUID | None` — владелец; `None` — легаси/безвладельческий контекст;
- `session_id: str`;
- `channel: Channel`;
- `timestamp: datetime` — aware UTC, момент создания/наблюдения;
- `language: str` — дефолт `"ru"`;
- `budget: SessionBudget`;
- `last_activity_at: datetime | None`;
- `idle_threshold_seconds: float` — копия порога из `[sessions]` на момент создания.

Вычисляемые свойства (не поля): `is_idle` (`False` при `last_activity_at is None`, иначе `timestamp - last_activity_at > idle_threshold_seconds`), `is_idle_at(now)`. Обновления — через `replace`/`with_*` (`with_budget`, `with_timestamp`, `touched`, фабрика `legacy`). Неизвестный `channel` — `ValueError`.

### 2. `SessionBudget` и `Channel`

- `SessionBudget(slots_limit, slots_used, disk_limit_mb, disk_used_mb)` — лимит и использовано раздельно; вычисляемые `slots_free`/`disk_free_mb`; инвариант `used <= limit` проверяется при создании. Единицы: слоты — целые, диск — MB. В 0.3 это только контракт учёта: потоки и диск не реализуются, `disk_mb=0` по умолчанию.
- `Channel` — `StrEnum` со значениями `cli`, `agent`, `api`, `telegram`, `test`; в БД/JSONB хранится строковое значение. Значения `other` нет: неизвестный канал отклоняется (`ValueError`). `api` и `telegram` пока только enum/CHECK, адаптеров нет.

### 3. `TimeProvider`

`griga/session/time_provider.py` определяет интерфейс `TimeProvider.now() -> datetime` (aware UTC) и реализации:

- `SystemTimeProvider` — продакшн, CLI, agent;
- `FakeTimeProvider` — тесты и воспроизводимость (`advance`/`set`).

Через провайдер идут `SessionMeta.timestamp`, `last_activity_at`, `is_idle`, `SessionRegistry`, `ResourceManager`. Прямые чтения времени запрещены: `time.time()`, `datetime.now()`, `date.today()`, `os.statvfs`, `shutil.disk_usage`, `time.monotonic`, обращение к `channel` — только через `SessionMeta`/`TimeProvider`/`SessionRegistry`/`ResourceManager`. Аудит/логирование — узкий allowlist (`griga/logger.py`, `griga/visualization/snapshot.py`, `griga/storage/memory.py` для `created_at` аудита, `griga/learning/reflection.py` для события, `griga/graph/edge_service.py` для `promoted_at`) плюс сам `SystemTimeProvider`. Внешний дататайм — Phase 1+. Проверка — статический сканер `tests/test_0_3_no_direct.py` с allowlist и runtime-mock (`os.statvfs`/`shutil.disk_usage`).

### 4. `SessionRegistry` и таблица `sessions`

`SessionRegistry` — владелец жизненного цикла поверх PostgreSQL + write-through кэш в памяти процесса:

- таблица `sessions`: `session_id PK`, `owner_id`, `channel`, `started_at`, `last_activity_at`, `closed_at`, `status` (`open|closed`), `metadata JSONB`;
- `is_idle` в БД не хранится (ни булевым, ни статусом) — вычисляется по порогу и часам;
- методы `register`, `touch`, `get`, `list`, `idle`, `close`; `touch` вызывается в начале и конце `Dialogue.turn` по часам реестра;
- сессия переживает перезапуск процесса: кэш — не источник истины, новый экземпляр читает БД; `get` по умолчанию читает кэш, для критичных чтений доступен `refresh=True`; `list`/`idle` всегда читают БД;
- `SessionEpisode` (узел-событие графа `NodeType.EVENT`, `kind='session_episode'`, ADR-051) остаётся носителем опыта/рефлексии, а `sessions` — оперативными метаданными; дублирования нет, общий ключ — значение `session_id`.

### 5. `ResourceManager`, `user_quotas`, `resource_pool`

Квота пользователя вынесена из `users.metadata` в отдельные таблицы:

- `user_quotas` (`owner_id PK`, `slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`, `period_started_at`, `reset_at`, `updated_at`; CHECK `used <= limit`);
- `resource_pool` — одна строка `pool_id='global'` с глобальными лимитами инстанса из `[sessions]`.

`ResourceManager.acquire(owner_id, channel, *, slots=1, disk_mb=0) -> SessionBudget` и `release(owner_id, *, slots, disk_mb) -> SessionBudget`. Атомарность в пределах строки — один autocommit `UPDATE ... WHERE used + cost <= limit ... RETURNING` (совместимо с DEBT-101, без явных транзакций). Порядок списания — «пользователь → пул»; при отказе пула выполняется компенсация. Межстрочная атомарность не ACID — документированное ограничение (в 0.9 закрыто через `ResourceManager.reconcile`, ADR-059). `release` использует `GREATEST(0, …)`. Backfill `user_quotas` ленивый и идемпотентный (`INSERT ... ON CONFLICT DO NOTHING`) из дефолтов `[sessions]` (или `users.metadata.slots_limit/disk_limit_mb`, если заданы). `Dialogue` ресурсы не списывает: это делает точка входа до входа в диалог и освобождает после завершения.

### 6. Конфиг `[sessions]`

Секция `[sessions]` в `config.toml`, `SessionConfig` в `griga/config.py`:

- `idle_threshold_seconds` (1800), `idle_check_interval_seconds` (60);
- `default_slots_limit` (4), `default_disk_limit_mb` (512);
- `global_slots_limit` (16), `global_disk_limit_mb` (4096).

Есть валидация; отсутствие секции — дефолты. `idle_check_interval_seconds` в 0.3 — только параметр конфига: фоновый планировщик не создаётся, уборка/закрытие простаивающих сессий — позже.

### 7. Прокидывание во все точки входа и легаси-совместимость

- `cli.py` → `Channel.CLI`, `agent.py` → `Channel.AGENT`, тесты → `Channel.TEST`.
- `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер принимают `session_meta: SessionMeta | None = None`.
- **Продакшн:** мета обязательна и передаётся явно из CLI/agent.
- **Тесты/легаси:** при `session_meta=None` `Dialogue` синтезирует легаси-мету (`Channel.TEST`, нулевой `SessionBudget`, `last_activity_at=None`, время через провайдер), сохраняя обратную совместимость существующих тестов и регрессии 25 реплик.
- `Dialogue` не ветвится по каналу и не читает время напрямую; при расхождении `session_id`/`owner_id` с метой — `ValueError`.

Контракт с 0.2: `SessionMeta` не трогает `scope`/`origin`/ACL и не меняет `materialize`/`EdgeService`; правило «постоянные факты → `scope=user`» не конфликтует; `owner_id`/`session_id` в `graph_events` — аудит, в `sessions` — оперативный учёт.

## Альтернативы и почему отклонены

- **pydantic вместо dataclasses.** Новая зависимость при том, что проект на stdlib `dataclass` и простой валидации `__post_init__`; отклонено.
- **Пакет `griga/time/`.** Конфликт имён со stdlib `time`; всё, что о сессии, собрано в `griga/session/`.
- **Кэш реестра как единственный источник истины / инвалидация по TTL.** Теряет сессии при перезапуске и расходится между процессами; выбран write-through + чтение `list`/`idle` из БД.
- **Хранить `is_idle` булевым в БД.** Устаревает без фонового цикла; выбрано вычисление.
- **Квота в `users.metadata` JSONB.** Невозможно атомарно списать без транзакции/блокировки JSONB; выбраны отдельные `user_quotas` и `resource_pool`.
- **Транзакции для `acquire`/`release`.** DEBT-101 (0.3 без транзакций); выбран однострочный атомарный `UPDATE ... WHERE` + компенсация, остаточный риск зафиксирован и закрыт reconcile в 0.9.
- **`SessionMeta` как `ContextVar`/глобал.** Противоречит принципу «параметр, не глобальная переменная»; отклонено.
- **Обязательный `session_meta` в `Dialogue`.** Сломал бы легаси-тесты и регрессию 25; выбран `None` + легаси-мета, обязательность — в продакшн-точках входа.
- **Отдельная таблица эпизодов.** `SessionEpisode` уже хранится узлом-событием графа (ADR-051); дублирование не нужно.
- **Значение канала `other`.** Маскирует ошибки; выбран отказ (`ValueError`).

## Последствия и ограничения

- Аддитивно добавлены таблицы `sessions`, `user_quotas`, `resource_pool` (`IF NOT EXISTS`); граф, узлы, рёбра, `scope`/ACL не изменены; профили «Даша» (18/6 на момент приёмки 0.3) и «пользователь» (200/258) сохранены.
- `DEBT-101` оставался открытым до 0.9: межстрочная согласованность «пользователь + пул» обеспечивается компенсацией, не ACID; при аварии между шагами слот мог «подвиснуть» до ручной сверки/`reconcile` (закрыто в 0.9).
- `idle_check_interval_seconds` не запускает фоновый цикл; `registry.idle()` — явный запрос. Автоматическое закрытие/уборка простаивающих сессий — позже (Phase 1/3).
- Потоки и диск не реализованы: `SessionBudget` — контракт учёта; фактические лимиты и оценка `disk_mb` — ответственность вызывающей стороны.
- Легаси-путь без `session_meta` (`Channel.TEST`, нулевой бюджет) сохраняется для тестов/eval до 0.5/0.9.
- `api`/`telegram` — только значения enum/CHECK без адаптеров.
- В 0.4 поверх контракта появились `--resume`/`--session` (история из эпизода) и `relative_time`; в 0.2–0.3 остаточная проблема новых записей с `scope/origin=NULL` вне миграции закрыта в 0.4 (ADR-054).

## Проверка

- Новые тесты 0.3 — 7 файлов, **58 тестов** (`test_0_3_session_meta.py`, `_time_provider.py`, `_config.py`, `_session_registry.py`, `_resource_manager.py`, `_integration.py`, `_no_direct.py`).
- Полный прогон на приёмке 0.3 — **1281 passed, 6 skipped, 0 failed**; регрессия 25 — 9 passed, `allowed=25`, `failed=0`; `capture_regression_baseline.py --check` — `CHECK OK` (`09b0c2a9…`), baseline не перезаписан (исправление Д-1: при `--check` часы заморожены на дате снимка).
- `scripts/migrate_0_2.py --check` — `CHECK OK` (исправление Д-2: 4 узла Даши получили `scope=user`, `origin=legacy`; «Даша» 18/6); `test_0_3_no_direct.py` — 6 passed, allowlist не расширялся; `[pg]` на 0.3 — 2 passed (после pre-Phase 1 — 8 passed, ADR-059).
- SQL-сверка: «Даша» 18 узлов / 6 рёбер, «пользователь» 200/258, `scope/origin=NULL` 0/0; в 0.9 контракт и таблицы не менялись.
