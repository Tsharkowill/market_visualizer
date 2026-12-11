# Initial Implementation Backlog

This is a proposed sequential backlog. Review ticket scopes against the actual repository and market-data lake before implementation. Do not start all tickets at once.

Status values: `TODO`, `IN PROGRESS`, `BLOCKED`, `DONE`.

---

## Milestone 0 — Repository and environment discovery

### MV-001 — Inspect the existing market-data lake
**Status:** DONE (`docs/discovery/MV-001-lake-discovery.md`)  
**Dependencies:** None

**Goal:** Understand the actual lake layout and identify one OHLCV dataset for the first vertical slice.

**Scope:**
- Inspect relevant repository/lake documentation and configuration.
- Identify the configured lake root and how the app should receive it.
- Identify one representative OHLCV dataset, Parquet paths, columns, types, identifiers, frequency, date semantics, and units.
- Identify how a provider symbol maps to the identifier stored in the lake.
- Record uncertainty and inconsistencies.

**Non-goals:** Do not modify or reorganize the lake. Do not implement the application. Do not infer schema from filenames alone.

**Acceptance criteria:**
- A discovery note documents the verified path/configuration approach and representative schema.
- One concrete example query identifies a sample asset and date range.
- Unresolved assumptions are explicitly listed for user review.

**Tests:** No app tests required; provide reproducible inspection/query commands.

---

## Milestone 1 — Application foundation

### MV-002 — Establish frontend and backend project tooling
**Status:** DONE  
**Dependencies:** MV-001

**Goal:** Create the minimal maintainable frontend/backend structure using the locked stack defaults in `AGENTS.md §5`.

**Scope:**
- Set up Python `3.12` backend with `uv` + `pyproject.toml` using `backend/src/market_visualizer/` layout (`FastAPI`, `Pydantic v2`, `uvicorn`, `ruff`, `pytest`).
- Add a centralized settings module reading `MARKET_DATA_LAKE_PATH`, `APP_DATA_DIR`, `SQLITE_DB_PATH`, and `API_PORT` (no hardcoded developer paths).
- Add `GET /api/v1/health` returning a typed Pydantic response (e.g., `status`, `version`) and structured error handling foundation.
- Set up `Vite` + `React` + `TypeScript` (`strict: true`) frontend under `frontend/` with `npm`, `ESLint`, `Vitest`, and `@testing-library/react` + `jsdom`.
- Configure Vite dev proxy `/api` → `http://localhost:8000` and build a minimal application shell that fetches and displays `/api/v1/health`.
- Populate exact backend/frontend commands in `AGENTS.md §7` and add minimal local setup instructions.

**Non-goals:** No market-data query, authentication, elaborate state-management framework, or empty scaffolding for future modules.

**Acceptance criteria:**
- Frontend and backend start locally using documented commands in `AGENTS.md §7`.
- `GET /api/v1/health` responds `200 OK` with typed JSON.
- Frontend loads and displays backend health status via `/api/v1/health`.
- `ruff` (lint + format check), `pytest`, `tsc --noEmit`, `eslint`, and `vitest` all pass.
- Dependency versions and setup commands are documented.

**Tests:** Backend health endpoint test (`pytest`); frontend smoke/render test with mocked health fetch (`vitest`); lint/format/typecheck passes on both sides.

### MV-003 — Add Docker Compose runtime and persistent configuration
**Status:** DONE
**Dependencies:** MV-002

**Goal:** Run the app using the intended local Docker deployment with read-only lake access and nginx API proxying.

**Scope:**
- Add `backend/Dockerfile` (`python:3.12-slim` + `uv`, running uvicorn on `API_PORT`, default `8000`).
- Add `frontend/Dockerfile` (multi-stage build serving Vite static assets via `nginx` and reverse-proxying `/api/*` → `http://backend:8000`).
- Add `docker-compose.yml` and `.env.example` configuring `MARKET_DATA_LAKE_PATH` (mounted `:ro` at `/data/market_data`) and `APP_DATA_DIR` (bind mount or named volume at `/data/app`).
- Add container health checks for backend and frontend.
- Populate Docker Compose commands in `AGENTS.md §7`.

