# Griga AGI

**Символическое ядро с графом знаний, волной активации, эпизодической памятью и детерминированным realizer'ом без LLM.**
Граф знаний — единственный источник фактов; ответ строится символическим
realizer'ом v0 из плана ответа с эпистемическим статусом
(`know` / `suppose` / `unknown`), а Верификатор проверяет текст перед
показом. Локальная LLM-стилизация и облачные API не используются.

## Статус на 02.01.2027

- **Phase 0 (блоки 0.1–0.9) закрыта**; **pre-Phase 1 cleanups** (пункты 2, 4, 5) приняты и закоммичены.
- Ветка `foundation`: HEAD `6a25a01` = `origin/foundation`. `main` и `origin/main` — `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
- Версия пакета — `0.10.1`; новый релиз не присваивался, итоги Phase 0 и pre-Phase 1 — в [`CHANGELOG.md`](CHANGELOG.md) (`[Unreleased]`).
- Следующая фаза — **Phase 1** ([`docs/ROADMAP.md`](docs/ROADMAP.md), долги — [`docs/DEBT.md`](docs/DEBT.md)).
- Только русский MVP: `en`/`zh`-контент, полная trust-модель, Telegram и др. — Phase 2/4.

## Ключевые возможности

- **Символическое ядро:** граф знаний (узлы и рёбра), волна активации
  `Spreader` с остаточной активацией между ходами, Хебб/забывание,
  эпизодическая память с датами и причинно-следственные связи `CAUSES`.
- **Декларативный парсер (блок 0.9):** 202 паттерна в
  `griga/perception/parser_patterns.json` (`lexicon` 139, `regex` 43,
  `ontology` 15, `frame` 5; все `ru`, из них 76 `lexicon.runtime_*`).
  Pattern-узлы `NodeType.PATTERN` живут только в системном in-memory графе;
  в рабочей БД их 0. `FastParser` и `DeepParser` не содержат русских
  таблиц и `re.compile` — это проверяется строгим AST-тестом.
- **Realizer v0 без LLM (блок 0.5):** `ResponsePlan` / `PlanClaim` /
  `EpistemicStatus` (`griga/speech/plan.py`), `Realizer`
  (`griga/speech/realizer.py`), `[generator] backend = "realizer"`,
  пороги `[epistemic]` (`know_threshold = 0.7`, `suppose_threshold = 0.3`),
  банк 175 конструкций и 36 интентов, fallback из данных графа.
  Верификатор проверяет текст realizer'а; LLM-инфраструктура удалена.
- **Трассировка и объяснение без LLM (блок 0.6):** `answer_trace`
  (`NodeType.EVENT`, `kind="answer_trace"`, `service=True`), `service`-фильтр
  в активации/темах/Верификаторе, читаемое объяснение последнего ответа:
  `/why` в `chat` и фраза «объясни, почему ты так сказал…» через
  `Dialogue.turn`; шаблоны — `griga/tracing/explain_templates.json`.
  Retention: `[tracing] retention_days = 7`, чистка трасс сессии после
  рефлексии в `close_session`, явный свип — `scripts/sweep_retention.py`.
- **Рефлексия v0 и v1 (ADR-051, ADR-057):** пост-сессионный пересмотр графа
  без LLM (`repeat`, `conflict_triple`, `conflict_slot`, `reaction`,
  `is_a_closure`); гештальты (`kind="gestalt"`), вычисляемый «зуд» и
  приоритет, фон по `is_idle` только явным вызовом (без таймеров и потоков),
  сон-реплей по `answer_trace`, частная и общая (анонимные агрегаты)
  рефлексия, двухфазность. Интерактивно: `/reflect [sleep|background|aggregate|general]`.
- **Доверие-минимум (блок 0.8):** `edges.metadata["trust"]`, агрегат
  источников в таблице `trust_sources`, единый `TrustManager`
  (`griga/graph/trust.py`), начальные значения по `origin`
  (`system = 1.0`, `user = 0.5`, `legacy = 0.5`, `promoted = 0.8`,
  `inferred = 0.5`), промоушен с согласием, аудит `trust_change`,
  миграция `scripts/migrate_0_8.py`. В рабочей БД — 8 таблиц.
- **ACL, слои и происхождение (блок 0.2, 0.9):** `scope`
  (`global` / `user` / `session` / `self` / `quarantine`), `origin`
  (`system` / `legacy` / `user` / `promoted` / `inferred`), ACL по
  умолчанию (`enforce_acl=True`), `EdgeService` (канон + зеркало),
  self-model, азбука `data/azbuka.json` и синонимы.
- **Сессии, ресурсы, время и логи (блоки 0.3–0.4):** `SessionMeta`,
  `SessionRegistry`, `ResourceManager` (квоты и глобальный пул),
  `TimeProvider`, относительное время `griga/session/relative_time.py`,
  текстовый и JSONL-лог (`griga.trace.v1`, `dt_ms`, приватность
  `include_text = false`), заглушки `Environment`/`BackgroundLoop` и
  `BodyStub`.
- **Обслуживание данных (блок 0.9):** удаление пользователя
  `scripts/delete_user.py` (dry-run по умолчанию, полный каскад,
  идемпотентно), свип retention `scripts/sweep_retention.py`, сверка
  квот/пула `scripts/reconcile_slots.py`, единая проверка
  `scripts/check_all.py`, миграции с `--check`.
- **Интерфейсы:** `python -m griga` (`chat`, `ingest`, `status`,
  `visualize`, `users`, `history`, `safety`, `language`, `reflect`,
  `promote`/`unpromote`), agent CLI `python -m griga.interfaces.agent`,
  локальный D3-визуализатор.

## Надёжность на 02.01.2027

- `pytest -q -o addopts=`: **1530 passed, 0 failed, 0 skipped** (TZ=UTC;
  `scripts/check_all.py` принудительно выставляет UTC).
- `pytest -q -o addopts= -m pg`: **8 passed, 0 skipped** при заданной
  тестовой БД `GRIGA_TEST_DATABASE_URL`; без неё `[pg]`-тесты пропускаются.
- Регрессия 25 реплик: **12 passed**; `capture_regression_baseline.py --check`
  → `CHECK OK`, `total=25 allowed=25 failed=0`,
  `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`;
  baseline не перезаписан.
- Единая проверка: `python scripts/check_all.py` (полный pytest, `-m pg`,
  pyflakes, baseline, `migrate_0_2/0_8 --check`, SHA baseline-файлов).
- Фактический срез рабочей БД не менялся в 0.9 и pre-Phase 1: **8 таблиц**
  (`edges`, `graph_events`, `nodes`, `resource_pool`, `sessions`,
  `trust_sources`, `user_quotas`, `users`); Даша — 18/6; «пользователь» —
  203/258 с оговоркой о pre-existing открытой сессии `d9bc30c6…`
  (не тронута; 3 `answer_trace`, `sessions=1`, `user_quotas=1`, пул 1/16).

## Быстрый старт

Генеративная модель и сетевые API не требуются; LLM-зависимостей в
проекте нет. PostgreSQL нужен для `chat`/`agent`/`visualize` и рабочей БД;
автономные тесты, многоходовые сценарии и `scripts/check_all.py --no-db`
работают без внешней БД (in-memory хранилище и тестовые фикстуры).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env   # укажите GRIGA_DATABASE_URL и GRIGA_TEST_DATABASE_URL (PostgreSQL)
python -m scripts.init_db     # создаёт таблицы, если БД ещё не подготовлена
python -m griga --version
python -m griga chat
```

