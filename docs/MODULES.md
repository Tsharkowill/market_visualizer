# Module Boundaries

## 1. Principles

- Modular monolith; no independently deployed internal services.
- Modules own their logic and expose intentional interfaces.
- Dependencies flow toward domain/application capabilities, not sideways through implementation details.
- FastAPI routes are adapters, not business-logic containers.
- Add directories when implementation reaches them; this is a logical design, not a requirement to create empty scaffolding for every future feature.

## 2. Proposed repository layout

```text
market-visualizer/
├── frontend/
│   └── src/
│       ├── app/
│       ├── components/
│       ├── features/
│       │   ├── explorer/
│       │   ├── assets/
│       │   ├── comparisons/
│       │   └── workspaces/
│       ├── visualizations/
│       ├── api/
│       ├── state/
│       └── types/
├── backend/
│   ├── api/
│   │   ├── routes/
│   │   └── schemas/
│   ├── application/
│   ├── catalog/
│   ├── data_access/
│   ├── assets/
│   ├── analytics/
│   │   ├── indicators/
│   │   ├── statistics/
│   │   ├── comparisons/
│   │   └── transformations/
│   ├── screening/
│   ├── workspaces/
│   ├── jobs/
│   ├── storage/
│   └── tests/
├── config/
├── scripts/
├── tickets/
└── docs/
```

The actual Python package may use a `src/` layout if that improves packaging/import hygiene. Choose one convention in the foundation ticket and apply it consistently.

## 3. Backend responsibilities

### `api/`
FastAPI construction, route registration, HTTP schemas, REST endpoints, SSE endpoints, and HTTP error mapping. No analytical algorithms or substantive DuckDB query logic in route handlers.

### `application/`
Coordinates use cases across modules. Provides service functions called by routes and reusable by other Python clients where appropriate.

### `catalog/`
Dataset metadata definitions, catalog models, discovery, schema/file validation, coverage metadata, and dataset lookup. Must not expose arbitrary file access to API callers.

### `data_access/`
DuckDB connection lifecycle, dataset-specific query adapters, safe query construction, and conversion to typed internal results. Read-only access to the lake. No frontend presentation logic.

### `assets/`
Canonical asset identity, provider identifier mapping, provider classifications, custom tags, and asset collections/watchlists. Ticker symbols must not be treated as globally unique identifiers.

### `analytics/`
Reusable transformations, indicators, statistics, and comparison calculations. Use pure functions where practical, with explicit inputs, parameters, units, and output semantics. No FastAPI dependency.

### `screening/`
Composable screening conditions and query execution. Uses catalog, data-access, asset, and analytics interfaces. No arbitrary user-supplied Python or SQL execution initially.

### `workspaces/`
Workspace persistence, versioned workspace/visualization configuration models, layout/component references, and configuration validation/migration. Does not store market-data rows.

### `jobs/`
In-process background job lifecycle, status, progress, and result references. SSE transport belongs in API adapters. Job persistence across restarts is out of initial scope.

### `storage/`
SQLite connection/session management and migrations for application metadata. Not a store for market-data history.

## 4. Frontend responsibilities

### `app/`
Application bootstrap, routing, navigation, and global layout.

### `components/`
Reusable UI primitives and common components. Avoid placing feature-specific workflows here.

### `features/`
User-facing feature areas such as explorer, assets, comparisons, and workspaces. Feature components compose API calls and reusable visualizations.

### `visualizations/`
Reusable chart components. Each has typed data/configuration props and manages its D3 lifecycle cleanly within React. Start with the first required chart; do not build a generic plugin framework.

### `api/`
Typed API client and request handling. Generated OpenAPI types are the source for API contract types. Keep transport concerns out of chart components.

### `state/`
Shared frontend state only where it is genuinely shared. Keep transient state local to components. Avoid a heavyweight state library without a demonstrated need.

## 5. Dependency rules

```text
API routes -> application services -> catalog/data_access/assets/analytics/etc.
analytics -> small shared domain types/utilities (not FastAPI)
data_access -> catalog definitions and DuckDB
frontend features -> frontend API client -> FastAPI
frontend visualizations -> typed data/configuration props
```

Avoid circular dependencies, route handlers importing one another's internals, analytics importing FastAPI, data access importing frontend code, visualization components issuing SQL, or frontend duplicating authoritative backend calculations.

## 6. First vertical slice

```text
React chart view
  -> typed frontend API client
  -> FastAPI OHLCV endpoint
  -> application service
  -> data-access query
  -> DuckDB
  -> existing Parquet OHLCV data
```

Keep this slice narrow: one verified dataset layout, one asset, one date range, and one basic time-series visualization. Expand only after the path is tested.
