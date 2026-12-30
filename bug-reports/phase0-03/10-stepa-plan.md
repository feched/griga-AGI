# Архитектурный план блока 0.3 «Контракт метаданных сессии» — Стёпа

- **Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `9041c4e` (тег `v0.10.1` → `518569c`; `main`/`origin/main` = `985463a`).
- **Роль:** Стёпа, архитектор. Код не правлю, коммитов нет; пишу только в `bug-reports/phase0-03/`.
- **Вход прочитан:** `00-source-plan-0.3.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`, `phase0-02/12-acl-input.md` §5a, `phase0-02/14-known-limitations.md`, `phase0-02/91-dasha-graph-rule.md`, `phase0-02/10-stepa-plan.md` (стиль), код: `griga/dialogue.py`, `griga/config.py`, `config.toml`, `griga/storage/schema.sql`, `griga/storage/postgres.py`, `griga/storage/memory.py`, `griga/graph/edge_service.py`, `griga/interfaces/cli.py`, `griga/interfaces/agent.py`, `griga/thinking/spreader.py`, `griga/learning/episode.py`, `griga/learning/reflection.py`, `griga/perception/*` (`parser.py`, `timeutil.py`, `materialize.py`), `griga/memory/users.py`, `griga/logger.py`, `griga/visualization/snapshot.py`, `tests/test_m45_dialog_regression.py`, `tests/test_0_2_*.py`, `tests/test_config.py`, `tests/test_m47_3_session.py`, `scripts/migrate_0_2.py`.
- **Итог:** 0.3 — контракт метаданных, а не новая логика диалога: 6 результатов + прокидывание во все точки входа + запрет прямых чтений + ADR-вход + тесты. Потоки/диск/гормоны/Telegram-адаптер/LLM/мёртвый код не трогаем.
- **Артефакты блока (мои 4 + исполнителей 3):**
  - `10-stepa-plan.md` — этот план (ответы на 13 вопросов, задачи Антону, риски, DoD).
  - `11-session-contract.md` — канонический контракт: поля, сигнатуры, DDL, схема кэша/атомарности, список прямых чтений, требования к тестам.
  - `12-adr-input.md` — **вход/проект ADR** (сам ADR пишет пользователь — см. вопрос 9).
  - `13-dasha-requirements.md` — требования к сценариям Даши (ТС-01…ТС-10 по DoD §6).
  - `20-anton-report.md` (Антон), `21-dasha-scenarios.md`, `22-dasha-report.md` (Даша), `99-final-report.md` (лид, после приёмки).

---

## 0. Сводка решений по 13 вопросам

