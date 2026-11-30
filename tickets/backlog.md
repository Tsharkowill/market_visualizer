# Initial Implementation Backlog

This is a proposed sequential backlog. Review ticket scopes against the actual repository and market-data lake before implementation. Do not start all tickets at once.

Status values: `TODO`, `IN PROGRESS`, `BLOCKED`, `DONE`.

---

## Milestone 0 — Repository and environment discovery

### MV-001 — Inspect the existing market-data lake
**Status:** TODO  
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

**Goal:** Create the minimal maintainable frontend/backend structure.

**Scope:**
- Set up Python backend package and dependency management.
- Set up React + TypeScript frontend.
- Add formatting/linting and basic test runners for each side.
- Add minimal developer instructions.
- Add a basic health endpoint and frontend application shell.

**Non-goals:** No market-data query, authentication, elaborate state-management framework, or empty scaffolding for every future module.

**Acceptance criteria:**
- Frontend and backend start locally using documented commands.
- Backend health endpoint responds successfully.
- Frontend loads and can display backend health.
- Formatting/linting and minimal tests run.
- Dependency versions and setup commands are documented.

**Tests:** Backend health endpoint test; frontend smoke/render test; basic toolchain checks.

### MV-003 — Add Docker Compose runtime and persistent configuration
**Status:** TODO  
**Dependencies:** MV-002

**Goal:** Run the app using the intended local Docker deployment.

**Scope:**
- Add frontend and backend services in Docker Compose.
- Configure external market-data lake path and application-data path.
- Persist SQLite/application data outside container lifecycle.
- Mount the market-data lake read-only into the backend.
- Add minimal health checks.

**Non-goals:** No public deployment, reverse-proxy stack, multi-user authentication, or container per internal module.

**Acceptance criteria:**
- `docker compose up` starts frontend and backend.
- Frontend reaches backend over the service network.
- Backend sees the configured lake mount as read-only.
- Application metadata persists across container recreation.
- No developer-specific absolute path is hardcoded into the image.

**Tests:** Compose configuration validation; health checks; manual persistence and read-only mount verification.

### MV-004 — Establish typed API contract generation
**Status:** TODO  
**Dependencies:** MV-002

**Goal:** Make backend Pydantic/OpenAPI definitions the source of truth for frontend API types.

**Scope:**
- Define a typed health response as the first contract.
- Generate/export OpenAPI.
- Generate corresponding TypeScript types.
- Document a reproducible generation command.
- Add a check or procedure to detect stale generated types.

**Non-goals:** Do not define every future endpoint or hand-maintain duplicate API types.

**Acceptance criteria:**
- OpenAPI is generated from FastAPI.
- TypeScript generation works from that document.
- Process is documented and repeatable.
- Health contract test verifies the response shape.

**Tests:** OpenAPI generation check; backend response schema test; TypeScript typecheck.

---

## Milestone 2 — Dataset catalog and data access

### MV-005 — Define initial dataset catalog models and metadata
**Status:** TODO  
**Dependencies:** MV-001, MV-002

**Goal:** Represent the verified OHLCV dataset in a structured catalog.

**Scope:**
- Define typed dataset metadata models.
- Include stable dataset ID, type, schema/fields, logical location, frequency, coverage, known units/currency, provenance, and date semantics.
- Add an explicit definition for the verified first OHLCV dataset.
- Separate logical dataset identity from physical paths.

**Non-goals:** No full catalog UI, speculative support for all future dataset types, or invented metadata.

**Acceptance criteria:** The first dataset is described by explicit metadata; metadata validates and loads; dataset-specific semantics are preserved; valid/invalid metadata tests exist.

### MV-006 — Implement dataset discovery and validation
**Status:** TODO  
**Dependencies:** MV-005

**Goal:** Check configured lake contents against explicit catalog definitions.

**Scope:** Inspect configured locations for expected files; validate expected files/schema where practical; derive coverage where possible; report missing or incompatible data clearly.

**Non-goals:** No ingestion/repair, broad filesystem indexing, or ambiguous schema inference.

**Acceptance criteria:** Catalog reports first dataset availability; missing/incompatible files produce actionable diagnostics; discovery never writes to the lake; tests use temporary fixtures.

### MV-007 — Implement DuckDB read-only data access
**Status:** TODO  
**Dependencies:** MV-005, MV-006

**Goal:** Query the first verified OHLCV dataset through DuckDB.

**Scope:** Configure DuckDB access to the read-only lake; implement a narrow dataset-specific OHLCV query; use safe parameterized query construction; bound by canonical asset identifier and date range; return typed internal results.

**Non-goals:** No arbitrary SQL endpoint, broad query builder, or writes to source Parquet.

**Acceptance criteria:** Known asset/date range returns expected rows; rows are ordered; empty ranges are predictable; invalid inputs are safe; source lake remains unchanged.

**Tests:** Temporary Parquet fixture with known values; empty-range and invalid-input tests; read-only verification where supported.

### MV-008 — Expose catalog and OHLCV through FastAPI
**Status:** TODO  
**Dependencies:** MV-004, MV-006, MV-007

**Goal:** Provide typed REST endpoints for the first vertical slice.

**Scope:** Dataset list/detail for the first catalog; bounded OHLCV endpoint; Pydantic request/response schemas; consistent error mapping.

**Non-goals:** No screening endpoint, arbitrary query endpoint, or visualization UI.

**Acceptance criteria:** API returns dataset metadata and verified sample data; schemas appear in OpenAPI; unknown dataset/asset and invalid range return documented errors; route handlers contain no analytical or DuckDB implementation logic.

**Tests:** API tests with temporary fixtures; contract/schema tests; error-path tests.

---

## Milestone 3 — First complete visualization

### MV-009 — Build a reusable time-series chart
**Status:** TODO  
**Dependencies:** MV-002, MV-004

**Goal:** Render a basic interactive time-series chart using React and D3.

**Scope:** Typed chart props/configuration; date/time x-axis and close-price y-axis; hover inspection/tooltip; reasonable resize behaviour; loading/empty/error states at view level; isolate D3 lifecycle within the component.

**Non-goals:** No full charting framework, arbitrary user-authored D3, indicator overlays, or complex multi-axis chart.

**Acceptance criteria:** Renders deterministic fixture data; axes and plotted values match inputs; hover displays observation details; empty/loading states work; component is reusable with different datasets/configurations.

**Tests:** Component rendering tests; representative and empty data tests; TypeScript typecheck.

### MV-010 — Connect the chart to live backend OHLCV data
**Status:** TODO  
**Dependencies:** MV-008, MV-009

**Goal:** Complete the first end-to-end vertical slice.

**Scope:** Simple asset/date-range selection; typed API request; pass returned data to chart; show asset/dataset context; handle loading, empty, and API errors.

**Non-goals:** No full Market Explorer, saved workspaces, indicators, or broad asset-search UI.

**Acceptance criteria:** User selects supported sample asset/date range; frontend retrieves data through FastAPI; chart displays actual Parquet-backed observations; errors are understandable; frontend has no direct lake/DuckDB access; manual end-to-end verification is documented.

**Tests:** Frontend API-client or mocked integration tests; deterministic backend endpoint tests; manual check against configured sample lake.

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
