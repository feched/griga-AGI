# 11-session-contract.md — Контракт метаданных сессии (блок 0.3)

Канонический контракт для Антона и Даши. Источник решений — `10-stepa-plan.md` (§0). Здесь — точные поля, сигнатуры, DDL, SQL, правила кэша/атомарности, список прямых чтений и требования к тестам.

Новый пакет **`griga/session/`** (никаких зависимостей из `griga.session` в `dialogue`/`graph`/`speech`/`perception`; `griga.session` импортирует только stdlib и `griga.config`):

```
griga/session/__init__.py      # реэкспорт публичных имён
griga/session/models.py        # Channel, SessionBudget, SessionMeta, ошибки валидации
griga/session/time_provider.py # TimeProvider, SystemTimeProvider, FakeTimeProvider
griga/session/registry.py      # SessionRegistry
griga/session/resources.py     # ResourceManager, QuotaExceededError
```

---

## 1. Модели (`griga/session/models.py`)

### 1.1 `Channel`

```python
try:
    from enum import StrEnum
except ImportError:  # Python 3.10 fallback
    from enum import Enum
    class StrEnum(str, Enum):
        pass

class Channel(StrEnum):
    CLI = "cli"
    AGENT = "agent"
    API = "api"
    TELEGRAM = "telegram"
    TEST = "test"

# допустимые значения для БД/валидации (не менять без миграции):
CHANNEL_VALUES = ("cli", "agent", "api", "telegram", "test")
```

- В JSONB/БД — строковое значение (`Channel.CLI.value == "cli"`).
- Неизвестный канал отклоняется: `Channel("other")` → `ValueError` (сообщение: `unknown channel 'other'`), `SessionMeta(..., channel="other")` → `ValueError`. Значения `other` нет.
- Приведение строки: конструктор `SessionMeta` делает `Channel(channel)`; регистр не нормализуем (только точные значения).

### 1.2 `SessionBudget`

```python
@dataclass(frozen=True)
class SessionBudget:
    slots_limit: int
    slots_used: int = 0
    disk_limit_mb: float = 0.0
    disk_used_mb: float = 0.0

    def __post_init__(self) -> None:
        if self.slots_limit < 0:
            raise ValueError("slots_limit must be >= 0")
        if self.slots_used < 0 or self.slots_used > self.slots_limit:
            raise ValueError("slots_used must be in [0, slots_limit]")
        if self.disk_limit_mb < 0:
            raise ValueError("disk_limit_mb must be >= 0")
        if self.disk_used_mb < 0 or self.disk_used_mb > self.disk_limit_mb:
            raise ValueError("disk_used_mb must be in [0, disk_limit_mb]")

    @property
    def slots_free(self) -> int:
        return max(0, self.slots_limit - self.slots_used)

    @property
    def disk_free_mb(self) -> float:
        return max(0.0, self.disk_limit_mb - self.disk_used_mb)

    def with_usage(self, *, slots_used=None, disk_used_mb=None) -> "SessionBudget": ...
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "SessionBudget": ...
```

- `slots_free`/`disk_free_mb` — **свойства**, не поля; лимит и использование раздельно.
- Единицы диска — **MB**, `float` (в `user_quotas`/`resource_pool` — `DOUBLE PRECISION`); слоты — `int` (целые «единицы потока/операции», в 0.3 фактически `1` на сессию, но лимит конфигурируемый).

### 1.3 `SessionMeta`

```python
@dataclass(frozen=True)
class SessionMeta:
    user_id: uuid.UUID | None
    session_id: str
    channel: Channel
    timestamp: datetime                 # aware UTC, момент создания/наблюдения
    language: str = "ru"
    budget: SessionBudget = field(default_factory=lambda: SessionBudget(0, 0, 0.0, 0.0))
    last_activity_at: datetime | None = None
    idle_threshold_seconds: float = 1800.0

    def __post_init__(self) -> None:
        # channel: Channel(...) или ValueError
        # session_id: непустая строка
        # timestamp/last_activity_at: если naive — ValueError (контракт aware UTC)
        # idle_threshold_seconds > 0

    @property
    def is_idle(self) -> bool:
        """Вычисляется из timestamp и last_activity_at; не поле и не в БД."""
        return self.is_idle_at(self.timestamp)

    def is_idle_at(self, now: datetime) -> bool:
        if self.last_activity_at is None:
            return False
        return (now - self.last_activity_at).total_seconds() > self.idle_threshold_seconds

    def with_budget(self, budget: SessionBudget) -> "SessionMeta": ...
    def with_timestamp(self, moment: datetime) -> "SessionMeta": ...
    def touched(self, at: datetime) -> "SessionMeta": ...
```

