# 12-adr-input.md — Вход для ADR блока 0.3 «Контракт метаданных сессии»

**Кто пишет ADR:** по общему правилу фазы ADR пишет **пользователь**. Этот файл — не ADR, а **вход/проект** для него: решения архитектора (Стёпы), которые пользователь переносит в ADR (или использует как основу). Пока ADR не создан пользователем, для реализации и приёмки действует контракт `11-session-contract.md`.

**Дата:** 30.12.2026. **Ветка:** `foundation`, HEAD `9041c4e`. **Блок:** 0.3. **Статус входа:** готов.

---

## 1. Контекст

- Метаданные сессии размазаны по коду: время берётся напрямую (`datetime.now()` в parser/timeutil/episode/audit), канал не передаётся, бюджет не формализован, сессия эфемерна (нет реестра, переживающего перезапуск), квота пользователя не хранится отдельно (только `users.metadata` JSONB — атомарно не списать), `is_idle` не вычисляется.
- 0.2 добавил слои `scope/origin`, ACL, `graph_events.owner_id/scope`, но не трогал жизненный цикл сессии. 0.4 (тело v0) и Phase 4 (Telegram) требуют контракт метаданных.
- Принципы фазы: не сносить — надстраивать; без нового хардкода; `SessionMeta` — параметр, не глобальная переменная; конфиг в `config.toml`; регрессия 25 реплик не хуже baseline.

## 2. Решение (что фиксируем в ADR)

1. **`SessionMeta`** — единый снаружи графа объект метаданных сессии, передаётся параметром в каждый вызов (не глобальная переменная, не `ContextVar`, не синглтон):
   - поля: `user_id: UUID | None` (владелец; `None` — легаси/безвладельческий контекст), `session_id: str`, `channel: Channel`, `timestamp: datetime` (aware UTC, момент создания/наблюдения), `language: str` (дефолт `ru`), `budget: SessionBudget`, `last_activity_at: datetime | None`, `idle_threshold_seconds: float` (копия порога из `[sessions]` на момент создания);
   - вычисляемые свойства (не поля): `is_idle` (`False` при `last_activity_at is None`; иначе `timestamp - last_activity_at > idle_threshold_seconds`), `is_idle_at(now)`;
   - модель: `frozen=True` dataclass (stdlib, не pydantic); обновления через `replace`/`with_*`; неизвестный `channel` — `ValueError`.
2. **`SessionBudget`** — лимит и использовано раздельно: `slots_limit: int`, `slots_used: int`, `disk_limit_mb: float`, `disk_used_mb: float`; `slots_free`/`disk_free_mb` — вычисляемые свойства; `used <= limit` валидируется. Единицы: слоты — целые, диск — MB. Потоки/диск в 0.3 не реализуются — только контракт учёта.
3. **`Channel`** — `StrEnum`: `cli`, `agent`, `api`, `telegram`, `test`; в БД/JSONB — строковое значение; неизвестный канал отклоняется (значения `other` нет). `api`/`telegram` — только в enum и CHECK, адаптеров нет.
4. **`TimeProvider`** — интерфейс `now() -> datetime` (aware UTC); реализации: `SystemTimeProvider` (продакшн/CLI/agent) и `FakeTimeProvider` (тесты/воспроизводимость: `advance`/`set`). Живёт в `griga/session/time_provider.py`. `SessionMeta.timestamp`, `last_activity_at`, `is_idle`, `SessionRegistry`, `ResourceManager` — только через провайдера. Внешний дататайм — Phase 1+.
5. **`SessionRegistry`** — владелец жизненного цикла поверх PostgreSQL + write-through кэш в памяти процесса:
   - таблица `sessions` (`session_id PK`, `owner_id`, `channel`, `started_at`, `last_activity_at`, `closed_at`, `status` `open|closed`, `metadata JSONB`); `is_idle` не хранится (ни булевым, ни статусом);
   - методы `register/touch/get/list/idle/close`; `touch` в начале и конце `Dialogue.turn` (часы реестра); сессия переживает перезапуск процесса (кэш — не источник истины; новый экземпляр читает БД);
   - `SessionEpisode` (узел-событие графа, `kind='session_episode'`) остаётся для опыта/рефлексии; `sessions` — оперативные метаданные; дублирования нет, общий ключ — значение `session_id`.
