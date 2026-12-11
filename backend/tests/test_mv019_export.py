"""Tests for bounded CSV/Parquet export and the Python-access example (MV-019).

All fixtures are temporary Parquet lakes / SQLite DBs — never ``~/market_data``.
"""

from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from market_visualizer.catalog.discovery import _cache
from market_visualizer.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]


def _write_flat(lake: Path, ticker: str, days: list[date], base: float) -> None:
    d = lake / "yfinance" / ticker
    d.mkdir(parents=True, exist_ok=True)
    n = len(days)
    table = pa.table(
        {
            "Date": pa.array(days, type=pa.date32()),
            "Open": [base + i for i in range(n)],
            "High": [base + 1 + i for i in range(n)],
            "Low": [base - 1 + i for i in range(n)],
            "Close": [base + 0.5 + i for i in range(n)],
            "Volume": pa.array([1000 + i for i in range(n)], type=pa.int64()),
            "Dividends": [0.0] * n,
            "Stock Splits": [0.0] * n,
        }
    )
    pq.write_table(table, str(d / "ohlcv.parquet"))


@pytest.fixture()
def lake(tmp_path: Path) -> Path:
    root = tmp_path / "lake"
    days = [date(2024, 1, 2) + timedelta(days=i) for i in range(30)]
    _write_flat(root, "AAPL", days, 100.0)
    _write_flat(root, "AAUC.TO", days, 50.0)
    for i in range(10):
        _write_flat(root, f"T{i:02d}", days, 10.0 + i)
    return root


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, lake: Path, tmp_path: Path):
    from market_visualizer.settings import settings

    monkeypatch.setattr(settings, "market_data_lake_path", str(lake))
    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "t.db"))
    _cache.clear()
    with TestClient(app) as c:
        yield c


def _csv_rows(resp_bytes: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(resp_bytes.decode("utf-8"), newline="")))


