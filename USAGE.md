# Using Market Visualizer

Market Visualizer reads daily OHLCV price data from a local Parquet "data lake" and shows it as an interactive chart. The lake is **read-only**: the app never writes to it.

## 1. Prerequisites

| Tool | Needed for |
|---|---|
| A market-data lake with `yfinance/{TICKER}/ohlcv.parquet` files | all modes |
| Docker + Docker Compose | Docker mode |
| [`uv`](https://docs.astral.sh/uv/) (Python 3.12+) and Node.js 20+ with `npm` | local dev mode |

Lake layout expected (one full-history file per ticker):

```text
<lake>/yfinance/AAPL/ohlcv.parquet
<lake>/yfinance/AAUC.TO/ohlcv.parquet
```

Columns: `Date`, `Open`, `High`, `Low`, `Close`, `Volume`, `Dividends`, `Stock Splits`.
`AAPL` and `AAUC.TO` are separate assets (different exchange/currency).

## 2. Configuration

| Variable | Meaning | Default |
|---|---|---|
| `MARKET_DATA_LAKE_PATH` | Path to the lake (read-only) | `/data/market_data` |
| `APP_DATA_DIR` | Writable app data directory | `/data/app` |
| `API_PORT` | Backend port | `8000` |

Docker mode uses `MARKET_DATA_LAKE_PATH_HOST` (host path to your lake) and `FRONTEND_PORT` (default `8081`).

## 3. Run with Docker Compose

```bash
export MARKET_DATA_LAKE_PATH_HOST=/path/to/your/market_data
docker compose up --build        # first run builds both images
```

Open <http://localhost:8081>. The frontend (nginx) proxies `/api/*` to the backend, so no extra setup is needed. Stop with `docker compose down`.

## 4. Run locally (development)

Terminal 1 — backend:

```bash
cd backend
uv sync --all-extras
MARKET_DATA_LAKE_PATH=/path/to/your/market_data APP_DATA_DIR=/tmp/mv-app \
  uv run uvicorn market_visualizer.main:app --host 0.0.0.0 --port 8000
```

Terminal 2 — frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints (normally <http://localhost:5173>); `/api` is proxied to `http://localhost:8000`.

## 5. Using the chart

1. **Pick an asset.** Type in the *Asset* box (e.g. `AAPL`, `MSFT`, `.TO`). Search runs on the server, so any ticker in the lake can be found. Click a result to select it.
2. **Choose a date range.** Use the **1Y / 5Y / Max** presets or the Start/End date inputs. Dates are exchange-local trading dates.
3. **Read the context header.** It shows the asset ID, dataset ID, frequency, price adjustment (split and dividend adjusted), currency, snapshot date (the Parquet file's modified date), and bar count.
4. **Hover the chart** to see the date and open/high/low/close/volume for that day.

Messages you may see:

- *Search and select an asset above…* — nothing selected yet.
- *No OHLCV data available for the selected date range.* — the asset exists but has no bars in that window; widen the range.
- A red message such as `[ASSET_NOT_FOUND] …` — an error returned by the API (see below).

## 6. API

Base path `/api/v1`. Interactive docs (Swagger UI) are at `/docs` on the backend (<http://localhost:8000/docs> in dev mode).

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/health` | Liveness check |
| `GET /api/v1/datasets` / `/{dataset_id}` | Dataset metadata, availability, coverage |
| `GET /api/v1/assets?q=&dataset_id=&limit=&offset=` | Search/list assets (paginated) |
| `GET /api/v1/assets/{asset_id}/ohlcv?start_date=&end_date=` | Bounded daily OHLCV bars |

Asset IDs look like `yfinance:AAPL` (URL-encode the colon as `%3A` if needed). Errors always use:

```json
{"error": {"code": "ASSET_NOT_FOUND", "message": "...", "details": null}}
```

Codes: `VALIDATION_ERROR`, `DATASET_NOT_FOUND`, `ASSET_NOT_FOUND`, `DATA_UNAVAILABLE`, `UNSUPPORTED_OPERATION`, `INTERNAL_ERROR`.

## 7. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Asset list empty, dataset `insufficient_data` | `MARKET_DATA_LAKE_PATH` is wrong or the lake lacks `yfinance/{TICKER}/ohlcv.parquet`. In Docker, check `MARKET_DATA_LAKE_PATH_HOST`. |
| Docker: `/api/v1/assets` returns `Not Found` | Stale backend image. Run `docker compose build --no-cache backend` then `docker compose up`. |
| Port already in use | Change `FRONTEND_PORT` (Docker) or `API_PORT` (local). |
| Frontend loads but shows an API error | Backend isn't running or not reachable on port 8000 (dev mode). |

## 8. Developer checks

```bash
cd backend && uv run pytest -q && uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/
cd frontend && npm run typecheck && npm run lint && npm run test && npm run check:types
```

If you change backend API models, regenerate the frontend types (never hand-edit `generated.ts`):

```bash
cd backend && uv run python ../scripts/export_openapi.py && cd ../frontend && npm run generate:types
```

## 9. Seeding Classifications & Custom Tags

`data/tag_taxonomy.json` defines a curated set of durable business-model, thematic, and workflow tags. You can fetch Yahoo Finance `sector`/`industry` metadata offline and seed both `provider_classifications` and `tags`/`asset_tags` into SQLite idempotently:

```bash
# 1. Fetch sector/industry metadata for lake tickers (resumable, checkpoints every 50)
cd backend && MARKET_DATA_LAKE_PATH=/path/to/your/market_data \
  uv run --with yfinance python ../scripts/fetch_yfinance_classifications.py

# 2. Generate tag assignments validated against data/tag_taxonomy.json
uv run python ../scripts/generate_tag_assignments.py \
  --metadata ../data/yfinance_metadata.json \
  --output ../data/tag_assignments.json

# 3. Seed tags, classifications, and assignments into SQLite (uses APP_DATA_DIR / SQLITE_DB_PATH)
APP_DATA_DIR=/tmp/mv-app uv run python ../scripts/seed_tags.py \
  --classifications ../data/yfinance_classifications.json \
  --assignments ../data/tag_assignments.json
```

Notes:
- Re-running `seed_tags.py` is idempotent (existing tags and assignments are preserved; pass `--update-descriptions` to sync taxonomy description edits).
- You can also run `seed_tags.py` with no `--classifications`/`--assignments` flags to seed just the 52 taxonomy tags.
