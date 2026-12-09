"""Tests for the current lake layout: ``yfinance/{TICKER}/ohlcv.parquet`` with plain DATE."""

from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from market_visualizer.catalog.discovery import get_discovery_result, refresh_discovery
from market_visualizer.catalog.models import SnapshotStatus
from market_visualizer.data_access.exceptions import AssetNotFoundError
from market_visualizer.data_access.ohlcv import resolve_and_query_ohlcv

DS = "yfinance-eq-ohlcv"


def _write_flat(lake: Path, ticker: str, dates: list[date], empty: bool = False) -> None:
    d = lake / "yfinance" / ticker
    d.mkdir(parents=True, exist_ok=True)
    n = 0 if empty else len(dates)
    table = pa.table(
        {
            "Date": pa.array(dates[:n], type=pa.date32()),
            "Open": [10.0 + i for i in range(n)],
            "High": [11.0 + i for i in range(n)],
            "Low": [9.0 + i for i in range(n)],
            "Close": [10.5 + i for i in range(n)],
            "Volume": pa.array([1000 + i for i in range(n)], type=pa.int64()),
            "Dividends": [0.0] * n,
            "Stock Splits": [0.0] * n,
        }
    )
    pq.write_table(table, str(d / "ohlcv.parquet"))


@pytest.fixture
def lake(tmp_path: Path) -> Path:
    days = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)]
    _write_flat(tmp_path, "AAPL", days)
    _write_flat(tmp_path, "AAUC.TO", days)
    _write_flat(tmp_path, "EMPTY", days, empty=True)
    return tmp_path


def test_discovery_finds_flat_files(lake: Path) -> None:
    refresh_discovery(DS, lake_root=lake)
    res = get_discovery_result(DS)
    assert res is not None
    assert set(res.assets) == {"yfinance:AAPL", "yfinance:AAUC.TO"}
    snap = res.assets["yfinance:AAPL"].latest_valid_snapshot
    assert snap is not None and snap.status == SnapshotStatus.VALID and snap.row_count == 3
    assert any(d.ticker == "EMPTY" for d in res.diagnostics)


def test_query_plain_date_no_shift(lake: Path) -> None:
    r = resolve_and_query_ohlcv("yfinance:AAPL", str(lake))
    assert [b.trading_date for b in r.bars] == ["2024-01-02", "2024-01-03", "2024-01-04"]
    assert r.bars[0].close == 10.5


def test_query_plain_date_range_inclusive_and_to_suffix(lake: Path) -> None:
    r = resolve_and_query_ohlcv("yfinance:AAUC.TO", str(lake), "2024-01-03", "2024-01-04")
    assert [b.trading_date for b in r.bars] == ["2024-01-03", "2024-01-04"]


def test_unknown_asset(lake: Path) -> None:
    with pytest.raises(AssetNotFoundError):
        resolve_and_query_ohlcv("yfinance:NOPE", str(lake))