**Non-goals:** No public deployment, TLS/Traefik stack, multi-user authentication, or container per internal module.

**Acceptance criteria:**
- `docker compose config` validates cleanly and `docker compose up --build` starts frontend and backend healthy.
- Browser hitting the frontend container reaches `/api/v1/health` through nginx → `backend:8000` (no hardcoded localhost/host URLs in frontend bundle).
- Backend container sees `/data/market_data` mounted read-only (write attempt fails with read-only filesystem error).
- A file written to `/data/app` persists across `docker compose down && docker compose up`.
- No developer-specific absolute path is hardcoded into Dockerfiles or `docker-compose.yml`.

**Tests:** `docker compose config` validation; container health checks; manual verification of nginx `/api/v1/health` proxy, read-only lake mount, and `/data/app` persistence across container recreation.

### MV-004 — Establish typed API contract generation
**Status:** DONE
**Dependencies:** MV-002

**Goal:** Make backend Pydantic/OpenAPI definitions the single source of truth for frontend API types.

**Scope:**
- Add `scripts/export_openapi.py` that imports the FastAPI app and writes deterministic OpenAPI JSON (e.g., `backend/openapi.json` or `frontend/src/api/openapi.json`) without starting a live server.
- Add `openapi-typescript` to `frontend/` to generate `frontend/src/api/generated.ts` from the exported OpenAPI document.
- Wire the frontend health fetch (`frontend/src/api/`) to use the generated types (no handwritten duplicate health response interface).
- Add a repeatable check script/command (e.g., regenerate + `git diff --exit-code` or temp-file comparison) that fails if generated types are stale.
- Populate generation and staleness-check commands in `AGENTS.md §7`.

**Non-goals:** Do not define every future endpoint or hand-maintain duplicate API types.

**Acceptance criteria:**
- OpenAPI JSON exports offline from FastAPI cleanly and deterministically.
- `openapi-typescript` generates `frontend/src/api/generated.ts` with zero warnings/errors.
- Frontend health client compiles using generated types (`tsc --noEmit`).
- Stale-types check detects drift and passes when types are up to date.
- Backend contract test verifies `/api/v1/health` response matches the OpenAPI schema.

**Tests:** Offline OpenAPI export + stale-type check; backend health response contract test (`pytest`); frontend `tsc --noEmit` + `vitest`.

---

## Milestone 2 — Dataset catalog and data access

### MV-005 — Define initial dataset catalog models and metadata
**Status:** DONE  
**Dependencies:** MV-001, MV-002

**Goal:** Represent the verified `yfinance-eq-ohlcv` dataset in a structured catalog under `backend/src/market_visualizer/catalog/`.

**Scope:**
- Define typed Pydantic dataset metadata models (`DatasetDefinition`, `FieldSchema`, `DateSemantics`, `DatasetStatus`, etc.) with stable dataset ID, dataset type, expected columns/types, logical relative root (never raw host paths exposed externally), frequency (`1d`), price adjustment (`split_and_dividend_adjusted`), provenance, and timezone semantics (`America/New_York` trading date).
- Register the explicit definition for `yfinance-eq-ohlcv` matching `docs/discovery/MV-001-lake-discovery.md`.
- Keep logical dataset identity separate from physical filesystem paths.

**Non-goals:** No full catalog UI, speculative support for `coingecko`/`macro` or future dataset types, or invented metadata.

**Acceptance criteria:**
- `yfinance-eq-ohlcv` is defined by explicit typed metadata matching `MV-001`.
- Valid metadata loads and validates; invalid/incomplete definitions fail validation clearly.
- Dataset-specific semantics (`frequency`, `price_adjustment`, `exchange_timezone`, required columns) are preserved without forcing a universal row schema.

**Tests:** Unit tests (`pytest`) for valid metadata loading, schema/field validation failures, and logical-vs-physical path separation.

### MV-006 — Implement dataset discovery and validation
**Status:** DONE
**Dependencies:** MV-005

**Goal:** Inspect the configured lake against explicit catalog definitions and resolve each ticker's latest valid snapshot safely and fast.