Правила:
- **`is_idle` вычисляемое**; в БД/JSONB не хранится (ни булевым, ни `status='idle'`).
- `last_activity_at is None` → `is_idle=False` (новая/легаси-сессия).
- `timestamp` — момент наблюдения (обновляется `with_timestamp`/`touched` через провайдер реестра); `is_idle` по умолчанию считается на `timestamp`, для «сейчас» используйте `is_idle_at(clock.now())` или `SessionRegistry.idle()`.
- **`budget` кладёт в мету точка входа** после `ResourceManager.acquire(...)`; `SessionMeta` сам ничего не списывает. Для легаси/тестов дефолт — нулевой бюджет (не списывается, не блокирует; легаси-путь не работает с `ResourceManager`).
- **`SessionMeta` — параметр/атрибут экземпляра**, не модульная переменная, не синглтон, не `ContextVar`.

**Легаси-конструктор** (для `Dialogue` без явной меты и старых тестов), в `models.py` или `dialogue.py` (вызов из `dialogue.py`):
```python
def legacy_session_meta(
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    language: str = "ru",
    clock: TimeProvider | None = None,
    idle_threshold_seconds: float = 1800.0,
) -> SessionMeta:
    now = (clock or SystemTimeProvider()).now()
    return SessionMeta(
        user_id=owner_id,
        session_id=session_id,
        channel=Channel.TEST,
        timestamp=now,
        language=language,
        budget=SessionBudget(slots_limit=0, slots_used=0, disk_limit_mb=0.0, disk_used_mb=0.0),
        last_activity_at=None,
        idle_threshold_seconds=idle_threshold_seconds,
    )
```
(это единственное место, где легаси-путь создаёт мету; в продакшне CLI/agent мета создаётся явно с `Channel.CLI`/`Channel.AGENT`).

**Ошибка квоты** — в `griga/session/resources.py`:
```python
class QuotaExceededError(RuntimeError):
    def __init__(self, resource: str, owner_id, *, slots: int = 0, disk_mb: float = 0.0): ...
    # resource: "user:slots" | "user:disk" | "global:slots" | "global:disk"
```

---

## 2. `TimeProvider` (`griga/session/time_provider.py`)

```python
from datetime import datetime, timedelta, timezone

class TimeProvider(Protocol):
    def now(self) -> datetime: ...  # всегда aware UTC

class SystemTimeProvider:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

class FakeTimeProvider:
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        if self._now.tzinfo is None:
            raise ValueError("start must be timezone-aware")
    def now(self) -> datetime:
        return self._now
    def advance(self, seconds: float) -> datetime:
        if seconds < 0:
            raise ValueError("seconds must be >= 0")
        self._now = self._now + timedelta(seconds=seconds)
        return self._now
    def set(self, moment: datetime) -> None:
        if moment.tzinfo is None:
            raise ValueError("moment must be timezone-aware")
        self._now = moment
```

- Кто создаёт: `cli.py`/`agent.py` — `SystemTimeProvider()`; тесты/Даша — `FakeTimeProvider`.
- Передаётся в `SessionRegistry(storage, config, clock)` и `ResourceManager(storage, config, clock)`; `SessionMeta.timestamp` при создании = `clock.now()`.
- В `Dialogue` часы не передаются; `Dialogue` не читает время.
- `perception/parser.py:1136`: `self.clock = clock or SystemTimeProvider().now`; `perception/timeutil.py:27`: `(now or SystemTimeProvider().now()).date()`. Поведение прежнее (то же системное время), но без прямого `datetime.now()` в этих модулях.

---

## 3. DDL (`griga/storage/schema.sql`, в конец файла, аддитивно)

