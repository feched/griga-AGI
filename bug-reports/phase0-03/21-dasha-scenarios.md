# 21-dasha-scenarios.md — Формальные тест-кейсы приёмки блока 0.3 «Контракт метаданных сессии»

- **Автор:** Даша, тестировщик Griga AGI.
- **Дата:** 30.12.2026.
- **Рабочая папка:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `79bdea4` (`main`/`origin/main` = `985463a`).
- **Вход:** `03-brief-dasha.md`, `13-dasha-requirements.md`, `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`, `20-anton-report.md`.

## Общие правила приёмки и предусловия

1. Запуск — из корня `H:\GRISHA\griga-v01`, PowerShell с `-Encoding utf8`, интерпретатор `.\.venv\Scripts\python.exe`.
2. **Граф «Даша» не засоряется.** Фактическое состояние на входе и выходе: **18 узлов / 6 рёбер** (5 рёбер `scope='user'`, 1 — `scope='session'`). Старые числа 14/4 из брифа устарели и относятся к более раннему состоянию. Граф «пользователь»: **200 узлов / 258 рёбер** — не изменяется. `python -m griga users` — три профиля: `пользователь`, `Саша`, `Даша`.
3. Проверки метаданных, реестра, квот, CLI/agent выполняются только на `MemoryStorage` или временных пользователях PostgreSQL с последующей очисткой. В подграф Даши узлы/рёбра не добавляются.
4. Код, тесты, скрипты не изменяются; коммитов/тегов/веток нет; `git add`/`stash`/`restore` не используются. Пишутся только `21-dasha-scenarios.md` и `22-dasha-report.md`.
5. `.env` не читается и не цитируется; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются.
6. Критерий PASS: все ожидания ТС выполнены и подтверждены воспроизводимым фактическим выводом. Частичное выполнение или `skip` вместо проверки — FAIL (без «условного PASS»).

---

## ТС-01. Контракт `SessionMeta` + `SessionBudget` + `Channel`

**Цель:** проверить, что контракт метаданных сессии определён в `griga/session/`, поля и вычисляемые свойства соответствуют `11-session-contract.md` §1, неизвестный канал отклоняется.

**Предусловия:** чистое рабочее дерево не требуется (изменения 0.3 в рабочей копии), БД не требуется; используются только импорты и `MemoryStorage`.

**Данные:** `Channel`, `SessionBudget`, `SessionMeta`, `legacy_session_meta`, `dataclasses.fields`, тестовые значения слотов/диска.

**Шаги:**
1. Запустить тесты контракта:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_session_meta.py -q -o addopts=
   ```
2. Фактически вывести значения `Channel`, поля dataclass, свойства и ошибки валидации:
   ```powershell
   .\.venv\Scripts\python.exe -
   # код: перебор Channel, Channel("other"), dataclasses.fields(SessionMeta/SessionBudget),
   # проверка slots_free/disk_free_mb, FrozenInstanceError, naive timestamp, пустой session_id,
   # channel="other", legacy_session_meta
   ```

**Ожидаемый результат:**
1. `Channel` — `StrEnum`; значения ровно `cli`, `agent`, `api`, `telegram`, `test`; значения `other` нет; `Channel("other")` и `SessionMeta(..., channel="other")` → `ValueError`.
2. `SessionMeta` содержит поля `user_id`, `session_id`, `channel`, `timestamp`, `language`, `budget`, `last_activity_at`, `idle_threshold_seconds`; `SessionBudget` — `slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`; оба — stdlib `dataclass(frozen=True)`; изменение поля → `FrozenInstanceError`.
3. `is_idle`, `is_idle_at`, `slots_free`, `disk_free_mb` отсутствуют в `dataclasses.fields(...)`; `slots_free == max(0, limit - used)`, `disk_free_mb == max(0.0, limit - used)`; `is_idle` при `last_activity_at=None` → `False`; на пороге `==` → `False`; строго больше порога → `True`; `is_idle_at(now)` считается от переданного `now`.
4. Отрицательные лимиты/использование, `slots_used > slots_limit`, `disk_used_mb > disk_limit_mb`, пустой `session_id`, naive `timestamp`/`last_activity_at`, `idle_threshold_seconds <= 0` → `ValueError`.
5. `legacy_session_meta(...)` даёт `Channel.TEST`, нулевой бюджет, `last_activity_at=None`, `is_idle=False`, время из переданного `clock`.

**Способ доказательства:** вывод `pytest tests/test_0_3_session_meta.py -q -o addopts=`; фактический вывод проверочного скрипта (поля/свойства/ошибки); ссылки на `griga/session/models.py`.

**Критерий PASS/FAIL:** PASS, если все пункты 1–5 подтверждены фактическим выводом и тест-файл зелёный; иначе FAIL.

---

## ТС-02. `TimeProvider`

**Цель:** проверить интерфейс `TimeProvider`, реализации `SystemTimeProvider` и `FakeTimeProvider`, использование провайдера для `SessionMeta.timestamp`, отсутствие прямого чтения времени контрактом и перевод парсера/`timeutil`/эпизода на провайдер.

**Предусловия:** БД не требуется; тесты используют `FakeTimeProvider` и monkeypatch `time.time`.

**Данные:** `SystemTimeProvider`, `FakeTimeProvider(start)`, `advance(seconds)`, `set(moment)`, `legacy_session_meta(clock=...)`, `tests/test_m19_timeline.py`.

**Шаги:**
1. Запустить тесты провайдера и таймлайна:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_time_provider.py tests/test_m19_timeline.py -q -o addopts=
   ```