**Scope:**
- Implement `yfinance-eq-ohlcv` discovery under `catalog/` following `MV-001 §5.5`:
  - Scan `yfinance/{TICKER}/ohlcv/{YYYY-MM-DD}/ohlcv_{TICKER}_{YYYY-MM-DD}.parquet` with date directories sorted **descending** (newest-first).
  - Inspect Parquet footer metadata only (no full row scans) to find the first snapshot with `num_rows > 0` and all required columns (`Open`, `High`, `Low`, `Close`, `Volume`, `Date`).
  - Record skipped empty placeholder files (`__index_level_0__` / 0 rows), invalid schemas, and empty tickers in structured diagnostics.
  - Preserve directory names verbatim as `provider_symbol` and assign deterministic Milestone 2 IDs (`yfinance:{TICKER}`, keeping `TICKER` and `TICKER.TO` distinct).
- Cache discovery results in memory (run once at startup / lazily initialized with an explicit refresh helper) so HTTP requests do not re-scan 6,395 ticker directories per call.
- Never write to or modify the lake directory.

**Non-goals:** No ingestion/repair, indexing `coingecko`/`macro`, or ambiguous schema inference.

**Acceptance criteria:**
- Catalog reports `yfinance-eq-ohlcv` availability, discovered valid asset count, and actionable diagnostics for missing/empty/incompatible files.
- Multi-snapshot tickers (e.g., `MSFT`-style fixture) resolve to the **single latest valid** non-empty snapshot; empty newer placeholders (e.g., `AAPL`-style fixture) are skipped cleanly.
- `TICKER` and `TICKER.TO` resolve as distinct assets with verbatim `provider_symbol`.
- Discovery is read-only and cached in memory.

**Tests:** Deterministic `pytest` suite with temp Parquet fixtures covering: valid single file, multi-snapshot newest selection, newer 0-row placeholder fallback, missing required columns, `.TO` suffix separation, missing lake root, and read-only lake verification.

### MV-007 — Implement DuckDB read-only data access
**Status:** DONE  
**Dependencies:** MV-005, MV-006

**Goal:** Query `yfinance-eq-ohlcv` through DuckDB safely for one resolved asset snapshot and date range.

**Scope:**
- Implement read-only DuckDB query adapter under `backend/src/market_visualizer/data_access/`.
- Resolve `asset_id` (`yfinance:{TICKER}`) through the catalog to a **single** validated Parquet snapshot path — never glob `**/*.parquet` and never accept raw paths from callers.
- Query using safe parameterized DuckDB SQL following `MV-001 §8`:
  - Derive trading dates with `("Date" AT TIME ZONE 'America/New_York')::DATE AS trading_date` (never raw `"Date"::DATE`).
  - Filter by optional `start_date` / `end_date` (validate `start_date <= end_date`), order by `trading_date ASC`, enforce a safe max row limit (default `20000`).
  - Return typed internal result objects with `trading_date`, `open`, `high`, `low`, `close`, `volume`, `dividends`, `stock_splits`, plus snapshot/coverage metadata.

**Non-goals:** No arbitrary SQL endpoint, broad query builder, or writes to source Parquet.

**Acceptance criteria:**
- Known asset + date range returns exact expected bars ordered ascending by `trading_date`.
- `TIMESTAMPTZ` values at `00:00 America/New_York` (stored/displayed in `Canada/Pacific` or UTC) convert to the exact exchange-local `YYYY-MM-DD` date with zero 1-day-early/Sunday shifts.
- Multi-snapshot fixture returns rows from only the single resolved latest valid snapshot (no duplicated dates).
- Empty date ranges return an empty bar list cleanly; unknown asset IDs or invalid date ranges raise typed domain errors.
- Source lake files remain unmodified.

**Tests:** `pytest` suite using temporary Parquet fixtures with `TIMESTAMPTZ` timestamps (`America/New_York` midnight), multi-snapshot duplicate guard, empty-range, inverted date range, unknown asset, and max-row limit tests. Manual spot-check note against US + `.TO` samples from the real lake confirming zero weekend dates.

