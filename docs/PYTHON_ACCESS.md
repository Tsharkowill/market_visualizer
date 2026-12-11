# Python Access & Data Export (MV-019)

Market Visualizer's application services and analytics are plain Python — you can use them from scripts and notebooks **without starting FastAPI**. Authority: `docs/DESIGN_M4_M6.md §8`.

## 1. Configuration

Paths come from environment variables (read once when `market_visualizer.settings` is first imported, so set them before importing):

| Variable | Purpose |
|---|---|
| `MARKET_DATA_LAKE_PATH` | Read-only Parquet lake |
| `APP_DATA_DIR` | Writable dir holding the SQLite metadata DB (`market_visualizer.db`) |

## 2. Runnable example

[`scripts/python_access_example.py`](../scripts/python_access_example.py) covers every step below. It is exercised against a temporary lake by `backend/tests/test_mv019_export.py`.

```bash
cd backend
MARKET_DATA_LAKE_PATH=/path/to/lake APP_DATA_DIR=/tmp/mv-app \
  uv run python ../scripts/python_access_example.py            # first two discovered assets
MARKET_DATA_LAKE_PATH=/path/to/lake APP_DATA_DIR=/tmp/mv-app \
  uv run python ../scripts/python_access_example.py AAPL MSFT   # or choose tickers
```

## 3. Building blocks

```python
from pathlib import Path
from market_visualizer.settings import settings
from market_visualizer.catalog.discovery import refresh_discovery, get_discovery_result
from market_visualizer.storage import apply_migrations, get_connection
from market_visualizer.assets.registry import sync_from_discovery

# Catalog lookup — discover the lake, sync the canonical asset registry
refresh_discovery("yfinance-eq-ohlcv", lake_root=Path(settings.market_data_lake_path))
conn = get_connection(settings.sqlite_db_path)
apply_migrations(conn)
sync_from_discovery(conn, get_discovery_result("yfinance-eq-ohlcv"))
conn.close()

from market_visualizer.application.asset_service import list_assets
assets = list_assets(dataset_id="yfinance-eq-ohlcv", q="AAPL")["assets"]

# OHLCV (bounded, default 20,000 rows)
from market_visualizer.application.ohlcv_service import get_ohlcv
data = get_ohlcv("yfinance:AAPL", start_date="2024-01-01", end_date="2024-12-31")

# MV-015 analytics
from market_visualizer.analytics.indicators import sma, rsi, drawdown
from market_visualizer.analytics.models import PriceObservation
obs = [PriceObservation(b["trading_date"], b["close"]) for b in data["bars"]]
sma20 = sma(obs, window=20).values

# MV-016 comparison
from market_visualizer.application.comparison_service import compare_assets_service
result = compare_assets_service(series=[...], alignment="inner", normalization="base_100")

# Export helpers return an ExportResult (bytes + metadata)
from market_visualizer.application.export_service import export_ohlcv, export_comparison
csv_export = export_ohlcv("yfinance:AAPL", fmt="csv", indicators="sma:20,rsi:14")
Path("aapl.csv").write_bytes(csv_export.content)
```

> [!NOTE]
> With the installed `pyarrow`, prefer `pq.read_table(..., use_threads=False)` (or `pq.ParquetFile(...).read()`) in short-lived scripts: the multithreaded reader can abort the interpreter at exit in this environment.

## 4. Export formats

Available over HTTP (`GET /api/v1/assets/{asset_id}/ohlcv/export`, `GET /api/v1/comparison/export`) and via `export_service`.

**CSV** — plain RFC 4180 (CRLF, header row, no `#` comment lines). Loads with `pandas.read_csv(path)`, Polars, `duckdb.read_csv`, and Excel with no flags. Empty cells are nulls.

**Parquet** — same columns; the Arrow schema carries UTF-8 key-value metadata:
`mv.dataset_id`, `mv.asset_id` (single asset) / `mv.asset_ids` (JSON list, comparison), `mv.frequency`, `mv.price_adjustment`, `mv.snapshot_date` (comparison: JSON object per asset), `mv.analytics_params` (JSON: date range, bounds, indicators / alignment / normalization / warning codes).

```python
import pyarrow.parquet as pq
t = pq.read_table("aapl.parquet", use_threads=False)
t.schema.metadata[b"mv.dataset_id"]
```

### Columns

- **OHLCV export:** `asset_id, dataset_id, trading_date, currency, price_adjustment, snapshot_date, frequency, open, high, low, close, volume, dividends, stock_splits` + optional indicator columns.
- **Comparison export** (tidy long, one row per asset × aligned date): `asset_id, dataset_id, trading_date, currency, price_adjustment, snapshot_date, frequency, alignment, normalization, value`.

### Indicators (`indicators=` query param / argument)

Comma-separated: `sma:N`, `ema:N`, `rsi:N`, `volatility:N`, `returns`, `drawdown` (max 10). Columns are named `sma_20`, `rsi_14`, `returns`, … with nulls in warm-up rows.

### Response headers (HTTP)

`Content-Disposition` (sanitized filename), `X-MV-Dataset-Id`, `X-MV-Row-Count`, `X-MV-Truncated` (`true` if the row bound cut data off).

## 5. Bounds

| Bound | Value | On violation |
|---|---|---|
| `max_rows` (per asset) | 1 – 20,000 (default 20,000) | `422 VALIDATION_ERROR` |
| Comparison assets | 2 – 10 distinct `asset_ids` (required) | `422 VALIDATION_ERROR` |
| Indicators | ≤ 10, windows 1–1000 | `422 VALIDATION_ERROR` |
| Format | `csv` or `parquet` | `422` |

Exports always name explicit assets, so full-lake exports are impossible. If a series exceeds `max_rows`, the earliest rows are returned and `X-MV-Truncated: true` is set — narrow with `start_date`/`end_date`.