2. Фактически вывести `now()` системного провайдера (tzinfo/offset), `FakeTimeProvider.now()/advance()/set()`, ошибки negative/naive, `SessionMeta`/`legacy_session_meta` с fake.
3. Проверить размещение и отсутствие пакета `griga/time/`, а также использование `SystemTimeProvider` в `parser.py`, `timeutil.py`, `episode.py`:
   ```powershell
   Test-Path griga\time
   Select-String -Path griga\perception\parser.py,griga\perception\timeutil.py,griga\learning\episode.py -Pattern "SystemTimeProvider"
   ```

**Ожидаемый результат:**
1. `TimeProvider` — интерфейс с `now() -> datetime`; `SystemTimeProvider.now()` возвращает aware UTC (`tzinfo` не `None`, offset 0); `FakeTimeProvider(start)` возвращает заданное время, `advance(seconds)` сдвигает, `set(moment)` устанавливает; отрицательный `advance`, naive `start`/`moment` → `ValueError`.
2. `SessionMeta.timestamp` при создании через точку входа/`legacy_session_meta` равен `clock.now()`; при monkeypatch `time.time` → `AssertionError` `SessionMeta`/`legacy_session_meta` не падают; `Dialogue`/`SessionRegistry`/`ResourceManager` время напрямую не читают, `last_activity_at`/`is_idle` меняются только при `advance`.
3. `TimeProvider`/`SystemTimeProvider`/`FakeTimeProvider` находятся в `griga/session/time_provider.py`; `griga/time/` отсутствует.
4. В `griga/perception/parser.py`, `griga/perception/timeutil.py`, `griga/learning/episode.py` дефолтные часы — через `SystemTimeProvider`; `test_m19_timeline.py` зелёный (поведение дат не изменилось).

**Способ доказательства:** вывод pytest; фактический вывод fake-провайдера; результат `Test-Path griga\time`; строки `Select-String` с `SystemTimeProvider`.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов и зелёном `test_m19_timeline.py`; иначе FAIL.

---

## ТС-03. `SessionRegistry` (PostgreSQL `sessions` + write-through кэш, переживает перезапуск)

**Цель:** проверить DDL `sessions`, методы реестра, кэш/refresh, перезапуск (Memory и `[pg]`), обновление `last_activity_at` на `Dialogue.turn`, вычисляемость `is_idle`, отсутствие дублирования `SessionEpisode`.

**Предусловия:** доступна PostgreSQL (иначе `[pg]` фиксируется как `skip`/непроверенное, не PASS); используется `MemoryStorage` и временные пользователи с очисткой; графы Даши/пользователя не затрагиваются.

**Данные:** DDL `sessions` (`schema.sql`), `SessionRegistry(storage, config, clock)`, `FakeTimeProvider`, временный пользователь PG, `Dialogue` с `session_meta`/`registry`.

