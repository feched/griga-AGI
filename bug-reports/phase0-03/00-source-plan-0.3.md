# Рабочий план 0.3 «Контракт метаданных сессии» — исходник

Фаза: Phase 0. Блок 0.3 — третий блок, разблокирует 0.4 (тело v0) и Phase 4 (Telegram).
Кому: архитектору (проектирует как) → команде (исполняет).
Вход: ветка `foundation` (`9041c4e`), артефакты 0.1–0.2, `12-acl-input.md`, решения по `SessionRegistry`/`ResourceManager`/`TimeProvider` из обсуждения Phase 0.
Статус: обязателен до 0.4 и до любого адаптера (CLI сейчас, Telegram в Phase 4).

## 1. Зачем
Сейчас метаданные размазаны по коду: время берётся где попало (`time.time()`, `datetime.now()`); канал не передаётся вообще (в коде два интерфейса `cli.py`, `agent.py`, `Dialogue` о них не знает); бюджет не формализован (слоты потоков и свободное место на диске не часть контракта); сессия эфемерна (`Dialogue.session_id` есть, но нет реестра, переживающего перезапуск процесса); квота пользователя не хранится нигде, кроме `users.metadata` (JSONB) — атомарно списать нельзя; `is_idle` не вычисляется — нет `last_activity_at`, нет порога.

## 2. Результат (6 результатов)
1. `SessionMeta` — единый объект метаданных сессии: `user_id`, `session_id`, `channel` (enum), `timestamp`, `language`, `is_idle` (вычисляемое), `budget` (`SessionBudget`). Живёт **снаружи графа**, передаётся параметром в каждый вызов, не глобальная переменная.
2. `SessionBudget` — лимит и использовано раздельно: `slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`; `slots_free`/`disk_free_mb` — вычисляемые.
3. `Channel` enum (`StrEnum`): `cli`, `agent`, `api`, `telegram`, `test`; в JSONB/БД — строковое значение; неизвестный канал — отклонять, не добавлять `other`.
4. `SessionRegistry` — поверх PostgreSQL: таблица `sessions` (`session_id PK`, `owner_id`, `channel`, `started_at`, `last_activity_at`, `closed_at`, `status`, `metadata JSONB`) + горячий кэш в памяти; владелец жизненного цикла (`register/touch/get/list/idle/close`); сессия переживает перезапуск процесса.
5. `ResourceManager` — отдельный компонент, списывает ресурсы (`acquire`/`release`); квота пользователя — таблица `user_quotas` (`owner_id PK`, `slots_limit`, `disk_limit_mb`, `period_started_at`/`reset_at`), не в узле пользователя; глобальный пул инстанса — из `config.toml`.
6. `TimeProvider` — интерфейс (`now() -> datetime`); реализация в CLI — системные часы; внешний дататайм — позже (Phase 1+).

Плюс: `is_idle` вычисляемое: `now - last_activity_at > idle_threshold`; `idle_threshold_seconds` — секция `[sessions]` в `config.toml`. Единый интерфейс доступа: никакой компонент не читает `time.time()`, `os.statvfs`, `channel` напрямую — только через `SessionMeta` (исключения — логирование, оговорено). Прокидывание во все точки входа: CLI, agent, тесты, будущий Telegram-адаптер создают `SessionMeta` и передают вниз; `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер — принимают. ADR: поля, кто заполняет/читает, что при отсутствии (тесты — дефолты, продакшн — обязательные).

## 3. Задачи (порядок по зависимостям)
3.1. `SessionMeta` + `SessionBudget` + `Channel(StrEnum)` — контракт; `is_idle`/`slots_free`/`disk_free_mb` — вычисляемые свойства.
3.2. `TimeProvider` — интерфейс `now()`; реализация CLI — системные часы; `SessionMeta.timestamp` через провайдера.
3.3. `SessionRegistry` (PostgreSQL + кэш): таблица `sessions`, методы `register/touch/get/list/idle/close`; `last_activity_at` обновляется в начале/конце `Dialogue.turn`; `is_idle` не хранить булевым.
3.4. `ResourceManager` + `user_quotas`: `acquire(owner_id, channel, estimated_disk_mb)`, `release(...)`; персональная квота + общий пул из конфига; резервирование/возврат → `SessionMeta.budget`; `Dialogue` получает готовую сессию/разрешение.
3.5. Конфиг: `[sessions]` (`idle_threshold_seconds`, опционально `idle_check_interval_seconds`), `SessionConfig` в `griga/config.py`; глобальный пул инстанса — в конфиге.
3.6. Прокидывание во все точки входа: CLI, agent, тесты; `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер принимают; запрет прямых `time.time()`/`os.statvfs`/`channel` (исключения — логирование).
3.7. ADR.
3.8. Тесты: «не читает время/диск напрямую»; `SessionMeta` передаётся, не глобальная; `is_idle`; `channel` enum отклоняет неизвестный; `SessionRegistry` переживает перезапуск; `ResourceManager` списывает/возвращает; `SessionBudget` лимит/использовано раздельно, `free` вычисляется.

