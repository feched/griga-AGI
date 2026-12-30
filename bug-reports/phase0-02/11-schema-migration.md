# 0.2 — Схема БД, миграция, dry-run, бэкап и откат (приложение к `10-stepa-plan.md`)

Владелец документа: Стёпа (архитектор). Исполнитель: Антон (раздел «Команды Антону» и отчёт — `20-anton-report.md`).
База: ветка `foundation`, HEAD `e2c248b`. Код и коммиты в этом документе не меняются.

---

## 1. DDL: изменения в `griga/storage/schema.sql`

Схема применяется идемпотентно через `PostgresStorage.init_schema()` (`postgres.py:51–56`, `cur.execute(sql)`). Все изменения **аддитивны** (`ADD COLUMN IF NOT EXISTS`, `DROP ... IF EXISTS`, `CREATE ... IF NOT EXISTS`) — старая БД обновляется повторным `init_schema()`.

Порядок в `schema.sql` важен:

### 1.1 Колонки (после существующих `ALTER TABLE graph_events ... session_id`)

```sql
-- Блок 0.2: явные слои и происхождение (ADR — пишет пользователь; см. 12-acl-input.md).
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS scope TEXT
    CHECK (scope IS NULL OR scope IN ('global', 'user', 'self', 'quarantine'));
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS origin TEXT
    CHECK (origin IS NULL OR origin IN ('system', 'legacy', 'user', 'promoted', 'inferred'));

ALTER TABLE edges ADD COLUMN IF NOT EXISTS scope TEXT
    CHECK (scope IS NULL OR scope IN ('global', 'user', 'session', 'self', 'quarantine'));
ALTER TABLE edges ADD COLUMN IF NOT EXISTS origin TEXT
    CHECK (origin IS NULL OR origin IN ('system', 'legacy', 'user', 'promoted', 'inferred'));

ALTER TABLE graph_events ADD COLUMN IF NOT EXISTS owner_id UUID
    REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE graph_events ADD COLUMN IF NOT EXISTS scope TEXT;
```

- `shared` в CHECK для `edges.scope` **не входит**: после миграции таких строк нет; константа `SCOPE_SHARED` остаётся в `edge.py` только для чтения старых записей/легаси-фикстур в памяти и новых не пишется.
- `NULL` в колонках допустим только до backfill (скрипт миграции заполняет все строки; `--check` проверяет отсутствие NULL). На `ADD COLUMN` у старых строк значения NULL — CHECK пропускает.
- `graph_events.owner_id`: `ON DELETE SET NULL` (при удалении пользователя события не теряются; владелец становится «неизвестно»).

### 1.2 Индексы по слоям и аудиту

```sql
CREATE INDEX IF NOT EXISTS idx_nodes_owner_type    ON nodes (owner_id, type);
CREATE INDEX IF NOT EXISTS idx_nodes_owner_scope   ON nodes (owner_id, scope);
CREATE INDEX IF NOT EXISTS idx_edges_owner_scope   ON edges (owner_id, scope);
CREATE INDEX IF NOT EXISTS idx_edges_owner_relation ON edges (owner_id, relation_type);

CREATE INDEX IF NOT EXISTS idx_graph_events_owner  ON graph_events (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_graph_events_scope  ON graph_events (scope);
```

JSONB-индекс в 0.2 **не создаётся** (см. вопрос 10/11 плана): поиск идёт по колонкам `scope`/`origin`; JSONB-путь остаётся временным костылём чтения старых строк в памяти.

### 1.3 Уникальность узлов и рёбер (под self/quarantine и канон+зеркало)

Существующие индексы:
- `ux_nodes_global_name_type ON nodes (lower(name), type) WHERE owner_id IS NULL`;
- `ux_nodes_user_name_type ON nodes (owner_id, lower(name), type) WHERE owner_id IS NOT NULL`;
- `CONSTRAINT ux_edges_triple UNIQUE (source_id, target_id, relation_type)`.

Проблемы: (1) quarantine-узлы и self-узлы имеют `owner_id IS NULL` и конфликтовали бы с global-узлами; (2) зеркало совпадает по тройке с каноном в другом слое, но должно существовать отдельной строкой.

Замена:

```sql
-- Узлы: уникальность в пределах слоя.
DROP INDEX IF EXISTS ux_nodes_global_name_type;
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_global_name_type
    ON nodes (lower(name), type)
    WHERE owner_id IS NULL AND (scope = 'global' OR scope IS NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_self_name_type
    ON nodes (lower(name), type)
    WHERE owner_id IS NULL AND scope = 'self';
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_quarantine_name_type
    ON nodes (lower(name), type)
    WHERE owner_id IS NULL AND scope = 'quarantine';
-- ux_nodes_user_name_type остаётся как есть.

-- Рёбра: снять глобальную тройку и задать уникальность по слоям.
ALTER TABLE edges DROP CONSTRAINT IF EXISTS ux_edges_triple;
CREATE UNIQUE INDEX IF NOT EXISTS ux_edges_global_triple
    ON edges (source_id, target_id, relation_type)
    WHERE scope = 'global' AND owner_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_edges_user_triple
    ON edges (owner_id, source_id, target_id, relation_type)
    WHERE scope = 'user' AND owner_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_edges_self_triple
    ON edges (source_id, target_id, relation_type)
    WHERE scope = 'self';
CREATE UNIQUE INDEX IF NOT EXISTS ux_edges_quarantine_triple
    ON edges (source_id, target_id, relation_type)
    WHERE scope = 'quarantine';
-- session: уникальность прикладная (session_id лежит в metadata), индекс:
CREATE INDEX IF NOT EXISTS idx_edges_session_scope
    ON edges ((metadata->>'session_id'))
    WHERE scope = 'session';
```

**Что это меняет в `postgres.py`:**
- `save_edge` перестаёт использовать `ON CONFLICT (source_id, target_id, relation_type)` (его больше нет). Новый вид:
  ```sql
  INSERT INTO edges (id, source_id, target_id, relation_type, weight, owner_id, scope, origin, metadata)
  VALUES (...)
  ON CONFLICT (id) DO UPDATE SET
      weight = EXCLUDED.weight,
      owner_id = EXCLUDED.owner_id,
      scope = EXCLUDED.scope,
      origin = EXCLUDED.origin,
      metadata = EXCLUDED.metadata,
      updated_at = now()
  RETURNING id
  ```
  Дедупликация по тройке+слою остаётся в `KnowledgeGraph.add_edge`/`EdgeService` (в памяти, один процесс — DEBT-105). `tests/test_graph_postgres.py` и другие `[pg]`-тесты прогнать; при обнаружении зависимости от старого upsert по тройке — заменить вызов на `save_edge` с уже найденным `id`.
- `save_node` добавляет `scope, origin` в `INSERT`/`UPDATE`.
- `Edge.from_row`/`Node.from_row` читают `row.get("scope")`, `row.get("origin")`.
- `load_all_nodes/edges` — параметры `include_self=False`, `include_quarantine=False` и условия (см. `10-stepa-plan.md` §2.4).
- `log_event(..., owner_id=None, scope=None)` — две новые колонки в INSERT.
- `save_edges_batch(edges)` — пакетный upsert (цикл `save_edge` или `execute_values`), без транзакции (autocommit, DEBT-101).
- `load_events(limit)` возвращает `owner_id`, `scope` (уже `SELECT *`).

`MemoryStorage`: те же сигнатуры `load_all_*`, поля `owner_id`/`scope` в событиях, `save_edges_batch`.

---

## 2. Правила миграции данных (`scripts/migrate_0_2.py`)

Скрипт — новый, без внешних зависимостей кроме `psycopg2`/`json`. Все изменения идемпотентны: повторный запуск видит уже заполненные строки и ничего не меняет (счётчик `updated=0`).

### 2.1 Узлы

| Условие | `scope` | `origin` |
|---|---|---|
| `node.type == 'self'` (узел «Гриша») | `global` (self-core always-visible) | `system` |
| `metadata.seed == 'self_model'` | `global` (self-core target) | `system` |
| `metadata.azbuka` truthy или `metadata.source in system_sources` (azbuka/синонимы) | `global` | `system` |
| `owner_id IS NOT NULL` | `user` | `legacy` (если не системный признак; системный → `system`, но личные узлы с azbuka-меткой не встречаются) |
| `owner_id IS NULL` и системный признак | `global` | `system` |
| `owner_id IS NULL` и признаков нет | `global` | `legacy` |

Системный признак (`is_system_origin`) — предикат `10-stepa-plan.md` вопрос 6: `metadata.seed` в `system_sources` (`self_model`, `azbuka`, `synonyms`, `seed`) ИЛИ `metadata.azbuka` truthy ИЛИ `metadata.source` в `system_sources`. Это покрывает азбуку (`griga/graph/azbuka.py:23`, `source: "azbuka"`, `azbuka: True`) и синонимы (`scripts/load_synonyms.py`; метка `source="synonyms"`/`seed`).