Интерактивные команды `chat`: `/help`, `/status`, `/why`, `/history [N]`,
`/sessions`, `/graph`, `/reflect [подкоманда]`, `/exit`/`/quit`.
После закрытия сессии (слово выхода или `Ctrl+C`) эпизод сохранён и
запущена рефлексия; повторный прогон по эпизоду:

```powershell
python -m griga reflect --session <session_id>
```

Проверка проекта одной командой:

```powershell
python scripts/check_all.py
python scripts/check_all.py --no-db   # без требования тестовой PostgreSQL
```

Визуализатор графа (опционально):

```powershell
python -m griga visualize
python -m griga visualize --admin   # с админ-панелью пользователей
```

Чтение текста в граф:

```powershell
python -m griga ingest --file wiki_sun.txt
```

## Ограничения

- **Факты — только из графа.** Если факта нет, Гриша говорит «не знаю»
  или «ты этого не говорил»; генеративная модель не дополняет ответ.
- **Только русский MVP.** Коды языка профиля `ru`/`en`/`zh` сохраняются
  как параметр сессии/профиля, но парсер, 202 паттерна, 175 конструкций и
  шаблоны — русские; `en`/`zh`-контент и полная мультиязычность — Phase 2.
- **Сырой `metadata.source`/`phrase` фактов.** Новые create-события
  аудита очищены (whitelist, `metadata_sha256`, `redacted`), но исходный
  текст в metadata самих узлов/рёбер остаётся остаточным ограничением
  Phase 0 (миграция — Phase 1+); старые create-события не переписываются и
  удаляются вместе с пользователем через `delete_user.py`.
