# Data Model and Persistence

## 1. Separate market data from application metadata

### Market-data lake
- Existing Parquet files remain canonical.
- DuckDB queries those files.
- Runtime access is read-only.
- The application must not migrate or rewrite the lake during normal visualization operations.

### Application metadata
- SQLite database file persisted outside the container.
- Stores application-owned records such as workspaces, watchlists, tags, and preferences.
- Does not store historical OHLCV or duplicate source datasets.

## 2. Canonical asset identity

Ticker symbols are not globally unique and can change. Use a stable internal canonical asset ID.

An asset record may describe:
- Canonical asset ID.
- Display name.
- Asset type/category.
- Market/country/currency information where available.
- Provider identifiers/symbols.
- Provider/source provenance.

Provider identifiers map to canonical assets rather than serving as universal identity. Do not assume the same symbol means the same instrument across exchanges or providers.

Inspect the existing market-data lake identifiers before finalizing the schema.

## 3. Dataset catalog metadata

A dataset definition should be able to describe:
- Stable dataset ID.
- Human-readable name and description.
- Dataset type (e.g. OHLCV, macroeconomic, fundamentals, on-chain).
- Entity/asset relationship.
- Physical storage format and configured logical location.
- Schema/fields and data types.
- Frequency or observation interval.
- Units/currency where applicable.
- Coverage start/end or discovery-derived coverage.
- Provenance/provider.
- Timestamp/date semantics and timezone conventions.
- Optional refresh/freshness metadata.

The catalog combines explicit definitions with discovery/validation. Discovery must not infer ambiguous semantics solely from filenames.

## 4. Dataset-specific schemas

Do not force OHLCV, FRED observations, fundamentals, on-chain metrics, and future datasets into one universal row schema.

Use common catalog concepts for discovery and selection, while each dataset type retains meaningful fields and a suitable query adapter.

## 5. Custom tags and provider classifications

Keep distinct concepts separate:

1. Provider classifications: sector, industry, exchange, GICS, and similar sourced classifications.
2. User-defined custom tags: themes such as AI infrastructure, biotech, nuclear energy, or data centres.
3. Dynamic classifications: calculated states such as high momentum or elevated volatility.

Custom tags are many-to-many. Use a tag table and asset-tag join table, not a single tag field embedded in an asset record.

Future AI-assisted tagging should preserve provenance/evidence, source, confidence estimate, assignment date, and review status. AI suggestions must not silently become authoritative tags. This is future scope, not an initial runtime dependency.

## 6. Workspaces and visualization configurations

A workspace stores:
- Stable workspace ID.
- Name/description.
- Versioned layout/configuration document.
- References to visualization components and their configurations.
- References to assets, collections, and datasets as appropriate.
- Created/updated timestamps.

A visualization configuration describes data selection, calculations/transforms, and presentation settings. It references datasets and assets; it does not embed market-data rows.

Configuration documents must include a schema version. Build migrations as needed when multiple versions exist; do not build a large migration framework prematurely.

## 7. Asset collections

Saved collections/watchlists store:
- Collection ID and name.
- Optional description.
- Ordered membership if order matters.
- Canonical asset IDs.
- Created/updated timestamps.

Do not duplicate asset history in a collection.

## 8. SQLite

SQLite is appropriate for the initial single-user application metadata workload. It is a local file database, not a separate server.

Persist the SQLite file outside the application container. Use migrations for schema evolution. Use transactions for multi-record updates such as tag assignments.

Keep database access organized, but do not create needless abstraction layers around every query.