```sql
-- =====================================================================
-- Блок 0.3 «Контракт метаданных сессии»: реестр сессий, квоты, пул.
-- Всё аддитивно и идемпотентно (init_schema применяет schema.sql).
-- =====================================================================

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    owner_id UUID REFERENCES users(id) ON DELETE SET NULL,
    channel TEXT NOT NULL
        CHECK (channel IN ('cli', 'agent', 'api', 'telegram', 'test')),
    started_at TIMESTAMPTZ NOT NULL,
    last_activity_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'closed')),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_sessions_owner_started
    ON sessions (owner_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_status_activity
    ON sessions (status, last_activity_at DESC);

CREATE TABLE IF NOT EXISTS user_quotas (
    owner_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    slots_limit INTEGER NOT NULL CHECK (slots_limit >= 0),
    slots_used INTEGER NOT NULL DEFAULT 0 CHECK (slots_used >= 0),
    disk_limit_mb DOUBLE PRECISION NOT NULL CHECK (disk_limit_mb >= 0),
    disk_used_mb DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (disk_used_mb >= 0),
    period_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reset_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_user_quotas_slots CHECK (slots_used <= slots_limit),
    CONSTRAINT chk_user_quotas_disk CHECK (disk_used_mb <= disk_limit_mb)
);

CREATE TABLE IF NOT EXISTS resource_pool (
    pool_id TEXT PRIMARY KEY,
    slots_limit INTEGER NOT NULL CHECK (slots_limit >= 0),
    slots_used INTEGER NOT NULL DEFAULT 0 CHECK (slots_used >= 0),
    disk_limit_mb DOUBLE PRECISION NOT NULL CHECK (disk_limit_mb >= 0),
    disk_used_mb DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (disk_used_mb >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_resource_pool_slots CHECK (slots_used <= slots_limit),
    CONSTRAINT chk_resource_pool_disk CHECK (disk_used_mb <= disk_limit_mb)
);
```

Примечания:
- `status`: только `open`/`closed`; `is_idle` — вычисляемое, не хранится.
- `owner_id` nullable (легаси-сессии без владельца; новое — `SET NULL` при удалении пользователя).
- `resource_pool` — единственная строка `pool_id='global'`; лимиты синхронизируются из конфига, использование сохраняется между перезапусками.
- `init_schema()` уже выполняет весь `schema.sql`; отдельный скрипт миграции 0.3 не нужен. `scripts/migrate_0_2.py --check` не затрагивается (таблицы 0.3 его правилам безразличны; проверить, что скрипт не падает на новых таблицах).

---

## 4. `SessionRegistry` (`griga/session/registry.py`)

```python
class SessionRegistry:
    def __init__(self, storage, config: Config, clock: TimeProvider) -> None: ...

    def register(self, meta: SessionMeta) -> SessionMeta: ...
    def touch(self, session_id: str, at: datetime | None = None) -> SessionMeta: ...
    def get(self, session_id: str, *, refresh: bool = False) -> SessionMeta | None: ...
    def list(self, owner_id=None, *, status: str | None = None,
             limit: int = 100, refresh: bool = True) -> list[SessionMeta]: ...
    def idle(self, now: datetime | None = None) -> list[SessionMeta]: ...
    def close(self, session_id: str, at: datetime | None = None) -> SessionMeta: ...
    def invalidate(self, session_id: str | None = None) -> None: ...
```

**Storage-примитивы** (одинаковые имена в `PostgresStorage` и `MemoryStorage`):
- `save_session(meta) -> SessionMeta` — `INSERT ... ON CONFLICT (session_id) DO UPDATE SET last_activity_at = GREATEST(sessions.last_activity_at, EXCLUDED.last_activity_at), metadata = EXCLUDED.metadata, channel = EXCLUDED.channel, owner_id = EXCLUDED.owner_id, status = EXCLUDED.status` (идемпотентно; `started_at` не перезаписывается при конфликте — `LEAST`/оставляем существующее).
- `load_session(session_id) -> SessionMeta | None`
- `load_sessions(owner_id=None, *, status=None, limit=100) -> list[SessionMeta]` — `ORDER BY started_at DESC, session_id LIMIT %s`.
- `touch_session(session_id, at) -> SessionMeta | None`:
```sql
UPDATE sessions
SET last_activity_at = GREATEST(last_activity_at, %s),
    metadata = COALESCE(metadata, '{}'::jsonb)
WHERE session_id = %s AND status = 'open'
RETURNING session_id, owner_id, channel, started_at, last_activity_at,
          closed_at, status, metadata;
```
- `close_session(session_id, at) -> SessionMeta | None`:
```sql
UPDATE sessions
SET closed_at = COALESCE(closed_at, %s), status = 'closed'
WHERE session_id = %s
RETURNING ...;
```

