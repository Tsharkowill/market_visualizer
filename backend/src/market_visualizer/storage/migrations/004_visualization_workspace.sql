-- Migration 004: Visualization configs and workspaces (MV-017).
-- Creates separate tables for versioned visualization configurations
-- and workspace layouts. Never stores market-data rows.

CREATE TABLE IF NOT EXISTS visualization_configs (
    id            TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('price_time_series', 'asset_comparison')),
    schema_version INTEGER NOT NULL DEFAULT 1,
    config_json   TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspaces (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    description   TEXT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,
    layout_json   TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
