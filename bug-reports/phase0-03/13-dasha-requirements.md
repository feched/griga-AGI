# 0.3 — Требования к сценариям Даши (ТС-01…ТС-10)

Источник: Стёпа, архитектор (`10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`). Даша оформляет формальные тест-кейсы в `bug-reports/phase0-03/21-dasha-scenarios.md` и фактические результаты в `bug-reports/phase0-03/22-dasha-report.md` (см. `03-brief-dasha.md`).

## Правила приёмки (общие, обязательны)

- **Даша работает только в своём графе.** Профиль «Даша»: `id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, язык `ru`, личный подграф `owner_id = d4b6fc2d-…`, эталон на входе и выходе — **14 узлов / 4 ребра, все 4 ребра `scope=user`**. Не смешивать с графом основного пользователя (`«пользователь»` = 200 узлов / 258 рёбер) и чужими подграфами.
- Проверки метаданных/реестра/квот, требующие записи, выполняются на **`MemoryStorage` или временных пользователях** (не на подграфе Даши). Диалоги/сценарии «как Даша» — только через её профиль (`python -m griga chat --user "Даша"` / граф с `owner_id=Даша`); после любых проверок зафиксировать: Даша = 14/4 (все рёбра `scope=user`), «пользователь» = 200/258 не изменился, `python -m griga users` — три профиля.
- Запуск: PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`; ветка `foundation`; `main`/`origin/main` = `985463a` не трогаются; `.env` не читается и не цитируется; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются; коммитов/тегов/веток Даша не создаёт, не стейджит.
- В `21-dasha-scenarios.md` на каждый ТС: цель, предусловия, данные, шаги, ожидаемый результат, способ доказательства (команда + вывод/файл/фрагмент), критерий PASS/FAIL. В `22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство`, ссылки на артефакты, дефекты с шагами воспроизведения (Антону, самой не чинить).
- «Зелёный» ТС: ожидания выполнены полностью, доказательство воспроизводимо. Частичное выполнение = **FAIL** с указанием непроверенного (никаких «условных PASS»; `skip` по `[pg]` при недоступной БД фиксируется как непроверенное, а не PASS).

---

## ТС-01. Контракт `SessionMeta` + `SessionBudget` + `Channel`

**Проверить:**
1. `Channel` — `StrEnum`: значения ровно `cli`, `agent`, `api`, `telegram`, `test`; в строке/БД — строковое значение; значения `other` нет. Неизвестный канал отклоняется (`Channel("other")` / `SessionMeta(..., channel="other")` → `ValueError`).
2. `SessionMeta` содержит поля: `user_id`, `session_id`, `channel`, `timestamp`, `language`, `budget`, `last_activity_at`, `idle_threshold_seconds`; `SessionMeta` и `SessionBudget` — dataclasses (stdlib), `frozen=True`; неизменяемость проверена (`dataclasses.replace`/`FrozenInstanceError`).
3. Вычисляемые свойства **не являются полями** (`dataclasses.fields(...)` не содержит `is_idle`, `slots_free`, `disk_free_mb`; в БД/JSONB их нет):
   - `SessionBudget.slots_free == max(0, slots_limit - slots_used)`, `disk_free_mb == max(0.0, disk_limit_mb - disk_used_mb)`; лимит и использование хранятся раздельно;
   - `SessionMeta.is_idle`: при `last_activity_at=None` → `False`; `timestamp - last_activity_at > idle_threshold_seconds` → `True`; ровно на пороге (`==`) → `False`; `is_idle_at(now)` считается от переданного `now`.
4. Валидация: отрицательные лимиты/использование, `slots_used > slots_limit`, `disk_used_mb > disk_limit_mb`, пустой `session_id`, naive `timestamp` → `ValueError`.
5. `legacy_session_meta`/`Dialogue` без явной меты даёт `Channel.TEST` и нулевой бюджет (не падает, счётчики квот не меняются).

**Доказательство:** `pytest tests/test_0_3_session_meta.py -q -o addopts=`; фрагмент вывода/кода с полями и свойствами; проверка `repr`/`fields` для исключения хранения `is_idle` как поля.

---

## ТС-02. `TimeProvider`

