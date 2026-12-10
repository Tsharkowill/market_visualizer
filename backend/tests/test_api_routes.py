"""Tests for dataset, asset, and OHLCV API endpoints.

Uses ``pytest`` + ``httpx`` ``TestClient`` with temporary Parquet fixtures
and a fresh in-memory registry — never requires ``~/market_data``.
"""

from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from market_visualizer.main import app

# ---------------------------------------------------------------------------
# Fixtures — temporary Parquet lake with known data
# ---------------------------------------------------------------------------


@pytest.fixture()
def temp_lake(tmp_path: Path) -> Path:
    """Create a tiny market-data lake with known OHLCV snapshots.

    Structure::

        temp_lake/
        └── yfinance/
            ├── AAPL/
            │   └── ohlcv/
            │       └── 2025-01-15/
            │           └── ohlcv_AAPL_2025-01-15.parquet
            └── MSFT/
                └── ohlcv/
                    └── 2025-01-15/
                        └── ohlcv_MSFT_2025-01-15.parquet
    """
    lake_root = tmp_path / "lake"
    yfinance_root = lake_root / "yfinance"

    for ticker in ("AAPL", "MSFT", "GOOG", "AAUC", "AAUC.TO"):
        ticker_dir = yfinance_root / ticker
        date_dir = ticker_dir / "ohlcv" / "2025-01-15"
        date_dir.mkdir(parents=True, exist_ok=True)

        # Build a small historical snapshot
        # Date column must be TIMESTAMPTZ (UTC) for DuckDB timezone conversion
        def _ny_ts(ny_date: date) -> datetime:
            """00:00 America/New_York → UTC datetime (EST = UTC-5)."""
            return datetime(ny_date.year, ny_date.month, ny_date.day, 5, 0, 0, tzinfo=UTC)

        trading_dates = [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15)]
        table = pa.table(
            {
                "Open": pa.array([150.0 + i for i in range(3)], type=pa.float64()),
                "High": pa.array([155.0 + i for i in range(3)], type=pa.float64()),
                "Low": pa.array([148.0 + i for i in range(3)], type=pa.float64()),
                "Close": pa.array([152.0 + i for i in range(3)], type=pa.float64()),
                "Volume": pa.array([1_000_000 + i * 100_000 for i in range(3)], type=pa.int64()),
                "Dividends": pa.array([0.0] * 3, type=pa.float64()),
                "Stock Splits": pa.array([0.0] * 3, type=pa.float64()),
                "Date": pa.array(
                    [_ny_ts(d) for d in trading_dates], type=pa.timestamp("us", "UTC")
                ),
            }
        )

        pq.write_table(table, date_dir / f"ohlcv_{ticker}_2025-01-15.parquet")

    # Also create an empty placeholder for a third ticker (AMZN)
    amzn_dir = yfinance_root / "AMZN" / "ohlcv" / "2025-01-15"
    amzn_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist([]), amzn_dir / "ohlcv_AMZN_2025-01-15.parquet")

    # Give AAUC.TO a slightly different date range to verify independent query results
    to_date_dir = yfinance_root / "AAUC.TO" / "ohlcv" / "2025-01-15"
    to_date_dir.mkdir(parents=True, exist_ok=True)

    def _ny_ts(ny_date: date) -> datetime:
        return datetime(ny_date.year, ny_date.month, ny_date.day, 5, 0, 0, tzinfo=UTC)

    to_trading_dates = [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15), date(2025, 1, 16)]
    to_table = pa.table(
        {
            "Open": pa.array([80.0 + i for i in range(4)], type=pa.float64()),
            "High": pa.array([83.0 + i for i in range(4)], type=pa.float64()),
            "Low": pa.array([78.0 + i for i in range(4)], type=pa.float64()),
            "Close": pa.array([81.0 + i for i in range(4)], type=pa.float64()),
            "Volume": pa.array([500_000 + i * 50_000 for i in range(4)], type=pa.int64()),
            "Dividends": pa.array([0.0] * 4, type=pa.float64()),
            "Stock Splits": pa.array([0.0] * 4, type=pa.float64()),
            "Date": pa.array([_ny_ts(d) for d in to_trading_dates], type=pa.timestamp("us", "UTC")),
        }
    )
    pq.write_table(to_table, to_date_dir / "ohlcv_AAUC.TO_2025-01-15.parquet")

    return lake_root


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, temp_lake: Path, tmp_path: Path):
    """FastAPI TestClient with the temp lake rooted in environment.

    Monkey-patches ``settings.market_data_lake_path`` and
    ``settings.sqlite_db_path`` so the lifespan can create a
    temporary SQLite database during startup.

    Uses the context-manager protocol so Starlette runs the
    ``lifespan`` hook (which applies DB migrations and syncs the
    asset registry) before any request is dispatched.
    """
    from market_visualizer.settings import settings

    monkeypatch.setattr(settings, "market_data_lake_path", str(temp_lake))
    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "test.db"))
    # Clear discovery cache so the temp lake is scanned fresh
    from market_visualizer.catalog.discovery import _cache

    _cache.clear()
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# GET /api/v1/datasets
# ---------------------------------------------------------------------------