6. **`ResourceManager` + `user_quotas` + `resource_pool`**:
   - `user_quotas` (`owner_id PK`, `slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`, `period_started_at`, `reset_at`, `updated_at`; CHECK `used <= limit`); квота пользователя — отдельная таблица, не узел/поле пользователя в графе;
   - `resource_pool` (одна строка `pool_id='global'`) — глобальный пул инстанса, лимиты из `[sessions]` конфига;
   - `acquire(owner_id, channel, *, slots=1, disk_mb=0) -> SessionBudget` / `release(owner_id, *, slots, disk_mb) -> SessionBudget`; атомарность — один autocommit `UPDATE ... WHERE used + cost <= limit ... RETURNING` (DEBT-101: без явных транзакций); порядок «пользователь → пул», при отказе пула — компенсация; межстрочная атомарность не ACID — документированное ограничение до 0.9;
   - backfill `user_quotas` — лениво-идемпотентный `INSERT ... ON CONFLICT DO NOTHING` из дефолтов `[sessions]` (или `users.metadata.slots_limit/disk_limit_mb`, если заданы);
   - `Dialogue` не списывает ресурсы сам: точка входа делает `acquire`, кладёт `budget` в `SessionMeta`, по завершении — `release`.
7. **Конфиг `[sessions]`** в `config.toml` и `SessionConfig` в `griga/config.py`: `idle_threshold_seconds` (1800), `idle_check_interval_seconds` (60), `default_slots_limit` (4), `default_disk_limit_mb` (512), `global_slots_limit` (16), `global_disk_limit_mb` (4096); валидация; отсутствие секции → дефолты. `idle_check_interval_seconds` в 0.3 — только параметр конфига (фоновый планировщик не делаем).
8. **Прокидывание во все точки входа:** `cli.py` → `Channel.CLI`, `agent.py` → `Channel.AGENT`, тесты → `Channel.TEST`; `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер принимают `session_meta: SessionMeta | None = None`.
   - **Продакшн:** мета обязательна, передаётся явно из CLI/agent; без неё продакшн-путь не используется.
   - **Тесты/легаси:** при `session_meta=None` `Dialogue` синтезирует легаси-мету (`Channel.TEST`, нулевой бюджет, `last_activity_at=None`, время через провайдер) — обратная совместимость 1223 тестов и 25 реплик сохраняется.
   - `Dialogue` не ветвится по каналу и не читает время.
9. **Запрет прямых чтений:** никакой компонент не читает `time.time()`, `datetime.now()`, `date.today()`, `os.statvfs`, `shutil.disk_usage`, `time.monotonic`, `channel` напрямую — только через `SessionMeta`/`TimeProvider`/`SessionRegistry`/`ResourceManager`. **Исключения (аудит/логирование/артефакты):** `griga/logger.py:33`, `griga/visualization/snapshot.py:173`, `griga/storage/memory.py:188` (audit `created_at`), `griga/learning/reflection.py:734` (audit события), `griga/graph/edge_service.py:650` (`promoted_at`); реализация `SystemTimeProvider` — `griga/session/time_provider.py`. Проверка: статический сканер `tests/test_0_3_no_direct.py` с allowlist + runtime mock (`os.statvfs`/`shutil.disk_usage` → ошибка).
10. **Контракт с 0.2:** `SessionMeta` не трогает `scope`/`origin`/ACL и не меняет `materialize`/`EdgeService`; `12-acl-input.md` §5a («постоянные факты → `scope=user`») не конфликтует; `owner_id`/`session_id` в `graph_events` остаются аудитом, в `sessions` — оперативный учёт (не дублируем).

## 3. Кто заполняет / кто читает / что при отсутствии

| Поле / объект | Кто заполняет | Кто читает | При отсутствии / дефолт |
|---|---|---|---|
| `SessionMeta` | точка входа (CLI/agent/тест-фабрика) | `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер, `SessionRegistry`, `ResourceManager` (через `budget`) | в тестах/легаси синтезируется `Channel.TEST` + нулевой бюджет; в продакшне обязательна |
| `user_id` | точка входа (`user.id`) | реестр, квоты, аудит | `None` в легаси-контексте (`owner_id=None`, D-05); для `user_quotas` требуется существующий пользователь |
| `session_id` | точка входа (uuid hex) | `Dialogue`, `graph_events`, `SessionEpisode`, `sessions` | в легаси — существующий `Dialogue.session_id`; расхождение с метой → `ValueError` |
| `channel` | точка входа (`Channel.CLI/AGENT/TEST`); в 0.3 — только так | реестр (`sessions.channel`), диагностика | обязателен; неизвестное значение → `ValueError` |
| `timestamp` | `TimeProvider.now()` при создании/обновлении | `SessionMeta`, `EpisodeJournal`, реестр | обязателен (aware UTC) |
| `language` | точка входа (`user.language`) | `Dialogue` (как раньше), мета | дефолт `"ru"` |
| `budget` | точка входа после `ResourceManager.acquire` | `Dialogue` (read-only), диагностика, `release`-сценарий | нулевой `SessionBudget` в тестах/легаси (квоты не списываются) |
| `last_activity_at` | `SessionRegistry.touch` (из `Dialogue.turn`) | `is_idle`, `is_idle_at`, `registry.idle` | `None` → `is_idle=False` |
| `idle_threshold_seconds` | точка входа из `config.sessions` | `SessionMeta.is_idle` | 1800.0 |
| `sessions.*` | `SessionRegistry` (`register/touch/close`) | `SessionRegistry.get/list/idle`; будущий планировщик | новая сессия создаётся точкой входа; `get` отсутствующей → `None` |
| `user_quotas.*` | `ResourceManager.ensure_quota/acquire/release` | `ResourceManager` | строка создаётся лениво из дефолтов/`users.metadata` |
| `resource_pool` | `ResourceManager.ensure_pool` | `ResourceManager` | строка 'global' создаётся/синхронизируется из конфига |