**Проверить:**
1. Интерфейс `TimeProvider` с `now() -> datetime`; `SystemTimeProvider.now()` возвращает timezone-aware UTC (`tzinfo is not None`, offset 0); `FakeTimeProvider(start)` возвращает заданное время, `advance(seconds)` сдвигает, `set(moment)` устанавливает; отрицательный `advance`/naive `start`/`moment` → `ValueError`.
2. `SessionMeta.timestamp` при создании через точку входа/`legacy_session_meta` равен `clock.now()` (с `FakeTimeProvider` — ровно заданное значение); `Dialogue`/`SessionRegistry`/`ResourceManager` не читают время напрямую — `is_idle`/`last_activity_at` меняются только при `advance`.
3. `TimeProvider`/`SystemTimeProvider`/`FakeTimeProvider` живут в `griga/session/time_provider.py`; `griga/time/` не создан; `SystemTimeProvider` — единственный разрешённый источник системного времени (кроме allowlist-исключений §7).
4. В `griga/perception/parser.py`/`timeutil.py` дефолт часов — через `SystemTimeProvider` (поведение дат «сегодня/вчера» не изменилось — проверить существующий `test_m19_timeline.py`).

**Доказательство:** `pytest tests/test_0_3_time_provider.py tests/test_m19_timeline.py -q -o addopts=`; вывод `FakeTimeProvider.now()/advance()`; проверка `SessionMeta.timestamp` с fake.

---

## ТС-03. `SessionRegistry` (PostgreSQL `sessions` + кэш, переживает перезапуск)

**Проверить:**
1. DDL: таблица `sessions` создана (`information_schema.columns`/`\d+ sessions` или SQL-запрос): колонки `session_id TEXT PK`, `owner_id UUID FK`, `channel TEXT CHECK`, `started_at`, `last_activity_at`, `closed_at`, `status TEXT CHECK ('open','closed')`, `metadata JSONB DEFAULT '{}'`; индексы `idx_sessions_owner_started`, `idx_sessions_status_activity`; `init_schema()` идемпотентен (повторный вызов безопасен); колонки/статуса `idle` нет — `is_idle` не хранится.
2. Методы: `register(meta)` (идемпотентен: повтор не создаёт дубль и не откатывает `started_at`/`last_activity_at`), `touch(session_id, at)` (обновляет `last_activity_at` через `GREATEST`; для закрытой/отсутствующей — не меняет/`KeyError` по контракту), `get(session_id, refresh=...)`, `list(owner_id=..., status=...)`, `idle(now=...)`, `close(session_id, at)` (идемпотентно: `closed_at`/`status='closed'` один раз), `invalidate`.
3. Кэш write-through: после `register`/`touch`/`close` `get` без `refresh` возвращает актуальное; после изменения в БД в обход реестра `get(refresh=True)` и `list`/`idle` видят БД (источник истины); кэш экземплярный, не глобальный.
4. **Перезапуск:** (а) `MemoryStorage`: новый экземпляр `SessionRegistry` поверх того же storage видит зарегистрированную сессию (`get`/`list`); (б) `[pg]` (если БД доступна): `register` через один экземпляр/соединение, затем новый `PostgresStorage`/новый `SessionRegistry` (или отдельный процесс) → `get` находит сессию, `last_activity_at`/`status` сохранены; при недоступной БД — `skip` и явная запись в отчёте (не PASS).
5. `last_activity_at` на ходе: `Dialogue.turn` с переданными `session_meta` + `registry` (FakeTimeProvider) → после начала/конца хода `last_activity_at` = `clock.now()`, `is_idle` пересчитывается; после `advance` больше порога `registry.idle()` возвращает сессию; без реестра — диалог работает как раньше.
6. `SessionEpisode` не дублируется: `sessions.session_id` совпадает с `session_id` эпизода; узел эпизода остаётся `NodeType.EVENT`/`kind='session_episode'`; ходы в `sessions` не копируются.

**Доказательство:** `pytest tests/test_0_3_session_registry.py -q -o addopts=` (включая `-m pg` или аналог); SQL-выгрузка `information_schema`/`pg_indexes` по `sessions`; вывод теста перезапуска Memory + `[pg]`; SQL-выборка `sessions` по временной сессии (id/status/channel/last_activity_at).

---

## ТС-04. `ResourceManager` + `user_quotas` + `resource_pool`