class TestListDatasets:
    """Test GET /api/v1/datasets."""

    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        assert response.status_code == 200

    def test_returns_list_of_datasets(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1  # at least yfinance-eq-ohlcv

    def test_dataset_contains_required_fields(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        data = response.json()
        dataset = next((d for d in data if d["dataset_id"] == "yfinance-eq-ohlcv"), None)
        assert dataset is not None
        for field in (
            "dataset_id",
            "name",
            "description",
            "dataset_type",
            "frequency",
            "availability",
            "total_assets",
        ):
            assert field in dataset, f"Missing field: {field}"

    def test_yfinance_dataset_has_correct_type(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        data = response.json()
        ds = next(d for d in data if d["dataset_id"] == "yfinance-eq-ohlcv")
        assert ds["dataset_type"] == "ohlcv"
        assert ds["frequency"] == "1d"

    def test_yfinance_dataset_has_nonzero_assets(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        data = response.json()
        ds = next(d for d in data if d["dataset_id"] == "yfinance-eq-ohlcv")
        assert ds["total_assets"] >= 2  # AAPL + MSFT (AMZN is empty placeholder)


# ---------------------------------------------------------------------------
# GET /api/v1/datasets/{dataset_id}
# ---------------------------------------------------------------------------


class TestGetDatasetDetail:
    """Test GET /api/v1/datasets/{dataset_id}."""

    def test_returns_200_for_known_dataset(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        assert response.status_code == 200

    def test_returns_dataset_detail(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        data = response.json()
        assert data["dataset_id"] == "yfinance-eq-ohlcv"
        assert data["name"] == "Yahoo Finance Equity OHLCV"
        assert data["availability"] == "active"
        assert data["total_assets"] >= 2

    def test_returns_fields_metadata(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        data = response.json()
        field_names = {f["name"] for f in data["fields"]}
        for required in ("Open", "High", "Low", "Close", "Volume", "Date"):
            assert required in field_names

    def test_returns_date_semantics(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        data = response.json()
        assert "timezone" in data["date_semantics"]
        assert data["date_semantics"]["timezone"] == "America/New_York"

    def test_returns_diagnostics_summary(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        data = response.json()
        diag = data["diagnostics_summary"]
        assert "total_diagnostics" in diag
        assert "warnings" in diag
        assert "errors" in diag

    def test_returns_404_for_unknown_dataset(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/nonexistent-dataset")
        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "DATASET_NOT_FOUND"

    def test_error_envelope_format(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/nonexistent-dataset")
        body = response.json()
        error = body["error"]
        assert "code" in error
        assert "message" in error
        assert "details" in error


# ---------------------------------------------------------------------------
# GET /api/v1/assets
# ---------------------------------------------------------------------------


class TestListAssets:
    """Test GET /api/v1/assets."""

    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets")
        assert response.status_code == 200

    def test_returns_assets_list(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets")
        data = response.json()
        assert "assets" in data
        assert "pagination" in data
        assets = data["assets"]
        assert isinstance(assets, list)
        # Should have at least AAPL and MSFT (AMZN is empty placeholder)
        assert len(assets) >= 2

    def test_asset_contains_required_fields(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets")
        data = response.json()
        asset = data["assets"][0]
        for field in ("asset_id", "provider_symbol", "dataset_id"):
            assert field in asset

    def test_search_filters_by_provider_symbol(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets")
        data = response.json()
        total_before = data["pagination"]["total"]
        assert total_before >= 2

        response = client.get("/api/v1/assets", params={"q": "msft"})
        data_filtered = response.json()
        assert data_filtered["pagination"]["total"] >= 1
        for asset in data_filtered["assets"]:
            assert "msft" in asset["provider_symbol"].lower()

    def test_search_case_insensitive(self, client: TestClient) -> None:
        data_upper = response_data(client, "/api/v1/assets", params={"q": "AAPL"})
        data_lower = response_data(client, "/api/v1/assets", params={"q": "aapl"})
        assert data_upper["pagination"]["total"] == data_lower["pagination"]["total"]

    def test_pagination_basic(self, client: TestClient) -> None:
        data = response_data(
            client,
            "/api/v1/assets",
            params={"limit": 1, "offset": 0},
        )
        assert len(data["assets"]) <= 1
        assert data["pagination"]["has_more"] is True

    def test_pagination_offset(self, client: TestClient) -> None:
        data = response_data(
            client,
            "/api/v1/assets",
            params={"limit": 1, "offset": 1},
        )
        assert len(data["assets"]) <= 1

    def test_returns_404_for_unknown_dataset(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets", params={"dataset_id": "nonexistent-dataset"})
        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "DATASET_NOT_FOUND"


# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}/ohlcv
# ---------------------------------------------------------------------------


class TestGetOHLCV:
    """Test GET /api/v1/assets/{asset_id}/ohlcv."""

    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:AAPL/ohlcv")
        assert response.status_code == 200

    def test_returns_bars(self, client: TestClient) -> None:
        data = response_data(client, "/api/v1/assets/yfinance:AAPL/ohlcv")
        assert "bars" in data
        bars = data["bars"]
        assert isinstance(bars, list)
        assert len(bars) >= 2

    def test_bar_contains_required_fields(self, client: TestClient) -> None:
        data = response_data(client, "/api/v1/assets/yfinance:AAPL/ohlcv")
        bar = data["bars"][0]
        for field in ("trading_date", "open", "high", "low", "close", "volume"):
            assert field in bar

    def test_returns_metadata(self, client: TestClient) -> None:
        data = response_data(client, "/api/v1/assets/yfinance:AAPL/ohlcv")
        for field in (
            "asset_id",
            "provider_symbol",
            "dataset_id",
            "frequency",
            "exchange_timezone",
        ):
            assert field in data

    def test_returns_coverage_info(self, client: TestClient) -> None:
        data = response_data(client, "/api/v1/assets/yfinance:AAPL/ohlcv")
        coverage = data["coverage"]
        assert "row_count" in coverage
        assert "coverage_start" in coverage
        assert "coverage_end" in coverage
        assert "snapshot_date" in coverage

    def test_date_range_filter(self, client: TestClient) -> None:
        data_full = response_data(client, "/api/v1/assets/yfinance:AAPL/ohlcv")
        total_full = data_full["coverage"]["row_count"]

        data_filtered = response_data(
            client,
            "/api/v1/assets/yfinance:AAPL/ohlcv",
            params={
                "start_date": "2025-01-14",
                "end_date": "2025-01-14",
            },
        )
        assert data_filtered["coverage"]["row_count"] >= 1
        assert data_filtered["coverage"]["row_count"] <= total_full

    def test_returns_404_for_unknown_asset(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:NONEXISTENT/ohlcv")
        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] in ("ASSET_NOT_FOUND", "SNAPSHOT_RESOLUTION_ERROR")

    def test_error_envelope_for_ohlcv(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:NONEXISTENT/ohlcv")
        body = response.json()
        error = body["error"]
        assert "code" in error
        assert "message" in error
        assert "details" in error

    def test_invalid_date_format_rejected(self, client: TestClient) -> None:
        response = client.get(
            "/api/v1/assets/yfinance:AAPL/ohlcv",
            params={"start_date": "bad-format"},
        )
        assert response.status_code == 422  # FastAPI validation error for bad date format


# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}/ohlcv — .TO asset IDs
# ---------------------------------------------------------------------------


class TestOHLCVTOAsset:
    """Verify that TICKER and TICKER.TO resolve as distinct path-safe asset IDs."""

    def test_to_asset_returns_200(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:AAUC.TO/ohlcv")
        assert response.status_code == 200
        data = response.json()
        assert data["asset_id"] == "yfinance:AAUC.TO"
        assert data["provider_symbol"] == "AAUC.TO"

    def test_to_asset_has_more_bars_than_us(self, client: TestClient) -> None:
        """AAUC.TO (4 bars) has more bars than AAUC (3 bars) in the fixture."""
        us_data = response_data(client, "/api/v1/assets/yfinance:AAUC/ohlcv")
        to_data = response_data(client, "/api/v1/assets/yfinance:AAUC.TO/ohlcv")
        assert len(us_data["bars"]) == 3
        assert len(to_data["bars"]) == 4

    def test_to_asset_in_search(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets", params={"q": "AAUC.TO"})
        data = response.json()
        found = [a for a in data["assets"] if a["provider_symbol"] == "AAUC.TO"]
        assert len(found) == 1

    def test_to_asset_different_from_us_in_assets_list(self, client: TestClient) -> None:
        data = response_data(client, "/api/v1/assets")
        aapl_us = next((a for a in data["assets"] if a["provider_symbol"] == "AAUC"), None)
        aapl_to = next((a for a in data["assets"] if a["provider_symbol"] == "AAUC.TO"), None)
        assert aapl_us is not None
        assert aapl_to is not None
        assert aapl_us["asset_id"] == "yfinance:AAUC"
        assert aapl_to["asset_id"] == "yfinance:AAUC.TO"


# ---------------------------------------------------------------------------
# Path leakage assertions
# ---------------------------------------------------------------------------


class TestNoPathLeakage:
    """Verify API responses never leak host filesystem paths."""

    def _collect_strings(self, obj: object) -> list[str]:
        """Recursively collect all string values from a JSON-serializable object."""
        strings: list[str] = []
        if isinstance(obj, str):
            strings.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                strings.extend(self._collect_strings(v))
        elif isinstance(obj, (list, tuple)):
            for v in obj:
                strings.extend(self._collect_strings(v))
        return strings

    def _contains_host_path(self, strings: list[str]) -> tuple[bool, str]:
        """Return True if any string looks like an absolute host path."""
        for s in strings:
            if s.startswith("/") and ("/lake" in s or "/tmp" in s or "/root" in s or "/home" in s):
                return True, s
        return False, ""

    def test_datasets_list_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets")
        assert response.status_code == 200
        strings = self._collect_strings(response.json())
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in datasets list: {leaked}"

    def test_dataset_detail_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/yfinance-eq-ohlcv")
        assert response.status_code == 200
        strings = self._collect_strings(response.json())
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in dataset detail: {leaked}"

    def test_assets_list_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets")
        assert response.status_code == 200
        strings = self._collect_strings(response.json())
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in assets list: {leaked}"

    def test_ohlcv_response_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:AAPL/ohlcv")
        assert response.status_code == 200
        strings = self._collect_strings(response.json())
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in OHLCV response: {leaked}"

    def test_error_envelope_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:NONEXISTENT/ohlcv")
        assert response.status_code == 404
        body = response.json()
        strings = self._collect_strings(body)
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in error envelope: {leaked}"

    def test_unknown_dataset_error_has_no_host_paths(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/nonexistent-dataset")
        assert response.status_code == 404
        body = response.json()
        strings = self._collect_strings(body)
        leak_found, leaked = self._contains_host_path(strings)
        assert not leak_found, f"Host path leaked in error envelope: {leaked}"


# ---------------------------------------------------------------------------
# Additional error path coverage
# ---------------------------------------------------------------------------


class TestErrorPaths:
    """Comprehensive coverage of documented error responses."""

    def test_404_envelope_format(self, client: TestClient) -> None:
        """404 errors return the full error envelope with code/message/details."""
        for path in (
            "/api/v1/datasets/nonexistent-dataset",
            "/api/v1/assets/yfinance:NONEXISTENT/ohlcv",
        ):
            response = client.get(path)
            assert response.status_code == 404
            body = response.json()
            assert "error" in body
            assert "code" in body["error"]
            assert "message" in body["error"]
            assert "details" in body["error"]

    def test_dataset_not_found_code(self, client: TestClient) -> None:
        response = client.get("/api/v1/datasets/nonexistent-dataset")
        assert response.json()["error"]["code"] == "DATASET_NOT_FOUND"

    def test_asset_not_found_code(self, client: TestClient) -> None:
        response = client.get("/api/v1/assets/yfinance:NONEXISTENT/ohlcv")
        assert response.json()["error"]["code"] in (
            "ASSET_NOT_FOUND",
            "SNAPSHOT_RESOLUTION_ERROR",
        )

    def test_bad_asset_format_returns_404(self, client: TestClient) -> None:
        """Malformed asset_id (not yfinance: prefix) returns 404."""
        response = client.get("/api/v1/assets/bad-format/ohlcv")
        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] in ("ASSET_NOT_FOUND", "SNAPSHOT_RESOLUTION_ERROR")

    def test_inverted_date_range_returns_422(self, client: TestClient) -> None:
        """start_date after end_date returns 422 with INVALID_DATE_RANGE code."""
        response = client.get(
            "/api/v1/assets/yfinance:AAPL/ohlcv",
            params={
                "start_date": "2025-12-31",
                "end_date": "2025-01-01",
            },
        )
        assert response.status_code == 422
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "INVALID_DATE_RANGE"

    def test_partial_date_range_returns_422(self, client: TestClient) -> None:
        """Providing only one date parameter returns 422."""
        response = client.get(
            "/api/v1/assets/yfinance:AAPL/ohlcv",
            params={"start_date": "2025-01-13"},
        )
        assert response.status_code == 422
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "INVALID_DATE_RANGE"

    def test_invalid_date_format_returns_422(self, client: TestClient) -> None:
        """Malformed date string returns 422 (FastAPI validation)."""
        response = client.get(
            "/api/v1/assets/yfinance:AAPL/ohlcv",
            params={"start_date": "bad-format", "end_date": "2025-01-15"},
        )
        assert response.status_code == 422

    def test_duckdb_error_does_not_leak_paths_or_sql(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Forced duckdb.Error returns safe error without host paths or SQL."""
        import duckdb

        def _failing_connect(*_args: object, **_kwargs: object) -> object:
            raise duckdb.Error(
                "IO Error: Cannot open '/secret/host/path/ohlcv.parquet' "
                "in SELECT * FROM read_parquet('/secret/host/path/ohlcv.parquet')"
            )

        monkeypatch.setattr(duckdb, "connect", _failing_connect)
        response = client.get("/api/v1/assets/yfinance:AAPL/ohlcv")
        assert response.status_code == 500
        body = response.json()
        assert body["error"]["code"] == "DUCKDB_ERROR"
        raw = response.text
        assert "/" not in raw
        assert "SELECT" not in raw
        assert "read_parquet" not in raw


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def response_data(
    client: TestClient,
    path: str,
    params: dict | None = None,
) -> dict:
    """Make a GET request and return the parsed JSON body."""
    response = client.get(path, params=params)
    assert response.status_code == 200, (
        f"Request to {path} failed: {response.status_code} {response.text}"
    )
    return response.json()