### MV-008 — Expose catalog, assets, and OHLCV through FastAPI
**Status:** DONE  
**Dependencies:** MV-004, MV-006, MV-007

**Goal:** Provide typed REST endpoints for the complete first vertical slice, backed by thin route handlers and `application/` services.

**Scope:**
- Add `application/` service functions orchestrating catalog discovery, asset lookup/listing, and OHLCV queries (reusable without FastAPI).
- Add FastAPI routes under `api/routes/` and Pydantic schemas under `api/schemas/`:
  - `GET /api/v1/datasets` — list catalog datasets with availability and summary diagnostics.
  - `GET /api/v1/datasets/{dataset_id}` — dataset metadata, schema/semantics, coverage, and safe diagnostics (no host paths).
  - `GET /api/v1/assets` — paginated, searchable list of discovered assets (`q`, `dataset_id`, `limit`, `offset`) so `MV-010` can let users pick assets.
  - `GET /api/v1/assets/{asset_id}/ohlcv` — bounded daily OHLCV response matching `docs/API_CONTRACTS.md §4` (supporting `yfinance:AAPL` and `yfinance:AAUC.TO` path IDs safely).
- Map domain/validation exceptions to the structured error envelope in `docs/API_CONTRACTS.md §5` (`{"error": {"code", "message", "details"}}`) without leaking host paths, SQL, or tracebacks.
- Re-export OpenAPI and regenerate `frontend/src/api/generated.ts` (and verify stale-type check passes).

**Non-goals:** No screening endpoint, arbitrary query endpoint, SQLite persistence, or visualization UI.

**Acceptance criteria:**
- All 4 endpoints return typed responses matching OpenAPI schemas and `docs/API_CONTRACTS.md`.
- Unknown dataset/asset (`404`), invalid date range / bad `asset_id` (`400`/`422`), and unavailable lake (`503`) return the documented `{"error": ...}` envelope with zero leaked filesystem paths or SQL.
- Route handlers contain no DuckDB queries or analytical logic (verified by code review).
- Generated frontend TypeScript types are regenerated and pass `tsc --noEmit` + stale-type check.

**Tests:** FastAPI `TestClient` tests (`pytest`) with temporary Parquet fixtures covering happy paths, asset search/pagination, `.TO` asset IDs, all error paths, no-path-leakage assertions, and OpenAPI/TS staleness check.

---

## Milestone 3 — First complete visualization

### MV-009 — Build a reusable time-series chart
**Status:** DONE  
**Dependencies:** MV-002, MV-004

**Goal:** Render an interactive daily close-price time-series chart using React and D3.

**Scope:**
- Build a reusable chart component under `frontend/src/visualizations/` accepting typed data and config props (no direct API calls or transport types tightly coupled to the chart).
- Render `trading_date` (parsed as local calendar date, NOT shifted by UTC midnight timezone offset) on the x-axis and `close` price on the y-axis with formatted axes.
- Support hover inspection/tooltip showing date, OHLCV values (when provided), and formatted price/volume.
- Handle container resize cleanly (`ResizeObserver`) and clean up D3 selections/listeners on unmount.
- Support loading, empty, and error display states at the view/wrapper level.

**Non-goals:** No full charting framework, candlesticks, arbitrary user-authored D3, indicator overlays, or complex multi-axis chart.

**Acceptance criteria:**
- Renders deterministic fixture data with axes and plotted values matching inputs (no off-by-one timezone date shifts in the browser).
- Hover displays observation details cleanly.
- Empty, loading, and error states render clearly without crashing.
- Component is reusable across different datasets/configurations via props only.

**Tests:** `vitest` + `@testing-library/react` tests covering representative data render, empty/loading/error states, hover tooltip interaction, and `tsc --noEmit` + `eslint`.

### MV-010 — Connect the chart to live backend OHLCV data
**Status:** DONE  
**Dependencies:** MV-008, MV-009

**Goal:** Complete the first end-to-end vertical slice from Parquet → DuckDB → FastAPI → React + D3.

