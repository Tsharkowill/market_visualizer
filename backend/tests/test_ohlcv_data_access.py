"""Tests for DuckDB read-only OHLCV data access (MV-007).

Uses temporary Parquet fixtures with TIMESTAMPTZ timestamps at
``00:00 America/New_York`` to verify correct trading-date derivation,
multi-snapshot deduplication, and error handling.

No real market-data lake is required — all tests use ``tmp_path`` fixtures.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from market_visualizer.catalog.discovery import _cache
from market_visualizer.data_access.exceptions import (
    AssetNotFoundError,
    InvalidDateRangeError,
    SnapshotResolutionError,
)
from market_visualizer.data_access.models import OHLCVBar
from market_visualizer.data_access.ohlcv import (
    DEFAULT_MAX_ROW_LIMIT,
    _validate_iso_date,
    resolve_and_query_ohlcv,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_tz_aware_timestamp(ny_date: date) -> datetime:
    """Create a UTC-aware datetime representing 00:00 America/New_York on *ny_date*.

    This is the format yfinance writes: 00:00 Eastern stored as TIMESTAMPTZ.
    For EST (UTC-5), 00:00 ET = 05:00 UTC. For EDT (UTC-4), 00:00 ET = 04:00 UTC.
    We use EST for deterministic testing.
    """
    return datetime(ny_date.year, ny_date.month, ny_date.day, 5, 0, 0, tzinfo=UTC)


def _write_ohlcv_snapshot(
    path: Path,
    dates: list[date],
    base_open: float = 100.0,
) -> None:
    """Write a mini OHLCV parquet file with *dates* and synthetic OHLCV data.

    Each row gets a ``Date`` column at 00:00 America/New_York (stored as TIMESTAMPTZ).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamps = [_make_tz_aware_timestamp(d) for d in dates]
    n = len(dates)
    table = pa.table(
        {
            "Open": pa.array([base_open + i for i in range(n)], type=pa.float64()),
            "High": pa.array([base_open + i + 5 for i in range(n)], type=pa.float64()),
            "Low": pa.array([base_open + i - 3 for i in range(n)], type=pa.float64()),
            "Close": pa.array([base_open + i + 2 for i in range(n)], type=pa.float64()),
            "Volume": pa.array([1_000_000 + i * 1000 for i in range(n)], type=pa.int64()),
            "Dividends": pa.array([0.0] * n, type=pa.float64()),
            "Stock Splits": pa.array([0.0] * n, type=pa.float64()),
            "Date": pa.array(timestamps, type=pa.timestamp("us", "UTC")),
        }
    )
    pq.write_table(table, str(path))


