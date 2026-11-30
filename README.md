# Market Visualizer

A local-first financial visualization and market exploration platform.

## Starting point

The product PRD remains the product authority. This pack adds the technical design and an initial implementation backlog. Review these documents against the actual market-data lake before implementation.

## First working milestone

Build one complete vertical slice:

1. Discover one supported historical OHLCV dataset in the existing Parquet lake.
2. Query it through DuckDB.
3. Expose it through FastAPI using a typed API contract.
4. Request it from a React + TypeScript frontend.
5. Render an interactive time-series chart using D3.

The first chart proves the architecture end to end. It is not the complete visualization studio.

## Documents

- `docs/ARCHITECTURE.md` — system architecture, runtime boundaries, and data flow.
- `docs/MODULES.md` — module responsibilities and dependency rules.
- `docs/API_CONTRACTS.md` — API and schema principles.
- `docs/DATA_MODEL.md` — asset, dataset, and application metadata concepts.
- `docs/DEVELOPMENT_WORKFLOW.md` — single-agent development and review workflow.
- `tickets/backlog.md` — initial sequenced implementation backlog.

## Before implementation

1. Add the accepted PRD as `docs/PRD.md` (or update references to its actual location).
2. Confirm the real market-data lake path and inspect its directory/schema conventions.
3. Review MV-001 before writing application code.
4. Do not invent, reorganize, or migrate the existing data lake schema during initial setup.

## Guiding principles

- Local-first and single-user initially.
- Modular monolith, not distributed services.
- Prefer the simplest implementation that meets a demonstrated requirement.
- Parquet remains the market-data source of truth.
- SQLite stores application metadata, not historical market data.
- Analytical logic belongs in reusable Python modules, not FastAPI route handlers.
- Frontend handles interaction and rendering; backend owns reusable data preparation and analytical calculations.
- No LLM in the runtime application.
- No trading execution, trade controls, or automated investment decisions.
- No arbitrary SQL or filesystem access exposed through the API.
- No arbitrary user-supplied code execution in the initial version.
