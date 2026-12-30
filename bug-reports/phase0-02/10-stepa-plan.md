# Архитектурный план блока 0.2 «Разграничение и достройка» — Стёпа

- **Дата:** 29.12.2026 (после pre0.2, HEAD `e2c248b`, ветка `foundation`, тег `v0.10.1` → `518569c`; `main` = `origin/main` = `985463a`).
- **Роль:** Стёпа, архитектор. Код не правится, коммитов нет; пишу только в `bug-reports/phase0-02/`.
- **Вход прочитан:** `00-source-plan-0.2.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`, `phase0-01/16-self-model-note.md`, `phase0-01/13-debt-triage.csv` (DEBT-257/259/260 → Phase 0.2), `phase0-01/pre0.2/10-stepa-decisions.md`, `14-regression-baseline.json`; код: `schema.sql`, `postgres.py`, `memory.py`, `edge.py`, `node.py`, `graph.py`, `config.py`, `config.toml`, `dialogue.py`, `verifier.py`, `generator.py`, `spreader.py`, `reflection.py`, `hebb.py`, `users.py`, `cli.py`, `materialize.py`, `azbuka.py`.
- **Статус:** решения по 12 вопросам окончательные. Антон реализует поэтапно, без коммитов и пуша (коммиты/пуш — лид после зелёной приёмки Даши). Пользователь пишет ADR по ACL; мой вклад — вход `12-acl-input.md`, не ADR.
- **Артефакты блока (4 моих + 3 исполнителей):**
  - `10-stepa-plan.md` — этот план (решения, задачи, DoD, риски).
  - `11-schema-migration.md` — точный DDL, правила миграции, dry-run, бэкап, проверки, откат.
  - `12-acl-input.md` — вход для матрицы ACL (таблица правил + отказные тесты). **ADR не пишется.**
  - `13-dasha-requirements.md` — требования к сценариям Даши (ТС-01…ТС-10).
  - `20-anton-report.md` — пишет Антон (файлы, DDL, миграция, проверки, план коммитов).
  - `21-dasha-scenarios.md`, `22-dasha-report.md` — пишет Даша.
  - `99-final-report.md` — пишет лид после приёмки.

---

## 0. Сводка решений по 12 вопросам

