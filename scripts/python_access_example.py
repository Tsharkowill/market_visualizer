#!/usr/bin/env python3
"""Runnable example: use Market Visualizer directly from Python (no FastAPI).

Demonstrates catalog lookup, OHLCV retrieval, MV-015 analytics, an MV-016
comparison, and CSV/Parquet export helpers.

Configuration comes from environment variables (never hardcoded paths):

    MARKET_DATA_LAKE_PATH  read-only Parquet lake
    APP_DATA_DIR           writable dir for the SQLite metadata DB

Usage:
    cd backend && MARKET_DATA_LAKE_PATH=/path/to/lake APP_DATA_DIR=/tmp/mv-app \\
        uv run python ../scripts/python_access_example.py [YF_TICKER_A YF_TICKER_B]
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

_BACKEND_SRC = Path(__file__).resolve().parent.parent / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

import pyarrow.parquet as pq  # noqa: E402

from market_visualizer.analytics.indicators import rsi, sma  # noqa: E402
from market_visualizer.analytics.models import PriceObservation  # noqa: E402
from market_visualizer.application.asset_service import list_assets  # noqa: E402
from market_visualizer.application.comparison_service import compare_assets_service  # noqa: E402
from market_visualizer.application.export_service import (  # noqa: E402
    export_comparison,
    export_ohlcv,
)
from market_visualizer.application.ohlcv_service import get_ohlcv  # noqa: E402
from market_visualizer.catalog.discovery import (  # noqa: E402
    get_discovery_result,
    refresh_discovery,
)
from market_visualizer.settings import settings  # noqa: E402
from market_visualizer.storage import apply_migrations, get_connection  # noqa: E402

DATASET = "yfinance-eq-ohlcv"


def main(argv: list[str]) -> dict:
    # 1. Catalog lookup: discover the lake and sync the canonical asset registry.
    refresh_discovery(DATASET, lake_root=Path(settings.market_data_lake_path))
    conn = get_connection(settings.sqlite_db_path)
    try:
        apply_migrations(conn)
        from market_visualizer.assets.registry import sync_from_discovery

        discovery = get_discovery_result(DATASET)
        if discovery is not None:
            sync_from_discovery(conn, discovery)
    finally:
        conn.close()

    catalog = list_assets(dataset_id=DATASET, limit=50)
    asset_ids = [a["asset_id"] for a in catalog["assets"]]
    print(f"catalog: {len(asset_ids)} assets, e.g. {asset_ids[:3]}")

    ids = [f"yfinance:{t}" for t in argv] if argv else asset_ids[:2]

    # 2. OHLCV retrieval (bounded; max 20,000 rows by default).
    data = get_ohlcv(ids[0], dataset_id=DATASET)
    bars = data["bars"]
    print(f"ohlcv: {ids[0]} {len(bars)} bars, currency={data['currency']}")

    # 3. MV-015 analytics on the close series.
    obs = [PriceObservation(trading_date=b["trading_date"], close=b["close"]) for b in bars]
    sma2 = sma(obs, window=2).values
    rsi14 = rsi(obs, window=14).values
    print(f"analytics: sma_2 last={sma2[-1]}, rsi_14 last={rsi14[-1]}")

    # 4. MV-016 comparison across two assets.
    series = []
    for aid in ids[:2]:
        d = get_ohlcv(aid, dataset_id=DATASET)
        series.append(
            {
                "asset_id": aid,
                "series": [
                    {"trading_date": b["trading_date"], "close": b["close"]} for b in d["bars"]
                ],
                "metadata": {
                    "currency": d["currency"],
                    "dataset_id": DATASET,
                    "snapshot_date": d["coverage"]["snapshot_date"] or "",
                },
            }
        )
    comparison = compare_assets_service(series, alignment="inner", normalization="base_100")
    first = comparison["series_data"][0]
    n_dates, start = len(first["trading_dates"]), first["values"][0]
    print(f"comparison: {n_dates} aligned dates, base_100 start={start}")

    # 5. Export helpers return bytes you can write to disk or load in memory.
    csv_export = export_ohlcv(ids[0], fmt="csv", indicators="sma:2,drawdown")
    pq_export = export_comparison(ids[:2], fmt="parquet")
    table = pq.read_table(io.BytesIO(pq_export.content), use_threads=False)
    print(f"export: csv rows={csv_export.row_count}, parquet rows={table.num_rows}")
    keys = sorted(k.decode() for k in table.schema.metadata if k.startswith(b"mv."))
    print(f"export: parquet metadata keys={keys}")

    return {
        "asset_ids": ids,
        "bar_count": len(bars),
        "csv_rows": csv_export.row_count,
        "parquet_rows": table.num_rows,
    }


if __name__ == "__main__":
    main(sys.argv[1:])
