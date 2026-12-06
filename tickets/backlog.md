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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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
**Status:** TODO  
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

### MV-011 — Add SQLite application metadata foundation
**Status:** TODO  
**Dependencies:** MV-002, MV-003

**Goal:** Introduce persistent SQLite storage for application-owned metadata.

**Scope:** Configure database file outside container lifecycle; add schema migration tooling; establish connection lifecycle; add minimal persistence test.

**Non-goals:** No market data in SQLite and no large repository abstraction framework.

**Acceptance criteria:** Database created at configured path; migrations repeatable; data survives container restart; tests use temporary SQLite databases.

### MV-012 — Implement canonical asset registry
**Status:** TODO  
**Dependencies:** MV-011, MV-001

**Goal:** Establish stable asset identity independent of ticker symbols.

**Scope:** Inspect current lake identifiers; define canonical asset model and provider identifier mapping; add lookup by canonical ID and provider identifier; preserve exchange/provider context.

**Non-goals:** No automated global security-master ingestion or fuzzy identity matching without review.

**Acceptance criteria:** Same-symbol assets on different exchanges/providers can be distinguished; provider identifiers map to canonical IDs; initial OHLCV records resolve to canonical assets; tests cover duplicate symbols and missing mappings.

### MV-013 — Add classifications, custom tags, and asset collections
**Status:** TODO  
**Dependencies:** MV-012

**Goal:** Support asset organization and reusable collections.

**Scope:** Separate provider classifications from custom tags; implement many-to-many tag assignments; implement saved asset collections/watchlists; add minimal API operations.

**Non-goals:** No AI tag generation, dynamic tag engine, or elaborate taxonomy editor.

**Acceptance criteria:** Assets support multiple tags; tags apply to multiple assets; provider classifications retain provenance; collections support create/read/update and ordered membership if needed; persistence tests cover relationships.

---

## Milestone 5 — Market discovery and analytics

### MV-014 — Build initial Market Explorer
**Status:** TODO  
**Dependencies:** MV-012, MV-013

**Goal:** Provide a first usable asset discovery interface.

**Scope:** Browse/search supported assets; filter by provider classifications and custom tags; add assets to saved collections; use bounded/paginated API responses.

**Non-goals:** No full screening expression builder, dynamic classifications, or AI-assisted discovery.

**Acceptance criteria:** Search/filter supported assets; combine filters; bound results; save selected assets into a collection.

### MV-015 — Implement initial reusable analytics primitives
**Status:** TODO  
**Dependencies:** MV-007

**Goal:** Add a small set of backend analytical functions with explicit semantics.

**Scope:** Initial returns, rolling mean, volatility, and drawdown calculations as separately tested Python functions. Define parameters, output columns, units, and missing-data behaviour.

**Non-goals:** No arbitrary custom formulas, machine learning, or huge indicator catalogue.

**Acceptance criteria:** Documented input/output semantics; deterministic fixtures verify outputs; missing values and insufficient lookback are explicit; functions import without starting FastAPI.

### MV-016 — Add cross-asset comparison foundation
**Status:** TODO  
**Dependencies:** MV-015, MV-012

**Goal:** Compare a small selection of assets on aligned time axes.

**Scope:** Retrieve multiple canonical assets; define date alignment and missing-observation behaviour; support normalized/relative performance; return typed comparison results.

**Non-goals:** No correlation network or advanced statistical suite; do not assume common currency/frequency.

**Acceptance criteria:** Multiple assets compare over requested period; alignment/missing-data semantics documented and tested; normalization baseline explicit; currency/frequency caveats preserved.

---

## Milestone 6 — Workspaces and interoperability

### MV-017 — Define versioned visualization/workspace configuration
**Status:** TODO  
**Dependencies:** MV-011, MV-009

**Goal:** Persist reusable visualization configurations and workspace layouts.

**Scope:** Define schema/version; workspace layout and component references; persist/retrieve in SQLite; validate on load.

**Non-goals:** No drag-and-drop editor, plugin framework, or saved screening configurations.

**Acceptance criteria:** Workspace stores references to visualization configurations; configuration is versioned and validated; saving does not duplicate market-data rows; invalid configuration gives useful feedback.

### MV-018 — Build initial workspace UI
**Status:** TODO  
**Dependencies:** MV-017, MV-010

**Goal:** Compose and save a simple workspace containing reusable visualizations.

**Scope:** Create, rename, open, and save workspace; add first chart component; restore chart configuration on reload.

**Non-goals:** No complex responsive layout editor or collaboration.

**Acceptance criteria:** Workspace survives browser/application restart; chart configuration restored; workspace stores references/configuration, not duplicated data.

### MV-019 — Add data export and documented Python access
**Status:** TODO  
**Dependencies:** MV-007, MV-015

**Goal:** Make queried data and analytical results reusable outside the UI.

**Scope:** CSV and Parquet export for bounded query/analysis results; document Python use of catalog, data access, and analytics; preserve identifiers, timestamps, units, and provenance.

**Non-goals:** No notebook execution inside app and no unbounded full-lake export.

**Acceptance criteria:** User can export selected result to CSV and Parquet; key metadata/semantics preserved; Python examples work without HTTP server; export limits documented.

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