| № | Вопрос | Решение |
|---|---|---|
| 1 | Артефакты и формат | Только `bug-reports/phase0-02/`: `10-stepa-plan.md`, `11-schema-migration.md` (+ машинный JSON-отчёт dry-run пишется Антоном в `11-migration-dryrun.json` в `phase0-02/`, только счётчики без ПДн), `12-acl-input.md`, `13-dasha-requirements.md`; отчёты `20-…`, `21-…`, `22-…`, `99-…`. Бэкап БД — вне git (`%TEMP%\griga\backup-0.2\`). |
| 2 | `scope` в колонке | **Одномоментная миграция значений** `metadata["scope"]` → колонка `scope`; колонка — единственный источник истины. Код читает колонку; `metadata["scope"]` остаётся историческим снимком (не читается, кроме fallback для строк с NULL `scope` в легаси-фикстурах в памяти). Dual-write `metadata["scope"]` **не ведём** (кроме новых записей, где metadata сохраняется как есть для совместимости старых тестов/визуализатора; источник истины всё равно колонка). |
| 3 | Канон + зеркало | Новый модуль `griga/graph/edge_service.py`, класс `EdgeService`. Единственный публичный путь мутаций для Hebb/Forgetting/Supervised/Reflection/ретракции/materialize. Канон — в слое владельца субъекта (`source.owner_id`/scope субъекта); `mirror_of` ставит **только** `EdgeService.ensure_mirror`/`sync_batch`. Транзакций нет (DEBT-101 → 0.3): `sync_batch` — идемпотентные последовательные upsert'ы (канон → зеркала), возвращает `BatchResult`, повтор безопасен; `PostgresStorage.save_edges_batch`. |
| 4 | Trust/промоушен | В `config.toml` секции `[trust]` и `[promotion]`; в `griga/config.py` — `TrustPolicy` и `PromotionConfig`. Дефолты: `trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `auto_promote=true`, `system_sources=["self_model","azbuka","synonyms","seed"]`. `trust = min(1, distinct_owner_weight * distinct_owners)`; при конфликте `trust *= conflict_penalty`. Авто-промоушен — только `quarantine → global` при `distinct_owners >= min_distinct_owners` (≥2; валидатор запрещает <2) и `trust >= trust_threshold` и без конфликта; `origin in {system}` не промоутится. Ручной promote/unpromote — CLI под профилем `--user` (локальный владелец): promote разрешён contributor'у ребра; unpromote — contributor'у или `promoted_by`; системные рёбра — отказ. События `graph_events`: `action='promote'/'unpromote'`, `owner_id`, `scope`, `source='cli:promote'`. Анонимизация: из метаданных удаляются `source` (сырая фраза), `session_id`, `asserted_by`, `user_id`; личные узлы в промоушен не допускаются (отказ `personal_edge_requires_anonymization`). |
| 5 | Карантин | `scope='quarantine'`, `owner_id=NULL`; не попадает в обычные срезы (`load_all_*` исключает по умолчанию; включается только `include_quarantine=True` — сервис промоушена/CLI/аудит). В `KnowledgeGraph._is_edge_visible` и `Spreader._edge_allowed` — явный `False`. Рефлексия карантин не читает; видит только `EdgeService.quarantine_candidates()`. Всё «мировое» из пользовательской сессии (`_apply_scope` для non-user субъекта при наличии session/owner) пишется в карантин; узлы такого утверждения — `scope='quarantine'` (owner NULL), чтобы сеть не протекала в общий мир. |
| 6 | Origin | Отдельно от `source`. Значения: `system`, `legacy`, `user`, `promoted`, `inferred` (+ NULL в БД = «до миграции/неизвестно», никогда не основание авто-промоушена). Признак системного: `metadata.seed == "self_model"` ИЛИ `metadata.azbuka` truthy ИЛИ `metadata.source`/`metadata.seed` в `PromotionConfig.system_sources` (`self_model`, `azbuka`, `synonyms`, `seed`) — покрывает азбуку и синонимы без отдельного `seed`. Существующие global: системный признак → `system`, иначе → `legacy`. Новые записи ставят origin в materialize/сервисе. |
| 7 | `graph_events` backfill | «Однозначен» = в `COALESCE(after,before)` есть `owner_id` (валидный UUID, и если задан и в before, и в after — значения совпадают) и/или `scope` (допустимое значение, и при наличии в обоих — совпадает). Иначе `owner_id`/`scope` = NULL. NULL трактуется только как «до миграции / неизвестно»: не владелец, не «глобальный», в выборки `owner_id = X` не попадает. FK `owner_id → users(id) ON DELETE SET NULL`. |
| 8 | Верификатор self-путь | Дешевле **провайдер** `SelfFactsProvider` (`griga/graph/self_view.py`): лениво читает `storage.load_all_edges(owner_id, include_self=True)` и отдаёт только `scope='self'` (+ self-core `origin='system'`) на время self-хода, без второго полного `KnowledgeGraph` в памяти. `Verifier` получает `self_provider` и использует его только в `_is_self_intent`-ветке. Realizer: `include_self=True` включается **только** в self-сессии (self-интент/ход); обычная пользовательская сессия — `include_self=False`. |
| 9 | Тесты на отказы | Спецификация и ID — Стёпа (`12-acl-input.md`, `13-dasha-requirements.md`); pytest-тесты — Антон (`tests/test_0_2_acl.py`, `test_0_2_scope_origin.py`, `test_0_2_promotion.py`, `test_0_2_migration.py`, `test_0_2_self_path.py`); формальные сценарии и прогон — Даша. Формат pytest: имя `test_acl_<NN>_<кратко>`, в docstring — ID из `12-acl-input.md`. «Зелёным» считается: полный `pytest -q` без падений; 5 обязательных отказных тестов зелёные и в MemoryStorage, и (где доступен Postgres) в PostgresStorage; 25 реплик — `9 passed`, `allowed=True` на всех 25, контрольные утверждения baseline выполнены; `pyflakes griga` без новых ошибок; все `--check` скриптов 0.1 — OK. |
| 10 | Миграция | Скрипт `scripts/migrate_0_2.py` (новый): режимы `--dry-run` (по умолчанию, только SELECT, печатает план по правилам и счётчики), `--apply`, `--check`. Бэкап — `pg_dump` (plain SQL `.sql` либо custom `.dump`) в `%TEMP%\griga\backup-0.2\<timestamp>.sql` + `manifest.json` (размер, sha256, счётчики), путь фиксируется в `20-anton-report.md`, в git не кладётся. Запускает Антон. Проверка регрессии — `pytest tests/test_m45_dialog_regression.py -o addopts= -q` + `capture_regression_baseline.py --check` (baseline не перегенерируется). |
| 11 | Срок 3–5 дней | **Реален при 5 днях** и полной занятости Антона (Даша параллельно готовит ТС). Урезаем при затягивании: JSONB-индекс (в 0.2 не делаем вовсе — только btree по колонкам), полный прогон eval на Postgres (только точечный smoke), расширенные зеркала (оставляем сервис + 2 сценария: пользовательский канон + зеркало в self/global-срез), полную анонимизацию агрегатов (0.7) и полную trust-модель (0.8). Не урезаем: DoD-пункты, 5 отказных тестов, бэкап/dry-run/регрессию, self-core/self-слой, schema+CHECK+3 композитных индекса, `graph_events.owner_id/scope`, карантин+CLI promote/unpromote, Веерификатор self-путь. |
| 12 | Синхронизация с 0.1 | Все 6 пунктов pre0.2 закрыты коммитами `e63d7bd`, `9faa9b5`, `2883571`, `d26d214`, `e2c248b`; входные артефакты 0.1 прочитаны, блокеров 0.1 для 0.2 нет. В плане отмечено: `16-self-model-note` → DEBT-257/259/260 в 0.2; триаж по 257/259/260 → Phase 0.2; baseline не перегенерируется; 0.1-артефакты не правятся. |

---

## 1. Синхронизация с 0.1 (вопрос 12)

Проверено по `git log` и `pre0.2/10-stepa-decisions.md`:

- `e63d7bd` — `fix(version): sync __version__ to 0.10.1` (тег `v0.10.1` остался на `518569c`);
- `9faa9b5` — `fix(speech): import Mention in generator (D-03, pyflakes undefined name)`;
- `2883571` — `docs(phase0.1): apply pre0.2 architect decisions to triage and dead-code`;
- `d26d214` — `docs(phase0.1): record .env known limitation and version decision in freeze/LLM map`;
- `e2c248b` — `docs(phase0.1): pre0.2 architect decisions, reports and notes` (HEAD).

Выводы для 0.2:
1. Открытых пунктов 0.1, блокирующих 0.2, **нет**. Никаких догоняющих задач 0.1 в план 0.2 не переносим.
2. Входные артефакты 0.1 прочитаны: `16-self-model-note.md` (self-model → 0.2), `13-debt-triage.csv` (DEBT-257/259/260 → Phase 0.2), `pre0.2/10-stepa-decisions.md`, `14-regression-baseline.json` (`commit=518569c`, `tag=v0.10.1`, 25 реплик, 9 passed).
3. Блок 0.2 учитывает DEBT-257/259/260:
   - **DEBT-257** закрывается по сути self-слоем (раздел 3.1/3.2 плана: self-core always-visible `origin='system'`, динамические self-рёбра `scope='self'`, выборка по слою вместо смешения с general).
   - **DEBT-259** — в объёме 0.2: `answer_self` перечисляет все `CAN`/`CANNOT` из always-visible self-core (сейчас `griga/speech/generator.py:934–950` берёт `can_nodes[0]` и `cannot_nodes[0]`); правка + unit-тест (задача P7.3).
   - **DEBT-260** — минимальная часть в 0.2: при наличии событий в контексте рефлексия не отбрасывает факты того же диалога (`griga/dialogue.py:829–847`, `griga/learning/reflection.py`); тест. «Тон беседы не сохраняется» — выносится в открытый вопрос лиду (не блокирует DoD 0.2; при отказе — остаётся в реестре с пометкой частичного закрытия).
4. `.env` не читается и не цитируется; 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `main` — не трогаются.

---

## 2. Модель слоёв и данных (итог)

### 2.1 Константы слоёв (`griga/graph/edge.py`)

- Новые: `SCOPE_SELF = "self"`, `SCOPE_QUARANTINE = "quarantine"`.
- Существующие: `SCOPE_GLOBAL="global"`, `SCOPE_USER="user"`, `SCOPE_SESSION="session"`, `SCOPE_SHARED="shared"` (последний — только чтение старых записей/легаси-фикстур; новые записи и БД CHECK его не допускают).
- `ORIGIN_SYSTEM="system"`, `ORIGIN_LEGACY="legacy"`, `ORIGIN_USER="user"`, `ORIGIN_PROMOTED="promoted"`, `ORIGIN_INFERRED="inferred"`. `VALID_ORIGINS`.
- `NodeType.SELF` уже есть (`node.py:20`); новых типов узлов не вводим.

### 2.2 Срез чтения (по умолчанию)

`default slice = global (owner_id IS NULL, scope='global') + user (owner_id = текущий владелец, scope='user')`, а также `session`-рёбра текущей сессии (фильтрация уже есть в `KnowledgeGraph._is_edge_visible`). Не входят: `quarantine`, `self` (кроме self-core `origin='system'` — он `scope='global'`), чужие `user:{other}`.

- `self` добавляется только при `include_self=True` (self-сессия / self-путь верификатора).
- `quarantine` — только при `include_quarantine=True` (сервис промоушена, CLI `promote`/`unpromote`, аудит/миграция).
- `user:{other}` не читается никогда: при загрузке с владельцем U условие `owner_id = U`, чужие строки отсекаются на уровне SQL/фильтра; `Graph.add_edge` уже запрещает рёбра между узлами разных владельцев (`graph.py:352–357`) — сохраняем.

### 2.3 `Edge`/`Node` (`edge.py`, `node.py`)

- В `Node` и `Edge` добавить `scope: str | None = None`, `origin: str | None = None`; включить в `to_row()`/`from_row()`.
- `Edge.effective_scope`: колонка `scope` → `metadata.get("scope")` → `global` (owner NULL) / `user` (owner задан). `Node.effective_scope`: колонка → `global`/`user`. Это только fallback чтения для старых фикстур и строк до миграции; после миграции колонка заполнена у всех.
- `Edge` остаётся совместимым с тестами, которые ставят `metadata={"scope": ...}` в памяти: `effective_scope` читает metadata, если поле `scope` не задано.
- `is_mirror(edge)` — `bool(edge.metadata.get("mirror_of"))`; helper `canonical_edge_id(edge)` = `mirror_of` или `id`.

### 2.4 Загрузка (`postgres.py`, `memory.py`, `graph.py`)

- `PostgresStorage.load_all_nodes/load_all_edges(owner_id=None, *, include_global=True, include_self=False, include_quarantine=False)`:
  - по умолчанию (`include_quarantine=False`) добавлять `AND COALESCE(scope,'global') <> 'quarantine'`;
  - `include_self=False` → `AND COALESCE(scope, CASE WHEN owner_id IS NULL THEN 'global' ELSE 'user' END) <> 'self'`; `include_self=True` — без этого условия.
  - `owner_id=None` (легаси-контекст тестов/eval/ingest): поведение как раньше (`SELECT *`), но с отсечением quarantine и (если `include_self=False`) self — старые тесты на seed self-model не ломаются, т.к. self-core `scope='global'`.
  - При `owner_id не None`: `(owner_id IS NULL AND filter scope) OR owner_id = %s` — с существующими частями про global/user/session.
- `MemoryStorage` — те же параметры и та же семантика фильтра.
- `KnowledgeGraph.__init__(..., include_self: bool = False, include_quarantine: bool = False)`; `reload()` передаёт параметры; `for_owner()` — `include_self=False` (обычный срез владельца), `for_session()` — наследует `include_self`/`include_quarantine`.
- `_is_edge_visible(edge)`: после проверки session добавить: quarantine → `include_quarantine`; self → `include_self`; зеркала видимы как обычные рёбра своего среза (они и лежат в нём).
- `KnowledgeGraph.add_node/add_edge`: проверка запрета прямой записи в general (см. 2.6).

### 2.5 Запрет записи в general и self-узлы-как-факты

- Новый класс исключения `ScopeViolationError(ValueError)` в `griga/graph/edge.py` (или `griga/graph/errors.py`; простое имя, импорт из `edge.py`).
- `KnowledgeGraph.add_edge/add_node` (при `owner_id is not None` или `session_id is not None`, т.е. пользовательский контекст): запрос `scope='global'` (колонка или metadata) разрешён только при `origin == 'system'` или `origin == 'promoted'` (сид self-core, сервис промоушена); иначе — `ScopeViolationError("direct write to general is forbidden; use quarantine/promotion")`.
- Пользовательский контекст без сессии (тесты/eval/легаси `KnowledgeGraph(storage)` с owner_id=None) сохраняет прежнее поведение, чтобы не ломать 1172 теста; запрет проверяется в пользовательском графе (`owner_id`/`session_id` заданы) и в `EdgeService`. Отдельный параметр `enforce_acl: bool = True` у `KnowledgeGraph`; легаси-фикстуры при необходимости могут `enforce_acl=False`, но DoD-тест ACL-03 идёт с дефолтом.
- `materialize._apply_scope` (при `session_id is not None`): non-user субъект без упоминания пользователя → **`SCOPE_QUARANTINE`** (вместо `SCOPE_GLOBAL`); если субъект/объект — пользователь/владение → user/session как сейчас; мировые факты вне сессии (`session_id=None`, ingest) — как раньше (`global`, `origin='user'`/`'legacy'`).
- Self-узлы как факты о мире: `Spreader._edge_allowed` уже отсекает `metadata.seed == "self_model"` (строка 471) — сохранить; дополнительно в генераторе/верификаторе добавить предикат `is_self_fact(edge/node)` (`source.node_type is NodeType.SELF` или `scope == 'self'`) и не использовать его в ветках ответа о мире; в self-ответах (`answer_self`, `tell_about_self`, ADR-043) self-core доступен как обычный global-слой.
- Визуализатор (`griga/visualization/server.py`) читает граф владельца; фильтры слоя наследуются от `KnowledgeGraph`; отдельной работы не планируем (кроме проверки, что quarantine/self не попадают в обычный snapshot).

---

## 3. Ответы по 12 вопросам подробно

### Вопрос 1. Артефакты и формат

- Все артефакты 0.2 — в `bug-reports/phase0-02/`. Машинные данные — JSON/CSV только со счётчиками, без имён пользователей, содержимого фраз, UUID узлов и строк БД (без ПДн):
  - `11-migration-dryrun.json` — вывод `migrate_0_2.py --dry-run` (счётчики по правилам, предупреждения).
  - `11-migration-apply.json` — вывод `--apply` и `--check` (счётчики до/после, sha256 бэкапа без содержимого).
- Бэкап БД — вне git: `%TEMP%\griga\backup-0.2\` (в манифесте фиксируется путь/размер/sha256).
- `12-acl-input.md` — вход для пользовательского ADR; сам ADR пишет пользователь.
- `13-dasha-requirements.md` — требования к сценариям; Даша пишет `21-dasha-scenarios.md` и `22-dasha-report.md`.
- `20-anton-report.md` — отчёт Антона: файлы/строки, DDL, путь бэкапа, dry-run/apply/check, результаты проверок, план коммитов, ограничения.

### Вопрос 2. `scope` для узлов: одномоментно vs dual-write

**Решение: одномоментная миграция; колонка — источник истины.** Dual-write «колонка + metadata.scope» как переходный режим не вводим.

Обоснование: (а) старых узлов `scope` в metadata нет вообще — dual-write для узлов бессмысленен; (б) для рёбер миграция SQL-скриптом переносит значение из `metadata->>'scope'` в колонку за один проход; (в) после миграции в колонке непустое значение у всех строк, fallback на metadata нужен только тестам, работающим в памяти с фикстурами `metadata={"scope": ...}`; (г) расхождение колонки и metadata становится неопасным, т.к. читается колонка; `metadata["scope"]` остаётся историческим снимком (не обновляется новыми путями, кроме materialize, который продолжает писать его для совместимости существующих тестов `test_m50_shared_scope.py` и др.).

Что менять:
- `schema.sql`: `ALTER TABLE nodes ADD COLUMN IF NOT EXISTS scope TEXT CHECK (...)`, `origin TEXT CHECK (...)`; то же для `edges`; колонка `scope` допускает `NULL` (до backfill), после миграции — все непустые (проверяет `--check`).
- `Edge/Node` — см. 2.3.
- `postgres.py` `save_node`/`save_edge`: включить `scope, origin` в INSERT/UPDATE; `save_edge` перевести с `ON CONFLICT (source_id, target_id, relation_type)` на `ON CONFLICT (id) DO UPDATE` (нужно для канона+зеркал; старый уникальный индекс `ux_edges_triple` заменяется scope-зависимыми частичными — детали в `11-schema-migration.md` §1). Дедупликация остаётся в `KnowledgeGraph.add_edge`/`EdgeService` (по triple+scope в памяти).
- `memory.py`: `save_node`/`save_edge` не меняются структурно (объекты уже несут scope/origin), заменить фильтры загрузки (2.4).

### Вопрос 3. Канон + зеркало: сервис записи и batch

**Модуль:** `griga/graph/edge_service.py`, **класс** `EdgeService`.

API (минимальный, стабильный для 0.2):
```python
class EdgeService:
    def __init__(self, graph: KnowledgeGraph, config: Config | None = None,
                 session_id: str | None = None) -> None: ...

    # Единая точка записи рёбер (делегирует графовым примитивам):
    def add_edge(self, edge: Edge, *, session_id: str | None = None) -> Edge: ...
    def update_weight(self, edge, weight: float) -> Edge: ...
    def confirm_edge(self, edge, *, turn=None, by="user", session_id=None) -> Edge: ...
    def negate_edge(self, edge, *, source=None, session_id=None) -> Edge: ...
    def retract_edge(self, edge, *, source=None, turn=None, session_id=None) -> Edge: ...
    def restore_edge(self, edge, *, source=None, turn=None, weight=None, by=None, session_id=None) -> Edge: ...
    def set_status(self, edge_id, status: str, *, source=None) -> Edge: ...

    # Канон + зеркало:
    def ensure_mirror(self, canonical: Edge, *, scope: str, owner_id=None) -> Edge: ...
    def sync_batch(self, changes: list[EdgeChange]) -> BatchResult: ...
    def reconcile_mirrors(self, *, limit: int = 500) -> BatchResult: ...

    # Промоушен/карантин:
    def quarantine_candidates(self, *, owner_id=None) -> list[Edge]: ...
    def promote(self, edge_id, *, promoter_id, source="cli:promote") -> Edge: ...
    def unpromote(self, edge_id, *, actor_id, source="cli:unpromote") -> Edge: ...
```

- `EdgeChange` (dataclass): `kind: "upsert"|"weight"|"status"|"delete"`, `edge: Edge`, `before: dict | None`, `after: dict | None`, `action: str`.
- `BatchResult`: `applied: list[uuid.UUID]`, `failed: list[dict]`, `retry: list[EdgeChange]`.
- **Канон:** ребро создаётся/живёт в слое владельца субъекта: `source = graph.nodes[edge.source_id]`; `canonical_scope = 'user'` если `source.owner_id` задан, иначе `'global'`/`'self'`/`'quarantine'` по слою источника (для self — если source NodeType.SELF/метаданные self). `EdgeService.add_edge` всегда проставляет `origin` по правилам (2.1/вопрос 6) и `scope` колонку. Если в пользовательском контексте запрошен global — переводит в `quarantine` (а не бросает), а прямой `KnowledgeGraph.add_edge` бросает `ScopeViolationError` (ACL-03).
- **Зеркало:** только по явному запросу среза (`ensure_mirror`/`promote`/`sync_batch`): строка с новым `id`, теми же `source_id/target_id/relation_type/weight`, `scope`/`owner_id` целевого среза, `metadata["mirror_of"] = str(canonical.id)`, `origin` копируется, `metadata["mirror_version"]` не нужен (0.2). Канон не меняет `mirror_of`. Создаётся только если факт нужен другому срезу (0.2: промоушен global-ребра при необходимости видимости в исходном user-срезе — не создаём; зеркало используется для self-факта, поднятого в self-срез из общего self-core? и для тестового сценария «канон в user, зеркало в session/global»). Правило 0.2: **зеркало не создаётся автоматически для каждого ребра** — только если вызывающий код явно передал целевой срез (см. DoD: «зеркало — только если факт нужен другому срезу»).
- **Встраивание в `PostgresStorage`:** `save_edges_batch(edges: list[Edge]) -> BatchResult`/`executemany` через `psycopg2.extras.execute_values` (или цикл `save_edge` при autocommit — для 0.2 цикл достаточен, `execute_values` быстрее); `load_all_edges` уже отдаёт `scope`/`origin`. `log_events_batch` не обязателен — `log_event` по одному, ошибки аудита не откатывают запись (DEBT-101, как сейчас).
- **Batch без транзакций (DEBT-101):** `sync_batch` применяет изменения последовательно: сначала канон (upsert), затем зеркала; каждое изменение идемпотентно (upsert по `id`, повтор не дублирует); при ошибке на элементе — фиксирует `failed`, продолжает остальные (или останавливает по `stop_on_error=True`), возвращает `retry`; после частичного сбоя `reconcile_mirrors`/повторный `sync_batch` доводит состояние. Это достаточно для 0.2: транзакции и атомарность audit+запись — блок 0.3 (DEBT-101), не тащим.
- **Кто вызывает сервис:**
  - `griga/learning/hebb.py:78` (`update_edge_weight`) → `EdgeService(self.graph, self.config).update_weight`.
  - `griga/learning/forgetting.py:58` и `griga/learning/supervised.py:57` → тем же сервисом (единый путь веса).
  - `griga/learning/reflection.py:315,452,517,692` (`update_edge_weight`, `add_edge`), + прямая `self.kg.storage.save_edge(edge)` на строке 457 → заменить на метод сервиса (не писать в storage в обход).
  - Ретракт/восстановление: `griga/perception/materialize.py:628,710,782` (`retract_edge`, `update_edge_weight`, `negate_edge`) и вызовы из `dialogue.py` — через `EdgeService` (в `Dialogue` создать `self.edge_service = EdgeService(self.graph, self.config, session_id=...)` или получать сервис графа; `graph.retract_edge` оставить примитивом для обратной совместимости тестов).
  - Добавление фактов: `materialize.py:470,482` (`graph.add_edge`) → `EdgeService.add_edge` при наличии сервиса; для минимизации риска в 0.2 допустимо: `apply_parse` получает опциональный `service=None`, при `service` — через него, иначе прежний путь; `Dialogue` всегда передаёт сервис.
  - `dialogue.py:596` (seed self-model) — остаётся прямым `graph.add_edge` с `origin='system'`/`scope='global'` (системный сид разрешён).
- **Дедупликация/рефлексия и `mirror_of`:** `is_mirror(edge)` / `canonical_edge_id` используются: (а) в `Reflection` при сборе рёбер и подсчёте изменений (зеркало не отдельный факт), (б) в `TrustPolicy.compute` (distinct owners считаются по канону и событиям, зеркала не добавляют владельцев), (в) в `Spreader`: зеркало может участвовать в достижимости своего среза, но факты/рабочая память дедуплицируются по `canonical_edge_id`. Тест ACL-05: после создания зеркала число канонических фактов и ответы не меняются.

### Вопрос 4. Промоушен: TrustPolicy/PromotionConfig, пороги, кто утверждает

`config.toml`:
```toml
[trust]
# 0.2: простая доверительная политика; полная модель — блок 0.8.
trust_threshold = 0.7
min_distinct_owners = 2
distinct_owner_weight = 0.5
conflict_penalty = 0.5

[promotion]
auto_promote = true
require_manual_confirm = false
# Признаки системного происхождения (origin='system') при записи/миграции.
system_sources = ["self_model", "azbuka", "synonyms", "seed"]
```
`griga/config.py`:
- `@dataclass(frozen=True) class TrustPolicy`: поля выше; валидация: `0 < distinct_owner_weight <= 1`, `0 < conflict_penalty <= 1`, `0 <= trust_threshold <= 1`, `min_distinct_owners >= 2` (иначе `ValueError`: один владелец не промоутится).
- `@dataclass(frozen=True) class PromotionConfig`: `auto_promote: bool`, `require_manual_confirm: bool`, `system_sources: tuple[str, ...]`.
- В `Config`: `trust: TrustPolicy = TrustPolicy()`, `promotion: PromotionConfig = PromotionConfig()`; `load_config` читает `[trust]`/`[promotion]`; `_validate` проверяет значения. Дефолты в `config.toml` и dataclass совпадают.

**Формула trust (0.2):** хранится в `edge.metadata["trust"]` (пересчитывается сервисом) и/или считается на лету:
- `distinct_owners` = число различных `owner_id` (валидных UUID пользователей), сделавших утверждение этого факта: из `metadata["contributors"]` (список UUID, дедупликация) и/или `graph_events` с `action='assert'`/`'quarantine_add'` по entity_id. Сессии и повторные подтверждения одного владельца **не** увеличивают `distinct_owners`.
- `trust = min(1.0, distinct_owner_weight * distinct_owners)` (при дефолтах: 1 владелец → 0.5, 2 → 1.0).
- Проверка конфликта: активное global-ребро с тем же subject+relation и другим объектом, либо negated/retracted того же триплета → `conflict = True`, `trust = round(trust * conflict_penalty, 6)`.
- Авто-промоушен разрешён, если: `origin not in {'system'}` (системные вне промоушена), `promotion.auto_promote` и не `require_manual_confirm`, `distinct_owners >= min_distinct_owners`, `trust >= trust_threshold`, `conflict == False`, оба узла не личные (`owner_id IS NULL` у концов или оба глобальные; иначе — отказ персонального ребра), `scope == 'quarantine'`. Успешный промоушен: `scope='global'`, `owner_id=NULL`, `origin='promoted'`, metadata: `promoted_from='quarantine'`, `promoted_by` (uuid инициатора; для авто — `'system'`), `promoted_at` (ISO UTC), `session_id` (если ручной), `trust`, `contributors` сохраняются в обезличенном виде? — contributors UUID остаются в metadata канона (аудит; не ПДн — UUID), но при анонимизации личного опыта список очищается/хешируется? Решение: contributors остаются только как UUID (без имён), это техническая аудит-информация; при промоушене личного опыта канон создаётся заново между глобальными узлами, contributors не переносятся, ставится `anonymized=True`.
- **Ручной promote/unpromote:** CLI `griga promote <edge_id>` / `griga unpromote <edge_id>` в `griga/interfaces/cli.py` (новые команды в `choices` — `promote`, `unpromote`; `--user` задаёт профиль-инициатор; `--reason` опционально). Кто утверждает: **владелец профиля (локальный CLI)**; для `promote` профиль должен быть в `contributors` ребра или совпадать с автором утверждения (иначе rc=2 и отказ); `unpromote` — тот же профиль или `promoted_by`/администратор БД (флаг `--admin`); системные (`origin='system'`) и не-`promoted` рёбра unpromote запрещён. В мультипользовательском развёртывании роль «админ» появится в 0.4/0.8; сейчас локальный CLI = доверенный оператор.
- Аудит: `graph_events` action `promote`/`unpromote`, `source='cli:promote'`/`'cli:unpromote'`, `owner_id=promoter_id`, `scope='global'`, `before`/`after` содержат `scope`, `origin`, `promoted_*`, `trust` (без сырых фраз). Дополнительно `graph_events` action `trust_penalty` при конфликте.
- **Анонимизация личного опыта:** если ребро/узлы персональные (owner_id не NULL или среди концов есть USER/SELF-личный узел), авто-промоушен запрещён; ручной промоушен допускается только если оба конца — глобальные/карантинные концепты; метаданные чистятся до белого списка: `relation_type`, `label`, `weight`, `status`, `origin='promoted'`, `promoted_from`, `promoted_by`, `promoted_at`, `anonymized=True`. Удаляются: `source` (сырая фраза пользователя), `session_id`, `asserted_by`, `user_id`, `owner_id`, `retracted_by`, `negated_by`, `mirror_of` (пересоздаётся при необходимости), текстовые `label`-фразы личного опыта? — `label` оставляем только если он не содержит стоп-слов и не равен сырой фразе; для 0.2: `label` разрешён из whitelist RelationType.label_ru, иначе очищается. Полная анонимизация агрегатов — 0.7 (не делаем).

### Вопрос 5. Карантин: фильтрация, видимость, рефлексия

- Запись: `EdgeService.add_edge`/`materialize._apply_scope` — если пользователь (сессия/владелец) утверждает «мировой» факт (субъект не пользователь и нет владения), ребро и его новые узлы получают `scope='quarantine'`, `owner_id=NULL`, `origin='user'`; метаданные `contributors=[owner_id]`, `session_id` не сохраняется в каноне? (для аудита — `graph_events.session_id/owner_id`, в metadata карантина `contributors`). Если такой триплет уже есть в карантине — upsert: добавить владельца в `contributors` (дедуп), пересчитать `trust`, увеличить `assertion_count`.
- Чтение: `load_all_nodes/edges(include_quarantine=False)` — исключён; `KnowledgeGraph._is_edge_visible` — `False` для quarantine; `Spreader._edge_allowed` — явный `False` (до проверки shared); `get_node`/`find_node` не видят, т.к. узлы не загружены.
- Кто видит: только `EdgeService.quarantine_candidates()` / `promote`/`unpromote` / CLI / скрипт миграции / аудит в `graph_events` и SQL-отчётах. Визуализатор и обычный чат — нет.
- Рефлексия: читает только срез эпизода/владельца (user/global/session); карантин не читает; при создании «обобщённых» фактов пишет их через `EdgeService.add_edge` — они уходят в quarantine, если претендуют на мировые; рефлексия не считает их фактами о мире до промоушена.
- Тесты ACL: quarantine не виден ни одному пользователю (включая автора) в обычном срезе; виден только с `include_quarantine=True`.

### Вопрос 6. `origin` для существующих global

- Значения и константы: см. 2.1. `origin` — отдельно от `source` (source остаётся свободной строкой: фраза/документ/azbuka).
- Парсер/materialize ставит origin при записи: системные сиды/азбука/синонимы → `system`; пользовательские утверждения → `user`; отражение/вывод → `inferred`; промоушен → `promoted`; ingest/неизвестно → `legacy` (или `user` для ingest-документа; фиксируем `legacy` для ingest, чтобы не путать с личным опытом).
- **Как определяется seed/systems при миграции:** предикат `is_system_origin(node/edge, promotion_cfg)`:
  - `metadata.get("seed") == "self_model"`; или
  - `metadata.get("seed") in system_sources` (например `"azbuka"`, `"seed"`); или
  - `bool(metadata.get("azbuka"))`; или
  - `str(metadata.get("source") or "") in system_sources` (включая `"azbuka"`, `"synonyms"`; `AZBUKA_SOURCE = "azbuka"` в `griga/graph/azbuka.py:23`).
  Если `seed` нет, но факт из азбуки/синонимов — срабатывают метки `azbuka`/`source="azbuka"/"synonyms"` → `origin='system'`. Если ничего из этого нет — `legacy`.
- Существующие global без origin: `origin = 'system'` при срабатывании предиката, иначе `legacy`. `legacy` **не** основание авто-промоушена и не означает «проверено».
- Существующие shared с известным происхождением: `metadata.source` непустой/`asserted_by`/`seed`/`azbuka` → `scope='global'`, `origin='system'` при системном предикате, иначе `legacy`; без признаков происхождения → `scope='quarantine'`, `origin='legacy'`.

### Вопрос 7. `graph_events` backfill и NULL

- DDL: `ALTER TABLE graph_events ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES users(id) ON DELETE SET NULL;` и `ADD COLUMN IF NOT EXISTS scope TEXT;`; индексы `(owner_id, created_at DESC)`, `(scope)`. `PostgresStorage.log_event(..., owner_id=None, scope=None)` — новые опциональные параметры; `KnowledgeGraph._audit` передаёт `self.owner_id` и scope сущности; `MemoryStorage.log_event` — те же поля в словаре события.
- Backfill (подробные SQL — в `11-schema-migration.md` §3): для каждой строки берём `snap = COALESCE(after, before)`; `owner_id` заполняется, если в `snap` есть валидный UUID `owner_id` и (если есть и `before`, и `after`) значения совпадают; `scope` — если в `snap->'metadata'->>'scope'` или `snap->>'scope'` допустимое значение и не конфликтует между before/after. Условия «однозначен» не выполнены → NULL.
- NULL: только «до миграции / неизвестно». Это **не** «глобальный владелец» и не владелец: `owner_id IS NULL` не участвует в подсчёте distinct owners, не показывается как чей-либо инцидент, при фильтрации `owner_id = X` не попадает; CLI `history` печатает `—`. Тест: строка с NULL не увеличивает trust и не видна в выборке владельца.

### Вопрос 8. Верификатор: второй граф или провайдер

**Решение: провайдер `SelfFactsProvider` дешевле.** Второй `KnowledgeGraph(include_self=True)` грузит весь граф ещё раз (DEBT-104: граф целиком в памяти; удвоение памяти и времени загрузки на каждый self-ход). Провайдер:
- новый файл `griga/graph/self_view.py`:
  ```python
  class SelfFactsProvider:
      def __init__(self, graph: KnowledgeGraph) -> None: ...
      def facts_for(self, owner_id=None) -> list[Statement]  # или list[Edge]
      def refresh(self) -> None: ...
      def is_enabled(self) -> bool: ...
  ```
  Читает `graph.storage.load_all_edges(graph.owner_id, include_self=True, include_global=False)` (только self-слой) + self-core (`origin='system'`, `scope='global'`) из основного графа; кэширует на ход; обновляется после записи. Память — только self-рёбра.
- `griga/speech/verifier.py`: в `__init__` добавить `self_provider: SelfFactsProvider | None = None`; в методе проверки (там, где формируются `allowed` факты и `parents`/`_self_classes`) при `self._is_self_intent(intent)` и наличии провайдера добавлять факты провайдера к `allowed`; в обычных интентах провайдер не вызывается.
- `griga/dialogue.py`: при self-интенте (список self-интентов уже есть в `Verifier._is_self_intent` / строки 83,85) включать self-путь: передавать провайдер в `Verifier`, а для realizer — `include_self=True` **только** в self-сессии: либо отдельный ленивый `KnowledgeGraph(storage, owner_id, include_self=True)` создаваемый на self-ход, либо генератор получает `self_provider`. Выбор: **провайдер для верификатора; для realizer — `include_self=True` только в self-ветке (ленивый граф на ход с закрытием/переиспользованием в рамках хода)**. В обычной пользовательской сессии `include_self=False` — self-факты не участвуют в выводе и не выдают себя за мир (ACL-04).
- `answer_self`/ADR-043 в обычной сессии работают через self-core (`scope='global'`, `origin='system'`), поэтому не требуют `include_self=True`; динамические self-факты (`scope='self'`) — только self-путь.
- Проверка памяти: тест сравнивает, что при обычном ходе `SelfFactsProvider.facts_for` не вызывается и в `graph.nodes` нет self-узлов (если граф пользователя загружен с `include_self=False`).

### Вопрос 9. Тесты на отказы: кто, формат, «зелёный»

- **Стёпа:** спецификация тестов и ID (`12-acl-input.md`, `13-dasha-requirements.md`), ожидаемые сообщения об ошибках.
- **Антон:** pytest. Файлы:
  - `tests/test_0_2_acl.py` — ACL-01…ACL-10 (включая 5 обязательных);
  - `tests/test_0_2_scope_origin.py` — миграция/загрузка слоёв, origin, shared→quarantine/global;
  - `tests/test_0_2_promotion.py` — trust, авто/ручной промоушен, unpromote, graph_events, анонимизация;
  - `tests/test_0_2_canon_mirror.py` — EdgeService, mirror_of, sync_batch, рефлексия не считает зеркало фактом;
  - `tests/test_0_2_self_path.py` — self-core, self-срез, провайдер, верификатор/realizer self-путь, DEBT-257/259;
  - `tests/test_0_2_migration.py` — dry-run правила/идемпотентность на временной SQLite? нет — на `MemoryStorage`-эквиваленте/чистых функциях + Postgres-тест (skip при отсутствии DSN, как существующие `test_graph_postgres.py`).
- **Формат:** функция `def test_acl_01_a_does_not_see_b(...)`; в docstring первая строка — ID и формулировка отказа из `12-acl-input.md`; без сетевых вызовов; используют `MemoryStorage` и, где помечено `[pg]`, `PostgresStorage` (skip если БД недоступна по образцу `test_graph_postgres.py`). Тесты на разрешения тоже нужны (короткие позитивные: A видит свою запись; B видит global; self-core виден в обычной сессии).
- **Даша:** формальные сценарии ТС-01…ТС-10 в `21-dasha-scenarios.md` (входы, шаги, ожидания, доказательства) и фактический прогон в `22-dasha-report.md` (ТС | PASS/FAIL | факт | доказательство); изоляцию проверяет только на временных пользователях/хранилищах, профиль «Даша» не засоряет.
- **«Зелёный» результат 0.2:** (1) полный `pytest -q -o addopts=` — 0 failed (число passed зафиксировать; базовое 1172 passed, 6 skipped + новые); (2) все 5 обязательных отказных тестов проходят в Memory и помеченные `[pg]` — в Postgres; (3) 25 реплик: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed`, `allowed=True` на всех 25, контрольные утверждения baseline выполнены; расхождение `response_sha256` — WARN с объяснением, не молча (ожидается 0 расхождений, т.к. self-core сохраняет ответы); (4) `pyflakes griga` без новых ошибок (остаются только известные 3 unused import); (5) все `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) — OK; (6) миграция: dry-run без ошибок, apply идемпотентен, `--check` OK, данные «Даша» 14 узлов/4 ребра не изменились.

### Вопрос 10. Миграция: dry-run, бэкап, кто запускает

- Скрипт `scripts/migrate_0_2.py` (подробно — `11-schema-migration.md`):
  - `--dry-run` (по умолчанию): только SELECT; печатает JSON: `nodes_total`, `edges_total`, `events_total`, `planned`: `{self_scope, self_core_global, shared_to_global, shared_to_quarantine, origin_system, origin_legacy, scope_null_keep}`, `warnings`, `duplicates`; ничего не пишет.
  - `--backup`: `pg_dump` или JSON-дамп в `%TEMP%\griga\backup-0.2\`; `--apply` без бэкапа запрещён (или требует `--i-have-backup`).
  - `--apply`: выполняет backfill идемпотентно (только строки, где `scope IS NULL`/`origin IS NULL` или `metadata.scope='shared'` ещё не перенесён), затем удаляет/конвертирует shared, создаёт финальные частичные индексы/ограничения (см. 11 §4). Фиксирует `11-migration-apply.json` (счётчики до/после, без ПДн).
  - `--check`: проверяет инварианты (все scope/origin не NULL, нет scope='shared', нет quarantine в обычных выборках, счётчики пользователей/«Даши» 14/4, дубликаты, `graph_events` NULL допустимы).
- **Бэкап:** `pg_dump -Fc -f ...\0.2-<ts>.dump` (или plain SQL `-Fp`); если `pg_dump` недоступен — скрипт делает JSON-дамп таблиц `users, nodes, edges, graph_events` в тот же каталог. Манифест `manifest.json`: дата/время, DSN без пароля (только host/db), размер, sha256 файлов, счётчики строк. Каталог вне git; в отчёте — путь и sha256.
- **Кто запускает:** Антон (единственный исполнитель миграции); Даша проверяет результат по артефактам/сценариям, но сама миграцию не запускает (или запускает `--dry-run`/`--check` при приёмке). Перед `--apply` — обязательный dry-run и просмотр `warnings`.
- **Регрессия:** после миграции — `pytest tests/test_m45_dialog_regression.py -o addopts= -q` (9 passed) и `capture_regression_baseline.py --check` (`CHECK OK`); baseline-файл не перегенерировать. Сравнение 25 реплик с `14-regression-baseline.json`: `allowed=True` на всех, контрольные утверждения, хеши — по критерию baseline (расхождение хеша при `allowed=True` — WARN, разбирается в отчёте; FAIL при `allowed=False`/провале утверждения).

### Вопрос 11. Срок 3–5 дней и что урезаем

**Реалистично 5 рабочих дней** (Антон full-time; Даша параллельно готовит сценарии, приёмка на 5-й день). План по дням (раздел 5, задачи P0…P8). Если затягивается:
- **Урезаем (не влияет на DoD):** JSONB-индекс (в 0.2 не делаем вообще; только btree по колонкам); полный прогон eval/regression на Postgres (только smoke `test_graph_postgres` + Memory); расширенные зеркала (оставляем `EdgeService.ensure_mirror/sync_batch` + 2 сценария: канон в user + зеркало в целевом срезе, mirror_of не факт); полную анонимизацию агрегатов (0.7) и полную trust-модель (0.8); ручной рефакторинг всех вызовов за пределами перечисленных (остальное — через сервис-обёртку); DEBT-260 вторая часть («тон беседы»).
- **Не урезаем:** DoD-чек-лист, 5 обязательных отказных тестов, self-core/self-слой и DEBT-257, `scope`/`origin` колонки + CHECK + 3 композитных индекса, `graph_events.owner_id/scope` + backfill, карантин + trust + CLI promote/unpromote + graph_events, верификатор self-путь, бэкап + dry-run + `--check`, 25 реплик не хуже baseline, неизменность подграфа «Даша» (14 узлов/4 ребра).
- Если к концу 4-го дня не готовы P1–P3 — лид/архитектор фиксируют сокращение по списку «урезаем» и перенос остатка в отчёт; молча DoD не сокращаем.

### Вопрос 12. Синхронизация с 0.1

Ответ в разделе 1: все 6 пунктов pre0.2 закрыты коммитами `e63d7bd`, `9faa9b5`, `2883571`, `d26d214`, `e2c248b`; входные артефакты 0.1 прочитаны; блокеров нет; DEBT-257/259/260 учтены (257 — DoD, 259 — задача P7.3, 260 — минимальная часть P7.4 + открытый вопрос).

---

## 4. DDL и правила миграции (кратко; полностью — `11-schema-migration.md`)

1. **Аддитивные колонки:** `nodes.scope TEXT`, `nodes.origin TEXT`, `edges.scope TEXT`, `edges.origin TEXT`, `graph_events.owner_id UUID REFERENCES users(id) ON DELETE SET NULL`, `graph_events.scope TEXT`; все `ADD COLUMN IF NOT EXISTS`; CHECK на допустимые значения (NULL пропускается до backfill):
   - nodes.scope ∈ `('global','user','self','quarantine')`;
   - edges.scope ∈ `('global','user','session','self','quarantine')` (`shared` в CHECK не входит — после миграции его быть не должно);
   - origin ∈ `('system','legacy','user','promoted','inferred')`.
2. **Индексы:** `idx_nodes_owner_type (owner_id, type)`, `idx_nodes_owner_scope (owner_id, scope)`, `idx_edges_owner_scope (owner_id, scope)`, `idx_edges_owner_relation (owner_id, relation_type)` (+ существующие); `idx_graph_events_owner (owner_id, created_at DESC)`, `idx_graph_events_scope (scope)`. JSONB-индекс — не в 0.2.
3. **Уникальность под канон+зеркало:** снять `ux_edges_triple`, заменить scope-зависимыми частичными уникальными индексами (`ux_edges_global_triple`, `ux_edges_user_triple`, `ux_edges_self_triple`, `ux_edges_quarantine_triple`; session — прикладная дедупликация); узлы: `ux_nodes_global_name_type` — условие `AND (scope='global' OR scope IS NULL)`, добавить `ux_nodes_self_name_type`, `ux_nodes_quarantine_name_type`, `ux_nodes_user_name_type` оставить. Подробно — `11-schema-migration.md` §1.
4. **Правила данных:** self-model seed → self-core (`scope='global'`, `origin='system'`, всегда видим) + динамические self-рёбра (`scope='self'`); `metadata.scope` → колонка; shared без происхождения → quarantine, с происхождением → global; origin: системный предикат → `system`, иначе `legacy`; узлы пользователей → `user`; graph_events — частичный backfill, NULL = «неизвестно».

---

## 5. Задачи Антону (пошагово, с зависимостями)

Работать в `foundation`, коммиты **не делать** (только `git diff`/`git status`; коммиты и пуш — лид после приёмки Даши). Новые файлы/изменения — только по списку. Проверки запускать после каждого этапа.

### P0. Подготовка (0.5 дня)
- Прочитать `10-stepa-plan.md`, `11-schema-migration.md`, `12-acl-input.md`, `13-dasha-requirements.md`.
- Снять исходное состояние: `git status --porcelain`, `git rev-parse HEAD` (`e2c248b`), числа: `pytest -q -o addopts=` (базово 1172 passed, 6 skipped), `pytest tests/test_m45_dialog_regression.py -o addopts= -q` (9 passed), `capture_regression_baseline.py --check` (CHECK OK).
- Проверить доступность БД для миграции (без чтения `.env` в чат): запустить `scripts/migrate_0_2.py --dry-run` после P1 или SQL-разведку; зафиксировать счётчики до миграции (узлы/рёбра/пользователи/«Даша» 14/4).

### P1. Схема и миграция (1 день; зависит от P0)
Файлы:
- `griga/storage/schema.sql` — DDL из `11-schema-migration.md` §1 (колонки, CHECK, индексы, замена уникальных индексов; всё идемпотентно `IF NOT EXISTS`/`DROP ... IF EXISTS`).
- `griga/storage/postgres.py` — `save_node`/`save_edge` с `scope, origin`; `save_edge` `ON CONFLICT (id)`; `save_edges_batch`; `load_all_nodes/edges` параметры `include_self`, `include_quarantine`; `log_event(..., owner_id, scope)`; `load_events` — owner/scope в выдаче.
- `griga/storage/memory.py` — фильтры загрузки, `log_event(..., owner_id, scope)`, поля в событии.
- `griga/graph/node.py`, `griga/graph/edge.py` — поля `scope`, `origin`, `effective_scope`, `is_mirror`, `canonical_edge_id`, константы `SCOPE_SELF`, `SCOPE_QUARANTINE`, `ORIGIN_*`, `ScopeViolationError`.
- `scripts/migrate_0_2.py` — новый: `--dry-run`/`--apply`/`--check`/`--backup`; правила §3 из `11-schema-migration.md`; отчёты `11-migration-dryrun.json`/`11-migration-apply.json` (только счётчики).
- `tests/test_0_2_migration.py` — юнит-тесты правил (на чистых функциях/памяти) + `[pg]` dry-run/идемпотентность.
Проверки: `pytest tests/test_graph_postgres.py tests/test_memory.py tests/test_0_2_migration.py -o addopts= -q`; `pytest tests/test_m45_dialog_regression.py -o addopts= -q`; `pyflakes griga scripts`.
Важно: `schema.sql` применяется `PostgresStorage.init_schema()`; порядок DDL в файле: колонки → замены индексов → CHECK (CHECK в `ADD COLUMN` допустим: у новых колонок NULL у всех старых строк; для `scope` старого столбца нет — ок).

### P2. Разграничение слоёв и ACL (1 день; зависит от P1)
- `griga/graph/graph.py`: `include_self`/`include_quarantine` в `__init__`/`reload`/`for_owner`/`for_session`; `_is_edge_visible`; запрет записи в general (`ScopeViolationError`) + `enforce_acl`; helpers слоёв.
- `griga/perception/materialize.py`: `_apply_scope` → quarantine для мировых фактов из пользовательской сессии; origin при записи; `apply_parse(..., service=None)`.
- `griga/thinking/spreader.py`: `_edge_allowed` — quarantine False, self только при include_self (через graph), shared только чтение старых, зеркало участвует в достижимости, но дедуп по canonical id (если нужно — helper в graph).
- `griga/visualization/server.py` — проверить, что срезы не показывают quarantine/self (минимальная правка, если нужно).
- `tests/test_0_2_acl.py`, `tests/test_0_2_scope_origin.py` — ACL-01…ACL-10, origin/shared/слои.
Проверки: `pytest tests/test_0_2_acl.py tests/test_0_2_scope_origin.py tests/test_m50_shared_scope.py tests/test_m50_personal_subgraph.py -o addopts= -q`.

### P3. `EdgeService`: канон + зеркало (0.5–1 день; зависит от P2)
- `griga/graph/edge_service.py` — `EdgeService`, `EdgeChange`, `BatchResult`; `add_edge/update_weight/confirm/negate/retract/restore/set_status`, `ensure_mirror`, `sync_batch`, `reconcile_mirrors`.
- Вызовы: `hebb.py`, `forgetting.py`, `supervised.py`, `reflection.py` (строки 315,452,457,517,692), `materialize.py` (470,482,628,710,782), `dialogue.py` (создание сервиса, retraction-путь, seed остаётся системным).
- `tests/test_0_2_canon_mirror.py`.
Проверки: `pytest tests/test_0_2_canon_mirror.py tests/test_learning.py tests/test_m45_dialog_regression.py -o addopts= -q`.

### P4. Config, trust, карантин, промоушен, CLI (0.5–1 день; зависит от P3)
- `config.toml` — секции `[trust]`, `[promotion]`.
- `griga/config.py` — `TrustPolicy`, `PromotionConfig`, парсинг/валидация.
- `griga/graph/edge_service.py` — `promote/unpromote/quarantine_candidates`, trust-расчёт, анонимизация, `graph_events` promote/unpromote/trust_penalty.
- `griga/interfaces/cli.py` — команды `promote`, `unpromote` (choices, парсер, `--user`, `--reason`, `--admin`), вывод и коды возврата.
- `tests/test_0_2_promotion.py`.
Проверки: `pytest tests/test_0_2_promotion.py tests/test_config.py tests/test_cli.py -o addopts= -q` (если такие тесты есть; иначе `pytest -q`).

### P5. Self-слой и верификатор (0.5 дня; зависит от P2/P4)
- `griga/graph/self_view.py` — `SelfFactsProvider`.
- `griga/dialogue.py` — self-core всегда видим (сид self-core `scope='global'`, `origin='system'`; проверить `_seed_self_model`: проставить origin/scope; динамические self-факты → `scope='self'`), self-сессия/self-интент — провайдер для верификатора и `include_self=True` только в self-ветке.
- `griga/speech/verifier.py` — `self_provider`, self-ветка `allowed`/`parents`/`_self_classes`.
- `griga/speech/generator.py` — self-факты не выдаются за факты о мире; DEBT-259: все CAN/CANNOT в `answer_self` (строки 934–950) + группировка/перечисление.
- `tests/test_0_2_self_path.py` — ACL-04, self-core, DEBT-257/259, провайдер не вызывается в обычном ходе.
Проверки: `pytest tests/test_0_2_self_path.py tests/test_m43_seed_self_model.py tests/test_m45_dialog_regression.py -o addopts= -q`.

### P6. Миграция БД (0.5 дня; зависит от P1/P4; выполнять на рабочей БД только после P1–P5 зелёных)
1. `scripts/migrate_0_2.py --backup` → бэкап в `%TEMP%\griga\backup-0.2\`, проверить manifest/sha256/размер.
2. `--dry-run` → сохранить `11-migration-dryrun.json`, просмотреть warnings/duplicates; при конфликтах — остановиться и сообщить лиду.
3. `--apply` → `11-migration-apply.json`.
4. `--check` → OK; проверить 14 узлов / 4 ребра «Даша»; счётчики users/nodes/edges/graph_events до=после (кроме новых колонок).
5. `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK; полный `pytest -q -o addopts=`.

### P7. Доработки self-model и финал (0.5 дня; зависит от P5)
- P7.1 `DEBT-260` минимальная часть: в `Dialogue._reflection_seeds`/`Reflection` учитывать факты того же диалога при наличии событий; тест.
- P7.2 Проверки `--check` всех скриптов 0.1: `map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check`, `capture_regression_baseline.py --check`.
- P7.3 `pyflakes griga`; `git diff --stat`; отчёт `20-anton-report.md` со списком файлов, результатов, планом коммитов и открытыми вопросами.

### P8. Передача Даше и лиду
- Убедиться, что отчёт `20-anton-report.md` содержит: изменённые файлы/строки, DDL, путь/размер/sha256 бэкапа, dry-run/apply/check, результаты всех проверок, план коммитов, ограничения.
- Ничего не коммитить и не пушить.

### Предлагаемые формулировки коммитов (для лида после приёмки)
1. `feat(storage): add scope/origin columns, graph_events owner/scope and 0.2 indexes`
2. `feat(graph): scope-aware loading, quarantine/self filters and ACL write guard`
3. `feat(graph): EdgeService canonical/mirror writes and batch sync`
4. `feat(config): TrustPolicy and PromotionConfig for quarantine promotion`
5. `feat(cli): promote/unpromote quarantine edges with graph_events audit`
6. `feat(speech): verifier self-path and self-core answers (DEBT-257, DEBT-259)`
7. `feat(migration): scripts/migrate_0_2.py dry-run/apply/check with backup`
8. `test(0.2): ACL refusal tests, scope/origin, promotion, canon/mirror, self-path`
9. `docs(phase0.2): architect plan, schema migration and ACL input` (мои файлы, коммитит лид)
10. `docs(phase0.2): anton report and migration outputs`

Пуш — только `origin foundation` (без `--forces`/`--tags`), `main`/`origin/main` = `985463a`.

### Обязательные проверки Антона (итоговый список)
```powershell
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py --check
.\.venv\Scripts\python.exe -m pyflakes griga scripts
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --dry-run
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --check
git status --porcelain
```
Ожидаемо: 0 failed; 9 passed; CHECK OK ×4; pyflakes — только известные 3 unused import (новых нет); миграция — OK; в `git status` нет лишних/запрещённых файлов.

---

## 6. Требования к сценариям Даши (ТС-01…ТС-10)

Полные требования — `13-dasha-requirements.md`; кратко (Даша оформляет `21-dasha-scenarios.md`, прогон — `22-dasha-report.md`):
- **ТС-01 self-слой:** self-core always-visible (`origin='system'`), динамические self-рёбра `scope='self'`; `answer_self`/ADR-043 работают в пользовательской сессии; DEBT-257 закрыт по сути.
- **ТС-02 канон + зеркало:** канон в слое владельца субъекта; `mirror_of` ставит только `EdgeService`; batch-синхронизация идемпотентна; рефлексия/дедупликация не считают зеркало отдельным фактом.
- **ТС-03 shared и origin:** shared без origin → quarantine, с происхождением → global; `origin` проставлен у новых записей; существующие global по seed/азбуке/синонимам → `system`, остальные → `legacy`; новые `SCOPE_SHARED` не пишутся.
- **ТС-04 graph_events + индексы:** `owner_id`/`scope` в `graph_events`; аддитивная миграция; частичный backfill; NULL не владелец; колонки `scope` с CHECK; индексы `(owner_id, type)`, `(owner_id, scope)`, `(owner_id, relation_type)` существуют.
- **ТС-05 карантин + trust + промоушен:** `scope='quarantine'` не виден в обычном срезе; авто-промоушен при trust ≥ порога, `distinct_owners >= 2`, без конфликта; системные вне промоушена; один владелец не промоутится; CLI `promote`/`unpromote`; `graph_events` action=promote/unpromote; анонимизация личного опыта / отказ личного ребра.
- **ТС-06 матрица ACL (вход):** таблица правил (`12-acl-input.md`) согласована с поведением; отказные тесты зелёные; ADR пишет пользователь.
- **ТС-07 верификатор self-путь:** провайдер `SelfFactsProvider`; `include_self=True` только в self-сессии; в пользовательской сессии self-факты не выдают себя за мир.
- **ТС-08 миграция:** бэкап + dry-run; self-model → self/self-core; shared → global/quarantine; origin по seed/системным меткам; регрессия 25 реплик не хуже baseline; подграф «Даша» — 14 узлов, 4 ребра (не изменился).
- **ТС-09 тесты на отказы (5 обязательных):** A не видит B; активация не тянет из `user:{other}`; прямая запись в general запрещена; self-узел не выводится как факт о мире; `mirror_of` не считается отдельным фактом. Плюс ACL-06…ACL-10 из `12-acl-input.md`.
- **ТС-10 регрессия и гигиена:** полный pytest, 25 реплик 9 passed, pyflakes, `--check` скриптов 0.1; `git diff` — только утверждённые изменения; `main`/`origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` и личный untracked txt не в индексе; `.env` не читался.

---

## 7. Риски и открытые вопросы

| Риск | Митигация |
|---|---|
| Миграция без отката / порча данных «Даши» | Бэкап (pg_dump/JSON) вне git + `--dry-run` + `--check`; идемпотентный `--apply`; счётчики 14/4 до=после; повторы только по `scope IS NULL`/shared. |
| Замена `ux_edges_triple` на частичные индексы ломает дедупликацию | `save_edge` `ON CONFLICT (id)` + дедуп в `KnowledgeGraph.add_edge`/`EdgeService`; существующие `test_graph_postgres.py` прогнать; если `[pg]` тесты недоступны — проверить SQL вручную на временной БД. |
| Регрессия 25 реплик из-за ухода self-фактов из global | Self-core (весь seed=`self_model`) остаётся `scope='global'`, `origin='system'`, always-visible; `Spreader` по-прежнему отсекает seed self_model; ожидается 0 расхождений хешей. |
| Утечка карантина/self в обычный ответ | Явные `False` в `_is_edge_visible` и `Spreader._edge_allowed`; ACL-04/ACL-06; проверка snapshot визуализатора. |
| Персональные данные в промоушене/аудите/отчётах | Анонимизация (whitelist metadata), отказ для личных рёбер, `graph_events` без сырых фраз в отчётах; JSON-отчёты только со счётчиками. |
| `ENABLE`/запрет записи в general ломает легаси-тесты | `enforce_acl` включается при `owner_id`/`session_id`; легаси-контекст `KnowledgeGraph(storage)` без владельца сохраняет поведение; ACL-03 проверяет пользовательский граф. |
| Срок 3–5 дней | 5 дней с параллельной работой Даши; список «урезаем» (вопрос 11); ежедневный статус лиду при отставании. |
| DEBT-260 «тон беседы» неясен | В 0.2 — только баланс событий/фактов; вторая часть — открытый вопрос лиду, не блокирует DoD. |
| Memory-тесты с фикстурами `metadata.scope` | `effective_scope` читает metadata при пустой колонке; `SCOPE_SHARED` остаётся читаемым; `test_m50_*` не переписываются (кроме явных изменений семантики, согласованных с архитектором). |

**Открытые вопросы (лиду/пользователю):**
1. ADR по ACL пишет пользователь — вход `12-acl-input.md`; нужно подтверждение по manual promote (владелец профиля-контрибьютор vs админ) — в плане зафиксирован владелец профиля-контрибьютор, `--admin` как локальный оператор.
2. Судьба `SCOPE_SHARED` в коде после 0.2: оставить константу только для чтения или удалить в 0.9 (предложение — оставить до 0.9, CHECK её не допускает).
3. DEBT-260 вторая часть («тон беседы не сохраняется»): закрывать в 0.2 или оставить в реестре как частично закрытый (P3, вне DoD).
4. Нужен ли `include_self=True` для динамических self-фактов в обычной пользовательской сессии при явном вопросе «что ты думаешь о себе?» — сейчас только self-интенты (ADR-043) и self-core; self-факты вне self-ветки не подмешиваются.

---

## 8. Definition of Done — чек-лист 0.2

- [ ] self — явный слой: self-core always-visible (`scope='global'`, `origin='system'`), динамические self-рёбра `scope='self'`; DEBT-257 закрыт по сути (тест + отчёт).
- [ ] Межграфовые рёбра: канон + зеркало; `mirror_of` ставит только `EdgeService`; `sync_batch` идемпотентен без транзакций (DEBT-101 не тащим).
- [ ] shared выкинут: миграция shared → global/quarantine; новые `shared` не пишутся; `origin` введён и проставлен; существующие global: seed/системные метки → `system`, остальные → `legacy`.
- [ ] `graph_events` с `owner_id` + `scope`; миграция аддитивная; частичный backfill; NULL = «неизвестно».
- [ ] Индексы: колонка `scope` (CHECK) на nodes/edges; `origin` (CHECK); `(owner_id, type)`, `(owner_id, scope)`, `(owner_id, relation_type)`; `graph_events` индексы.
- [ ] Матрица ACL в ADR (пишет пользователь) + вход `12-acl-input.md`; отказные тесты зелёные.
- [ ] Карантин + trust + промоушен (гибрид, политика в `config.toml`) работают; ручной `promote`/`unpromote`; `graph_events action=promote/unpromote`; анонимизация/отказ личного.
- [ ] Верификатор с отдельным self-путём (`SelfFactsProvider`); realizer — `include_self=True` только в self-сессии.
- [ ] Миграция: бэкап + dry-run + apply + check; данные «Даша» 14 узлов / 4 ребра; регрессия 25 реплик не хуже baseline (`14-regression-baseline.json`).
- [ ] Тесты на отказы: A не видит B; активация не тянет из `user:{other}`; запись в general запрещена; self-узел не выводится как факт о мире; `mirror_of` не считается отдельным фактом (ACL-01…ACL-05 + ACL-06…ACL-10).
- [ ] DEBT-259 закрыт по сути (все CAN/CANNOT в answer_self); DEBT-260 — минимальная часть + решение по остатку.
- [ ] Полный `pytest -q -o addopts=` — 0 failed (число зафиксировано); `pyflakes griga` без новых; все `--check` 0.1 — OK.
- [ ] Отчёты: `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`; `main`/`origin/main` не тронуты; `.env` не читался; 17 удалённых `bug-reports/*.md` и личный untracked txt не в индексе.