**Кэш:** `self._cache: dict[str, SessionMeta] = {}` — экземплярный (не глобальный).
- **Write-through:** `register`/`touch`/`close` → storage, затем `_cache[session_id] = meta`.
- `get(session_id, refresh=False)`: если есть в кэше и `not refresh` → вернуть; иначе `storage.load_session`, положить в кэш (если не None).
- `list`/`idle`: читают storage (источник истины) и обновляют кэш; так свежие изменения других процессов видны.
- `invalidate(session_id=None)`: очистить запись/весь кэш.
- Перезапуск процесса: новый экземпляр реестра имеет пустой кэш и читает всё из storage; тесты — см. §8.

**Преобразование строки БД → `SessionMeta`:** `channel=Channel(row["channel"])`; `budget` в `sessions` не хранится отдельными колонками (это снимок на момент открытия, кладётся в `metadata["budget"]` при `register`, чтобы `get` восстановил `SessionBudget`; если нет — нулевой `SessionBudget`); `idle_threshold_seconds` — из конфига реестра (не из БД) при чтении; `timestamp` = `last_activity_at`; `started_at`/`closed_at`/`status` в `sessions` — оперативные поля. (Соответственно `SessionMeta` при чтении: `timestamp=last_activity_at` или `started_at`? Контракт: **`timestamp` = `last_activity_at`** для прочитанной сессии, `started_at` доступен в `metadata["started_at"]`/при необходимости отдельным атрибутом не вводим; `is_idle` тогда считается от последней активности. Для `register` в `metadata` пишем `{"started_at": iso, "language": ..., "budget": {...}}`.)

**Кто обновляет `last_activity_at`:** `Dialogue.turn` — `registry.touch(self.session_meta.session_id)` в начале хода и в конце (в т.ч. при исключении — `try/finally`, чтобы активность зафиксировалась). `Dialogue` обновляет `self.session_meta = self.session_meta.touched(meta.last_activity_at)` (или `meta.timestamp`) по возвращённой мете. `touch` использует часы реестра (`clock.now()`), не `Dialogue`.

**Связь с `SessionEpisode`:** `sessions.session_id` и узел эпизода (`metadata.session_id`) — один и тот же строковый id; `Dialogue` создаёт `EpisodeJournal(self.session_id, self.owner_id, started_at=self.session_meta.timestamp)` (если мета есть; иначе прежний дефолт). `sessions.metadata["episode_id"]` можно заполнить после `save_episode` (необязательно, не дублирует ходы). Рефлексия и граф не читают таблицу `sessions` в 0.3 — только `SessionRegistry` (и в будущем idle-планировщик).

---

## 5. `ResourceManager` + `user_quotas` + `resource_pool` (`griga/session/resources.py`)

```python
class ResourceManager:
    def __init__(self, storage, config: Config, clock: TimeProvider) -> None: ...
    def ensure_quota(self, owner_id) -> None: ...
    def ensure_pool(self) -> None: ...  # синхронизирует лимиты 'global' с config.sessions
    def acquire(self, owner_id, channel: Channel, *, slots: int = 1,
                disk_mb: float = 0.0) -> SessionBudget: ...
    def release(self, owner_id, *, slots: int | None = None,
                disk_mb: float | None = None,
                budget: SessionBudget | None = None,
                channel: Channel | None = None) -> SessionBudget: ...
    def available(self, owner_id) -> SessionBudget: ...
    def pool(self) -> SessionBudget: ...
```