**Проверить:**
1. DDL `user_quotas` (`owner_id PK FK`, `slots_limit`, `slots_used`, `disk_limit_mb`, `disk_used_mb`, `period_started_at`, `reset_at`, `updated_at`, CHECK `used <= limit`) и `resource_pool` (`pool_id PK`, лимиты/использование, CHECK, строка `'global'`) созданы и идемпотентны; `init_schema()` дважды безопасен.
2. На временном пользователе (`MemoryStorage` и `[pg]`): `acquire(owner_id, Channel.TEST, slots=1, disk_mb=...)` → `slots_used`/`disk_used_mb` увеличились, `SessionBudget` отражает лимит и использование раздельно, `slots_free`/`disk_free_mb` вычислены; `release(...)` возвращает ровно списанное (не уходит ниже 0 при повторном `release`).
3. Атомарность/лимит: списания до лимита проходят, следующее — `QuotaExceededError` (`user:slots`/`user:disk`), счётчики не изменились; на `[pg]` — последовательные `acquire` до лимита, затем отказ; CHECK не позволяет вручную выставить `used > limit` (SQL-ошибка).
4. Глобальный пул: лимиты синхронизированы с `config.sessions.global_slots_limit/global_disk_limit_mb` (`resource_pool` строка `'global'`); при отказе пула (`global:slots`/`global:disk`) персональная квота компенсирована (её `slots_used`/`disk_used_mb` вернулись к состоянию до `acquire`), выброшен `QuotaExceededError("global:...")`.
5. Backfill `user_quotas`: `ensure_quota(owner_id)` создаёт строку из дефолтов `[sessions]`; если в `users.metadata` заданы `slots_limit`/`disk_limit_mb` — берёт их; повторный вызов не перезаписывает существующую квоту; у временного пользователя; у «Даши»/«пользователя» граф не меняется (только квота при `acquire`, если проверяется).
6. `Dialogue` не списывает сам: с метой без реестра/ресурсов счётчики квот не меняются; точка входа (CLI/agent) вызывает `acquire` до создания диалога и `release` после закрытия; при `QuotaExceededError` CLI печатает сообщение и возвращает код 2, диалог не создаётся.
7. `os.statvfs`/`shutil.disk_usage` не вызываются: runtime-mock с `AssertionError` → `acquire`/`release`/`Dialogue.turn` проходят.

**Доказательство:** `pytest tests/test_0_3_resource_manager.py -q -o addopts=` (+ `[pg]` если доступна); SQL-выгрузка `user_quotas`/`resource_pool` по временному пользователю; вывод `QuotaExceededError`; проверка `os.statvfs` mock.

---

## ТС-05. Конфиг `[sessions]` и `SessionConfig`

**Проверить:**
1. `config.toml` содержит секцию `[sessions]` с ключами `idle_threshold_seconds`, `idle_check_interval_seconds`, `default_slots_limit`, `default_disk_limit_mb`, `global_slots_limit`, `global_disk_limit_mb`; значения соответствуют дефолтам `10-stepa-plan.md` §4.
2. `SessionConfig` в `griga/config.py` — frozen dataclass, `Config.sessions`; `load_config()` читает секцию; отсутствие секции даёт дефолты (старые конфиги/тесты не ломаются).
3. Валидация: `idle_threshold_seconds <= 0`, `idle_check_interval_seconds <= 0`, `default_slots_limit < 1`, `default_disk_limit_mb <= 0`, `global_slots_limit < default_slots_limit`, `global_disk_limit_mb < default_disk_limit_mb` → `ValueError` (проверить на временном `tmp_path`-конфиге, не на рабочем).
4. Изменение `idle_threshold_seconds` в тестовом конфиге меняет поведение `registry.idle()`/`is_idle` без правки кода (порог берётся из конфига, не хардкод).
5. `pytest tests/test_config.py` зелёный (существующие проверки не сломаны).

**Доказательство:** `pytest tests/test_0_3_config.py tests/test_config.py -q -o addopts=`; фрагмент `config.toml`/`SessionConfig`; вывод теста с невалидными значениями.

---

## ТС-06. Прокидывание `SessionMeta` во все точки входа