def _write_empty_placeholder(path: Path) -> None:
    """Write a 0-row placeholder parquet file (as yfinance rate-limit produces).

    Uses the actual OHLCV schema so discovery sees the file but rejects it
    for having no rows.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "Open": pa.array([], type=pa.float64()),
            "High": pa.array([], type=pa.float64()),
            "Low": pa.array([], type=pa.float64()),
            "Close": pa.array([], type=pa.float64()),
            "Volume": pa.array([], type=pa.int64()),
            "Dividends": pa.array([], type=pa.float64()),
            "Stock Splits": pa.array([], type=pa.float64()),
            "Date": pa.array([], type=pa.timestamp("us", "UTC")),
        }
    )
    pq.write_table(table, str(path))


def _setup_ticker(
    lake_root: Path,
    ticker: str,
    date_snapshots: dict[str, list[date]],  # snapshot_date → [trading_dates]
    base_open: float = 100.0,
) -> Path:
    """Set up a ticker directory with multiple snapshot dates and return the ticker_dir."""
    ticker_dir = lake_root / "yfinance" / ticker
    for snapshot_date, trading_dates in date_snapshots.items():
        date_dir = ticker_dir / "ohlcv" / snapshot_date
        date_dir.mkdir(parents=True)
        _write_ohlcv_snapshot(
            date_dir / f"ohlcv_{ticker}_{snapshot_date}.parquet",
            trading_dates,
            base_open,
        )
    return ticker_dir


# ---------------------------------------------------------------------------
# Tests — Date validation
# ---------------------------------------------------------------------------


class TestDateValidation:
    """Validate that _validate_iso_date enforces YYYY-MM-DD format."""

    def test_valid_date(self) -> None:
        assert _validate_iso_date("2025-01-15") == date(2025, 1, 15)

    def test_invalid_format_no_dash(self) -> None:
        with pytest.raises(InvalidDateRangeError):
            _validate_iso_date("2025/01/15")

    def test_invalid_format_wrong_length(self) -> None:
        with pytest.raises(InvalidDateRangeError):
            _validate_iso_date("2025-1-5")

    def test_invalid_month(self) -> None:
        with pytest.raises(InvalidDateRangeError):
            _validate_iso_date("2025-13-01")

    def test_invalid_day(self) -> None:
        with pytest.raises(InvalidDateRangeError):
            _validate_iso_date("2025-02-30")

    def test_empty_string(self) -> None:
        with pytest.raises(InvalidDateRangeError):
            _validate_iso_date("")


# ---------------------------------------------------------------------------
# Tests — Known asset + date range returns exact expected bars
# ---------------------------------------------------------------------------


class TestKnownAssetDateRange:
    """Known asset + date range returns exact expected bars ordered ascending by trading_date."""

    def test_basic_query_returns_correct_bars(self, tmp_path: Path) -> None:
        """Query a single snapshot with date filter returns correct bars."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "TEST",
            {
                "2025-01-01": [
                    date(2025, 1, 13),
                    date(2025, 1, 14),
                    date(2025, 1, 15),
                    date(2025, 1, 16),
                ]
            },
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:TEST",
            lake_root=str(lake_root),
            start_date="2025-01-14",
            end_date="2025-01-15",
        )

        assert result.asset_id == "yfinance:TEST"
        assert result.provider_symbol == "TEST"
        assert len(result.bars) == 2
        assert result.bars[0].trading_date == "2025-01-14"
        assert result.bars[1].trading_date == "2025-01-15"
        assert result.bars[0].open == 101.0
        assert result.bars[1].open == 102.0
        assert result.bars[0].volume == 1_001_000
        assert result.bars[1].volume == 1_002_000
        assert result.coverage_start == "2025-01-14"
        assert result.coverage_end == "2025-01-15"
        assert result.max_row_limit == DEFAULT_MAX_ROW_LIMIT

    def test_query_without_date_range_returns_all_bars(self, tmp_path: Path) -> None:
        """No date filter returns all bars in the snapshot."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "NODATE",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:NODATE", lake_root=str(lake_root))

        assert len(result.bars) == 3
        assert result.bars[0].trading_date == "2025-01-13"
        assert result.bars[-1].trading_date == "2025-01-15"

    def test_date_range_bounds_are_inclusive(self, tmp_path: Path) -> None:
        """start_date and end_date are both inclusive boundaries."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "BOUND",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:BOUND",
            lake_root=str(lake_root),
            start_date="2025-01-13",
            end_date="2025-01-15",
        )

        assert len(result.bars) == 3
        assert result.bars[0].trading_date == "2025-01-13"
        assert result.bars[-1].trading_date == "2025-01-15"

    def test_query_returns_ordered_by_trading_date_asc(self, tmp_path: Path) -> None:
        """Results are always ordered by trading_date ASC regardless of input date order."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "ORDERED",
            {"2025-01-01": [date(2025, 1, 15), date(2025, 1, 13), date(2025, 1, 14)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:ORDERED",
            lake_root=str(lake_root),
            start_date="2025-01-13",
            end_date="2025-01-15",
        )

        dates = [b.trading_date for b in result.bars]
        assert dates == ["2025-01-13", "2025-01-14", "2025-01-15"]


# ---------------------------------------------------------------------------
# Tests — TIMESTAMPTZ at 00:00 America/New_York → exact YYYY-MM-DD
# ---------------------------------------------------------------------------


class TestTzConversion:
    """TIMESTAMPTZ values at 00:00 America/New_York convert to exact exchange-local YYYY-MM-DD."""

    def test_no_one_day_early_shift(self, tmp_path: Path) -> None:
        """A Monday 00:00 ET should NOT become Sunday."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "TZTEST",
            {"2025-01-01": [date(2025, 1, 13)]},  # Monday, Jan 13, 2025
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:TZTEST", lake_root=str(lake_root))

        assert len(result.bars) == 1
        assert result.bars[0].trading_date == "2025-01-13"
        assert result.bars[0].trading_date != "2025-01-12", (
            "TIMESTAMPTZ shifted 1 day early — 'Date'::DATE was used instead of AT TIME ZONE"
        )

    def test_no_weekend_dates(self, tmp_path: Path) -> None:
        """Dates that could map to weekend in other tz still get correct trading_date."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "NOWEEKEND",
            {"2025-01-01": [date(2025, 1, 11), date(2025, 1, 13), date(2025, 1, 14)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:NOWEEKEND", lake_root=str(lake_root))

        assert result.bars[0].trading_date == "2025-01-11"
        assert result.bars[1].trading_date == "2025-01-13"
        assert result.bars[2].trading_date == "2025-01-14"

    def test_eastern_conversion_via_duckdb(self, tmp_path: Path) -> None:
        """DuckDB's AT TIME ZONE correctly converts UTC timestamps to Eastern trading dates."""
        lake_root = tmp_path / "lake"
        # Use dates spanning EST and potential EDT periods
        _setup_ticker(
            lake_root,
            "DUCKDBTZ",
            {"2025-01-01": [date(2025, 1, 2), date(2025, 6, 16), date(2025, 12, 29)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:DUCKDBTZ", lake_root=str(lake_root))

        assert len(result.bars) == 3
        assert result.bars[0].trading_date == "2025-01-02"
        assert result.bars[1].trading_date == "2025-06-16"
        assert result.bars[2].trading_date == "2025-12-29"

    def test_duckdb_at_time_zone_verify(self, tmp_path: Path) -> None:
        """Direct DuckDB SQL confirms AT TIME ZONE produces expected trading_date."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "VERIFY",
            {"2025-01-01": [date(2025, 1, 13)]},  # Monday
        )
        _cache.clear()

        parquet_path = (
            lake_root
            / "yfinance"
            / "VERIFY"
            / "ohlcv"
            / "2025-01-01"
            / "ohlcv_VERIFY_2025-01-01.parquet"
        )
        conn = duckdb.connect()
        try:
            sql = (
                f"SELECT (\"Date\" AT TIME ZONE 'America/New_York')::DATE "
                f"AS trading_date FROM read_parquet('{parquet_path.resolve()}')"
            )
            rows = conn.execute(sql).fetchall()
            assert len(rows) == 1
            trading_date = rows[0][0]
            assert str(trading_date) == "2025-01-13"
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Tests — Multi-snapshot deduplication (latest valid snapshot only)
# ---------------------------------------------------------------------------


class TestMultiSnapshotDedup:
    """Multi-snapshot fixture returns rows from only the single resolved latest valid snapshot."""

    def test_no_duplicated_dates_across_snapshots(self, tmp_path: Path) -> None:
        """Rows come from latest snapshot only, no duplicates."""
        lake_root = tmp_path / "lake"

        # Oldest snapshot (2025-01-01): 3 bars
        oldest = [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15)]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "MULTI"
            / "ohlcv"
            / "2025-01-01"
            / "ohlcv_MULTI_2025-01-01.parquet",
            oldest,
            100.0,
        )

        # Middle snapshot (2025-02-01): 5 bars
        middle = [
            date(2025, 1, 13),
            date(2025, 1, 14),
            date(2025, 1, 15),
            date(2025, 2, 1),
            date(2025, 2, 2),
        ]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "MULTI"
            / "ohlcv"
            / "2025-02-01"
            / "ohlcv_MULTI_2025-02-01.parquet",
            middle,
            110.0,
        )

        # Newest snapshot (2025-03-01): 5 bars (same dates as middle — full re-ingest)
        newest = [
            date(2025, 1, 13),
            date(2025, 1, 14),
            date(2025, 1, 15),
            date(2025, 2, 1),
            date(2025, 2, 2),
        ]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "MULTI"
            / "ohlcv"
            / "2025-03-01"
            / "ohlcv_MULTI_2025-03-01.parquet",
            newest,
            120.0,
        )

        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:MULTI", lake_root=str(lake_root))

        # Should only have the 5 bars from the newest snapshot
        assert len(result.bars) == 5
        # No duplicate dates
        trading_dates = [b.trading_date for b in result.bars]
        assert len(trading_dates) == len(set(trading_dates)), "Duplicate trading dates found!"
        # Bars come from the newest snapshot (base_open=120)
        assert result.bars[0].open == 120.0

    def test_fallback_to_older_valid_snapshot(self, tmp_path: Path) -> None:
        """When the newest snapshot is empty, fall back to the next valid one."""
        lake_root = tmp_path / "lake"

        ticker_dir = lake_root / "yfinance" / "FALLBACK"

        # Newest: empty placeholder
        date_dir_new = ticker_dir / "ohlcv" / "2025-03-01"
        date_dir_new.mkdir(parents=True)
        _write_empty_placeholder(date_dir_new / "ohlcv_FALLBACK_2025-03-01.parquet")

        # Older valid snapshot
        date_dir_old = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir_old.mkdir(parents=True)
        _write_ohlcv_snapshot(
            date_dir_old / "ohlcv_FALLBACK_2025-01-01.parquet",
            [date(2025, 1, 13), date(2025, 1, 14)],
            50.0,
        )

        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:FALLBACK", lake_root=str(lake_root))

        assert len(result.bars) == 2
        assert result.bars[0].trading_date == "2025-01-13"
        assert result.snapshot_date == "2025-01-01"  # Fallback snapshot date

    def test_newest_empty_placeholder_skipped(self, tmp_path: Path) -> None:
        """Empty placeholders in newer dates are skipped, oldest valid wins."""
        lake_root = tmp_path / "lake"

        ticker_dir = lake_root / "yfinance" / "SKIP"

        # Newest: empty
        date_dir_new = ticker_dir / "ohlcv" / "2025-03-01"
        date_dir_new.mkdir(parents=True)
        _write_empty_placeholder(date_dir_new / "ohlcv_SKIP_2025-03-01.parquet")

        # Middle: also empty
        date_dir_mid = ticker_dir / "ohlcv" / "2025-02-01"
        date_dir_mid.mkdir(parents=True)
        _write_empty_placeholder(date_dir_mid / "ohlcv_SKIP_2025-02-01.parquet")

        # Oldest: valid
        date_dir_old = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir_old.mkdir(parents=True)
        _write_ohlcv_snapshot(
            date_dir_old / "ohlcv_SKIP_2025-01-01.parquet",
            [date(2025, 1, 13)],
            75.0,
        )

        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:SKIP", lake_root=str(lake_root))

        assert len(result.bars) == 1
        assert result.bars[0].open == 75.0
        assert result.snapshot_date == "2025-01-01"


# ---------------------------------------------------------------------------
# Tests — Empty date ranges return empty bar list
# ---------------------------------------------------------------------------


class TestEmptyDateRange:
    """Empty date ranges return an empty bar list cleanly."""

    def test_no_overlap_returns_empty(self, tmp_path: Path) -> None:
        """Date range outside data returns 0 bars."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "EMPTY",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:EMPTY",
            lake_root=str(lake_root),
            start_date="2026-01-01",
            end_date="2026-12-31",
        )

        assert len(result.bars) == 0
        assert result.coverage_start is None
        assert result.coverage_end is None
        assert result.total_rows_in_snapshot == 2

    def test_single_day_no_match_returns_empty(self, tmp_path: Path) -> None:
        """A date range with no matching bars returns empty."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "SINGLE",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:SINGLE",
            lake_root=str(lake_root),
            start_date="2025-01-14",
            end_date="2025-01-14",
        )

        assert len(result.bars) == 0


# ---------------------------------------------------------------------------
# Tests — Error handling: unknown asset, invalid dates
# ---------------------------------------------------------------------------


class TestErrorHandling:
    """Unknown asset IDs and invalid date ranges raise typed domain errors."""

    def test_unknown_asset_raises_asset_not_found(self, tmp_path: Path) -> None:
        """Unknown asset_id raises AssetNotFoundError."""
        lake_root = tmp_path / "lake"
        _cache.clear()

        with pytest.raises(AssetNotFoundError) as exc_info:
            resolve_and_query_ohlcv("yfinance:UNKNOWN", lake_root=str(lake_root))

        assert exc_info.value.code == "ASSET_NOT_FOUND"
        assert exc_info.value.details is not None
        assert exc_info.value.details["asset_id"] == "yfinance:UNKNOWN"

    def test_unknown_asset_format_raises(self, tmp_path: Path) -> None:
        """Malformed asset_id (not yfinance: prefix) raises AssetNotFoundError."""
        lake_root = tmp_path / "lake"
        _cache.clear()

        with pytest.raises(AssetNotFoundError) as exc_info:
            resolve_and_query_ohlcv("unknown:BAR", lake_root=str(lake_root))

        assert exc_info.value.code == "ASSET_NOT_FOUND"

    def test_inverted_date_range_raises(self, tmp_path: Path) -> None:
        """start_date > end_date raises InvalidDateRangeError."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "INVERT",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        with pytest.raises(InvalidDateRangeError) as exc_info:
            resolve_and_query_ohlcv(
                "yfinance:INVERT",
                lake_root=str(lake_root),
                start_date="2025-01-20",
                end_date="2025-01-10",
            )

        assert exc_info.value.code == "INVALID_DATE_RANGE"
        assert exc_info.value.details is not None
        assert exc_info.value.details["start_date"] == "2025-01-20"
        assert exc_info.value.details["end_date"] == "2025-01-10"

    def test_partial_date_range_raises(self, tmp_path: Path) -> None:
        """Providing only start_date (without end_date) raises InvalidDateRangeError."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "PARTIAL",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        with pytest.raises(InvalidDateRangeError) as exc_info:
            resolve_and_query_ohlcv(
                "yfinance:PARTIAL",
                lake_root=str(lake_root),
                start_date="2025-01-13",
            )

        assert exc_info.value.code == "INVALID_DATE_RANGE"

    def test_no_snapshot_raises_snapshot_resolution_error(self, tmp_path: Path) -> None:
        """Asset with only empty snapshots raises SnapshotResolutionError."""
        lake_root = tmp_path / "lake"

        ticker_dir = lake_root / "yfinance" / "NOEMPTY"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        _write_empty_placeholder(date_dir / "ohlcv_NOEMPTY_2025-01-01.parquet")

        _cache.clear()

        with pytest.raises(SnapshotResolutionError) as exc_info:
            resolve_and_query_ohlcv("yfinance:NOEMPTY", lake_root=str(lake_root))

        assert exc_info.value.code == "SNAPSHOT_RESOLUTION_ERROR"
        assert exc_info.value.details is not None
        assert exc_info.value.details["asset_id"] == "yfinance:NOEMPTY"

    def test_invalid_iso_format_raises(self, tmp_path: Path) -> None:
        """Malformed date string raises InvalidDateRangeError."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "BADDATE",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        with pytest.raises(InvalidDateRangeError) as exc_info:
            resolve_and_query_ohlcv(
                "yfinance:BADDATE",
                lake_root=str(lake_root),
                start_date="not-a-date",
                end_date="2025-01-15",
            )

        assert exc_info.value.code == "INVALID_DATE_RANGE"


# ---------------------------------------------------------------------------
# Tests — Max row limit
# ---------------------------------------------------------------------------


class TestMaxRowLimit:
    """Enforces a safe max row limit on query results."""

    def test_max_row_limit_enforced(self, tmp_path: Path) -> None:
        """Query with more rows than max_row_limit returns exactly max_row_limit."""
        lake_root = tmp_path / "lake"
        dates = [date(2025, 1, 13) + timedelta(days=i) for i in range(50)]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "LIM"
            / "ohlcv"
            / "2025-01-01"
            / "ohlcv_LIM_2025-01-01.parquet",
            dates,
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:LIM",
            lake_root=str(lake_root),
            max_row_limit=10,
        )

        assert len(result.bars) == 10
        assert result.max_row_limit == 10
        assert result.total_rows_in_snapshot == 50

    def test_default_max_row_limit(self, tmp_path: Path) -> None:
        """Default max_row_limit is 20000."""
        lake_root = tmp_path / "lake"
        dates = [date(2025, 1, 13) + timedelta(days=i) for i in range(100)]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "DEFLIM"
            / "ohlcv"
            / "2025-01-01"
            / "ohlcv_DEFLIM_2025-01-01.parquet",
            dates,
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:DEFLIM", lake_root=str(lake_root))

        assert result.max_row_limit == DEFAULT_MAX_ROW_LIMIT
        assert len(result.bars) == 100  # Under the limit

    def test_max_row_limit_zero_uses_default(self, tmp_path: Path) -> None:
        """A max_row_limit of 0 falls back to the default."""
        lake_root = tmp_path / "lake"
        dates = [date(2025, 1, 13) + timedelta(days=i) for i in range(100)]
        _write_ohlcv_snapshot(
            lake_root
            / "yfinance"
            / "ZERO"
            / "ohlcv"
            / "2025-01-01"
            / "ohlcv_ZERO_2025-01-01.parquet",
            dates,
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:ZERO", lake_root=str(lake_root), max_row_limit=0)

        assert result.max_row_limit == DEFAULT_MAX_ROW_LIMIT
        assert len(result.bars) == 100


# ---------------------------------------------------------------------------
# Tests — Metadata completeness
# ---------------------------------------------------------------------------


class TestQueryResultMetadata:
    """OHLCVQueryResult contains complete snapshot/coverage metadata."""

    def test_metadata_fields_populated(self, tmp_path: Path) -> None:
        """All metadata fields are populated correctly."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "META",
            {"2025-02-15": [date(2025, 2, 10), date(2025, 2, 11), date(2025, 2, 12)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv(
            "yfinance:META",
            lake_root=str(lake_root),
            start_date="2025-02-10",
            end_date="2025-02-12",
        )

        assert result.asset_id == "yfinance:META"
        assert result.provider_symbol == "META"
        assert result.snapshot_path.endswith("ohlcv_META_2025-02-15.parquet")
        assert result.snapshot_date == "2025-02-15"
        assert result.total_rows_in_snapshot == 3
        assert result.coverage_start == "2025-02-10"
        assert result.coverage_end == "2025-02-12"

    def test_result_is_frozen(self, tmp_path: Path) -> None:
        """OHLCVQueryResult and OHLCVBar are frozen/immutable."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "IMMUT",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:IMMUT", lake_root=str(lake_root))

        # Bars should be immutable (frozen dataclass with slots)
        bar = result.bars[0]
        with pytest.raises(Exception):
            bar.trading_date = "2099-01-01"


# ---------------------------------------------------------------------------
# Tests — OHLCVBar field types
# ---------------------------------------------------------------------------


class TestOHLCVBarFields:
    """OHLCVBar fields have correct types and defaults."""

    def test_bar_with_dividends_and_splits(self, tmp_path: Path) -> None:
        """Bar correctly captures non-zero dividends and stock splits."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "DIV"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        ts = _make_tz_aware_timestamp(date(2025, 1, 13))
        table = pa.table(
            {
                "Open": pa.array([100.0], type=pa.float64()),
                "High": pa.array([105.0], type=pa.float64()),
                "Low": pa.array([98.0], type=pa.float64()),
                "Close": pa.array([103.0], type=pa.float64()),
                "Volume": pa.array([1_000_000], type=pa.int64()),
                "Dividends": pa.array([0.5], type=pa.float64()),
                "Stock Splits": pa.array([2.0], type=pa.float64()),
                "Date": pa.array([ts], type=pa.timestamp("us", "UTC")),
            }
        )
        pq.write_table(table, str(date_dir / "ohlcv_DIV_2025-01-01.parquet"))
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:DIV", lake_root=str(lake_root))

        bar = result.bars[0]
        assert bar.dividends == 0.5
        assert bar.stock_splits == 2.0

    def test_bar_volume_is_int(self, tmp_path: Path) -> None:
        """Volume is returned as an int."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "VOL",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        result = resolve_and_query_ohlcv("yfinance:VOL", lake_root=str(lake_root))

        bar = result.bars[0]
        assert isinstance(bar.volume, int)
        assert bar.volume == 1_000_000


# ---------------------------------------------------------------------------
# Tests — Source lake files remain unmodified
# ---------------------------------------------------------------------------


class TestReadOnlyLake:
    """Source lake files remain unmodified after queries."""

    def test_no_files_added_or_modified(self, tmp_path: Path) -> None:
        """Querying does not add, modify, or delete any lake files."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "ROTEST",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14)]},
        )
        _cache.clear()

        # Record file checksums before
        file_hashes: dict[str, str] = {}
        for p in (lake_root / "yfinance" / "ROTEST").rglob("*.parquet"):
            file_hashes[str(p)] = sha256(p.read_bytes()).hexdigest()

        # Query
        resolve_and_query_ohlcv("yfinance:ROTEST", lake_root=str(lake_root))

        # Record file checksums after
        for p in (lake_root / "yfinance" / "ROTEST").rglob("*.parquet"):
            assert str(p) in file_hashes, f"New file created: {p}"
            assert file_hashes[str(p)] == sha256(p.read_bytes()).hexdigest(), f"File modified: {p}"

    def test_no_new_files_in_lake(self, tmp_path: Path) -> None:
        """No temporary or artifact files are created in the lake."""
        lake_root = tmp_path / "lake"
        _setup_ticker(
            lake_root,
            "NOARTIFACT",
            {"2025-01-01": [date(2025, 1, 13)]},
        )
        _cache.clear()

        # Get all files before
        files_before = set()
        for p in lake_root.rglob("*"):
            if p.is_file():
                files_before.add(p.relative_to(lake_root))

        # Query
        resolve_and_query_ohlcv("yfinance:NOARTIFACT", lake_root=str(lake_root))

        # Get all files after
        files_after = set()
        for p in lake_root.rglob("*"):
            if p.is_file():
                files_after.add(p.relative_to(lake_root))

        assert files_before == files_after, (
            f"New files created in lake: {files_after - files_before}"
        )


# ---------------------------------------------------------------------------
# Tests — .TO exchange suffix separation
# ---------------------------------------------------------------------------


class TestTOAffixSeparation:
    """TICKER and TICKER.TO resolve as separate assets with distinct queries."""

    def test_separate_queries_for_us_and_to(self, tmp_path: Path) -> None:
        """US and .TO tickers return independent results."""
        lake_root = tmp_path / "lake"

        _setup_ticker(
            lake_root,
            "AAUC",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14)]},
        )
        _setup_ticker(
            lake_root,
            "AAUC.TO",
            {"2025-01-01": [date(2025, 1, 13), date(2025, 1, 14), date(2025, 1, 15)]},
        )
        _cache.clear()

        us_result = resolve_and_query_ohlcv("yfinance:AAUC", lake_root=str(lake_root))
        to_result = resolve_and_query_ohlcv("yfinance:AAUC.TO", lake_root=str(lake_root))

        assert us_result.asset_id == "yfinance:AAUC"
        assert to_result.asset_id == "yfinance:AAUC.TO"
        assert us_result.provider_symbol == "AAUC"
        assert to_result.provider_symbol == "AAUC.TO"
        # Same bars (same dates in fixture)
        assert len(us_result.bars) == 2
        assert len(to_result.bars) == 3
        # Different snapshot paths
        assert "AAUC/" in us_result.snapshot_path
        assert "AAUC.TO/" in to_result.snapshot_path


# ---------------------------------------------------------------------------
# Tests — OHLCVBar frozen dataclass
# ---------------------------------------------------------------------------


class TestOHLCVBarFrozen:
    """OHLCVBar is a frozen dataclass with slots (immutable, memory-efficient)."""

    def test_bar_is_frozen(self) -> None:
        """OHLCVBar cannot be modified after creation."""
        bar = OHLCVBar(
            trading_date="2025-01-13",
            open=100.0,
            high=105.0,
            low=98.0,
            close=103.0,
            volume=1_000_000,
        )
        with pytest.raises(Exception):
            bar.trading_date = "changed"

    def test_bar_has_default_dividends_splits(self) -> None:
        """Default dividends and stock_splits are 0.0."""
        bar = OHLCVBar(
            trading_date="2025-01-13",
            open=100.0,
            high=105.0,
            low=98.0,
            close=103.0,
            volume=1_000_000,
        )
        assert bar.dividends == 0.0
        assert bar.stock_splits == 0.0
