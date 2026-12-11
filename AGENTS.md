# AGENTS.md — Market Visualizer

Operational instructions for coding agents working in this repository. Keep sessions narrow, verifiable, and strictly within the assigned ticket.

## 1. Source-of-Truth Reading Order

Before writing code for any ticket, read only what applies in this order:
1. Assigned ticket and its dependencies in `tickets/backlog.md`.
2. `docs/discovery/MV-001-lake-discovery.md` (mandatory for any catalog, data-access, asset, or OHLCV work).
3. Relevant design docs:
   - `docs/PRD.md` — product scope & boundaries (product authority).
   - `docs/ARCHITECTURE.md` — runtime boundaries, data flow, non-goals.
   - `docs/MODULES.md` — directory layout & dependency rules.
   - `docs/API_CONTRACTS.md` — `/api/v1` REST, OpenAPI/TS generation, error model.
   - `docs/DATA_MODEL.md` — canonical asset IDs, catalog, SQLite metadata.
   - `docs/DESIGN_M4_M6.md` — locked Milestone 4–6 (`MV-011`–`MV-019`) schemas, math formulas, comparison rules, and export contracts.
   - `docs/DEVELOPMENT_WORKFLOW.md` — workflow & testing rules.
4. Existing code and tests in the areas you plan to touch.

## 2. Hard Rules (Never Violate)

- **Git:** Never run `git commit`, `git push`, `git merge`, `git rebase`, or destructive resets (`git reset --hard`, `git checkout --`). The user reviews diffs and commits manually.
- **Scope:** Implement **only** the assigned ticket's stated scope. Never start a second ticket, refactor unrelated files, or add empty scaffolding for future modules.
- **Data Lake (Read-Only):** Never write to, modify, move, or reorganize `~/market_data` or any configured market-data lake path.
- **No Hardcoded Paths:** Never hardcode developer-specific paths (e.g., `/home/sharko/...`) in application code, tests, scripts, or Dockerfiles. Receive paths via configuration/environment variables.
- **No Market Data in SQLite:** Parquet is canonical for historical market data. SQLite stores application metadata only (workspaces, tags, collections, asset registry, settings).
- **Thin API Routes:** FastAPI route handlers validate requests, call `application/` services, and map responses/errors. Never put DuckDB queries or analytical calculations in `api/routes/`.
- **Analytics Isolation:** Code under `analytics/` must not import FastAPI or HTTP objects; it must be importable directly from Python scripts/notebooks.
- **Generated API Types:** Backend Pydantic/FastAPI OpenAPI is the single contract source. Never hand-edit generated frontend API types or maintain manual duplicates.
- **Security Boundaries:** Never expose arbitrary SQL execution, raw host filesystem paths, stack traces, or arbitrary user code execution through the API.
- **Product Boundaries:** No runtime LLM/AI dependencies, no trade execution or brokerage code, no microservices.
- **Truthful Completion:** Never mark a ticket `DONE` in `tickets/backlog.md` unless **every** acceptance criterion is met and **every** required test/check passes. If blocked or failing, set status to `BLOCKED` (or leave `IN PROGRESS`) and report why.

## 3. Verified Data-Lake Invariants (from MV-001)

Apply these rules for `MV-005`–`MV-010` and any `yfinance` equity work:
- **First dataset ID:** `yfinance-eq-ohlcv` (`frequency: "1d"`, `price_adjustment: "split_and_dividend_adjusted"`).
- **Physical layout (current):** `yfinance/{TICKER}/ohlcv.parquet` — one full-history file per ticker. Legacy `yfinance/{TICKER}/ohlcv/{YYYY-MM-DD}/ohlcv_{TICKER}_{YYYY-MM-DD}.parquet` snapshots are still supported (scan newest-first via Parquet footer metadata; skip `num_rows == 0` placeholders; never glob across dates). Reported `snapshot_date` is the file mtime for the flat layout.
- **Trading date:** In the current layout `Date` is a plain `DATE` (use as-is). For legacy tz-aware `TIMESTAMPTZ` (`00:00 America/New_York`) always use `("Date" AT TIME ZONE 'America/New_York')::DATE`. The query layer picks the expression from the file schema. Return ISO `YYYY-MM-DD` `trading_date`.
- **Distinct exchange suffixes:** Preserve directory names verbatim as `provider_symbol`. Treat `TICKER` and `TICKER.TO` as **separate** assets (different exchanges/currencies). Before `MV-012`, use deterministic namespaced IDs (`yfinance:{TICKER}`, e.g. `yfinance:AAPL`, `yfinance:AAUC.TO`).
- **Out of initial slice:** Exclude `coingecko/` (hourly price/mcap/vol, not OHLCV) and `macro/` (placeholder test fixtures) from the first vertical slice.

## 4. Architecture & Dependency Direction

Modular monolith: one Python backend (`FastAPI` + `DuckDB` + `SQLite`), one `React` + `TypeScript` + `D3` frontend.

```text
Frontend views/features -> generated API client -> FastAPI routes
FastAPI routes -> application services -> catalog / data_access / assets / analytics / workspaces / storage
data_access -> catalog definitions + DuckDB (read-only Parquet)
analytics -> shared domain types/utilities only (NO FastAPI)
Frontend visualizations -> typed data/config props only (NO direct API/SQL calls)
```