| № | Вопрос | Решение (кратко) | Полный текст |
|---|---|---|---|
| 1 | Формат и место артефактов | Только `bug-reports/phase0-03/`, Markdown: `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`. Отдельных JSON/CSV в 0.3 не вводим (нет массовых данных); отчёты `20/21/22/99`. В git — только `bug-reports/phase0-03/`. | §1 |
| 2 | `SessionMeta`/`SessionBudget`/`Channel`: dataclass vs pydantic, место | **stdlib `dataclasses`** (pydantic в проекте не используется; новых зависимостей нет). Новый пакет `griga/session/`: `models.py` (`Channel`, `SessionBudget`, `SessionMeta`), `time_provider.py`, `registry.py`, `resources.py`, `__init__.py`. Зависимость только от `griga/config` (и `uuid`/`datetime`/`enum`), поэтому циклов нет: `griga/session` ничего не импортирует из `dialogue`/`graph`/`speech`/`perception`; обратный импорт — допустим. | `11-session-contract.md` §1 |
| 3 | `SessionRegistry`: кэш, перезапуск, `last_activity_at` | **Write-through кэш** в памяти процесса + БД как источник истины. `register/touch/close` пишут в storage и обновляют кэш; `get` — из кэша (или из БД при промахе и `refresh=True`); `list`/`idle` всегда читают storage и обновляют кэш. Перезапуск: новый экземпляр реестра стартует с пустым кэшем и видит сессии из БД. `last_activity_at` обновляется в начале и в конце `Dialogue.turn` через `registry.touch()` (часы — провайдер реестра). `is_idle` не хранится ни булевым, ни в `status`; `status` — `open`/`closed`. | §2, §3 |
| 4 | `ResourceManager`: атомарность без транзакций (DEBT-101) | Одна строка = один autocommit-`UPDATE` с условием `WHERE used + cost <= limit ... RETURNING` (атомарно на уровне строки в PostgreSQL, `CHECK` как страховка). Учёт: `user_quotas` (персональная квота) + `resource_pool` (одна строка `pool_id='global'`, лимиты из `config.toml`). Порядок: сначала персональная квота, затем глобальный пул; при отказе пула — **компенсирующий `release`** персональной квоты. `release` симметричен (`GREATEST(0, ...)`). Межстрочная согласованность — компенсацией, не ACID (DEBT-101 остаётся открытым до 0.9); повтор идемпотентен по смыслу «списать/вернуть один раз вызвавшим». | §4, `11-session-contract.md` §4 |
| 5 | `TimeProvider`: место, реализации, fake | Интерфейс `TimeProvider` (Protocol, `now() -> datetime`, aware UTC) и `SystemTimeProvider` + `FakeTimeProvider` — в `griga/session/time_provider.py`. Пакет `griga/time/` не создаём (путаница с stdlib `time`). Создаёт точку входа (CLI/agent/тест-фабрика); передаётся в `SessionRegistry`, `ResourceManager` и при создании `SessionMeta`; в `Dialogue` часы не передаются — только `SessionMeta` и (опционально) `SessionRegistry`. | §5 |
| 6 | `SessionMeta` в `Dialogue`: дефолт/обязательность | `Dialogue.__init__(..., session_meta: SessionMeta | None = None, registry: SessionRegistry | None = None)`. **В продакшне (CLI/agent) — обязательно** передаётся явно; в тестах/легаси при `None` синтезируется `Channel.TEST` и `SessionBudget` из дефолтов конфига (без БД), обратная совместимость 1223 тестов сохраняется. Если переданы и `session_id`, и `session_meta.session_id` и они расходятся — `ValueError`. `Dialogue` не списывает ресурсы сам: получает готовые `session_meta` (с `budget`) и разрешение от точки входа. | §6 |
| 7 | `sessions` и `SessionEpisode` | Не дублировать: `sessions` — оперативные метаданные жизни сессии (кто, канал, активность, статус, квота-снимок в `metadata JSONB`); `SessionEpisode` остаётся узлом-событием графа (`NodeType.EVENT`, `kind='session_episode'`) для опыта/рефлексии. Общий ключ — только значение `session_id` (TEXT); в `sessions.metadata` можно хранить `episode_id` как ссылку, не копировать ходы. | §7 |
| 8 | `user_quotas` backfill | Таблица новая; при `init_schema()` создаётся `IF NOT EXISTS`. Backfill — **лениво-идемпотентный**: `ResourceManager.ensure_quota(owner_id)` делает `INSERT ... ON CONFLICT (owner_id) DO NOTHING` из дефолтов `[sessions]`; если в `users.metadata` есть `slots_limit`/`disk_limit_mb` (числовые) — берёт их, иначе дефолты. Существующие пользователи (в т.ч. «Даша», «пользователь») получают строку при первом `acquire`; граф/подграфы не меняются. Массовый скрипт-миграция не нужен. | §8 |
| 9 | Значения `channel` | Подтверждаю: `cli`, `agent`, `api`, `telegram`, `test` (StrEnum, в БД/JSONB — строковое значение). `api` и `telegram` пока только в enum и DDL-CHECK, адаптеров нет. Неизвестный канал — `ValueError` при создании `Channel`/`SessionMeta` (не `other`). В коде `griga/` упоминаний `channel` сейчас нет (grep пуст) — конфликта имён нет. | §9 |
| 10 | Кто вычисляет `is_idle` | И `SessionMeta.is_idle` (вычисляемое свойство: `False`, если `last_activity_at is None`; иначе `timestamp - last_activity_at > idle_threshold_seconds`), и `SessionRegistry.idle()` (запрос к реестру: открытые сессии, у которых `now(clock) - last_activity_at > cfg.sessions.idle_threshold_seconds`, возвращает `list[SessionMeta]`). Реестр — для поиска/планировщика, `SessionMeta.is_idle` — для чтения конкретной сессии без БД. Порог берётся из `[sessions]` и копируется в `SessionMeta.idle_threshold_seconds` при создании (чтобы свойство работало без конфига). `last_activity_at` нет → `is_idle=False`. | §10 |
| 11 | Проверка «не читает время/диск/channel напрямую» | **Два уровня:** (а) статический сканер-тест `tests/test_0_3_no_direct.py` (AST/`re` по `griga/`, белый список исключений-логирования/аудита — таблица в `11-session-contract.md` §5) — основной и обязательный; (б) runtime-тест с `FakeTimeProvider` и monkeypatch `os.statvfs`/`shutil.disk_usage` → `AssertionError`, прогоняющий `Dialogue.turn` и `ResourceManager` без обращения к ним. | §11 |
| 12 | Срок 1–2 дня | **Реален при 2 полных днях** Антона + параллельно Даша (0.5–1 день). Что урезаем при затягивании: TTL/инвалидацию кэша (оставляем простой write-through), точную межстрочную атомарность «квота+пул» (компенсация достаточна для DoD), backfill из `users.metadata` (только дефолты), отдельный статический разбор сложными правилами (grep-паттерны + allowlist), расширенные конкурентные `[pg]`-тесты (1 базовый тест на перезапуск и 1 на квоту). **Не урезаем:** все 6 результатов, контракт `SessionMeta`, запрет прямых чтений, прокидывание в CLI/agent/tests, DDL+`[pg]` smoke, регрессию 25 реплик, Даша 14/4. | §12 |
| 13 | Синхронизация с 0.2 | Конфликтов нет. `12-acl-input.md` §5a («постоянные факты о пользователе → `scope=user`») — правило парсера/materialize про слой графа; `SessionMeta`/`sessions` **не трогают `scope`, `origin`, рёбра, узлы и ACL**. `owner_id`/`session_id` в `graph_events` (0.2) остаются аудитом; в `sessions` — оперативный учёт, не дублируем в графе. Легаси-контекст `owner_id=None` (D-05) сохраняется: `SessionMeta.user_id: UUID | None`, в продакшне CLI/agent всегда `user.id`. D-01 (DEBT-260) и D-05 — не в 0.3. | §13 |

---

## 1. Артефакты и границы (вопрос 1)