- **Доверие-минимум.** В 0.8 реализованы живой trust, формулы,
  `trust_sources` и промоушен; истории конфликтов, восстановления trust,
  «скептичности по умолчанию» и влияния `answer_trace`/Верификатора на
  trust нет — это Phase 2. `trust` не равен `weight`.
- **Фон только по явному вызову.** `Environment`/`BackgroundLoop` — заглушки
  без потоков, таймеров и сна; фоновый цикл — Phase 1/3. `/reflect
  background` проверяет `is_idle` вручную; `BodyStub` не выделяет потоки и
  диск (Phase 4).
- **Общий доступ (`scope=shared`).** Новые записи `shared` не пишутся;
  старые переведены миграцией 0.2 в `global`/`quarantine`; полноценный
  общий доступ — `DEBT-331`.
- **Масштаб и атомарность.** Граф целиком в памяти (`DEBT-104`), один
  процесс без блокировок (`DEBT-105`), снапшотов/rollback и версии схемы
  нет (`DEBT-102`, `DEBT-103`); атомарность graph+audit принята как
  ограничение single-process (`DEBT-101` закрыт reconcile'ом).
- **Секреты и approval-gate.** `.env` лежит в рабочей папке (`DEBT-112`);
  approval-gate для реальных инструментов и роли — `DEBT-013` (Phase 1/2),
  в CLI `approval`-действия запрещены.
- **CI и YAML.** `PyYAML` отсутствует; `.github/workflows/ci.yml` проверен
  структурно контрактным тестом; библиотечная YAML-валидация — Phase 2/4.
- **UDPipe-модель локальная.** Она не хранится в git; при отсутствии
  модели включается эвристический fallback на `pymorphy2`.

## Документация

- [`docs/Home.md`](docs/Home.md) — точка входа (Obsidian-vault).
- [`docs/VISION.md`](docs/VISION.md) — что и зачем.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — архитектура графа,
  активации и модулей.
- [`docs/USAGE.md`](docs/USAGE.md) — подробное руководство по запуску,
  командам, конфигу и проверкам.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — статус Phase 0, Phase 1 и история.
- [`docs/DEBT.md`](docs/DEBT.md) — реестр долгов и открытых вопросов.
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) — термины.
- [`docs/DIALOG_REGRESSION.md`](docs/DIALOG_REGRESSION.md) — эталонные
  25 реплик и регрессия.
- [`docs/adr/README.md`](docs/adr/README.md) — журнал архитектурных решений.
- [`CHANGELOG.md`](CHANGELOG.md) — история релизов и фактические итоги
  Phase 0 / pre-Phase 1.

Решения Phase 0 (ADR-052…059, созданы 02.01.2027):

- [`docs/adr/0052-scope-origin-acl.md`](docs/adr/0052-scope-origin-acl.md) — scope, origin и ACL;
- [`docs/adr/0053-session-metadata.md`](docs/adr/0053-session-metadata.md) — контракт метаданных сессии;
- [`docs/adr/0054-body-v0.md`](docs/adr/0054-body-v0.md) — тело v0;
- [`docs/adr/0055-realizer-no-llm.md`](docs/adr/0055-realizer-no-llm.md) — realizer без LLM;
- [`docs/adr/0056-answer-trace.md`](docs/adr/0056-answer-trace.md) — трассировка `answer_trace`;
- [`docs/adr/0057-reflection-v1.md`](docs/adr/0057-reflection-v1.md) — рефлексия v1;
- [`docs/adr/0058-trust-minimum.md`](docs/adr/0058-trust-minimum.md) — доверие-минимум;
- [`docs/adr/0059-phase0-tail-cleanup.md`](docs/adr/0059-phase0-tail-cleanup.md) — хвосты Phase 0.