### 2.2 Рёбра — порядок применения правил

Для каждого ребра (по строке БД) вычисляется `meta_scope = metadata->>'scope'` и признак системности по узлам/метаданным.

1. **Self-model / self:**
   - `metadata.seed == 'self_model'` (seed-рёбра «Гриши» `is_a сущность/ии-собеседник`, `has_property`, `can`, `cannot` — 10 рёбер из `dialogue.py:524–570`) → **self-core**: `scope='global'`, `origin='system'` (always-visible; так работают `answer_self`/ADR-043 в пользовательской сессии; `Spreader` по-прежнему исключает `seed=="self_model"` из активации — строка 471).
   - прочие рёбра, где `source` или `target` — узел типа SELF (динамические self-рёбра, выученные в диалоге/рефлексии) → `scope='self'`, `origin='legacy'` (мигрированные; новые получат `user`/`inferred`).
2. **`meta_scope` отсутствует / `NULL`:**
   - `owner_id IS NOT NULL` → `scope='user'`;
   - `owner_id IS NULL` → `scope='global'`;
   - `origin`: системный признак → `system`, иначе `legacy`.
3. **`meta_scope == 'global'`:** `scope='global'`, `origin`: системный признак → `system`, иначе `legacy`.
4. **`meta_scope == 'user'`:**
   - `owner_id IS NOT NULL` → `scope='user'`;
   - `owner_id IS NULL`, но в metadata есть `user_id`/`owner_id` — валидный UUID → **не выдумываем владельца** в 0.2 (правило плана: старые строки — NULL/legacy): `scope='quarantine'`, warning `user_scope_without_owner`.
5. **`meta_scope == 'session'`:**
   - `metadata.session_id` задан → `scope='session'`;
   - нет `session_id` → `scope='user'` при `owner_id IS NOT NULL`, иначе `scope='quarantine'` (warning).
6. **`meta_scope == 'shared'` (выкидываем):**
   - **с известным происхождением** — есть непустой `metadata.source` ИЛИ `metadata.asserted_by` ИЛИ `metadata.seed` ИЛИ `metadata.azbuka` ИЛИ `metadata.origin` → `scope='global'`; `origin='system'` при системном признаке, иначе `legacy`;
   - **без происхождения** (ни одного из полей) → `scope='quarantine'`, `origin='legacy'`, `owner_id=NULL`.
7. **`scope` уже заполнен (повторный запуск):** не трогаем, кроме `metadata`-остатка `shared` (если строка уже `global`/`quarantine` — просто очищаем/игнорируем метку; в БД метку не обязательно удалять — читается колонка; `--check` проверяет колонку).

`origin` для рёбер, где колонка пуста: правила те же (системный признак → `system`, иначе `legacy`; для новых записей код ставит `user`/`inferred`/`promoted`).

### 2.3 `graph_events` — частичный backfill

Для строк, где `owner_id IS NULL` и/или `scope IS NULL`:

```sql
WITH cand AS (
    SELECT id, before, after
    FROM graph_events
    WHERE owner_id IS NULL OR scope IS NULL
),
norm AS (
    SELECT
        id,
        before,
        after,
        COALESCE(after, before) AS snap
    FROM cand
)
UPDATE graph_events ge
SET owner_id = COALESCE(ge.owner_id, n.owner_uuid),
    scope    = COALESCE(ge.scope, n.scope_val)
FROM (
    SELECT
        n.id,
        CASE
            WHEN (n.after->>'owner_id') ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
             AND (n.before IS NULL OR n.before->>'owner_id' IS NULL OR n.before->>'owner_id' = n.after->>'owner_id')
            THEN (n.after->>'owner_id')::uuid
            WHEN (n.snap->>'owner_id') ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
             AND (n.before IS NULL OR n.before->>'owner_id' IS NULL OR n.after IS NULL OR n.after->>'owner_id' IS NULL
                  OR n.before->>'owner_id' = n.after->>'owner_id')
            THEN (n.snap->>'owner_id')::uuid
            ELSE NULL
        END AS owner_uuid,
        CASE
            WHEN n.before->'metadata'->>'scope' IS NOT NULL AND n.after->'metadata'->>'scope' IS NOT NULL
             AND n.before->'metadata'->>'scope' <> n.after->'metadata'->>'scope'
            THEN NULL
            WHEN COALESCE(n.after->'metadata'->>'scope', n.snap->'metadata'->>'scope')
                 IN ('global','user','session','self','quarantine','shared')
            THEN COALESCE(n.after->'metadata'->>'scope', n.snap->'metadata'->>'scope')
            WHEN COALESCE(n.after->>'scope', n.snap->>'scope')
                 IN ('global','user','session','self','quarantine','shared')
            THEN COALESCE(n.after->>'scope', n.snap->>'scope')
            ELSE NULL
        END AS scope_val
    FROM norm n
) n
WHERE ge.id = n.id
  AND (ge.owner_id IS NULL OR ge.scope IS NULL)
  AND (n.owner_uuid IS NOT NULL OR n.scope_val IS NOT NULL);
```