- Пишем только в `bug-reports/phase0-03/`: Стёпа — `10…13`, Антон — `20-anton-report.md`, Даша — `21-dasha-scenarios.md`, `22-dasha-report.md`, лид — `99-final-report.md`.
- Формат — Markdown (нет машинных выгрузок, требующих JSON/CSV; DDL и сигнатуры — в markdown-блоках). Существующие `00…03` этого блока не перезаписываем.
- **Не трогаем:** `main`, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `.env` (не читать и не цитировать). Коммиты/пуш — только лид после зелёной приёмки Даши.
- **Сам ADR пишет пользователь** (общее правило фазы, как в 0.2). Мой вклад — `12-adr-input.md` (готовый вход/проект). В плане это отмечено в вопросе 9 и DoD: «ADR-вход готов; ADR создаёт пользователь» — не блокер реализации контракта.

## 2. `SessionRegistry` (вопросы 3, 7, 10; детали `11-session-contract.md` §2–3)

**DDL `sessions`** (аддитивно в `schema.sql`):
```sql
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    owner_id UUID REFERENCES users(id) ON DELETE SET NULL,
    channel TEXT NOT NULL CHECK (channel IN ('cli','agent','api','telegram','test')),
    started_at TIMESTAMPTZ NOT NULL,
    last_activity_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_sessions_owner_started ON sessions (owner_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_status_activity ON sessions (status, last_activity_at DESC);
```

**Методы** (реализуются над storage в `griga/session/registry.py`, storage-примитивы в `postgres.py` и `memory.py`):
- `register(meta: SessionMeta) -> SessionMeta` — `INSERT ... ON CONFLICT (session_id) DO UPDATE SET last_activity_at = GREATEST(sessions.last_activity_at, EXCLUDED.last_activity_at)` (идемпотентно); кэш обновляется.
- `touch(session_id: str, at: datetime | None = None) -> SessionMeta` — `UPDATE sessions SET last_activity_at = GREATEST(last_activity_at, %s) WHERE session_id = %s AND status = 'open' RETURNING *`; при отсутствии сессии — `KeyError`; обновляет кэш. `at` по умолчанию — `clock.now()`.
- `get(session_id, *, refresh=False) -> SessionMeta | None` — кэш, при промахе/`refresh` — из storage.
- `list(owner_id=None, *, status=None, limit=100, refresh=True) -> list[SessionMeta]` — из storage (свежесть важнее), кэш обновляется.
- `idle(now=None) -> list[SessionMeta]` — из storage: `status='open' AND last_activity_at < now - threshold` (Python-фильтр по `SessionMeta.is_idle_at(now)` для единообразия и переносимости на MemoryStorage), где `now = now or clock.now()`, `threshold = config.sessions.idle_threshold_seconds`.
- `close(session_id, at: datetime | None = None) -> SessionMeta` — `UPDATE ... SET closed_at = COALESCE(closed_at, %s), status='closed' ... RETURNING *` (идемпотентно), кэш обновляет.

**Кэш:** словарь `_cache: dict[str, SessionMeta]` внутри экземпляра `SessionRegistry` (не модульный/не глобальный). Write-through: каждая мутация пишет в storage и заменяет запись в кэше; `get` — только из кэша, если запись есть и `refresh=False`; `list`/`idle` читают storage и обновляют кэш. Перезапуск: новый `SessionRegistry` = пустой кэш, данные берутся из PostgreSQL; тест «переживает перезапуск» — новый экземпляр реестра поверх того же хранилища (Memory) и поверх нового соединения/процесса (`[pg]`). В `Dialogue.turn`: в начале (`self._touch_session("start")`) и в конце (в `finally` или перед `return`, `self._touch_session("end")`), если `registry` и `session_meta` заданы; без реестра — no-op. `Dialogue` сам `time`/`datetime` не читает.

**Связь с `SessionEpisode`:** при создании `Dialogue` `EpisodeJournal(..., started_at=session_meta.timestamp)` (если meta задана), при `close_session` эпизод закрывается временем сессии/реестра; узел эпизода в графе не меняет схему. `sessions.metadata` может содержать `{"episode_id": ..., "language": ...}`, но ходы эпизода там не дублируются.

## 3. `ResourceManager` + `user_quotas` (вопросы 4, 8; детали `11-session-contract.md` §4)

