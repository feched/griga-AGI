-- Griga AGI v0.1 — начальная схема (ADR-001, ADR-014).
-- Выполняется идемпотентно: PostgresStorage.init_schema().

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS nodes (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    owner_id UUID REFERENCES users(id) ON DELETE CASCADE,
    confidence REAL NOT NULL DEFAULT 0.5
        CHECK (confidence >= 0.0 AND confidence <= 1.0),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes (lower(name));
CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes (type);
CREATE INDEX IF NOT EXISTS idx_nodes_owner ON nodes (owner_id);

-- Один глобальный узел на (имя, тип); регистр не важен.
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_global_name_type
    ON nodes (lower(name), type)
    WHERE owner_id IS NULL;

-- Один личный узел на (владелец, имя, тип).
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_user_name_type
    ON nodes (owner_id, lower(name), type)
    WHERE owner_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS edges (
    id UUID PRIMARY KEY,
    source_id UUID NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    target_id UUID NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL,
    weight REAL NOT NULL DEFAULT 0.5
        CHECK (weight >= 0.05 AND weight <= 1.0),
    owner_id UUID REFERENCES users(id) ON DELETE CASCADE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ux_edges_triple UNIQUE (source_id, target_id, relation_type),
    CONSTRAINT chk_edges_no_self_loop CHECK (source_id <> target_id)
);

CREATE INDEX IF NOT EXISTS idx_edges_source ON edges (source_id);
CREATE INDEX IF NOT EXISTS idx_edges_target ON edges (target_id);
CREATE INDEX IF NOT EXISTS idx_edges_owner ON edges (owner_id);
CREATE INDEX IF NOT EXISTS idx_edges_relation ON edges (relation_type);

-- Аудит и версионирование изменений графа (ARCHITECTURE §5.3).
CREATE TABLE IF NOT EXISTS graph_events (
    id BIGSERIAL PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id UUID NOT NULL,
    action TEXT NOT NULL,
    before JSONB,
    after JSONB,
    source TEXT,
    session_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- M47.3 (ADR-047 §5): session_id в audit-событиях; миграция для старых БД.
ALTER TABLE graph_events ADD COLUMN IF NOT EXISTS session_id TEXT;

CREATE INDEX IF NOT EXISTS idx_graph_events_entity
    ON graph_events (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_graph_events_created
    ON graph_events (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_graph_events_session
    ON graph_events (session_id);

-- =====================================================================
-- Блок 0.2 «Разграничение и достройка»: слои scope/origin, владелец и
-- слой в аудите, индексы по слоям. Всё аддитивно и идемпотентно.
-- =====================================================================

-- 1.1 Колонки слоя и происхождения (NULL допустим до backfill).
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

-- 1.2 Индексы по слоям и аудиту (JSONB-индексы в 0.2 не создаются).
CREATE INDEX IF NOT EXISTS idx_nodes_owner_type    ON nodes (owner_id, type);
CREATE INDEX IF NOT EXISTS idx_nodes_owner_scope   ON nodes (owner_id, scope);
CREATE INDEX IF NOT EXISTS idx_edges_owner_scope   ON edges (owner_id, scope);
CREATE INDEX IF NOT EXISTS idx_edges_owner_relation ON edges (owner_id, relation_type);

CREATE INDEX IF NOT EXISTS idx_graph_events_owner  ON graph_events (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_graph_events_scope  ON graph_events (scope);

-- 1.3 Уникальность узлов и рёбер в пределах слоя (канон + зеркало).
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
CREATE INDEX IF NOT EXISTS idx_edges_session_scope
    ON edges ((metadata->>'session_id'))
    WHERE scope = 'session';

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

-- =====================================================================
-- Блок 0.8 «Доверие (минимум)»: агрегат доверия источника.
-- Аддитивно и идемпотентно; существующие таблицы/индексы не меняются.
-- =====================================================================

CREATE TABLE IF NOT EXISTS trust_sources (
    source_key TEXT PRIMARY KEY,
    trust REAL NOT NULL CHECK (trust >= 0.0 AND trust <= 1.0),
    confirmation_count INTEGER NOT NULL DEFAULT 0
        CHECK (confirmation_count >= 0),
    conflict_count INTEGER NOT NULL DEFAULT 0
        CHECK (conflict_count >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