**Атомарное списание (PostgreSQL, autocommit, без явной транзакции — DEBT-101):**
```sql
-- user_quotas
UPDATE user_quotas
SET slots_used = slots_used + %s,
    disk_used_mb = disk_used_mb + %s,
    updated_at = now()
WHERE owner_id = %s
  AND slots_used + %s <= slots_limit
  AND disk_used_mb + %s <= disk_limit_mb
RETURNING slots_limit, slots_used, disk_limit_mb, disk_used_mb;
```
Если `fetchone()` — `None` → отказ по лимиту (`QuotaExceededError`, `resource`: определить, какой лимит превышен отдельным `SELECT` только для сообщения/диагностики, не для решения). Для пула — то же с `WHERE pool_id = 'global'`.

**Порядок и компенсация:** 
1. `ensure_quota(owner_id)` + `ensure_pool()`.
2. `reserve_quota(owner_id, slots, disk_mb)` (атомарный UPDATE выше). Нет строки → `QuotaExceededError("user:...")`.
3. `reserve_pool(slots, disk_mb)`. Нет строки → `release_quota(owner_id, slots, disk_mb)` (компенсация) и `QuotaExceededError("global:...")`.
4. Вернуть `SessionBudget` пользователя (лимиты/использование из `RETURNING`).
5. `release`: `release_quota` + `release_pool` (симметрично; `GREATEST(0, ...)`). Если `release_pool` упал после `release_quota` — повтор безопасен (использование не уходит ниже 0); зафиксировать в логе/исключении. Суммарное освобождение = аргументы; по умолчанию `slots=1, disk_mb=0`, если не передан `budget` (для сессии CLI: `release(owner_id, slots=1, disk_mb=0)`; в `budget` хранится снимок, а не «сколько вернуть» — возвращаем то, что списывали при открытии; для этого точка входа хранит запрошенные `slots`/`disk_mb` либо использует `budget.slots_used`? **Правило:** `release(..., budget=budget)` возвращает `min(slots, budget.slots_used)`? Нет — квота на сессию = 1 слот; в `acquire` возвращён `SessionBudget` — **использование пользователя суммарно по всем сессиям**, а не только этой. Поэтому точка входа обязана помнить, сколько она списала (1 слот, 0 MB) и передать явно `release(owner_id, slots=1, disk_mb=0)`. `budget` в `release` — только вспомогательный для диагностики, не источник суммы.) — зафиксировать это правило в docstring, чтобы Антон не спутал.

**Backfill `user_quotas`:** `ensure_quota(owner_id)`:
```sql
INSERT INTO user_quotas (owner_id, slots_limit, disk_limit_mb)
VALUES (%s, %s, %s)
ON CONFLICT (owner_id) DO NOTHING;
```
Значения: из `users.metadata` (`slots_limit`, `disk_limit_mb` — если присутствуют и валидны как числа ≥0), иначе `config.sessions.default_slots_limit`/`default_disk_limit_mb`. Чтение `users.metadata` — один `SELECT metadata FROM users WHERE id=%s` (учёт существующего пользователя; для нового пользователя строка users уже создана точкой входа до `acquire`). Если пользователя нет — `KeyError`/`ValueError` (не создаём квоту осиротевшей).

**`ensure_pool()`:**
```sql
INSERT INTO resource_pool (pool_id, slots_limit, disk_limit_mb)
VALUES ('global', %s, %s)
ON CONFLICT (pool_id) DO UPDATE SET
    slots_limit = EXCLUDED.slots_limit,
    disk_limit_mb = EXCLUDED.disk_limit_mb,
    updated_at = now();
```
(использование не сбрасывается; при уменьшении лимита ниже использованного — CHECK/логика не даст, ошибка конфигурации).

**MemoryStorage:** те же методы; для атомарности в одном процессе — последовательное изменение словаря (без потоков в 0.3); при тесте конкурентности — только `[pg]`.

**Ограничение (честно в ADR-входе):** межстрочная атомарность «пользователь + пул» не ACID (DEBT-101); компенсация покрывает отказ одного из шагов; при падении процесса между шагами возможен «подвисший» слот пользователя (закрытие — 0.9/транзакции либо reconcile-скрипт). В 0.3 это документированное ограничение, не блокер DoD.