**«Однозначен»:** значение есть в `after` или (при отсутствии `after`) в `before`, валидно, и если оба снимка содержат это поле — они совпадают. Значение `shared` в событии — историческое (`scope` события не колонка рёбер; допустимо оставить как есть либо нормализовать в `global` — решение: **оставляем как историческое**, в колонке события фиксируем факт на момент события; в отчёте это оговаривается).
**NULL:** остаётся там, где вывод невозможен; трактовка — только «до миграции / неизвестно». Никогда не владелец, не «глобальный», не участвует в подсчёте distinct owners. `graph_events` строки не удаляются и не переписываются, кроме заполнения двух новых колонок.

### 2.4 Числовые инварианты (до = после)

Скрипт считает и сравнивает:
- `nodes_total`, `edges_total`, `users_total`, `graph_events_total` — до `--apply` и после (должны совпасть: миграция только обновляет колонки, не создаёт/удаляет строки);
- подграф «Даша» (`users.name = 'Даша'`/id `d4b6fc2d-940e-4c40-8d75-3eeb7717d608`): `nodes = 14`, `edges = 4` — до и после;
- распределения: `by_scope` (nodes/edges), `by_origin`; `shared_rows_remaining = 0`; `scope_null_remaining = 0`; `events_without_owner` (допустимо), `events_without_scope` (допустимо).

---

## 3. Скрипт `scripts/migrate_0_2.py` (контракт)

CLI:
```powershell
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --backup
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --dry-run      # по умолчанию, только SELECT
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --apply --backup-file <путь-или-manifest>
.\.venv\Scripts\python.exe scripts\migrate_0_2.py --check
```
- `--dry-run` (default): подключается к БД (DSN из `GRIGA_DATABASE_URL`, `load_dotenv()` как везде), **никаких записей**; печатает и сохраняет `bug-reports/phase0-02/11-migration-dryrun.json` со структурой:
  ```json
  {
    "schema": "migration_0_2_dryrun_v1",
    "created_at": "...",
    "db": {"host": "...", "dbname": "..."},
    "totals": {"users": 0, "nodes": 0, "edges": 0, "graph_events": 0},
    "planned": {
      "nodes_self_core_global_system": 0,
      "nodes_user_scope": 0,
      "nodes_global_legacy": 0,
      "edges_self_core_global_system": 0,
      "edges_dynamic_self": 0,
      "edges_shared_to_global": 0,
      "edges_shared_to_quarantine": 0,
      "edges_scope_from_metadata": 0,
      "edges_scope_legacy_default": 0,
      "origin_system": 0,
      "origin_legacy": 0,
      "events_owner_backfilled": 0,
      "events_scope_backfilled": 0,
      "events_left_null": 0
    },
    "warnings": [{"code": "user_scope_without_owner", "entity": "edge", "count": 0}],
    "duplicates": {"edges_triple_by_scope": 0, "nodes_name_type_by_scope": 0},
    "dasha": {"nodes": 14, "edges": 4},
    "ok": true
  }
  ```
  Никаких имён/фраз/UUID строк в JSON (только счётчики и коды предупреждений).