Create module directories only when a ticket requires them (see `docs/MODULES.md`).

## 5. Locked Stack & Configuration Defaults

Use these defaults across `MV-002`–`MV-010` (do not swap tools without user approval):
- **Backend:** Python `3.12` (Docker base `python:3.12-slim`), `uv` + `pyproject.toml`, `src/` layout (`backend/src/market_visualizer/`), `FastAPI`, `Pydantic v2`, `DuckDB`, `ruff` (lint + format), `pytest`.
- **Frontend:** `Vite` + `React` + `TypeScript` (`strict: true`), `npm`, `D3`, `Vitest` + `@testing-library/react` + `jsdom`, `ESLint`.
- **OpenAPI → TS (`MV-004`):** `scripts/export_openapi.py` exports `app.openapi()` offline (no running server required); `openapi-typescript` generates `frontend/src/api/generated.ts` (never hand-edited).
- **Dev & Docker Networking (`MV-002`–`MV-003`):** Backend listens on port `8000`. Local dev uses Vite's `/api` proxy to `http://localhost:8000`. Docker frontend serves static assets via `nginx` and reverse-proxies `/api/*` to `http://backend:8000` so the browser reaches the backend without CORS hacks or hardcoded host URLs.
- **Environment Variables:**
  - `MARKET_DATA_LAKE_PATH` — read-only path to the Parquet lake (e.g., `/data/market_data` in Docker).
  - `APP_DATA_DIR` — writable host-persisted app data directory (e.g., `/data/app` in Docker).
  - `SQLITE_DB_PATH` — SQLite metadata DB path (default `${APP_DATA_DIR}/market_visualizer.db`, used from `MV-011`).
  - `API_PORT` — backend port (default `8000`).
- **API Error Envelope:** All `/api/v1` errors return `{"error": {"code": "<MACHINE_CODE>", "message": "<safe human message>", "details": <optional object/list>}}` (never raw stack traces, SQL, or host paths).

## 6. Per-Ticket Execution Workflow

1. Confirm dependencies of the assigned ticket are `DONE` in `tickets/backlog.md`. If a prerequisite is incomplete, stop and report the blocker.
2. Read the ticket, relevant docs, and existing code/tests.
3. Implement only the ticket's stated scope, respecting all Hard Rules and module boundaries.
4. Write/update **deterministic** automated tests using small temporary fixtures (temp Parquet files, temp SQLite DBs, mocked API responses). Routine automated tests must **never** require `~/market_data`.
5. Run linting, formatting checks, typechecks, and the relevant test suites.
6. If a contract, module boundary, data model, deployment config, or key command changed, update the relevant doc (and Section 7 below) in the same ticket.
7. Update the ticket status in `tickets/backlog.md` only if all acceptance criteria and checks pass.
8. Output the Handoff Report (Section 8) and **stop** for user/reviewer inspection.

## 7. Project Commands

> **Maintainer note:** Populate exact commands here during `MV-002`, `MV-003`, and `MV-004`, and keep them current whenever tooling changes.

| Check / Task | Command |
|---|---|
| Backend install / sync | `cd backend && uv sync --all-extras` |
| Backend dev server | `cd backend && uv run uvicorn market_visualizer.main:app --host 0.0.0.0 --port 8000` |
| Backend tests | `cd backend && uv run pytest -q` |
| Backend lint & format check | `cd backend && uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/` |
| Frontend install | `cd frontend && npm install` |
| Frontend dev server | `cd frontend && npm run dev` |
| Frontend tests | `cd frontend && npm run test` |
| Frontend typecheck & lint | `cd frontend && npm run typecheck && npm run lint` |
| Export OpenAPI & generate TS types | `cd backend && uv run python ../scripts/export_openapi.py && cd ../frontend && npm run generate:types` |
| Check generated TS types are up to date | `cd frontend && npm run check:types` |
| Python-access example (MV-019) | `cd backend && MARKET_DATA_LAKE_PATH=<lake> APP_DATA_DIR=<dir> uv run python ../scripts/python_access_example.py` |
| Docker Compose config | `docker compose config` |
| Docker Compose build & start | `docker compose up --build` |
| Docker Compose stop | `docker compose down` |

## 8. Required Handoff Report Format

End every ticket session with this exact structure so the user and reviewer can verify the work quickly:

```markdown
## Ticket Report: <MV-XXX> — <Title>
**Result:** DONE | BLOCKED | NEEDS_REVIEW

### Summary
- 2–4 bullets describing what was implemented.

### Files Changed
- `path/to/file` — brief purpose (created / modified / deleted)

### Decisions & Assumptions
- Any implementation choices or assumptions made within ticket scope.

### Verification Run
For each command run (tests, linters, typechecks, manual checks):
- Command: `<exact command>`
- Output summary: `<pass/fail counts, test names or key output — never just "all passed">`

### Acceptance Criteria Checklist
- [x] <AC 1> — <evidence / test name>
- [x] <AC 2> — <evidence / test name>

### Blockers / Follow-up Tickets
- Any unresolved issues or out-of-scope improvements discovered (do not implement them in this ticket).
```
