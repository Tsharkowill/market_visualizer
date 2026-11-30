# API Contracts

## 1. Contract-first principles

The API is a stable boundary between React and Python application services.

- Define request and response models using Pydantic.
- Let FastAPI generate OpenAPI.
- Generate frontend TypeScript types/client definitions from OpenAPI.
- Do not manually maintain duplicate API type definitions.
- Add contract tests for important endpoints.
- Treat breaking contract changes as deliberate changes requiring updates to both sides and tests.

Select a compatible TypeScript generation tool during the foundation ticket. Keep the process reproducible and document the command.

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
| POST | `/api/v1/jobs` | Start a supported background operation |
| GET | `/api/v1/jobs/{job_id}` | Retrieve job status |
| GET | `/api/v1/jobs/{job_id}/events` | SSE status/progress stream |
| GET | `/api/v1/jobs/{job_id}/result` | Retrieve completed job result |

Implement endpoints only when a feature ticket requires them.

## 4. Initial OHLCV response concept

The first chart endpoint should accept a bounded request:
- Canonical asset ID.
- Dataset ID/provider where needed.
- Start and end date.
- Optional interval only if the source supports it.
- Optional limit/pagination strategy where appropriate.

The response should include:
- Canonical asset ID.
- Dataset ID/source.
- Timestamp/date.
- Open, high, low, close, volume.
- Currency/unit and interval/frequency metadata where known.
- Relevant missing-data or coverage notes.

Do not assume all datasets share columns, currencies, frequencies, or timestamp conventions. The first endpoint supports only the verified existing OHLCV schema.

## 5. Error model

Use a consistent structured error response. At minimum distinguish:
- Invalid request/validation failure.
- Unknown asset or dataset.
- Requested data unavailable or outside coverage.
- Unsupported operation.
- Internal application failure.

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