**Шаги:**
1. Запустить тесты реестра и `[pg]`-тест:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_session_registry.py -q -o addopts=
   .\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
   ```
2. Выгрузить DDL фактически из PostgreSQL:
   ```sql
   SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name='sessions' ORDER BY ordinal_position;
   SELECT indexname FROM pg_indexes WHERE tablename='sessions';
   SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='sessions'::regclass;
   ```
3. Проверить на `MemoryStorage`: `register`/`touch`/`get`/`list`/`idle`/`close`/`invalidate`, идемпотентность, кэш и `refresh=True`, перезапуск новым экземпляром реестра, `is_idle` не хранится, статус только `open`/`closed`.
4. Проверить `Dialogue.turn`: `last_activity_at == clock.now()` после хода, `registry.idle()` после `advance`; `dialogue.close_session()` закрывает сессию в реестре; `Dialogue` без реестра работает как раньше.
5. На `MemoryStorage` проверить `SessionEpisode`: узел эпизода `NodeType.EVENT`, `metadata.kind='session_episode'`, `metadata.session_id == sessions.session_id`; ходы в строке `sessions` не копируются.

**Ожидаемый результат:**
1. Таблица `sessions` имеет колонки `session_id TEXT PK`, `owner_id UUID FK`, `channel TEXT CHECK`, `started_at`, `last_activity_at`, `closed_at`, `status TEXT CHECK ('open','closed')`, `metadata JSONB`; индексы `idx_sessions_owner_started`, `idx_sessions_status_activity`; `init_schema()` идемпотентен; колонки/статуса `idle` нет.
2. `register` идемпотентен, не откатывает `started_at`/`last_activity_at`; `touch` обновляет через GREATEST, для закрытой/отсутствующей — `KeyError`; `get` с кэшем/`refresh`; `list` с фильтрами; `idle` с порогом из конфига; `close` идемпотентен; `invalidate` очищает.
3. Write-through: после мутаций `get` без `refresh` актуален; изменения в storage в обход реестра видны при `refresh=True` и в `list`/`idle`; кэш экземплярный.
4. Перезапуск: новый экземпляр `SessionRegistry` поверх того же `MemoryStorage` видит сессию; `[pg]`-тест с новым соединением/реестром проходит (2 passed).
5. `last_activity_at` обновляется в начале/конце `Dialogue.turn`; `is_idle` вычисляется; без реестра диалог работает.
6. `sessions.session_id` совпадает с `session_id` эпизода; узел эпизода `NodeType.EVENT`/`kind='session_episode'`; ходы не копируются.

**Способ доказательства:** вывод pytest (включая `2 passed` по `-m pg`); SQL-выгрузка `information_schema`/`pg_indexes`/`pg_constraint`; фактический вывод скрипта по `SessionEpisode` и строке `sessions`; код `registry.py`/`dialogue.py`.

**Критерий PASS/FAIL:** PASS, если DDL и все методы/перезапуск/эпизод подтверждены; если `[pg]` пропущен без выполнения — FAIL/непроверено; иначе FAIL.

---

## ТС-04. `ResourceManager` + `user_quotas` + `resource_pool`

**Цель:** проверить DDL квот/пула, `acquire`/`release`, атомарность и отказы, компенсацию при отказе пула, backfill, обновление `SessionBudget` и поведение точки входа при `QuotaExceededError`, отсутствие прямых чтений диска.

**Предусловия:** временный пользователь (Memory/PG), очистка после; БД доступна; используется `FakeTimeProvider`.

**Данные:** `user_quotas`, `resource_pool` (`pool_id='global'`), `ResourceManager`, `QuotaExceededError`, `Channel`, конфиг `SessionConfig`.

**Шаги:**
1. Запустить тесты менеджера и `[pg]`-тест:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_resource_manager.py -q -o addopts=
   .\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
   ```