**Scope:**
- Extend `frontend/src/api/` with typed calls to `/api/v1/datasets`, `/api/v1/assets`, and `/api/v1/assets/{asset_id}/ohlcv` using `generated.ts`.
- Build a clean first chart view under `frontend/src/features/` with:
  - Searchable asset selector (populated from `GET /api/v1/assets`, supporting e.g. `AAPL`, `MSFT`, `AAUC.TO`) and start/end date range controls (with sensible default range, e.g. 1Y/5Y/Max presets or date inputs).
  - Asset & dataset context header (canonical ID, dataset ID, frequency, adjustment basis, snapshot date, bar count).
  - Loading, empty-range, and structured API error states.
  - Passes fetched bars into the reusable `MV-009` D3 chart component.
- Document a concise manual end-to-end verification run against `~/market_data` (local dev and/or Docker Compose).

**Non-goals:** No full Market Explorer, saved workspaces, indicators, or broad filtering UI.

**Acceptance criteria:**
- User searches/selects a supported asset and date range; frontend fetches via typed client from FastAPI.
- Chart displays real Parquet-backed daily observations with accurate trading dates (no timezone day shift).
- Empty ranges and API errors show readable feedback from the structured error envelope.
- Frontend has no direct lake or DuckDB access and zero handwritten API contract duplicates.
- Manual end-to-end verification against `~/market_data` is documented in the handoff report.

**Tests:** Frontend mocked API integration tests (`vitest`) covering asset selection, date-range fetch, empty state, and error handling; full backend `pytest` + frontend `tsc --noEmit` / `eslint` / `vitest` + stale-OpenAPI check; manual check against real lake (`AAPL`, `MSFT`, and one `.TO` ticker).

**Milestone review:** Stop here for user review. Confirm the end-to-end architecture feels right before expanding the application.

---

## Milestone 4 — Asset management

> **Design Authority:** Read `docs/DESIGN_M4_M6.md` before implementing any ticket in Milestones 4–6 (`MV-011`–`MV-019`). All schemas, math formulas, alignment rules, and export contracts are locked there. Milestones 4–6 remain scoped to `yfinance-eq-ohlcv` only (keeping schemas extensible for future `coingecko`/`macro` datasets).

### MV-011 — Add SQLite application metadata foundation
**Status:** DONE  
**Dependencies:** MV-002, MV-003

**Goal:** Introduce persistent SQLite storage for application-owned metadata following `docs/DESIGN_M4_M6.md §2`.