**DDL** (в `schema.sql`):
```sql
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
Единственная строка пула — `pool_id='global'`; `ResourceManager.__init__/ensure_pool()` синхронизирует её лимиты с `config.sessions.global_slots_limit/global_disk_limit_mb` (`INSERT ... ON CONFLICT (pool_id) DO UPDATE SET slots_limit=..., disk_limit_mb=..., updated_at=now()`; использование не сбрасывается).

**Методы:**
- `acquire(owner_id, channel, *, slots: int = 1, disk_mb: float = 0.0) -> SessionBudget` — `ensure_quota(owner_id)`, затем атомарный `UPDATE user_quotas ... WHERE owner_id=%s AND slots_used + %s <= slots_limit AND disk_used_mb + %s <= disk_limit_mb RETURNING ...`; если 0 строк — `QuotaExceededError(resource="user:slots"|"user:disk")`; затем то же для `resource_pool WHERE pool_id='global'`; при отказе пула — компенсация `release_quota(owner_id, slots, disk_mb)` и `QuotaExceededError(resource="global:...")`. Возвращает `SessionBudget(slots_limit=..., slots_used=..., disk_limit_mb=..., disk_used_mb=...)` пользователя (лимит пользователя — то, что попадает в `SessionMeta.budget`; факт пула — диагностика/`ResourcePool`).
- `release(owner_id, *, slots: int | None = None, disk_mb: float | None = None, budget: SessionBudget | None = None) -> SessionBudget` — по умолчанию возвращает списанное из переданного бюджета или явные слагаемые; `GREATEST(0, used - x)`; симметрично освобождает пул; идемпотентность — ответственность вызывающего (один `release` на один `acquire`), повторное освобождение не уводит в минус благодаря `GREATEST`.
- `available(owner_id) -> SessionBudget` / `pool()` — диагностика.
- `ensure_quota(owner_id)` — `INSERT INTO user_quotas (owner_id, slots_limit, disk_limit_mb) VALUES (...) ON CONFLICT (owner_id) DO NOTHING`, где значения из `users.metadata` (`slots_limit`, `disk_limit_mb`, если числа) или дефолты `sessions.default_*`.

**Место в `Dialogue`/CLI:** `Dialogue` не вызывает `acquire`/`release`. Точка входа (`cli.py`, `agent.py`, тестовая фабрика) делает `budget = resources.acquire(user.id, Channel.CLI, slots=1, disk_mb=0)` → `SessionMeta(..., budget=budget)` → `registry.register(meta)` → `Dialogue(..., session_meta=meta, registry=registry)`. По завершении — `registry.close(...)`, затем `resources.release(user.id, budget=...)`. При `QuotaExceededError` CLI печатает понятное сообщение и возвращает код 2, диалог не создаётся.

## 4. Конфиг `[sessions]` (вопрос 5/3 исходника; детали `11-session-contract.md` §6)

`config.toml`:
```toml
[sessions]
# 0.3: порог простоя и период проверки (сек).
idle_threshold_seconds = 1800.0
idle_check_interval_seconds = 60.0
# 0.3: дефолтная персональная квота (слоты потоков/диска, MB).
default_slots_limit = 4
default_disk_limit_mb = 512.0
# 0.3: глобальный пул инстанса.
global_slots_limit = 16
global_disk_limit_mb = 4096.0
```
`SessionConfig` в `griga/config.py` (frozen dataclass): поля с теми же именами/дефолтами, `Config.sessions: SessionConfig = SessionConfig()`. Парсинг через `_number`/`_integer`; валидация: `idle_threshold_seconds > 0`, `idle_check_interval_seconds > 0`, `default_slots_limit >= 1`, `default_disk_limit_mb > 0`, `global_slots_limit >= default_slots_limit`, `global_disk_limit_mb >= default_disk_limit_mb`. Отсутствие секции → дефолты (старые конфиги/тесты не ломаются).

## 5. `TimeProvider` (вопросы 5, 10; детали `11-session-contract.md` §5)

`griga/session/time_provider.py`:
```python
class TimeProvider(Protocol):
    def now(self) -> datetime: ...

class SystemTimeProvider:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

class FakeTimeProvider:
    def __init__(self, start: datetime | None = None): ...
    def now(self) -> datetime: ...
    def advance(self, seconds: float) -> datetime: ...
    def set(self, moment: datetime) -> None: ...