---

## 6. Конфиг `[sessions]` (`griga/config.py`, `config.toml`)

```python
@dataclass(frozen=True)
class SessionConfig:
    idle_threshold_seconds: float = 1800.0
    idle_check_interval_seconds: float = 60.0
    default_slots_limit: int = 4
    default_disk_limit_mb: float = 512.0
    global_slots_limit: int = 16
    global_disk_limit_mb: float = 4096.0
```
- `Config.sessions: SessionConfig = SessionConfig()`.
- `load_config`: `sessions = _section(data, "sessions")`; `_number`/`_integer`; `_validate`: `idle_threshold_seconds > 0`, `idle_check_interval_seconds > 0`, `default_slots_limit >= 1`, `default_disk_limit_mb > 0`, `global_slots_limit >= default_slots_limit`, `global_disk_limit_mb >= default_disk_limit_mb`.
- `config.toml`: секция `[sessions]` с комментариями (значения — дефолты выше). Существующие тесты `test_config.py` не ломаются (новые поля не проверяются старыми тестами).

---

## 7. Точки входа и прокидывание (сигнатуры)

**`griga/dialogue.py`**
```python
class Dialogue:
    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        owner_id: uuid.UUID | None = None,
        session_id: str | None = None,
        session_meta: SessionMeta | None = None,
        registry: SessionRegistry | None = None,
        # ... остальные существующие параметры без изменений ...
    ) -> None: ...
```
- Если `session_meta` задана: `session_id` = `session_meta.session_id` (если `session_id` тоже задан и не совпадает — `ValueError`); `owner_id` = `session_meta.user_id` при `owner_id is None` (если оба заданы и не совпадают — `ValueError`); `channel`/`language` для внутренних нужд берутся из меты, но **логика диалога не меняется** (никакого ветвления по каналу).
- Если `session_meta is None`: `session_meta = legacy_session_meta(owner_id=owner_id, session_id=self.session_id, language=self._language, idle_threshold_seconds=config.sessions.idle_threshold_seconds)` — `Channel.TEST`.
- `EpisodeJournal(..., started_at=session_meta.timestamp)`.
- `turn()`: в начале `self._touch_session()`; в конце (в `finally`, до `return` — аккуратно с возвратом `TurnResult`) ещё `self._touch_session()`. `_touch_session`: если `self.registry is not None`: `meta = self.registry.touch(self.session_meta.session_id)`; `self.session_meta = self.session_meta.touched(meta.last_activity_at)` (в `try/except`: ошибка реестра не должна ронять диалог? — **логировать и продолжать**; в тестах реестр Memory — ошибок нет).
- `close_session()`: логика рефлексии не меняется; `registry.close()` — вызывающая точка входа (или добавить в `Dialogue.close_session` только при переданном `registry`? **Решение:** `close_session()` дополнительно вызывает `registry.close(self.session_meta.session_id)` при `self.registry is not None` — идемпотентно, точка входа тоже может вызвать; `resources.release` — **не** в `Dialogue`, только точка входа).

**`griga/graph/graph.py`**: `KnowledgeGraph.__init__(..., session_meta: SessionMeta | None = None)` — сохранить `self.session_meta`, не менять загрузку/логику. (В `cli.py`/`agent.py` создать мету до графа и передать.)

**`griga/thinking/spreader.py`**: `Spreader.__init__(..., session_meta: SessionMeta | None = None)` — сохранить атрибут.

**`griga/perception/parser.py`**: `PerceptionParser.__init__(..., session_meta: SessionMeta | None = None)`; `self.clock = clock or SystemTimeProvider().now`; `session_meta` сохранить. **`deep_parser.py`**: `DeepParser.__init__(..., session_meta: SessionMeta | None = None)` — сохранить. `timeutil.py`: дефолт `SystemTimeProvider().now`.