- `--backup`: `pg_dump` (если в PATH) → `%TEMP%\griga\backup-0.2\0.2-<UTC timestamp>.dump` (custom `-Fc`) или `.sql` (`-Fp`); fallback — JSON-дамп таблиц `users, nodes, edges, graph_events` в `0.2-<ts>.json`. Рядом `manifest.json`: `created_at`, `format`, `files:[{name,bytes,sha256}]`, `totals`. Каталог создаётся, если нет. В git каталог не попадает.
- `--apply`: без бэкапа не запускается (требует `--backup-file <manifest>` или одновременно `--backup`); проверяет, что `init_schema()` уже применён (колонки существуют; если нет — просит Антона выполнить `PostgresStorage.init_schema()`/`python -m scripts.init_db`); выполняет правила §2 в одной последовательности батчей (autocommit, каждая строка идемпотентна); после — проверяет дубликаты под новые частичные уникальные индексы (если есть — останавливается и печатает, ничего не удаляя); пишет `11-migration-apply.json` (счётчики до/после, без ПДн).
- `--check`: только SELECT; проверяет: все `nodes.scope/edges.scope` NOT NULL; нет `scope='shared'`; все `origin` NOT NULL; `quarantine` не пересекается с обычными срезами; счётчики «Даша» 14/4; дубликаты по слоям = 0; `graph_events.owner_id` — либо NULL, либо существующий user. Код возврата 0/1; печатает `CHECK OK` или список нарушений.
- Скрипт не импортирует `griga.config` глобально (чтобы работать до/после правок), системный предикат дублирует по `system_sources` из `config.toml` (читает `[promotion].system_sources`, дефолт `["self_model","azbuka","synonyms","seed"]`).

---

## 4. Порядок применения и откат

1. **Бэкап:** `migrate_0_2.py --backup` → проверить `manifest.json` (файл не пуст, sha256 совпадает, `totals` совпадают с `--dry-run`).
2. **Схема:** `init_schema()` (повторный `--init-db`/CLI) — колонки и индексы добавятся, данные не меняются (новые колонки NULL). Если на БД уже был `ux_edges_triple` и он снят в DDL — данные не теряются; частичные уникальные индексы создаются на пустых колонках, поэтому создание проходит без конфликтов? **Проверить:** при `CREATE UNIQUE INDEX ... WHERE scope='global'` все строки имеют `scope IS NULL` → индекс пуст/не включает их → успешно. После backfill `scope` заполняется по правилам; дубликаты внутри слоя проверяются `--dry-run` до `--apply`.
3. **Dry-run:** `--dry-run` → сохранить `11-migration-dryrun.json`; при `duplicates > 0` или `warnings` — разобрать до apply.
4. **Apply:** `--apply --backup-file <manifest>` → `11-migration-apply.json`.
5. **Check:** `--check` → `CHECK OK`.
6. **Регрессия и тесты:** `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK; полный `pytest -q -o addopts=` → 0 failed; `scripts/run_eval.py` (если без Postgres — не обязателен; smoke).
7. **Откат (если нужно):** остановить процессы; восстановить БД из бэкапа:
   - custom dump: `pg_restore --clean --if-exists -d <db> <dump>`;
   - plain SQL: `psql -d <db> -f <файл>.sql`;
   - JSON-fallback: скрипт восстановления не входит в 0.2 — поднимать из dump; если бэкап только JSON — восстановление таблиц вручную/скриптом Антона по manifest (оговорить в отчёте).
   После отката: `pytest tests/test_m45_dialog_regression.py -o addopts= -q`.

---

## 5. Что проверить по итогам миграции (для отчёта Антона и Даши)

- [ ] `manifest.json`: размер и sha256 бэкапа; `totals` до = после.
- [ ] `11-migration-dryrun.json`: `warnings` и `duplicates` = 0 (или объяснены).
- [ ] `11-migration-apply.json`: `nodes_total`/`edges_total`/`users_total`/`graph_events_total` до = после.
- [ ] `--check` → `CHECK OK`: `scope`/`origin` не NULL, `shared` = 0, колонки/индексы на месте (`\d+ nodes`, `\d+ edges`, `\d+ graph_events` или SQL по `information_schema`).
- [ ] «Даша»: 14 узлов, 4 ребра; её срез не изменился (сравнить список имён/типов и рёбер до/после без вывода личных фраз в отчёт).
- [ ] `graph_events`: новые колонки есть; NULL допустимы; `history` работает; событий с `owner_id` не меньше, чем вывел dry-run.
- [ ] Регрессия 25 реплик не хуже baseline: 9 passed, `allowed=True` ×25, контрольные утверждения; `capture_regression_baseline.py --check` OK (baseline не перегенерирован).
- [ ] Полный `pytest` — 0 failed; `pyflakes griga` без новых ошибок; все `--check` скриптов 0.1 — OK.
- [ ] В git нет бэкапов/ПДн; `git status` — только утверждённые файлы.