```
- Все временные метки сессии/квот/реестра — **aware UTC** (`datetime.now(timezone.utc)`). Существующие наивные `datetime.now()` в легаси-логике (эпизод, аудит) не ломаем: `SessionMeta.from_legacy`/конвертация к UTC в storage.
- Кто создаёт: точка входа (`cli.py`, `agent.py` — `SystemTimeProvider`; тесты — `FakeTimeProvider`); передаётся в `SessionRegistry`, `ResourceManager`; `SessionMeta.timestamp` заполняется `clock.now()` при создании; `Dialogue` провайдер не получает (не читает время сам).
- Fake живёт в `griga/session/time_provider.py` (не только в tests) — нужен скриптам/eval и Даше для воспроизводимых проверок `is_idle`.
- В `perception/parser.py:1136` (`self.clock = clock or datetime.now`) и `perception/timeutil.py:27` (`now or datetime.now()`) дефолт меняем на `SystemTimeProvider().now` — то же системное время, но без прямого `datetime.now()` в этих модулях (см. §8).

## 6. `SessionMeta` в `Dialogue` и точки входа (вопросы 6, 7, 9; детали `11-session-contract.md` §1–2)

- `Dialogue.__init__(..., session_meta: SessionMeta | None = None, registry: SessionRegistry | None = None)`: хранит `self.session_meta`; при `None` синтезирует легаси-мету (`Channel.TEST`, `session_id`/`owner_id` из существующих аргументов, `budget` из дефолтов конфига, `timestamp = SystemTimeProvider().now()`, `last_activity_at=None`), чтобы 1223 старых теста и 25 реплик работали без изменений.
- Если переданы оба `session_id` и `session_meta.session_id` и они разные — `ValueError("session_id mismatch")`; если `session_id is None` — берётся `session_meta.session_id`.
- Продакшн-точки входа (`cli.py:_run_chat`, `agent.py:main` и `/user`) **обязаны** передавать явную мету с `Channel.CLI`/`Channel.AGENT`; тест `test_0_3_integration.py` проверяет наличие `Channel.CLI`/`Channel.AGENT` в коде/создаваемой мете (и что без меты CLI не работает как легаси — по коду).
- `session_meta` прокидывается вниз без изменения логики: `KnowledgeGraph(..., session_meta=None)`, `Spreader(..., session_meta=None)`, `PerceptionParser(..., session_meta=None)`/`DeepParser` — параметр опционален, сохраняется в атрибут, существующие вызовы не ломаются. `Dialogue` передаёт свою мету в `apply_parse`/сервисы через уже имеющиеся `owner_id`/`session_id` (контракт 0.2 не меняем; дополнительные аргументы не вводим, чтобы не трогать логику).
- `Channel`: `StrEnum` (`try: from enum import StrEnum`, fallback `class StrEnum(str, Enum)` для Python 3.10); значения `cli`, `agent`, `api`, `telegram`, `test`; неизвестное — `ValueError`.
- `SessionMeta` — параметр/атрибут экземпляра, не модульная переменная и не `ContextVar`-глобал. `SessionBudget` и `SessionMeta` — `frozen=True` dataclasses; обновление — через `replace`/`with_budget(...)`, `with_timestamp(...)`, `touched(at)`. Свойства: `is_idle`, `is_idle_at(now)`, `SessionBudget.slots_free`, `disk_free_mb`.

## 7. Прямые чтения `time.time()`/`datetime.now()`/`os.statvfs`/`channel` (вопрос 11)

**Фактический скан на HEAD `9041c4e`** (grep по `griga/`, `tests/`, `scripts/`):
- `griga/graph/edge_service.py:650` — `datetime.now(timezone.utc)` в `promoted_at` → **исключение (аудит-метаданные промоушена)**.
- `griga/learning/reflection.py:734` — `datetime.now().isoformat()` в событии рефлексии → **исключение (аудит)**.
- `griga/storage/memory.py:188` — `created_at: datetime.now()` в audit-событии → **исключение (аудит/лог)**.
- `griga/learning/episode.py:77,89,164,188` — дефолты `SessionEpisode`/`EpisodeJournal` (`started_at`, `close`, `from_metadata`) → **трогаем**: в `Dialogue` передаём `started_at=session_meta.timestamp`, `close(now=...)`; дефолт-фабрики переводим на `SystemTimeProvider().now` (чтобы не было прямого чтения в модуле; поведение то же).
- `griga/logger.py:33` — `datetime.now()` для длительности/имени трейса → **исключение (логирование)**.
- `griga/visualization/snapshot.py:173` — `datetime.now(timezone.utc)` в `generated_at` снимка → **исключение (артефакт/лог)**.
- `griga/perception/timeutil.py:27` — `now or datetime.now()` → **трогаем**: дефолт `SystemTimeProvider().now`.
- `griga/perception/parser.py:1136` — `self.clock = clock or datetime.now` (используется в `:1708, 2683, 2731, 2753`) → **трогаем**: дефолт `SystemTimeProvider().now`; существующая инъекция `clock` сохраняется.
- `griga/session/time_provider.py` — новая реализация `SystemTimeProvider.now()` → разрешённый источник системного времени.
- `os.statvfs` / `shutil.disk_usage` / `time.time()` в `griga/` сейчас **не встречаются** (grep пуст); новые вызовы запрещены.
- `channel` в `griga/` сейчас **не встречается** (grep пуст); новый `channel` допускается только в `griga/session/`, точках входа (`griga/interfaces/`) и тестах; чтение канала — только через `SessionMeta.channel`.
- `time.monotonic`/`perf_counter`/`date.today` в `griga/` — не встречаются; запрещены вне `griga/session/time_provider.py` (для `date.today` — вообще запрещён; даты — через `TimeProvider`).

**Формат проверки:** `tests/test_0_3_no_direct.py` — статический сканер по `griga/**/*.py`:
1. Запрещённые паттерны: `time.time(`, `datetime.now(`, `datetime.utcnow(`, `date.today(`, `os.statvfs(`, `shutil.disk_usage(`, `time.monotonic(`.
2. Белый список: `griga/session/time_provider.py` (реализация провайдера) + файлы/строки исключений-аудита/лога: `griga/logger.py`, `griga/visualization/snapshot.py`, `griga/storage/memory.py` (audit), `griga/learning/reflection.py` (audit), `griga/graph/edge_service.py` (promoted_at). Белый список — константа в тесте; добавление строки требует пометки в docstring/ADR-входе.
3. `channel`: запрет `os.environ...channel`, `argparse...channel`, `"cli"/"agent"/...` как строк в `griga/` вне `griga/session/` и `griga/interfaces/`; проверка, что `Channel` импортируется только из `griga.session`.
4. Runtime-тест (в том же файле или `test_0_3_resource_manager.py`): с `monkeypatch` на `os.statvfs`/`shutil.disk_usage` → `AssertionError`; `Dialogue.turn` с `FakeTimeProvider`/`SessionMeta` и `ResourceManager.acquire` не вызывают их; `SessionMeta.timestamp` равен `fake.now()`.

## 8. Задачи Антону (порядок по зависимостям)

> Все пути — от корня `H:\GRISHA\griga-v01`. Каждый шаг — отдельный логический коммит (коммитит лид после приёмки; Антон только перечисляет план коммитов в `20-anton-report.md`). Формулировки: `feat(0.3): …`, `test(0.3): …`, `docs(0.3): …` (ниже — предлагаемые сообщения).

**P1. Каркас пакета `griga/session/` и контракт (1-й коммит)**
- Новые файлы: `griga/session/__init__.py` (экспорт `Channel`, `SessionBudget`, `SessionMeta`, `TimeProvider`, `SystemTimeProvider`, `FakeTimeProvider`, `SessionRegistry`, `ResourceManager`, `QuotaExceededError`), `models.py`, `time_provider.py`, `registry.py`, `resources.py`.
- `Channel(StrEnum)`; `SessionBudget` (`slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`; свойства `slots_free`, `disk_free_mb`); `SessionMeta` (`user_id: uuid.UUID | None`, `session_id: str`, `channel: Channel`, `timestamp: datetime`, `language: str = "ru"`, `budget: SessionBudget`, `last_activity_at: datetime | None = None`, `idle_threshold_seconds: float = 1800.0`; свойства `is_idle`, `is_idle_at(now)`; `with_budget`, `with_timestamp`, `touched(at)`, `legacy(...)`).
- Валидация: неизвестный channel → `ValueError`; отрицательные лимиты/использование → `ValueError`; `used > limit` → `ValueError`; `timestamp`/`last_activity_at` naive → привести к UTC (или требовать aware в конструкторе — см. `11-session-contract.md` §1).
- `TimeProvider` Protocol, `SystemTimeProvider`, `FakeTimeProvider`.
- Тесты: `tests/test_0_3_session_meta.py`, `tests/test_0_3_time_provider.py`.
- Коммит: `feat(0.3): session contract — Channel, SessionBudget, SessionMeta, TimeProvider`.

**P2. Конфиг и DDL (1–2-й коммит)**
- `griga/config.py`: `SessionConfig`, поле `Config.sessions`, парсинг `[sessions]`, валидация; `config.toml`: секция `[sessions]` с дефолтами.
- `griga/storage/schema.sql`: `sessions`, `user_quotas`, `resource_pool` (DDL выше, идемпотентно, `CREATE TABLE IF NOT EXISTS`).
- Тесты: `tests/test_0_3_config.py` (дефолты, отсутствие секции, невалидные значения), обновить/дополнить `tests/test_config.py` при необходимости (существующие проверки не менять).
- Коммит: `feat(0.3): [sessions] config and sessions/user_quotas/resource_pool schema`.

**P3. Storage-примитивы и `SessionRegistry` (2–3-й коммит)**
- `postgres.py`: `save_session`, `load_session`, `load_sessions`, `touch_session`, `close_session` (SQL из `11-session-contract.md` §3); `init_schema` уже применяет `schema.sql` целиком — DDL подхватится.
- `memory.py`: те же методы (dict `sessions`), `truncate_all` очищает `sessions`/`user_quotas`/`resource_pool`.
- `griga/session/registry.py`: `SessionRegistry(storage, config, clock)` с методами `register/touch/get/list/idle/close`, write-through кэш, `is_idle` через `meta.is_idle_at(clock.now())`.
- Тесты: `tests/test_0_3_session_registry.py` (MemoryStorage + `[pg]` тест «переживает перезапуск»: новый экземпляр реестра/новое соединение видит сессию; `skip` при недоступной БД с маркером `pg`).
- Коммит: `feat(0.3): SessionRegistry with PostgreSQL sessions and write-through cache`.

**P4. `ResourceManager` + `user_quotas` + `resource_pool` (3-й коммит)**
- `postgres.py`: `save_quota`, `load_quota`, `reserve_quota` (атомарный `UPDATE ... WHERE ... RETURNING`), `release_quota`, `ensure_quota`, `sync_pool`, `reserve_pool`, `release_pool`, `load_pool`.
- `memory.py`: те же методы (в памяти — с блокировкой/последовательным изменением словаря).
- `griga/session/resources.py`: `ResourceManager(storage, config, clock)`, `QuotaExceededError(resource, owner_id, slots, disk_mb)`, `acquire/release/available/pool/ensure_quota`.
- Тесты: `tests/test_0_3_resource_manager.py` (списание/возврат, лимит/использование раздельно, `free` вычисляется, отказ при исчерпании, компенсация при отказе пула, backfill из `users.metadata`/дефолтов, `[pg]` на `UPDATE ... WHERE`).
- Коммит: `feat(0.3): ResourceManager with atomic user quotas and global pool`.

**P5. Прокидывание `SessionMeta` и точки входа (3–4-й коммит)**
- `griga/dialogue.py`: `session_meta: SessionMeta | None = None`, `registry: SessionRegistry | None = None`; синтез легаси-меты при `None`; проверка расхождения `session_id`; `EpisodeJournal(started_at=...)`; `_touch_session` в начале и конце `turn()` (в т.ч. при ingest-ветке `_turn_learning`, если удобно — в `turn()` до ветвления и в `finally`); `close_session()` — `registry.close`, если реестр задан (или вызывающий делает это сам; договориться: `Dialogue.close_session` не закрывает реестр без явного вызова — лучше точка входа закрывает после `dialogue.close_session()`; в плане: `Dialogue` только `touch`, закрытие — точка входа).
- `griga/graph/graph.py`: `KnowledgeGraph.__init__(..., session_meta: SessionMeta | None = None)` — сохранить атрибут, не менять логику.
- `griga/thinking/spreader.py`: `Spreader.__init__(..., session_meta=None)` — сохранить атрибут.
- `griga/perception/parser.py`, `deep_parser.py`: `PerceptionParser(..., session_meta=None)`, `DeepParser(..., session_meta=None)`; дефолт часов — `SystemTimeProvider().now`; `timeutil.py` — дефолт `SystemTimeProvider().now`.
- `griga/interfaces/cli.py` (`_run_chat`), `griga/interfaces/agent.py` (`main`, `/user`): создать `SystemTimeProvider`, `SessionRegistry`, `ResourceManager`; `acquire` → `SessionMeta(channel=Channel.CLI|AGENT, ...)` → `register` → передать в `KnowledgeGraph`/`Dialogue`; по завершении — `registry.close` + `resources.release`; при `QuotaExceededError` — сообщение и rc=2.
- `griga/learning/episode.py`: дефолтные `datetime.now` заменить на `SystemTimeProvider().now` (или оставить с include в allowlist — решено трогать).
- Тесты: `tests/test_0_3_integration.py` (CLI/agent создают мету с нужным channel; `Dialogue` без меты работает; две `Dialogue` с разными метами не перезаписывают друг друга; `last_activity_at` меняется на ходе; `Dialogue` не списывает ресурсы).
- Коммит: `feat(0.3): pass SessionMeta through Dialogue, graph, Spreader, parser and entry points`.

**P6. Запрет прямых чтений и сканер (4-й коммит)**
- `tests/test_0_3_no_direct.py` — статический сканер + runtime monkeypatch (`os.statvfs`/`shutil.disk_usage`).
- Убрать/перевести на провайдер прямые чтения из §7 (parser/timeutil/episode; аудит-исключения оставить в allowlist).
- Коммит: `test(0.3): forbid direct time/disk/channel reads with static scanner and runtime mock`.

**P7. Документы (4–5-й коммит)**
- `20-anton-report.md`: изменённые/новые файлы, DDL, результаты всех проверок, план коммитов, ограничения, открытые вопросы.
- При необходимости — правки `10…13` не делает (только Стёпа); замечания — в отчёт/лиду.
- Коммит (после приёмки): `docs(0.3): Anton implementation report`; сам ADR — пользователь.

**Проверки Антона (все обязательны, зафиксировать фактический вывод в отчёте):**
1. `pytest -q -o addopts=` — 0 failed; базово до 0.3: **1223 passed, 6 skipped**; новые тесты зелёные (число passed = 1223 + новые).
2. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; 25 реплик — `allowed=True` ×25; `scripts/capture_regression_baseline.py --check` → `CHECK OK` (baseline не перезаписывать).
3. `pyflakes griga scripts` — без новых ошибок (допустимы только известные 3 `imported but unused`: `forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern` — сверять по отчёту 0.1).
4. `scripts/migrate_0_2.py --check` → `CHECK OK`; все `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) → OK.
5. `[pg]`-тесты: `pytest -q -o addopts= -m pg` (или существующий механизм маркера `pg` — посмотреть в тестах) — новые проверки `sessions`/`user_quotas`/`resource_pool` и перезапуск реестра зелёные; при недоступной БД — `skip` и явная фиксация в отчёте (D-04: не выдавать skip за PASS).
6. Даша: подграф «Даша» = **14 узлов / 4 ребра**, все 4 ребра `scope=user`; граф «пользователь» = **200 узлов / 258 рёбер** не изменён; `python -m griga users` — три профиля (`пользователь`, `Даша`, …).
7. `tests/test_config.py` и существующие тесты не сломаны; `Dialogue(...)` без `session_meta` работает.
8. `git status`/`git diff --stat`: только ожидаемые файлы + `bug-reports/phase0-03/`; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не в индексе; `main`/`origin/main` = `985463a`; коммитов/пушей Антон не делал; `.env` не читал.

**Риски и меры:**
- Обратная совместимость `Dialogue`: обязательный параметр сломал бы 1223 теста → дефолт `None` + легаси-мета; продакшн-обязательность контролируется тестом точек входа и кодом CLI/agent.
- Циклы импорта: `griga/session` импортирует только stdlib + `griga.config`; `dialogue`/`graph`/`spreader`/`parser` импортируют `griga.session.models`/`time_provider` точечно (или под `TYPE_CHECKING`), storage — без импорта session (duck typing по аргументам).
- `[pg]`-тесты и D-04: новые тесты на таблицы 0.3 пишем с `skip` при недоступной БД; 0.2-тесты не трогаем.
- Кэш реестра: рассинхрон при нескольких процессах → `list`/`idle` читают БД; `get` по умолчанию из кэша, при критичных сценариях — `refresh=True`; документировано в `11-session-contract.md` §2.
- DEBT-101: межстрочная атомарность не ACID; компенсация + CHECK; в отчёте и ADR-входе честно фиксируем ограничение (закрытие — 0.9/транзакции).
- Даша/пользователь: никаких тестовых записей в их подграфы; все проверки — `MemoryStorage`/временные пользователи; после прогона фиксируем 14/4 и 200/258.

## 9. Требования к Даше (файл `13-dasha-requirements.md`)

- Даша пишет `bug-reports/phase0-03/21-dasha-scenarios.md` (формальные тест-кейсы ТС-01…ТС-10 по DoD §6) и `22-dasha-report.md` (таблица `ТС | PASS/FAIL | факт | доказательство`, дефекты с шагами воспроизведения Антону; сама не чинит).
- **Критично:** Даша работает **только в своём графе** — профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, 14 узлов / 4 ребра, все рёбра `scope=user`). Не смешивать с графом основного пользователя; не писать тестовые факты в её подграф; для проверок метаданных/реестра/квот — `MemoryStorage`, временные пользователи/граф или профильная сессия Даши с немедленной фиксацией 14/4 после. Граф «пользователь» 200/258 не трогать.
- Сценарии покрывают: контракт `SessionMeta`/`SessionBudget`/`Channel` (вычисляемые свойства, отказ неизвестного channel), `TimeProvider` (Fake + системные часы CLI), `SessionRegistry` (таблица, методы, кэш, перезапуск, `last_activity_at`, `is_idle` не хранится), `ResourceManager`+`user_quotas` (лимит/использование раздельно, атомарность/отказ/возврат, глобальный пул, `budget` в мете), `[sessions]` конфиг, прокидывание во все точки входа (`CLI`/`AGENT`/`TEST`, `Dialogue`/`KnowledgeGraph`/`Spreader`/парсер, легаси-вызовы работают, `SessionMeta` не глобальная), запрет прямых чтений, ADR-вход, тесты 3.8, регрессия и гигиена (25 реплик, baseline `--check`, pytest, pyflakes, migrate_0_2 `--check`, Даша 14/4, пользователь 200/258, users три профиля, `main`=985463a, коммитов нет).
- «Зелёный» ТС — только полное выполнение ожиданий с воспроизводимым доказательством; частичное = FAIL (без «условного PASS»).

## 10. Синхронизация с 0.2 и открытые вопросы (вопросы 12, 13)

- **Что фиксируем:** `12-acl-input.md` §5a («постоянные факты → `scope=user`») не конфликтует: 0.3 не меняет `scope`/`origin`/видимость/ACL и не переписывает `materialize`/`EdgeService`; `SessionMeta` — про метаданные сессии, не про слой фактов. `owner_id`/`session_id` из 0.2 (`graph_events`) не дублируем: `sessions` — отдельный оперативный реестр; `graph_events` остаётся аудитом.
- **Не в 0.3:** D-01 (DEBT-260, минимальная часть закрыта в 0.2 фиксами; «тон беседы» — открытый вопрос лиду), D-05 (легаси-контекст `owner_id=None`), D-04 (новые `[pg]`-тесты 0.2 — 0.4; в 0.3 добавляем `[pg]` только на новые таблицы). Мёртвый код (0.9), LLM (0.5), потоки/диск/гормоны/Telegram-адаптер — вне 0.3.
- **Открытые вопросы лиду/пользователю:** (1) подтвердить, что ADR-текст по 0.3 пишет пользователь (мой `12-adr-input.md` — вход), и нужен ли он до коммита или параллельно; (2) нужен ли отдельный `scripts/check_0_3_contract.py` (сейчас сканер — pytest-тест; если Даше удобнее CLI-проверка, добавить тонкую обёртку); (3) нужно ли включать `idle_check_interval_seconds` в работающий планировщик (в 0.3 — только конфиг + `registry.idle()`; фоновый цикл не делаем).

## 11. DoD-чек-лист 0.3 (проверка приёмки)

- [ ] `SessionMeta` + `SessionBudget` + `Channel(StrEnum)` определены; `is_idle`/`slots_free`/`disk_free_mb` — вычисляемые свойства (не поля); неизвестный channel отклоняется.
- [ ] `TimeProvider` — интерфейс; CLI — `SystemTimeProvider`; `timestamp` через провайдера; `FakeTimeProvider` для тестов; прямого `time.time()`/`datetime.now()` в контракте нет.
- [ ] `SessionRegistry` (PostgreSQL `sessions` + write-through кэш): `register/touch/get/list/idle/close`; переживает перезапуск (Memory + `[pg]`); `is_idle` не хранится; `last_activity_at` обновляется в начале/конце `Dialogue.turn`.
- [ ] `ResourceManager` + `user_quotas` (+ `resource_pool`): `acquire`/`release`; атомарный `UPDATE ... WHERE`; персональная квота + глобальный пул из конфига; отказ при исчерпании; `SessionBudget` лимит/использовано раздельно; `Dialogue` получает готовую мету/разрешение.
- [ ] `[sessions]` в `config.toml`; `SessionConfig` в `griga/config.py`; дефолты и валидация.
- [ ] `SessionMeta` прокинут во все точки входа (`cli`→`Channel.CLI`, `agent`→`Channel.AGENT`, тесты→`Channel.TEST`); `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер — принимают; легаси-вызовы без меты работают.
- [ ] Ни один компонент не читает `time.time()`, `datetime.now()`, `os.statvfs`, `channel` напрямую (исключения — аудит/логирование из allowlist); сканер + runtime-mock зелёные.
- [ ] `12-adr-input.md` готов (сам ADR пишет пользователь — зафиксировать); поля, кто заполняет/читает, дефолты тестов/обязательность продакшна, вычисляемые свойства, enum, TimeProvider.
- [ ] Тесты 3.8 зелёные (перечень в `13-dasha-requirements.md` ТС-09): «не читает время/диск напрямую»; `SessionMeta` не глобальная; `is_idle`; `channel` enum; перезапуск реестра; `ResourceManager`; `SessionBudget`.
- [ ] Регрессия 25 реплик не хуже baseline (`9 passed`, `allowed=True` ×25, `--check` OK, baseline не перезаписан).
- [ ] Даша 14/4 (все рёбра `scope=user`), «пользователь» 200/258 не затронут, три профиля; `migrate_0_2.py --check` OK; `pyflakes` без новых ошибок.