2. Выгрузить DDL/CHECK `user_quotas`/`resource_pool` из PostgreSQL (колонки, CHECK `used <= limit`, строка `'global'`).
3. На `MemoryStorage` и временном пользователе проверить: `acquire` увеличивает `slots_used`/`disk_used_mb`, `SessionBudget` отражает лимит и использование раздельно, `slots_free`/`disk_free_mb` вычислены; `release` возвращает ровно списанное, повторный `release` не уводит ниже 0; отказ `user:slots`/`user:disk` не меняет счётчики; отказ пула `global:*` компенсирует персональную квоту; `ensure_quota` берёт `users.metadata.slots_limit/disk_limit_mb` либо дефолты и не перезаписывает существующую квоту.
4. Проверить `Dialogue` не списывает сам; точка входа CLI/agent вызывает `acquire` до диалога и `release` после; при `QuotaExceededError` CLI печатает сообщение и возвращает код 2, диалог не создаётся.
   - Smoke с временным пользователем (`tmp03quota_*`) с `metadata={slots_limit:0,disk_limit_mb:0}`:
     ```powershell
     .\.venv\Scripts\python.exe -m griga chat --user <tmp> --text "я люблю яблоки"
     ```
     затем удалить временного пользователя и его строки.
5. Runtime-mock `os.statvfs`/`shutil.disk_usage` → `AssertionError`: `acquire`/`release`/`Dialogue.turn` проходят.

**Ожидаемый результат:**
1. DDL `user_quotas` и `resource_pool` созданы, CHECK `used <= limit` присутствуют; `resource_pool` содержит строку `'global'` с лимитами из `[sessions]` (`16` слотов, `4096.0` MB); `init_schema()` дважды безопасен.
2. `acquire`/`release` работают, `SessionBudget` и свободные величины вычисляются; двойной `release` не уходит в минус.
3. Отказы по лимитам дают `QuotaExceededError` с корректным `resource`, счётчики не изменяются; при отказе пула персональная квота компенсирована.
4. `ensure_quota` backfill корректен; `Dialogue` сам не списывает; CLI при квоте 0 возвращает код 2 и сообщение `Недоступно: ...`.
5. `os.statvfs`/`shutil.disk_usage` не вызываются (runtime-mock зелёный).

**Способ доказательства:** вывод pytest (Memory + `2 passed` `[pg]`); SQL-выгрузка колонок/CHECK/`resource_pool`; фактический вывод `QuotaExceededError` и `QUOTA_CLI_EXIT=2`; отсутствие оставшихся строк временного пользователя; вывод runtime-mock теста.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов (включая `[pg]`), иначе FAIL.

---

## ТС-05. Конфиг `[sessions]` и `SessionConfig`

**Цель:** проверить секцию `[sessions]` в `config.toml`, `SessionConfig` в `griga/config.py`, дефолты, валидацию и влияние порога на поведение реестра.

**Предусловия:** используется рабочий `config.toml` (без правок) и временные `tmp_path`-конфиги в тестах; рабочие файлы не изменяются.

**Данные:** `config.toml` строки 89–98, `SessionConfig`, `Config.sessions`, `load_config`.