**`griga/interfaces/cli.py` (`_run_chat`)**:
```python
clock = SystemTimeProvider()
config = cfg
registry = SessionRegistry(storage, config, clock)
resources = ResourceManager(storage, config, clock)
try:
    budget = resources.acquire(user.id, Channel.CLI, slots=1, disk_mb=0.0)
except QuotaExceededError as exc:
    print(f"Недоступно: {exc}")
    return 2
now = clock.now()
meta = SessionMeta(
    user_id=user.id, session_id=uuid_module.uuid4().hex,
    channel=Channel.CLI, timestamp=now, language=user.language,
    budget=budget, last_activity_at=now,
    idle_threshold_seconds=cfg.sessions.idle_threshold_seconds,
)
meta = registry.register(meta)
graph = KnowledgeGraph(storage, owner_id=user.id, session_meta=meta)
dialogue = Dialogue(graph, cfg, owner_id=user.id, session_id=meta.session_id,
                    session_meta=meta, registry=registry, ...)
...
# завершение (в т.ч. once_text и выход из цикла):
dialogue.close_session()
registry.close(meta.session_id)
resources.release(user.id, slots=1, disk_mb=0.0)
```
(то же в `agent.py` с `Channel.AGENT`; при `/user` — закрыть старую сессию/освободить слот, открыть новую с новым `acquire`).

**Легаси/тесты:** `Dialogue(graph, cfg, ...)` без `session_meta`/`registry` работает как раньше; 25 реплик и 1223 теста не трогаем.

---

## 8. Прямые чтения: список и allowlist (решение по вопросу 11)

Скан на HEAD `9041c4e` (`grep` по `griga/`, `tests/`, `scripts/`):

| Файл:строка | Что | Решение |
|---|---|---|
| `griga/graph/edge_service.py:650` | `datetime.now(timezone.utc)` → `promoted_at` (аудит-метаданные) | оставить, **исключение (аудит)** |
| `griga/learning/reflection.py:734` | `datetime.now().isoformat()` → событие рефлексии | оставить, **исключение (аудит)** |
| `griga/storage/memory.py:188` | `datetime.now()` → `created_at` audit-события | оставить, **исключение (аудит/лог)** |
| `griga/learning/episode.py:77,89,164,188` | дефолты `SessionEpisode`/`EpisodeJournal` | **трогаем**: дефолт-фабрики → `SystemTimeProvider().now`; `Dialogue` передаёт `started_at=session_meta.timestamp`; `close(now=...)` — из меты/реестра |
| `griga/logger.py:33` | `datetime.now()` для трейса | оставить, **исключение (логирование)** |
| `griga/visualization/snapshot.py:173` | `datetime.now(timezone.utc)` в `generated_at` | оставить, **исключение (артефакт/лог)** |
| `griga/perception/timeutil.py:27` | `now or datetime.now()` | **трогаем**: `SystemTimeProvider().now` |
| `griga/perception/parser.py:1136` | `self.clock = clock or datetime.now` (использование :1708, 2683, 2731, 2753) | **трогаем**: `SystemTimeProvider().now` |
| `griga/session/time_provider.py` (новый) | `SystemTimeProvider.now()` | разрешённый источник системного времени |
| `os.statvfs`/`shutil.disk_usage`/`time.time()` в `griga/` | не найдено | запрещены; при появлении — ошибка сканера |
| `channel` в `griga/` | не найдено | новый только в `griga/session/`, `griga/interfaces/`, тестах |

**Проверка (обязательная, `tests/test_0_3_no_direct.py`):**
- Статический сканер по `griga/**/*.py`:
  - запрещённые подстроки/паттерны: `time.time(`, `datetime.now(`, `datetime.utcnow(`, `date.today(`, `os.statvfs(`, `shutil.disk_usage(`, `time.monotonic(`;
  - allowlist: `griga/session/time_provider.py` (весь файл) + перечисленные исключения-аудит по пути+строке (или по строке-паттерну с пометкой `# 0.3 audit exception`); при изменении файла строка ищется по паттерну, а не по номеру, чтобы не ломаться от сдвига;
  - `channel`: запрещены `os.environ`/`argparse` с `channel`, импорт `Channel` вне `griga.session`/`griga.interfaces`/тестов; `griga/dialogue.py`, `graph.py`, `spreader.py`, `parser.py` не читают `channel` из окружения/аргументов, только из переданной `session_meta`.
