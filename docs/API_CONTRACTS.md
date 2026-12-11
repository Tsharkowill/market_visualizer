# API Contracts

## 1. Contract-first principles

The API is a stable boundary between React and Python application services.

- Define request and response models using Pydantic.
- Let FastAPI generate OpenAPI.
- Generate frontend TypeScript types/client definitions from OpenAPI.
- Do not manually maintain duplicate API type definitions.
- Add contract tests for important endpoints.
- Treat breaking contract changes as deliberate changes requiring updates to both sides and tests.

Use `scripts/export_openapi.py` to export FastAPI's OpenAPI schema offline and `openapi-typescript` to generate frontend TypeScript types (`frontend/src/api/generated.ts`). Keep the process reproducible and document the exact commands in `AGENTS.md`.

## 2. API conventions

Initial base path: `/api/v1`.

Use resource-oriented REST endpoints and standard HTTP semantics. Use ISO 8601 timestamps and explicit timezone expectations. Use stable canonical asset IDs rather than symbols alone.

Use pagination for potentially large collections. Avoid unbounded screening results or large raw time series by default.

## 3. Initial endpoint candidates

These are design targets, not a requirement to implement every endpoint during foundation setup.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Basic application health |
| GET | `/api/v1/datasets` | List supported/discovered datasets |
| GET | `/api/v1/datasets/{dataset_id}` | Dataset metadata and coverage |
| GET | `/api/v1/assets` | Search/list assets |
| GET | `/api/v1/assets/{asset_id}` | Canonical asset details |
| GET | `/api/v1/assets/{asset_id}/ohlcv` | Retrieve historical OHLCV |
| GET | `/api/v1/assets/{asset_id}/ohlcv/export` | Bounded CSV/Parquet OHLCV (+indicators) export (MV-019) |
| GET | `/api/v1/comparison/export` | Bounded CSV/Parquet comparison export (MV-019) |
| POST | `/api/v1/jobs` | Start a supported background operation |
| GET | `/api/v1/jobs/{job_id}` | Retrieve job status |
| GET | `/api/v1/jobs/{job_id}/events` | SSE status/progress stream |
| GET | `/api/v1/jobs/{job_id}/result` | Retrieve completed job result |

Implement endpoints only when a feature ticket requires them.

## 4. Initial OHLCV response concept

The first chart endpoint (`GET /api/v1/assets/{asset_id}/ohlcv`) accepts a bounded request:
- Canonical asset ID (`asset_id`, e.g., `yfinance:AAPL`, `yfinance:AAUC.TO` in Milestone 2; URL-encoded when needed).
- Optional `dataset_id` (defaults to `yfinance-eq-ohlcv` for the first vertical slice).
- Optional `start_date` and `end_date` (ISO `YYYY-MM-DD`, exchange-local trading dates; reject `start_date > end_date`).
- Enforce a reasonable maximum bar bound (e.g., default full range up to `20000` daily rows; reject invalid limits).

The response includes:
- `asset_id`, `provider_symbol`, `dataset_id`, `frequency` (`"1d"`), `price_adjustment` (`"split_and_dividend_adjusted"`), `currency` (when unambiguously known, e.g. `"CAD"` for `.TO`, else `null`), `exchange_timezone` (`"America/New_York"`).
- `bars`: ordered ascending by `trading_date`, each containing:
  - `trading_date` (ISO `YYYY-MM-DD`, derived via `("Date" AT TIME ZONE 'America/New_York')::DATE`)
  - `open`, `high`, `low`, `close`, `volume`
  - `dividends`, `stock_splits`
- `coverage` / notes (e.g. `snapshot_date`, `row_count`, `truncated`).

Do not assume all datasets share columns, currencies, frequencies, or timestamp conventions. The first endpoint supports only the verified `yfinance-eq-ohlcv` schema from `docs/discovery/MV-001-lake-discovery.md`.

## 5. Error model

All `/api/v1` error responses use a consistent JSON envelope:

```json
{
  "error": {
    "code": "ASSET_NOT_FOUND",
    "message": "Asset 'yfinance:UNKNOWN' was not found in dataset 'yfinance-eq-ohlcv'.",
    "details": null
  }
}
```

Standard error codes and HTTP statuses:
- `VALIDATION_ERROR` (`422` / `400`) — invalid query parameters, malformed date, `start_date > end_date`, invalid `asset_id` format.
- `DATASET_NOT_FOUND` (`404`) — unknown dataset ID.
- `ASSET_NOT_FOUND` (`404`) — unknown asset ID.
- `DATA_UNAVAILABLE` (`404` or `503`) — dataset/lake unavailable or requested data has no valid snapshot.
- `UNSUPPORTED_OPERATION` (`400` / `501`) — unsupported dataset or parameter combination.
- `INTERNAL_ERROR` (`500`) — unexpected backend failure.

Do not leak host filesystem paths, SQL text, secrets, or stack traces to the browser. Detailed exceptions belong in server logs.

## 6. Background jobs

A job response should include:
- `job_id`
- `status`
- `progress` when available
- `message` or safe error information
- timestamps where useful
- result reference/endpoint when completed

SSE events should carry a job identifier, event type, and current status/progress. Clients must be able to recover by polling REST job status if an SSE connection drops.

## 7. OpenAPI and TypeScript generation

The backend owns canonical schema definitions. The frontend consumes generated types/client definitions.

Document:
1. How to export/retrieve OpenAPI.
2. How to generate TypeScript types.
3. How tests or checks detect stale generated artifacts, if committed.
4. Which side owns contract changes.

Do not hand-edit generated API types. Keep handwritten frontend view models separate when they are presentation-specific rather than API contracts.