class TestOhlcvCsv:
    def test_plain_rfc4180_csv_with_provenance(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?format=csv")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/csv")
        text = r.content.decode()
        assert not text.startswith("#") and "\n#" not in text
        assert "\r\n" in text
        # DuckDB loads it with default flags.
        path = Path(os.environ.get("TMPDIR", "/tmp")) / "mv019_probe.csv"
        path.write_bytes(r.content)
        try:
            n = duckdb.sql(f"select count(*) from read_csv('{path}')").fetchall()[0][0]
        finally:
            path.unlink()
        assert n == 30
        rows = _csv_rows(r.content)
        assert rows[0]["asset_id"] == "yfinance:AAPL"
        assert rows[0]["dataset_id"] == "yfinance-eq-ohlcv"
        assert rows[0]["trading_date"] == "2024-01-02"
        assert rows[0]["price_adjustment"] == "split_and_dividend_adjusted"
        assert rows[0]["snapshot_date"]
        assert float(rows[0]["close"]) == 100.5

    def test_headers(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export")
        assert r.headers["x-mv-dataset-id"] == "yfinance-eq-ohlcv"
        assert r.headers["x-mv-row-count"] == "30"
        assert r.headers["x-mv-truncated"] == "false"
        assert "attachment" in r.headers["content-disposition"]
        assert ".csv" in r.headers["content-disposition"]

    def test_indicator_columns(self, client: TestClient) -> None:
        r = client.get(
            "/api/v1/assets/yfinance:AAPL/ohlcv/export?indicators=sma:3,returns,drawdown"
        )
        assert r.status_code == 200
        rows = _csv_rows(r.content)
        assert rows[0]["sma_3"] == "" and rows[1]["sma_3"] == ""
        assert abs(float(rows[2]["sma_3"]) - 101.5) < 1e-9
        assert "returns" in rows[0] and "drawdown" in rows[0]

    def test_date_range_and_to_suffix_distinct(self, client: TestClient) -> None:
        r = client.get(
            "/api/v1/assets/yfinance:AAUC.TO/ohlcv/export?start_date=2024-01-05&end_date=2024-01-07"
        )
        rows = _csv_rows(r.content)
        assert [x["trading_date"] for x in rows] == ["2024-01-05", "2024-01-06", "2024-01-07"]
        assert rows[0]["asset_id"] == "yfinance:AAUC.TO"
        assert rows[0]["currency"] == "CAD"

    def test_filename_is_sanitized(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAUC.TO/ohlcv/export")
        assert 'filename="yfinance_AAUC_TO_ohlcv.csv"' in r.headers["content-disposition"]


class TestOhlcvParquet:
    def test_parquet_columns_and_metadata(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?format=parquet&indicators=sma:3")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/vnd.apache.parquet")
        table = pq.read_table(io.BytesIO(r.content), use_threads=False)
        assert table.num_rows == 30
        for col in ("asset_id", "dataset_id", "trading_date", "currency", "close", "sma_3"):
            assert col in table.column_names
        meta = {k.decode(): v.decode() for k, v in table.schema.metadata.items()}
        assert meta["mv.dataset_id"] == "yfinance-eq-ohlcv"
        assert meta["mv.asset_id"] == "yfinance:AAPL"
        assert meta["mv.frequency"] == "1d"
        assert meta["mv.price_adjustment"] == "split_and_dividend_adjusted"
        assert meta["mv.snapshot_date"]
        assert json.loads(meta["mv.analytics_params"])["indicators"] == ["sma_3"]


class TestOhlcvBounds:
    def test_max_rows_above_limit_rejected(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?max_rows=20001")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_max_rows_truncates_and_flags(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?max_rows=5")
        assert r.status_code == 200
        assert r.headers["x-mv-row-count"] == "5"
        assert r.headers["x-mv-truncated"] == "true"

    def test_bad_indicator_rejected(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?indicators=macd:12")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_unknown_asset_404_envelope(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:NOPE/ohlcv/export")
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "ASSET_NOT_FOUND"

    def test_bad_format_rejected(self, client: TestClient) -> None:
        r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?format=xlsx")
        assert r.status_code == 422


class TestComparisonExport:
    def test_csv_tidy_long(self, client: TestClient) -> None:
        r = client.get(
            "/api/v1/comparison/export?asset_ids=yfinance:AAPL&asset_ids=yfinance:AAUC.TO"
        )
        assert r.status_code == 200
        assert r.headers["x-mv-row-count"] == "60"
        rows = _csv_rows(r.content)
        assert {x["asset_id"] for x in rows} == {"yfinance:AAPL", "yfinance:AAUC.TO"}
        first = [x for x in rows if x["asset_id"] == "yfinance:AAPL"][0]
        assert float(first["value"]) == pytest.approx(100.0)
        assert first["normalization"] == "base_100" and first["alignment"] == "inner"
        assert "#" not in r.content.decode().splitlines()[0]

    def test_parquet_metadata(self, client: TestClient) -> None:
        r = client.get(
            "/api/v1/comparison/export?asset_ids=yfinance:AAPL&asset_ids=yfinance:AAUC.TO"
            "&format=parquet&normalization=raw"
        )
        assert r.status_code == 200
        table = pq.read_table(io.BytesIO(r.content), use_threads=False)
        meta = {k.decode(): v.decode() for k, v in table.schema.metadata.items()}
        assert json.loads(meta["mv.asset_ids"]) == ["yfinance:AAPL", "yfinance:AAUC.TO"]
        assert json.loads(meta["mv.analytics_params"])["normalization"] == "raw"
        assert meta["mv.dataset_id"] == "yfinance-eq-ohlcv"

    def test_requires_assets(self, client: TestClient) -> None:
        r = client.get("/api/v1/comparison/export")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_single_asset_rejected(self, client: TestClient) -> None:
        r = client.get("/api/v1/comparison/export?asset_ids=yfinance:AAPL")
        assert r.status_code == 422

    def test_more_than_ten_assets_rejected(self, client: TestClient) -> None:
        qs = "&".join(f"asset_ids=yfinance:T{i:02d}" for i in range(10))
        ok = client.get(f"/api/v1/comparison/export?{qs}")
        assert ok.status_code == 200
        r = client.get(f"/api/v1/comparison/export?{qs}&asset_ids=yfinance:AAPL")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_bad_normalization_rejected(self, client: TestClient) -> None:
        r = client.get(
            "/api/v1/comparison/export?asset_ids=yfinance:AAPL&asset_ids=yfinance:AAUC.TO"
            "&normalization=zscore"
        )
        assert r.status_code == 422


def test_python_access_example_runs_without_http_server(lake: Path, tmp_path: Path) -> None:
    env = {
        **os.environ,
        "MARKET_DATA_LAKE_PATH": str(lake),
        "APP_DATA_DIR": str(tmp_path / "app"),
    }
    env.pop("SQLITE_DB_PATH", None)
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "python_access_example.py"),
            "AAPL",
            "AAUC.TO",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert "catalog: 12 assets" in out
    assert "ohlcv: yfinance:AAPL 30 bars" in out
    assert "comparison: 30 aligned dates, base_100 start=100.0" in out
    assert "export: csv rows=30, parquet rows=60" in out
    assert "mv.analytics_params" in out