**Шаги:**
1. Запустить тесты конфига и существующие тесты конфига:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_config.py tests/test_config.py -q -o addopts=
   ```
2. Вывести секцию `[sessions]` из `config.toml`:
   ```powershell
   Select-String -Path config.toml -Pattern "^\[sessions\]" -Context 0,10
   ```
3. Проверить дефолты `SessionConfig()`, отсутствие секции → дефолты, невалидные значения → `ValueError`, кастомные значения парсятся; изменение `idle_threshold_seconds` в тестовом конфиге меняет `registry.idle()`/`is_idle` без правки кода.

**Ожидаемый результат:**
1. В `config.toml` есть `[sessions]` с ключами `idle_threshold_seconds=1800.0`, `idle_check_interval_seconds=60.0`, `default_slots_limit=4`, `default_disk_limit_mb=512.0`, `global_slots_limit=16`, `global_disk_limit_mb=4096.0`.
2. `SessionConfig` — frozen dataclass, `Config.sessions` присутствует; `load_config()` читает секцию; при отсутствии секции — дефолты.
3. Невалидные значения (`idle_threshold_seconds <= 0`, `idle_check_interval_seconds <= 0`, `default_slots_limit < 1`, `default_disk_limit_mb <= 0`, `global_slots_limit < default_slots_limit`, `global_disk_limit_mb < default_disk_limit_mb`) → `ValueError`.
4. Порог `idle_threshold_seconds` берётся из конфига (не хардкод): тест с 60 c и `FakeTimeProvider` подтверждает изменение `registry.idle()`.
5. `tests/test_config.py` зелёный.

**Способ доказательства:** вывод pytest; фрагмент `config.toml`; ссылки на `griga/config.py:135-145, 200, 294-313, 362-383`; вывод `test_invalid_sessions_values_rejected`.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов и зелёных тестах; иначе FAIL.

---

## ТС-06. Прокидывание `SessionMeta` во все точки входа

**Цель:** проверить создание меты в CLI (`Channel.CLI`), agent (`Channel.AGENT`), легаси/тестах (`Channel.TEST`), приём параметра `KnowledgeGraph`/`Spreader`/парсерами, отсутствие глобальной переменной, отсутствие ветвления/списаний в `Dialogue`.

**Предусловия:** временный пользователь для smoke CLI (удаляется), `MemoryStorage` для тестов; граф Даши не затрагивается.

**Данные:** `griga/interfaces/cli.py`, `griga/interfaces/agent.py`, `griga/dialogue.py`, `griga/graph/graph.py`, `griga/thinking/spreader.py`, `griga/perception/parser.py`, `deep_parser.py`, тесты `test_0_3_integration.py`.

**Шаги:**
1. Запустить интеграционные тесты:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_integration.py -q -o addopts=
   ```
2. Проверить по коду создание меты и цикл сессии в CLI/agent:
   ```powershell
   Select-String -Path griga\interfaces\cli.py -Pattern "Channel\.CLI|SessionMeta|SystemTimeProvider|resources\.acquire|resources\.release|QuotaExceededError" -Context 1,2
   Select-String -Path griga\interfaces\agent.py -Pattern "Channel\.AGENT|SessionMeta|SystemTimeProvider|resources\.acquire|resources\.release|QuotaExceededError|registry\.close" -Context 1,2
   ```
3. CLI smoke с временным пользователем:
   ```powershell
   .\.venv\Scripts\python.exe -m griga chat --user <tmp03dasha_*> --text "я люблю яблоки"
   ```
   Затем SQL-проверка строки `sessions` (`channel='cli'`, статус, времена), проверка `user_quotas`, и удаление всех строк временного пользователя (`nodes`, `edges`, `graph_events`, `sessions`, `user_quotas`, `users`).
4. Проверить два `Dialogue` с разными мета не перезаписывают друг друга; `session_id`/`owner_id` mismatch → `ValueError`; легаси `Dialogue(graph, cfg)` работает с `Channel.TEST` и нулевым бюджетом; `KnowledgeGraph`/`Spreader`/`Parser`/`DeepParser` принимают `session_meta=None` и сохраняют мету.
5. Проверить отсутствие модульной переменной/`ContextVar`:
   ```powershell
   # поиск ContextVar и ^[A-Z_]*SESSION_META= в dialogue/graph/spreader/parser
   ```

**Ожидаемый результат:**
1. `cli.py` создаёт `SessionMeta` с `Channel.CLI`, `SystemTimeProvider`, вызывает `resources.acquire` до диалога, `registry.close`/`resources.release` в завершении; `agent.py` — `Channel.AGENT`, при `/user` закрывает старую сессию (`registry.close(meta.session_id)`), освобождает слот и открывает новую с новым `acquire`.
2. CLI smoke завершается с кодом 0, отвечает, в `sessions` появляется строка с `channel='cli'`, после выхода `status='closed'`, `closed_at` заполнен, `user_quotas.slots_used=0`.
3. Легаси-вызовы без меты работают; синтезированная мета — `Channel.TEST`, нулевой бюджет, `last_activity_at=None`; несоответствие `session_id`/`owner_id` → `ValueError`.
4. `KnowledgeGraph`, `Spreader`, `PerceptionParser`, `DeepParser` принимают `session_meta=None` и с метой сохраняют атрибут; две `Dialogue` независимы; в модулях нет модульной переменной `SessionMeta`/`ContextVar`.
5. `Dialogue` не ветвится по `channel` и не вызывает `acquire`/`release`.