## 4. Что НЕ делаем
Не реализуем потоки/диск (только контракт `SessionBudget`), не реализуем гормоны, не пишем Telegram-адаптер (только `Channel.TELEGRAM` в enum и контракт), не трогаем логику `Dialogue` (только прокидывание `SessionMeta`), не пишем ADR по ACL (пишет пользователь), не трогаем `main`, не удаляем мёртвый код (0.9) и LLM (0.5), не делаем «постоянное мышление»/среду.

## 5. Принципы
Не сносить — надстраивать; никакого нового хардкода; каждый блок = ADR + тесты + критерий выхода; бюджет 8 GB VRAM / 32 GB RAM; `SessionMeta` — параметр, не глобальная переменная; регрессия 25 реплик не хуже baseline.

## 6. DoD 0.3
- [ ] `SessionMeta` + `SessionBudget` + `Channel(StrEnum)` определены; `is_idle`/`slots_free`/`disk_free_mb` вычисляемые
- [ ] `TimeProvider` — интерфейс; CLI — системные часы; `timestamp` через провайдера, не `time.time()`
- [ ] `SessionRegistry` (PostgreSQL `sessions` + кэш): `register/touch/get/list/idle/close`; переживает перезапуск
- [ ] `ResourceManager` + `user_quotas`: `acquire`/`release`; квота пользователя + глобальный пул из конфига
- [ ] `[sessions]` в `config.toml`; `SessionConfig` в `config.py`
- [ ] `SessionMeta` прокинут во все точки входа; `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер — принимают
- [ ] Ни один компонент не читает `time.time()`, `os.statvfs`, `channel` напрямую (исключения — логирование)
- [ ] ADR: поля, кто заполняет/читает, что при отсутствии
- [ ] Тесты (перечень 3.8) зелёные
- [ ] Регрессия 25 реплик не хуже baseline

## 7. Риски
Асинхронность/глобальная переменная; `Dialogue` и обратная совместимость (параметр с дефолтом для легаси/тестов, продакшн — обязательный); `SessionRegistry` кэш vs БД (write-through/инвалидация); `ResourceManager` атомарность без транзакций (DEBT-101); `is_idle` и порог; `TimeProvider` и fake для тестов; канал и существующие интерфейсы; срок 1–2 дня; зависимость от 0.2 (`user_id`/`session_id` уже в 0.2, не конфликтовать).

## 8. Вопросы архитектору (13)
1. Формат и место артефактов 0.3 (`bug-reports/phase0-03/`? JSON/CSV + MD?).
2. `SessionMeta` — dataclass или pydantic? Где живёт (`griga/session/`? `griga/interfaces/`?); циклические зависимости?
3. `SessionRegistry` — кэш: write-through или инвалидация; поведение при перезапуске; синхронизация `last_activity_at`.
4. `ResourceManager` — атомарность: `UPDATE ... WHERE used + cost <= limit`? без транзакций (DEBT-101) как гарантировать? batch?
5. `TimeProvider` — где живёт: интерфейс в `griga/time/`? `SystemTimeProvider` в CLI? Fake для тестов — где?
6. `SessionMeta` и `Dialogue`: параметр с дефолтом или обязательный; как не сломать существующие вызовы `Dialogue.turn`.
7. `SessionRegistry` и `SessionEpisode`: `SessionEpisode` — узел-событие в графе остаётся для опыта/рефлексии, оперативные метаданные — в `sessions`; как не дублировать `session_id`.
8. `user_quotas` — миграция: таблица новая; backfill из `users.metadata` или пустая на старте.
9. `channel` в существующих вызовах: `cli`/`agent`; `test` для тестов; `api`/`telegram` — в enum, пока не используются. Подтверждаешь?
10. `is_idle` — кто вычисляет: `SessionRegistry.idle()` или `SessionMeta.is_idle` через `TimeProvider`? `last_activity_at` нет (новая сессия) — `is_idle=False`?
11. Тесты «не читает время/диск напрямую»: grep по коду или runtime-проверка (mock `time.time`)? Формат?
12. Срок 1–2 дня: реален? Что урезаем (кэш-инвалидация, fake-провайдер), что не урезаем (DoD).
13. Синхронизация с 0.2: `12-acl-input.md` §5a не конфликтует с 0.3? `SessionMeta` не трогает `scope`, только метаданные.

**Итог:** 0.3 — контракт, а не «сделать»: 6 результатов + прокидывание во все точки входа + ADR. Никаких потоков/диска/гормонов/Telegram. Живёт снаружи графа, передаётся параметром. Ни один компонент не читает время/диск/канал напрямую.
