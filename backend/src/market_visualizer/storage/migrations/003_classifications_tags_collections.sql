-- Migration 003: Classifications, tags, and collections (MV-013).

-- ---------------------------------------------------------------------------
-- Provider classifications (MV-013 §4)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS provider_classifications (
    asset_id      TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    scheme        TEXT NOT NULL,   -- 'exchange' | 'country' | 'currency' | 'sector' | 'industry'
    value         TEXT NOT NULL,   -- e.g. 'TSX', 'CAD', 'CA', 'Technology'
    provider      TEXT NOT NULL,   -- e.g. 'yfinance', 'upstream_seed'
    provenance    TEXT NOT NULL,   -- e.g. 'symbol_suffix_rule', 'inferred_unsuffixed_yfinance'
    updated_at    TEXT NOT NULL,   -- ISO 8601 UTC timestamp
    PRIMARY KEY (asset_id, scheme, provider)
);

CREATE INDEX IF NOT EXISTS idx_provider_classifications_asset_id
    ON provider_classifications(asset_id);

-- ---------------------------------------------------------------------------
-- Custom tags (MV-013 §4)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS tags (
    id           TEXT PRIMARY KEY,   -- deterministic slug-based id
    name         TEXT NOT NULL UNIQUE,
    slug         TEXT NOT NULL UNIQUE,
    description  TEXT NULL,
    created_at   TEXT NOT NULL,      -- ISO 8601 UTC timestamp
    updated_at   TEXT NOT NULL       -- ISO 8601 UTC timestamp
);

-- ---------------------------------------------------------------------------
-- Asset-tag join (many-to-many, MV-013 §4)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS asset_tags (
    asset_id   TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    tag_id     TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,         -- ISO 8601 UTC timestamp
    PRIMARY KEY (asset_id, tag_id)
);

CREATE INDEX IF NOT EXISTS idx_asset_tags_tag_id
    ON asset_tags(tag_id);

-- ---------------------------------------------------------------------------
-- Collections / watchlists (MV-013 §4)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS collections (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    description  TEXT NULL,
    created_at   TEXT NOT NULL,      -- ISO 8601 UTC timestamp
    updated_at   TEXT NOT NULL       -- ISO 8601 UTC timestamp
);

-- ---------------------------------------------------------------------------
-- Collection items (ordered by position ASC, MV-013 §4)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS collection_items (
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    asset_id      TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,
    added_at      TEXT NOT NULL,       -- ISO 8601 UTC timestamp
    PRIMARY KEY (collection_id, asset_id)
);

CREATE INDEX IF NOT EXISTS idx_collection_items_collection_id
    ON collection_items(collection_id);