**Проверить:**
1. `cli.py` (`_run_chat`) создаёт `SessionMeta` с `Channel.CLI`, регистрирует в реестре, передаёт в `KnowledgeGraph`/`Dialogue`; при завершении закрывает сессию и освобождает квоту. Проверить по коду и/или фактическим запуском `python -m griga chat --text ... --user <временный>`: в `sessions`/выводе — сессия с `channel='cli'`.
2. `agent.py` (`main`, `/user`) — `Channel.AGENT`; смена `/user` закрывает старую сессию и открывает новую (временный пользователь, не «Даша»/«пользователь» без нужды).
3. Тесты/легаси: `Dialogue(graph, cfg)` без `session_meta`/`registry` работает (1223 теста + 25 реплик); синтезированная мета — `Channel.TEST`, нулевой бюджет; `session_id` mismatch (`Dialogue(..., session_id="x", session_meta=meta_с_другим_id)`) → `ValueError`.
4. `KnowledgeGraph`, `Spreader`, `PerceptionParser`/`DeepParser` принимают `session_meta=None` (обратная совместимость) и с метой — сохраняют атрибут, не меняя поведения (`pytest` старых тестов зелёный).
5. **`SessionMeta` не глобальная:** две `Dialogue` с разными `SessionMeta` (разные `session_id`/`user_id`/`channel`) в одном процессе не перезаписывают друг друга (`dialogue_a.session_meta`/`dialogue_b.session_meta` независимы, `graph`/`spreader`/`parser` каждого видят свою мету); в модулях `griga` нет модульной переменной/синглтона с `SessionMeta`.
6. `Dialogue` не читает `channel` и не ветвится по нему; `Dialogue` не списывает ресурсы сам.

**Доказательство:** `pytest tests/test_0_3_integration.py -q -o addopts=`; фрагменты кода `cli.py`/`agent.py` (создание `Channel.CLI`/`AGENT`); вывод smoke-запуска CLI с временным пользователем (`sessions.channel='cli'`); тест двух `Dialogue`; `git`/grep отсутствия модульных `SessionMeta`.

---

## ТС-07. Запрет прямых чтений `time.time()` / `datetime.now()` / `os.statvfs` / `channel`

**Проверить:**
1. Статический сканер (`tests/test_0_3_no_direct.py`) проходит: в `griga/**/*.py` нет запрещённых паттернов (`time.time(`, `datetime.now(`, `datetime.utcnow(`, `date.today(`, `os.statvfs(`, `shutil.disk_usage(`, `time.monotonic(`) вне allowlist.
2. Allowlist соответствует `11-session-contract.md` §8: `griga/session/time_provider.py` (реализация провайдера) + исключения-аудит/лог (`logger.py`, `visualization/snapshot.py`, `storage/memory.py` audit, `learning/reflection.py` audit, `graph/edge_service.py` `promoted_at`); при попытке добавить новый вызов в файл вне allowlist — тест падает (проверить искусственно/логикой теста, не ломая рабочее дерево).
3. `perception/parser.py`/`timeutil.py`/`learning/episode.py` переведены на `SystemTimeProvider().now`; прямых `datetime.now()` в них нет; поведение дат/времени не изменилось (существующие тесты зелёные).
4. `channel`: в `griga/` нет чтения `channel` из `os.environ`/`argparse`/хардкод-строк вне `griga/session/` и `griga/interfaces/`; `Channel` импортируется только из `griga.session`; `Dialogue`/`KnowledgeGraph`/`Spreader`/парсер не читают канал сами.
5. Runtime-mock: при monkeypatch `os.statvfs`/`shutil.disk_usage` → `AssertionError` (и `time.time` → ошибка при попытке прямого вызова) `ResourceManager.acquire/release` и `Dialogue.turn` с `SessionMeta`/`FakeTimeProvider` не вызывают их; `SessionMeta.timestamp == fake.now()`.
6. `os.statvfs`/`shutil.disk_usage`/`time.time` не появились в изменённых файлах (grep по diff/файлам).

**Доказательство:** `pytest tests/test_0_3_no_direct.py -q -o addopts=`; вывод сканера (0 нарушений/список allowlist); grep-вывод по `griga/`; вывод runtime-mock теста.

---

## ТС-08. ADR-вход и документы

