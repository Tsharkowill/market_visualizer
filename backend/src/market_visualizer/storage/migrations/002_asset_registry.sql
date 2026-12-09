-- Migration 002: Asset registry (MV-012).
-- Establishes canonical asset identity and provider symbol mappings.

-- Canonical assets table.
CREATE TABLE IF NOT EXISTS assets (
    id              TEXT PRIMARY KEY,       -- e.g. 'yfinance:AAPL', 'yfinance:AAUC.TO'
    display_name    TEXT NOT NULL,           -- Human-readable name (initially provider_symbol)
    asset_type      TEXT NOT NULL,           -- e.g. 'equity', 'crypto', 'macro_series'
    primary_exchange TEXT NULL,              -- e.g. 'TSX', 'NASDAQ', NULL when unknown
    currency        TEXT NULL,               -- e.g. 'USD', 'CAD', NULL when unknown
    country         TEXT NULL,               -- ISO 2-letter code, e.g. 'US', 'CA', NULL when unknown
    created_at      TEXT NOT NULL,           -- ISO 8601 UTC timestamp
    updated_at      TEXT NOT NULL            -- ISO 8601 UTC timestamp
);

-- Provider-symbol → canonical asset mapping.
-- Composite PK: (provider, provider_symbol, dataset_id).
CREATE TABLE IF NOT EXISTS asset_provider_mappings (
    provider         TEXT NOT NULL,          -- e.g. 'yfinance'
    provider_symbol  TEXT NOT NULL,          -- verbatim directory name, e.g. 'AAUC.TO'
    dataset_id       TEXT NOT NULL,          -- e.g. 'yfinance-eq-ohlcv'
    asset_id         TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    is_active        INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL,          -- ISO 8601 UTC timestamp
    updated_at       TEXT NOT NULL,          -- ISO 8601 UTC timestamp
    PRIMARY KEY (provider, provider_symbol, dataset_id)
);

-- Index for fast asset → provider lookups.
CREATE INDEX IF NOT EXISTS idx_asset_provider_mappings_asset_id
    ON asset_provider_mappings(asset_id);