**Способ доказательства:** вывод pytest; фрагменты `Select-String`; фактический вывод CLI smoke и SQL-строка `sessions`; фактический вывод проверки `ContextVar`/`SESSION_META`; отсутствие следов временного пользователя после очистки.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов; иначе FAIL.

---

## ТС-07. Запрет прямых чтений `time.time()` / `datetime.now()` / `os.statvfs` / `channel`

**Цель:** проверить статический сканер и runtime-mock запрета прямых чтений времени/диска/канала, корректность allowlist и перевода parser/timeutil/episode на `SystemTimeProvider`.

**Предусловия:** рабочее дерево не изменяется; искусственная проверка сканера выполняется только логически/на синтетических данных в памяти.

**Данные:** `tests/test_0_3_no_direct.py`, `griga/**/*.py`, allowlist из `11-session-contract.md` §8.

**Шаги:**
1. Запустить тесты запрета прямых чтений:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_no_direct.py -q -o addopts=
   ```
2. Выполнить независимый статический скан `griga/**/*.py` по паттернам `time.time(`, `datetime.now(`, `datetime.utcnow(`, `date.today(`, `os.statvfs(`, `shutil.disk_usage(`, `time.monotonic(` с allowlist §8 и вывести нарушения и попадания allowlist.
3. Проверить логику сканера на синтетических данных в памяти (чистый файл, файл с `datetime.now()` вне allowlist, файл из allowlist).
4. Проверить, что `Channel` импортируется только из `griga.session`/`griga.interfaces`, а `channel` не читается из `os.environ`/`argparse`.
5. Проверить, что `os.statvfs`/`shutil.disk_usage` monkeypatch → `AssertionError` не срабатывает в `ResourceManager.acquire/release` и `Dialogue.turn` с `FakeTimeProvider`.

**Ожидаемый результат:**
1. `test_0_3_no_direct.py` полностью зелёный (5 тестов).
2. Статический скан: `VIOLATIONS=0`; попадания allowlist только в разрешённых файлах (`griga/session/time_provider.py`, `logger.py`, `snapshot.py`, `memory.py`, `reflection.py`, `edge_service.py`).
3. Синтетическая проверка ловит `datetime.now()` вне allowlist и пропускает allowlist.
4. Нарушений по `channel` нет; импорт `Channel` вне разрешённых каталогов отсутствует.
5. Runtime-mock проходит; `SessionMeta.timestamp == fake.now()`.

**Способ доказательства:** вывод pytest; фактический вывод сканера (`VIOLATIONS= 0` и список 7 allowlist-строк); вывод синтетической проверки (`bad ['griga/bad.py:1: datetime.now(']`, `clean []`, `allow []`); вывод runtime-теста.

**Критерий PASS/FAIL:** PASS при всех пунктах; иначе FAIL.

---

## ТС-08. ADR-вход и документы

**Цель:** проверить полноту `12-adr-input.md`, фиксацию авторства ADR, наличие документов блока и фиксацию открытых вопросов.

**Предусловия:** только чтение файлов `bug-reports/phase0-03/` и списка `docs/adr/`.

**Данные:** `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21/22`, каталог `docs/adr/`.

**Шаги:**
1. Проверить наличие файлов:
   ```powershell
   Get-ChildItem bug-reports\phase0-03 -Name
   ```
2. Проверить в `12-adr-input.md` поля/правила/альтернативы/ограничения и явную запись «ADR пишет пользователь»:
   ```powershell
   Select-String -Path bug-reports\phase0-03\12-adr-input.md -Pattern "ADR пишет|SessionMeta|SessionBudget|Channel|TimeProvider|SessionRegistry|ResourceManager|\[sessions\]|0.2|вычисляем|неизвестн"
   ```
3. Проверить, появился ли ADR 0.3 в `docs/adr/` и соответствует ли он входу (если файл ADR 0.3 отсутствует — зафиксировать, что ADR ещё не создан пользователем).
4. Зафиксировать открытые вопросы из `10-stepa-plan.md` §10 (автор/срок ADR; отдельный CLI-сканер; планировщик `idle_check_interval_seconds`) как известные, не блокирующие.

**Ожидаемый результат:**
1. `12-adr-input.md` заполнен: поля `SessionMeta`/`SessionBudget`/`Channel`, кто заполняет/читает, что при отсутствии (тесты — дефолты/легаси, продакшн — обязательна), вычисляемые свойства, channel enum, `TimeProvider`, `SessionRegistry`, `ResourceManager`, `[sessions]`, синхронизация с 0.2.
2. Явно зафиксировано: ADR пишет пользователь; `12-adr-input.md` — вход/проект, не ADR; подмена ADR текстом архитектора/Даши не допускается.
3. Документы `10`, `11`, `12`, `13`, `20` на месте; `20-anton-report.md` содержит файлы, DDL, проверки, план коммитов, ограничения; `21/22` заполнены Дашей.
4. Открытые вопросы зафиксированы как известные и не блокирующие.
5. ADR 0.3 в `docs/adr/` отсутствует — это ожидаемо (его пишет пользователь), не дефект 0.3.

**Способ доказательства:** список файлов; выдержки `Select-String` из `12-adr-input.md`; список `docs/adr/`; ссылки на `10-stepa-plan.md` §10.

**Критерий PASS/FAIL:** PASS при выполнении всех пунктов; иначе FAIL.

---

## ТС-09. Тесты 3.8 (перечень обязательных проверок в pytest)

**Цель:** убедиться, что в `tests/test_0_3_*.py` фактически есть и зелёные все обязательные проверки DoD §3.8.

**Предусловия:** рабочее дерево 0.3; БД доступна для `[pg]`.

**Данные:** семь файлов `tests/test_0_3_*.py` (58 тестов).

**Шаги:**
1. Собрать и прогнать все тесты 0.3:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_*.py -q -o addopts= --collect-only
   .\.venv\Scripts\python.exe -m pytest tests/test_0_3_session_meta.py tests/test_0_3_time_provider.py tests/test_0_3_config.py tests/test_0_3_session_registry.py tests/test_0_3_resource_manager.py tests/test_0_3_integration.py tests/test_0_3_no_direct.py -q -o addopts=
   ```
2. Сопоставить каждый пункт DoD §3.8 с файлом и именем теста.

**Ожидаемый результат (таблица соответствия):**

| Пункт 3.8 | Файл | Ключевые тесты |
|---|---|---|
| «Не читает время/диск напрямую» | `tests/test_0_3_no_direct.py` | `test_no_direct_time_or_disk_reads`, `test_runtime_no_disk_or_clock_reads_and_fake_time` |
| «`SessionMeta` передаётся, не глобальная» | `tests/test_0_3_integration.py`, `tests/test_0_3_no_direct.py` | `test_two_dialogues_do_not_overwrite_each_other`, `test_no_global_session_meta_in_dialogue_graph_spreader_parser` |
| «`is_idle` вычисляется» | `tests/test_0_3_session_meta.py`, `tests/test_0_3_session_registry.py` | `test_meta_defaults_and_computed_is_idle_not_field`, `test_meta_is_idle_at_threshold`, `test_idle_uses_threshold_from_config_and_provider`, `test_new_session_and_no_activity_are_not_idle` |
| «`channel` enum отклоняет неизвестный» | `tests/test_0_3_session_meta.py` | `test_channel_values_and_unknown_rejected` |
| «`SessionRegistry` переживает перезапуск» | `tests/test_0_3_session_registry.py` | `test_session_survives_registry_restart_memory`, `test_pg_schema_idempotent_and_session_survives_restart` (`[pg]`) |
| «`ResourceManager` списывает/возвращает» | `tests/test_0_3_resource_manager.py` | `test_acquire_and_release_counters`, `test_limit_and_used_are_separate`, `test_user_slots_refusal_does_not_change_counters`, `test_global_pool_refusal_compensates_user_quota`, `test_pg_atomic_reserve_to_limit_and_release` |
| «`SessionBudget`: лимит/использовано раздельно, `free` вычисляется» | `tests/test_0_3_session_meta.py` | `test_budget_fields_free_computed_and_validation` |
| Дополнительно: конфиг, TimeProvider, легаси, mismatch | `tests/test_0_3_config.py`, `tests/test_0_3_time_provider.py`, `tests/test_0_3_integration.py` | `test_session_config_defaults`, `test_invalid_sessions_values_rejected`, `test_fake_time_provider_start_advance_set`, `test_dialogue_without_meta_works_legacl`, `test_session_id_and_owner_id_mismatch_raise` |

Всего собрано **58 тестов**, все зелёные; `[pg]`-тесты выполнены (2 passed), не пропущены.

**Способ доказательства:** вывод `--collect-only` (58 tests collected); вывод pytest (`58 passed`); таблица сопоставления выше; вывод `-m pg` (`2 passed, 1285 deselected`).

**Критерий PASS/FAIL:** PASS только при 0 failed и фактическом выполнении `[pg]`; `skip` `[pg]` без проверки — не PASS.

---

## ТС-10. Регрессия и гигиена

**Цель:** проверить полный pytest, 25 реплик, baseline `--check`, pyflakes, `--check` скриптов 0.1, `migrate_0_2.py --check`, состояние графов, git-гигиену и комплект отчётов.

**Предусловия:** обязательны все прогоны ниже; baseline не перезаписывается; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не стейджятся; `.env` не читается; коммитов/тегов/веток нет.

**Данные:** весь набор тестов, `bug-reports/phase0-01/tools/*.py`, `scripts/migrate_0_2.py`, PostgreSQL (SQL-сверка графов), git.

**Шаги:**
1. Полный pytest:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q -o addopts=
   ```
2. 25 реплик:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q
   .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
   ```
3. `pyflakes`:
   ```powershell
   .\.venv\Scripts\python.exe -m pyflakes griga scripts
   ```
4. `--check` скриптов 0.1 и `migrate_0_2`:
   ```powershell
   .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
   .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
   .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py --check
   .\.venv\Scripts\python.exe scripts\migrate_0_2.py --check
   ```
5. `[pg]`-тесты:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
   ```
6. SQL-сверка графов до и после всех прогонов:
   - Даша `d4b6fc2d-940e-4c40-8d75-3eeb7717d608`: `nodes`, `edges`, `edges by scope`;
   - «пользователь» `a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`: `nodes`, `edges`;
   - `python -m griga users`.
7. Git-гигиена:
   ```powershell
   git status --porcelain
   git diff --cached --name-only
   git rev-parse main origin/main HEAD
   git branch --show-current
   ```

**Ожидаемый результат:**
1. Полный pytest: 0 failed; зафиксировать фактические passed/skipped (до 0.3 было 1223 passed / 6 skipped; ожидается +58 новых).
2. 25 реплик: `9 passed`; `total=25 allowed=25 failed=0`; `--check` **CHECK OK** (по требованию ТС-10).
3. `pyflakes griga scripts`: без **новых** ошибок (допустимы известные 3 `imported but unused` и не связанное с 0.3 `scripts/demo_validation.py`).
4. `map_llm_traces`, `triage_debt`, `collect_dead_code` → `CHECK OK`; `migrate_0_2.py --check` → **CHECK OK** (по требованию ТС-10).
5. `[pg]`-тесты новых таблиц/перезапуска — PASS (или явный skip как непроверенное, не PASS).
6. Граф Даши — фактическое состояние до/после (**18 узлов / 6 рёбер**: 5 `scope=user`, 1 `scope=session**) без изменений; «пользователь» — **200/258** без изменений; три профиля; временные пользователи/сессии удалены.
7. Git: в индексе пусто; 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` не в индексе; `main`/`origin/main` = `985463a`; HEAD `79bdea4`; коммитов/тегов/веток Даша не создавала.
8. `20-anton-report.md` заполнен; `21-dasha-scenarios.md` и `22-dasha-report.md` заполнены.

**Способ доказательства:** выводы всех команд; SQL-выгрузка графов до/после; `git status --porcelain`/`git diff --cached`/`git rev-parse`; список файлов `bug-reports/phase0-03/`.

**Критерий PASS/FAIL:** PASS только при одновременном выполнении всех пунктов. Подтверждённые расхождения по `capture_regression_baseline.py --check` и `migrate_0_2.py --check` означают **FAIL** по ТС-10.