**Проверить:**
1. `bug-reports/phase0-03/12-adr-input.md` заполнен и содержит: поля `SessionMeta`/`SessionBudget`/`Channel`, кто заполняет/читает, что при отсутствии (тесты — дефолты/легаси-мета, продакшн — обязательна), `is_idle`/`slots_free`/`disk_free_mb` — вычисляемые, `Channel` enum (неизвестный отклоняется), `TimeProvider` (интерфейс, `SystemTimeProvider`, `FakeTimeProvider`), модель `SessionRegistry` (write-through, перезапуск), `ResourceManager` (атомарность/компенсация, backfill), `[sessions]`, синхронизацию с 0.2.
2. В документе явно зафиксировано: **ADR пишет пользователь**; `12-adr-input.md` — вход/проект, не ADR; сам ADR (если появился) соответствует входу; подмена ADR текстом архитектора/Даши не допускается.
3. Документы блока на месте: `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; `20-anton-report.md` содержит DDL, проверки, план коммитов, ограничения; `21/22` заполнены Дашей.
4. Зафиксировать открытые вопросы из `10-stepa-plan.md` §10 (кто/когда пишет ADR; отдельный CLI-сканер; планировщик `idle_check_interval_seconds`) как известные, не блокирующие приёмку, если лид не решит иначе.

**Доказательство:** ссылки на файлы `bug-reports/phase0-03/`; выдержки из `12-adr-input.md` (поля/правила/альтернативы/ограничения); отметка об авторе ADR.

---

## ТС-09. Тесты 3.8 (перечень обязательных проверок в pytest)

**Проверить, что в `tests/test_0_3_*.py` фактически есть и зелёные:**
1. «Не читает время/диск напрямую» — `test_0_3_no_direct.py` (сканер + runtime-mock `os.statvfs`/`shutil.disk_usage`/`time.time`).
2. «`SessionMeta` передаётся, не глобальная» — `test_0_3_integration.py` (две `Dialogue`/`Graph`/`Spreader` с разными метами; нет модульного синглтона).
3. «`is_idle` вычисляется» — `test_0_3_session_meta.py`/`test_0_3_session_registry.py` (порог, `last_activity_at=None` → `False`, `FakeTimeProvider.advance`, `registry.idle()`).
4. «`channel` enum отклоняет неизвестный» — `test_0_3_session_meta.py` (`ValueError`, значения ровно 5).
5. «`SessionRegistry` переживает перезапуск» — `test_0_3_session_registry.py` (Memory: новый экземпляр поверх storage; `[pg]`: новое соединение/процесс — при доступной БД; skip фиксируется).
6. «`ResourceManager` списывает/возвращает» — `test_0_3_resource_manager.py` (лимит/использование, отказ/компенсация, backfill, глобальный пул).
7. «`SessionBudget`: лимит/использовано раздельно, `free` вычисляется» — `test_0_3_session_meta.py`.
8. Дополнительно: `test_0_3_config.py`, `test_0_3_time_provider.py`; легаси-вызовы `Dialogue` без меты работают; `session_id` mismatch → `ValueError`.

**Доказательство:** `pytest tests/test_0_3_*.py -q -o addopts=` (0 failed; указать passed/skipped); сопоставление «ID DoD §3.8 → файл → имя теста → PASS».

---

## ТС-10. Регрессия и гигиена

**Проверить:**
1. Полный `pytest -q -o addopts=` → 0 failed; зафиксировать фактические passed/skipped (до 0.3: **1223 passed, 6 skipped**; новые тесты добавляют passed; если старые тесты менялись/удалялись — перечислить с обоснованием).
2. 25 реплик: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; `allowed=True` ×25; `scripts/capture_regression_baseline.py --check` → **CHECK OK**; baseline не перезаписан.
3. `pyflakes griga scripts` — без новых ошибок (сверить с известными 3 `imported but unused` из 0.1/0.2; привести вывод).
4. Все `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) → OK; `scripts/migrate_0_2.py --check` → **CHECK OK**.
5. `[pg]`-тесты 0.3: новые `sessions`/`user_quotas`/`resource_pool` + перезапуск реестра — PASS, либо `skip` при недоступной БД с явной фиксацией (не PASS по умолчанию); существующие `[pg]`-тесты не сломаны.
6. Подграфы: «Даша» = **14 узлов / 4 ребра**, все 4 ребра `scope=user`; граф «пользователь» = **200 узлов / 258 рёбер** не изменён; `python -m griga users` → три профиля; временные тестовые пользователи/сессии не засорили их графы (SQL-сверка до/после).
7. Гигиена репозитория: `git status --porcelain`/`git diff --stat` — только утверждённые изменения 0.3 + артефакты `bug-reports/phase0-03/`; 17 удалённых `bug-reports/*.md` остаются удалёнными и не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не цитировался; `main` и `origin/main` = `985463a`; коммитов/тегов/ветки Даша не создавала (у Антона — план коммитов, фактический коммит/пуш — лид после приёмки).
8. Отчёты: `20-anton-report.md` заполнен (файлы, DDL, проверки, план коммитов `feat(0.3)`, ограничения, открытые вопросы); `21-dasha-scenarios.md` и `22-dasha-report.md` заполнены.

**Доказательство:** выводы команд, `git status --porcelain`/`git diff --stat`, `git rev-parse main origin/main`, список файлов `bug-reports/phase0-03/`, SQL-сверка Даша 14/4 и «пользователь» 200/258, вывод `python -m griga users`.