## 4. Рассмотренные альтернативы и почему отклонены

- **pydantic вместо dataclasses** — новая зависимость; в проекте всё на stdlib `dataclass`; валидация простая (`__post_init__`). Отклонено.
- **`griga/time/` для TimeProvider** — конфликт имён со stdlib `time` при импортах и лишний пакет; всё, что про сессию, — в `griga/session/`. Отклонено.
- **Кэш реестра как единственный источник истины / инвалидация по TTL** — теряет сессии при перезапуске и расходится между процессами; выбран write-through + чтение `list/idle` из БД. Отклонено.
- **Хранить `is_idle` булевым в БД** — устаревает без фонового цикла; требуется порог и часы; выбрано вычисление. Отклонено.
- **Квота в `users.metadata` JSONB** — невозможно атомарно списать без транзакции/блокировки JSONB-документа; выбранa отдельная таблица `user_quotas` + `resource_pool`. Отклонено.
- **Транзакции для acquire/release** — DEBT-101 (0.3 без транзакций); выбран атомарный однострочный `UPDATE ... WHERE` + компенсация; остаточный риск зафиксирован. Отклонено в пользу DEBT-101-совместимого.
- **`SessionMeta` как `ContextVar`/глобал** — противоречит принципу «параметр, не глобальная переменная» и тесту «не глобальная». Отклонено.
- **Обязательный `session_meta` в `Dialogue`** — сломает 1223 теста/25 реплик; выбран дефолт `None` + легаси-мета, обязательность в продакшн-точках входа. Отклонено.
- **Отдельная таблица эпизодов** — `SessionEpisode` уже живёт узлом-событием графа (ADR-051); 0.3 не дублирует. Отклонено.
- **Канал `other`** — маскирует ошибки; выбран отказ (`ValueError`). Отклонено.

## 5. Последствия и ограничения (для раздела ADR)

- Новые таблицы `sessions`, `user_quotas`, `resource_pool` (аддитивно, `IF NOT EXISTS`); граф/узлы/рёбра/`scope`/ACL не меняются, «Даша» 14/4 и «пользователь» 200/258 сохраняются.
- DEBT-101 остаётся открытым: межстрочная согласованность «пользователь + пул» обеспечивается компенсацией, не ACID; при аварийном завершении между шагами возможен временно занятый слот до ручной сверки/0.9.
- `idle_check_interval_seconds` не запускает фоновый цикл в 0.3 (только конфиг + `SessionRegistry.idle()`); уборка/закрытие простаивающих сессий — позже.
- Потоки/диск не реализуются: `SessionBudget` — контракт учёта; фактические лимиты и оценка `disk_mb` — ответственность вызывающей стороны (в 0.3 `disk_mb=0` по умолчанию).
- `SessionRegistry.get` по умолчанию читает кэш; для критичных чтений — `refresh=True`; `list`/`idle` всегда читают БД.
- Легаси-путь без `session_meta` (`Channel.TEST`, нулевой бюджет) сохраняется для тестов/eval до 0.5/0.9.
- Регрессия 25 реплик не хуже baseline; новые тесты — `tests/test_0_3_*.py`.

## 6. Что пользователю перенести в ADR (минимальный каркас)

1. Заголовок/дата/статус (принято) и контекст (из §1).
2. Решение (§2, пункты 1–10) — можно дословно.
3. Таблица «кто заполняет/читает/при отсутствии» (§3) — по желанию, как приложение.
4. Альтернативы (§4) кратко.
5. Последствия/ограничения (§5).
6. Ссылки: `11-session-contract.md`, `10-stepa-plan.md`, `13-dasha-requirements.md`.