**Scope:**
- Implement SQLite connection lifecycle under `backend/src/market_visualizer/storage/` using Python stdlib `sqlite3` (`PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `busy_timeout = 5000`).
- Read DB path from `settings.sqlite_db_path` (default `${APP_DATA_DIR}/market_visualizer.db`), creating parent directories if needed.
- Add a lightweight numbered `.sql` migration runner (`storage/migrations/001_...sql`) tracked in `schema_migrations`, executed idempotently at startup and via an explicit `apply_migrations` helper.
- Verify persistence across container restarts in Docker Compose (`/data/app`).

**Non-goals:** No market data in SQLite, no SQLAlchemy/Alembic or heavy ORM/repository framework.

**Acceptance criteria:** Database created at configured path; migrations run idempotently and repeatably; foreign keys and WAL mode verified; data survives container restart; tests use temporary SQLite databases (`tmp_path`).

### MV-012 — Implement canonical asset registry
**Status:** DONE  
**Dependencies:** MV-011, MV-006, MV-007

**Goal:** Establish stable canonical asset identity in SQLite independent of bare ticker symbols (`docs/DESIGN_M4_M6.md §3`).

**Scope:**
- Add SQLite migration for `assets` and `asset_provider_mappings` tables using deterministic namespaced canonical IDs (`yfinance:{TICKER}`, e.g., `yfinance:AAPL`, `yfinance:AAUC.TO`) backed by `asset_provider_mappings(provider, provider_symbol, dataset_id -> asset_id)`.
- Automatically upsert discovered `yfinance-eq-ohlcv` assets idempotently into SQLite on startup and catalog refresh without clobbering user metadata/tags/collections.
- Add lookup by canonical `asset_id` and by `(provider, provider_symbol)` under `backend/src/market_visualizer/assets/`, and resolve OHLCV queries through the canonical registry.
- Preserve exchange/country/currency context where unambiguously derivable (`.TO` → `TSX`/`CA`/`CAD`, keeping `TICKER` and `TICKER.TO` distinct).

**Non-goals:** No automated global security-master ingestion, opaque UUID migration, or fuzzy identity matching.

**Acceptance criteria:** `TICKER` and `TICKER.TO` resolve as distinct canonical assets; provider identifiers map to canonical IDs; startup/refresh upsert is idempotent; OHLCV queries resolve via canonical assets; tests cover duplicate symbols across suffixes, idempotent re-sync, and missing mappings.

### MV-013 — Add classifications, custom tags, and asset collections
**Status:** DONE  
**Dependencies:** MV-012

**Goal:** Support asset organization via provenance-tracked provider classifications, many-to-many custom tags, and ordered saved collections (`docs/DESIGN_M4_M6.md §4`).

**Scope:**
- Add SQLite migration for `provider_classifications` (`scheme IN ('exchange', 'country', 'currency', 'sector', 'industry')` with `provider` and `provenance`), `tags` + `asset_tags` (many-to-many with normalized unique `slug`), and `collections` + `collection_items` (ordered by `position ASC`).
- Auto-populate deterministic exchange/country/currency provider classifications from unambiguous Yahoo symbol suffixes during sync (deferring sector/industry enrichment to a later seed/upstream feed).
- Add thin `/api/v1` REST endpoints for tags, asset-tag assignments, provider classification listing, and collection CRUD/reordering, then regenerate `frontend/src/api/generated.ts`.

**Non-goals:** No AI tag generation, dynamic tag engine, sector/industry scraping or seed-file ingestion, or elaborate taxonomy editor.

**Acceptance criteria:** Assets support multiple tags and tags apply to multiple assets; provider classifications remain separate from custom tags and retain provenance; collections support create/read/update/delete and ordered membership; transactional persistence tests cover relationships and cascade/delete rules; OpenAPI/TS staleness check passes.

---

## Milestone 5 — Market discovery and analytics

### MV-014 — Build initial Market Explorer
**Status:** DONE
**Dependencies:** MV-012, MV-013, MV-010

**Goal:** Provide a first usable asset discovery interface backed by canonical assets, classifications, tags, and collections (`docs/DESIGN_M4_M6.md §4`).

**Scope:**
- Extend `GET /api/v1/assets` with bounded pagination (`limit` default 50, max 200) and combinable filters: text search `q`, provider classifications (`exchange`, `currency`, `country`, plus `sector`/`industry` pass-through), custom tags, and `collection_id`.
- Build the initial Market Explorer view under `frontend/src/features/explorer/` using generated API types to browse/search assets, combine exchange/currency + custom tag filters, create/apply custom tags, and add selected assets into saved collections.

**Non-goals:** No full screening expression builder, dynamic classifications, sector/industry enrichment UI, or AI-assisted discovery.

**Acceptance criteria:** Users can search and combine classification/tag/collection filters; API responses are bounded/paginated; users can save selected assets into a collection; frontend mocked API tests + backend filter tests + OpenAPI/TS staleness check pass.

**Progress:**
- [x] Backend: Extended `GET /api/v1/assets` with bounded pagination, classification/tag/collection filters
- [x] Backend: Added comprehensive test suite (`test_mv014_asset_filters.py`, 22 tests)
- [x] Frontend: Generated updated TypeScript types from OpenAPI schema (openapi-typescript + staleness check pass)
- [x] Frontend: Built Market Explorer view (`frontend/src/features/explorer/`)
- [x] Frontend: Implemented asset search, filter, and collection management UI

### MV-015 — Implement initial reusable analytics primitives
**Status:** DONE  
**Dependencies:** MV-007

**Goal:** Add six pure-Python backend analytical functions with locked mathematical semantics (`docs/DESIGN_M4_M6.md §5`).

**Scope:**
- Implement 6 single-series primitives under `backend/src/market_visualizer/analytics/` (zero FastAPI imports):
  1. `returns` (`method="simple" | "log"`, default `"simple"`, decimal fractions)
  2. `sma` (rolling mean, strict `min_periods=window`)
  3. `ema` (`alpha = 2 / (window + 1)`, SMA-seeded at index `window - 1`)
  4. `rsi` (Wilder's smoothing `alpha = 1 / window`, default `14`, range `0–100`, `50.0` when flat, `100.0` when `avg_loss == 0` and `avg_gain > 0`)
  5. `rolling_volatility` (sample std `ddof=1` of simple returns, `annualization_factor: int | None = 252`)
  6. `drawdown` (peak-to-trough on adjusted `close`, values `<= 0.0`, plus `max_drawdown` / `peak_date` / `trough_date`)
- Strict full-window warmup emitting `None` (JSON `null`), never `NaN` or `Inf`; explicit input/output typed models with units and parameters.
- **Workflow note:** Write the deterministic golden test suite first, then implement against it.

**Non-goals:** No arbitrary custom formulas, machine learning, correlations (handled in `MV-016`), or chart UI.

**Acceptance criteria:** Golden test suite passes for all 6 primitives including warmup, flat-series, zero/negative-price, and invalid-window edge cases; zero `NaN`/`Inf` outputs; functions import and run without FastAPI.

### MV-016 — Add cross-asset comparison foundation
**Status:** DONE  
**Dependencies:** MV-015, MV-012

**Goal:** Compare 2–10 canonical assets on aligned daily calendars with normalized performance and pairwise return correlations (`docs/DESIGN_M4_M6.md §6`).

**Scope:**
- Implement multi-asset alignment and comparison under `analytics/comparisons/` + `application/` + thin `/api/v1` comparison endpoint:
  - Bounded to 2–10 assets and max `20000` aligned dates.
  - Calendar alignment: `alignment="inner"` (default, intersection of trading dates) and `alignment="outer_null"` (opt-in union with `null` gaps; no forward-fill).
  - Normalization: `normalization="base_100"` (default, `100.0` on first common non-null date), `"cumulative_return"`, or `"raw"`.
  - Pairwise Pearson return correlation matrix (+ optional rolling correlation window) on aligned simple returns (never raw prices).
  - Preserve per-series `currency`/`exchange`/`snapshot_date` and emit structured `warnings` (`MIXED_CURRENCIES`, `UNKNOWN_CURRENCY`, `PARTIAL_DATE_OVERLAP`, `DROPPED_NON_COMMON_DATES`, `NO_COMMON_DATES`).
- Re-export OpenAPI and regenerate `frontend/src/api/generated.ts`.
- **Workflow note:** Write deterministic golden tests (including US vs. `.TO` holiday misalignment, zero-overlap, and USD/CAD warning cases) before implementation.

**Non-goals:** No silent FX conversion, forward-fill alignment, intraday resampling, correlation network UI, or chart UI.

**Acceptance criteria:** Golden tests pass for `inner`/`outer_null` alignment, `base_100`/`cumulative_return`/`raw`, pairwise + rolling return correlation, zero-overlap handling, and mixed-currency/dropped-date warnings; OpenAPI/TS staleness check passes.

---

## Milestone 6 — Workspaces and interoperability

### MV-017 — Define versioned visualization/workspace configuration
**Status:** DONE
**Dependencies:** MV-011, MV-009, MV-015, MV-016

**Goal:** Persist versioned, validated visualization configurations and workspace layouts in SQLite (`docs/DESIGN_M4_M6.md §7`).

**Scope:**
- Add SQLite migration for separate `visualization_configs` and `workspaces` tables.
- Define Pydantic `schema_version: 1` models validated on both write and read:
  - Visualization discriminated union: `kind="price_time_series"` (single asset + `date_range` + optional `sma`/`ema` overlays) and `kind="asset_comparison"` (2–10 assets + `date_range` + `alignment` + `normalization`).
  - Workspace layout: ordered 1-or-2-column stack (`type="stack"`, `columns: 1 | 2`, `panels: [{panel_id, visualization_id, order, span}]`) referencing `visualization_configs` IDs.
- Add thin `/api/v1` CRUD endpoints for visualization configs and workspaces, rejecting broken references, unsupported schema versions, or malformed configs with structured `VALIDATION_ERROR` responses.
- Re-export OpenAPI and regenerate `frontend/src/api/generated.ts`.

**Non-goals:** No freeform `(x, y, w, h)` drag-and-drop grid, plugin framework, saved screening configs, or duplicating market-data rows.

**Acceptance criteria:** Workspaces reference `visualization_configs` IDs; `schema_version: 1` is validated on save and load; saving never embeds market-data rows; invalid/unsupported configs return structured error feedback; SQLite persistence + API contract tests + OpenAPI/TS staleness check pass.

### MV-018 — Build initial workspace UI
**Status:** DONE  
**Dependencies:** MV-017, MV-010

**Goal:** Compose, render, and save a simple stack-layout workspace containing reusable price charts with optional SMA/EMA overlays (`docs/DESIGN_M4_M6.md §7`).

**Scope:**
- Build workspace management UI under `frontend/src/features/workspaces/` using generated API types: create, rename, open, delete, and manually save workspaces.
- Support adding, configuring, reordering, and removing `price_time_series` panels in the 1-or-2-column stack layout.
- Extend the reusable `MV-009` D3 chart component (via optional typed overlay props) to render same-axis `SMA` and `EMA` overlay lines computed by the backend (`MV-015`), and restore full panel configs on reload/restart.

**Non-goals:** No drag-and-drop grid editor, multi-line `asset_comparison` panel UI, separate-axis sub-panel indicators (RSI/drawdown/volatility), or real-time collaboration.

**Acceptance criteria:** Workspaces and `price_time_series` + SMA/EMA overlay configs survive browser/application restart; workspaces store configuration references only; frontend mocked integration tests + `tsc --noEmit` + `eslint` + `vitest` pass.

### MV-019 — Add data export and documented Python access
**Status:** IN PROGRESS  
**Dependencies:** MV-007, MV-015, MV-016

**Goal:** Make bounded query and analytical results reusable outside the UI via CSV/Parquet export and documented direct Python access (`docs/DESIGN_M4_M6.md §8`).

**Scope:**
- Add bounded CSV and Parquet export endpoints (and service helpers) for single-asset OHLCV (+ optional `MV-015` indicators) and `MV-016` comparisons:
  - Plain RFC 4180 CSV (no `#` comment headers) with explicit tidy provenance columns (`asset_id`, `dataset_id`, `trading_date`, `currency`, `price_adjustment`, `snapshot_date`, ...) + safe `X-MV-*` headers.
  - Parquet with tidy columns + UTF-8 Arrow schema key-value metadata (`mv.*`).
  - Enforce bounds (`max_rows = 20000`, `max_assets = 10`); reject unbounded full-lake requests.
- Add concise Python interoperability documentation and verified runnable examples (`docs/PYTHON_ACCESS.md` or scripts) demonstrating catalog lookup, OHLCV retrieval, `MV-015` analytics, and `MV-016` comparisons without running FastAPI.

**Non-goals:** No in-app notebook execution and no unbounded full-lake export.

**Acceptance criteria:** CSV loads cleanly without special comment flags; Parquet preserves tidy columns and Arrow `mv.*` metadata; bounds are enforced and documented; Python examples execute cleanly against temp fixtures without starting HTTP server.

---

## Later backlog candidates (not MVP blockers)

- Candlesticks, heatmaps, scatter plots, histograms, correlation matrices, treemaps, and rankings.
- More dataset adapters: macro, fundamentals, on-chain, ownership/flows, and alternative data.
- Additional indicators and statistical tools.
- Saved standalone visualizations and screening configurations.
- Dynamic classifications.
- News/filing monitoring and human-reviewed AI tag suggestions.
- More sophisticated job persistence/cancellation.
- Measured caching and performance improvements.
- Custom formulas and user-authored visualization extensions with an explicit safety model.

## Ralph execution rule

Run tickets in dependency order. A ticket is not complete until acceptance criteria and tests pass. Stop for user review at each milestone, especially after MV-010.