- Runtime: `monkeypatch.setattr(os, "statvfs", fail)`, `monkeypatch.setattr(shutil, "disk_usage", fail)`; `ResourceManager.acquire/release` на `MemoryStorage` + `Dialogue.turn` с `SessionMeta`/`FakeTimeProvider` проходят без вызова; `SessionMeta.timestamp == fake.now()` (проверяет, что время из провайдера).

---

## 9. Что должен доказать pytest (перечень 3.8)

Файлы и минимальные проверки (Антон; Даша дублирует сценариями ТС-09):
- `tests/test_0_3_session_meta.py`: поля/дефолты; `Channel` enum отклоняет `"other"`; `is_idle`/`is_idle_at` вычисляются (не поля/`dataclasses.fields`); `slots_free`/`disk_free_mb` вычисляются; лимит/использовано раздельно; валидация отрицательных и `used > limit`; `SessionBudget` frozen.
- `tests/test_0_3_time_provider.py`: `SystemTimeProvider.now()` aware UTC; `FakeTimeProvider` стартует с заданного, `advance`/`set`; `legacy_session_meta`/создание `SessionMeta` берёт `clock.now()`; `timestamp` не зависит от `time.time()` (mock `time.time` → ошибка, если вызван).
- `tests/test_0_3_session_registry.py`: `register` идемпотентен; `get` (кэш/промах/`refresh`); `list` фильтры `owner_id`/`status`; `touch` меняет `last_activity_at`; `close` идемпотентен; `idle` с `FakeTimeProvider` (порог из конфига; новая сессия не idle; `last_activity_at=None` → не idle); **перезапуск**: новый `SessionRegistry` поверх того же `MemoryStorage` видит сессию; `[pg]`: новый реестр поверх нового соединения `PostgresStorage` видит сессию (`pytest.mark.pg`, skip без БД); DDL `sessions` существует/идемпотентна (`init_schema` дважды); `is_idle` не хранится (нет колонки/статуса `idle`).
- `tests/test_0_3_resource_manager.py`: `acquire` списывает `slots_used`/`disk_used_mb` и возвращает корректный `SessionBudget`; `release` возвращает; лимит/использовано раздельно, `free` вычисляется; отказ по `user:slots`/`user:disk` (исключение, счётчики не изменились); отказ пула `global:*` с компенсацией персональной квоты (счётчики вернулись); `ensure_quota` backfill из `users.metadata` и дефолтов; `[pg]`: атомарный `UPDATE ... WHERE` (два последовательных `acquire` до лимита, третий отказ), CHECK не даёт уйти в минус/превысить; runtime-mock `os.statvfs`/`shutil.disk_usage` не вызываются.
- `tests/test_0_3_config.py`: дефолты `[sessions]`; отсутствие секции → дефолты; невалидные значения (`idle_threshold_seconds<=0`, `global_slots_limit < default_slots_limit`, …) → `ValueError`; `load_config` рабочего `config.toml` проходит.
- `tests/test_0_3_integration.py`: `Dialogue` без меты работает (легаси); `Dialogue` с метой — `last_activity_at` обновляется в начале/конце `turn` через реестр; `Dialogue` не вызывает `acquire`/`release`; `close_session` закрывает в реестре; две `Dialogue` с разными `SessionMeta` не перезаписывают друг друга (не глобальная); CLI/agent создают мету с `Channel.CLI`/`Channel.AGENT` (по исходнику/через фабричную функцию); `KnowledgeGraph`/`Spreader`/`Parser` принимают `session_meta` (не падают, атрибут сохранён); `session_id` mismatch → `ValueError`.
- `tests/test_0_3_no_direct.py`: сканер + runtime (см. §8).

Критерий «зелёного»: `pytest -q -o addopts=` без падений; базово 1223 passed / 6 skipped (зафиксировать фактические); 25 реплик — 9 passed и `allowed=True` ×25; `capture_regression_baseline.py --check` → `CHECK OK`; `pyflakes griga scripts` без новых ошибок; `migrate_0_2.py --check` → `CHECK OK`; `[pg]`-тесты — PASS или явный skip с фиксацией в отчёте (не выдавать skip за PASS).
