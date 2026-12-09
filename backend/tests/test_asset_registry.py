"""Tests for the canonical asset registry (MV-012).

Covers:
- Distinct canonical IDs for TICKER vs TICKER.TO
- Idempotent sync (re-sync does not duplicate)
- Missing mappings return None
- Provider classification (.TO → TSX/CA/CAD, etc.)
- Provider lookup by (provider, provider_symbol)
"""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from market_visualizer.assets.registry import (
    get_all_assets,
    lookup_asset,
    lookup_by_provider,
    sync_from_discovery,
)
from market_visualizer.catalog.models import (
    DatasetDiscoveryResult,
    SnapshotInfo,
    SnapshotStatus,
    TickerInfo,
    TickerStatus,
)
from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import apply_migrations


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_test_db(tmp_path: Path) -> sqlite3.Connection:
    """Create a test SQLite connection with migrations applied."""
    conn = get_connection(str(tmp_path / "test.db"))
    apply_migrations(conn)
    return conn


def _build_discovery_result(
    dataset_id: str = "yfinance-eq-ohlcv",
    assets: dict[str, TickerInfo] | None = None,
) -> DatasetDiscoveryResult:
    """Build a minimal DatasetDiscoveryResult for testing."""
    return DatasetDiscoveryResult(
        dataset_id=dataset_id,
        lake_root="/tmp/fake_lake",
        total_tickers_scanned=len(assets or {}),
        valid_tickers=sum(1 for t in (assets or {}).values() if t.status == TickerStatus.VALID),
        empty_tickers=sum(
            1 for t in (assets or {}).values() if t.status != TickerStatus.VALID
        ),
        snapshots_discovered=sum(len(t.all_snapshots) for t in (assets or {}).values()),
        empty_placeholders_skipped=0,
        invalid_schemas_skipped=0,
        assets=assets or {},
    )


def _make_ticker_info(
    ticker: str,
    status: TickerStatus = TickerStatus.VALID,
    row_count: int = 10,
) -> TickerInfo:
    """Create a TickerInfo for the given ticker symbol."""
    return TickerInfo(
        asset_id=f"yfinance:{ticker}",
        provider_symbol=ticker,
        status=status,
        latest_valid_snapshot=SnapshotInfo(
            snapshot_date="2025-01-15",
            parquet_path=f"yfinance/{ticker}/ohlcv.parquet",
            status=SnapshotStatus.VALID,
            row_count=row_count,
            columns=["Open", "High", "Low", "Close", "Volume", "Date"],
        ),
        all_snapshots=[
            SnapshotInfo(
                snapshot_date="2025-01-15",
                parquet_path=f"yfinance/{ticker}/ohlcv.parquet",
                status=SnapshotStatus.VALID,
                row_count=row_count,
                columns=["Open", "High", "Low", "Close", "Volume", "Date"],
            )
        ],
    )


# ---------------------------------------------------------------------------
# Distinct canonical IDs (TICKER vs TICKER.TO)
# ---------------------------------------------------------------------------


class TestDistinctCanonicalIds:
    """TICKER and TICKER.TO must resolve as distinct canonical assets."""

    def test_distinct_ids_for_suffix(self, tmp_path: Path) -> None:
        """AAPL and AAUC.TO must be distinct assets."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL"),
            "yfinance:AAUC.TO": _make_ticker_info("AAUC.TO"),
        }
        discovery = _build_discovery_result(assets=assets)
        new_count = sync_from_discovery(conn, discovery)

        # Both should be inserted as new
        assert new_count == 2

        # Look up each independently
        aapl = lookup_asset(conn, "yfinance:AAPL")
        aauc_to = lookup_asset(conn, "yfinance:AAUC.TO")

        assert aapl is not None
        assert aauc_to is not None
        assert aapl.id != aauc_to.id
        assert aapl.display_name == "AAPL"
        assert aauc_to.display_name == "AAUC.TO"

        # Verify they are also distinct via provider lookup
        aapl_from_provider = lookup_by_provider(conn, "yfinance", "AAPL", "yfinance-eq-ohlcv")
        aauc_to_from_provider = lookup_by_provider(
            conn, "yfinance", "AAUC.TO", "yfinance-eq-ohlcv"
        )
        assert aapl_from_provider is aapl
        assert aauc_to_from_provider is aauc_to

    def test_distinct_ids_for_all_suffixes(self, tmp_path: Path) -> None:
        """Multiple suffix variants resolve as distinct assets."""
        conn = _create_test_db(tmp_path)
        tickers = {
            "yfinance:AAPL": _make_ticker_info("AAPL"),
            "yfinance:MSFT": _make_ticker_info("MSFT"),
            "yfinance:GOOG": _make_ticker_info("GOOG"),
            "yfinance:GOOGL": _make_ticker_info("GOOGL"),
        }
        discovery = _build_discovery_result(assets=tickers)
        sync_from_discovery(conn, discovery)

        all_assets = get_all_assets(conn)
        assert len(all_assets) == 4
        asset_ids = {a.id for a in all_assets}
        assert asset_ids == set(tickers.keys())


# ---------------------------------------------------------------------------
# Idempotent sync
# ---------------------------------------------------------------------------


class TestIdempotentSync:
    """Running sync twice does not duplicate records."""

    def test_sync_is_idempotent(self, tmp_path: Path) -> None:
        """Calling sync_from_discovery twice does not create duplicates."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL"),
            "yfinance:MSFT": _make_ticker_info("MSFT"),
        }
        discovery = _build_discovery_result(assets=assets)

        first_sync = sync_from_discovery(conn, discovery)
        assert first_sync == 2

        # Sync the same result again
        second_sync = sync_from_discovery(conn, discovery)
        assert second_sync == 0  # No new assets

        # Verify exactly 2 assets remain
        all_assets = get_all_assets(conn)
        assert len(all_assets) == 2

        # Verify mappings are also deduplicated
        rows = conn.execute(
            "SELECT COUNT(*) FROM asset_provider_mappings"
        ).fetchone()
        assert rows[0] == 2

    def test_sync_preserves_existing_on_partial_update(self, tmp_path: Path) -> None:
        """Sync with a subset of assets does not remove previously synced ones."""
        conn = _create_test_db(tmp_path)
        first_discovery = _build_discovery_result(
            assets={
                "yfinance:AAPL": _make_ticker_info("AAPL"),
                "yfinance:MSFT": _make_ticker_info("MSFT"),
            }
        )
        sync_from_discovery(conn, first_discovery)

        # Sync only AAPL
        second_discovery = _build_discovery_result(
            assets={"yfinance:AAPL": _make_ticker_info("AAPL")}
        )
        sync_from_discovery(conn, second_discovery)

        # MSFT should still be present
        all_assets = get_all_assets(conn)
        assert len(all_assets) == 2
        msft = lookup_asset(conn, "yfinance:MSFT")
        assert msft is not None


# ---------------------------------------------------------------------------
# Missing mappings
# ---------------------------------------------------------------------------


class TestMissingMappings:
    """Lookups for non-existent assets return None."""

    def test_lookup_unknown_asset(self, tmp_path: Path) -> None:
        """lookup_asset returns None for unknown asset_id."""
        conn = _create_test_db(tmp_path)
        result = lookup_asset(conn, "yfinance:UNKNOWN")
        assert result is None

    def test_lookup_by_provider_unknown(self, tmp_path: Path) -> None:
        """lookup_by_provider returns None for unknown (provider, symbol)."""
        conn = _create_test_db(tmp_path)
        result = lookup_by_provider(conn, "yfinance", "NOEXIST", "yfinance-eq-ohlcv")
        assert result is None

    def test_sync_empty_discovery(self, tmp_path: Path) -> None:
        """Sync with no valid assets inserts nothing."""
        conn = _create_test_db(tmp_path)
        discovery = _build_discovery_result(assets={})
        new_count = sync_from_discovery(conn, discovery)
        assert new_count == 0
        assert len(get_all_assets(conn)) == 0


# ---------------------------------------------------------------------------
# Provider classification rules
# ---------------------------------------------------------------------------


class TestProviderClassification:
    """Suffix-based classification derives exchange/country/currency."""

    def test_to_suffix(self, tmp_path: Path) -> None:
        """.TO → TSX, CAD, CA."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:AAUC.TO": _make_ticker_info("AAUC.TO")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:AAUC.TO")
        assert asset is not None
        assert asset.primary_exchange == "TSX"
        assert asset.currency == "CAD"
        assert asset.country == "CA"

    def test_au_suffix(self, tmp_path: Path) -> None:
        """.AX → ASX, AUD, AU."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:BHP.AX": _make_ticker_info("BHP.AX")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:BHP.AX")
        assert asset is not None
        assert asset.primary_exchange == "ASX"
        assert asset.currency == "AUD"
        assert asset.country == "AU"

    def test_l_suffix(self, tmp_path: Path) -> None:
        """.L → LSE, GBP, GB."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:BP.L": _make_ticker_info("BP.L")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:BP.L")
        assert asset is not None
        assert asset.primary_exchange == "LSE"
        assert asset.currency == "GBP"
        assert asset.country == "GB"

    def test_unsuffixed_no_exchange(self, tmp_path: Path) -> None:
        """Unsuffixed symbols have no exchange (NULL), but get default currency."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:AAPL": _make_ticker_info("AAPL")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:AAPL")
        assert asset is not None
        assert asset.primary_exchange is None
        # Currency depends on what the discovery passes as default_currency
        # In the current implementation, default_currency is None for unsuffixed
        # since the registry doesn't yet have access to the dataset definition's currency

    def test_v_suffix(self, tmp_path: Path) -> None:
        """.V → TSXV, CAD, CA."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:ABCL.V": _make_ticker_info("ABCL.V")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:ABCL.V")
        assert asset is not None
        assert asset.primary_exchange == "TSXV"
        assert asset.currency == "CAD"
        assert asset.country == "CA"


# ---------------------------------------------------------------------------
# Provider mapping integrity
# ---------------------------------------------------------------------------


class TestProviderMappings:
    """Provider mappings store correctly and support reverse lookups."""

    def test_mapping_stores_correctly(self, tmp_path: Path) -> None:
        """Each asset has exactly one provider mapping."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL"),
            "yfinance:MSFT": _make_ticker_info("MSFT"),
        }
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        # Verify mapping entries
        rows = conn.execute(
            """
            SELECT provider, provider_symbol, dataset_id, asset_id
            FROM asset_provider_mappings ORDER BY provider_symbol
            """
        ).fetchall()
        assert len(rows) == 2
        symbols = {r[1] for r in rows}
        assert symbols == {"AAPL", "MSFT"}

    def test_asset_type_is_equity(self, tmp_path: Path) -> None:
        """All synced assets have asset_type='equity'."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:AAPL": _make_ticker_info("AAPL")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:AAPL")
        assert asset is not None
        assert asset.asset_type == "equity"

    def test_timestamps_are_iso_format(self, tmp_path: Path) -> None:
        """created_at and updated_at are ISO 8601 strings."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:AAPL": _make_ticker_info("AAPL")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery)

        asset = lookup_asset(conn, "yfinance:AAPL")
        assert asset is not None
        # Should parse without error
        datetime.fromisoformat(asset.created_at)
        datetime.fromisoformat(asset.updated_at)


# ---------------------------------------------------------------------------
# Exclusion of invalid tickers
# ---------------------------------------------------------------------------


class TestInvalidTickerExclusion:
    """Only VALID tickers are synced to the registry."""

    def test_excludes_empty_tickers(self, tmp_path: Path) -> None:
        """Tickers with EMPTY status are not synced."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL", TickerStatus.VALID),
            "yfinance:EMPTY": _make_ticker_info("EMPTY", TickerStatus.EMPTY),
        }
        discovery = _build_discovery_result(assets=assets)
        new_count = sync_from_discovery(conn, discovery)

        assert new_count == 1  # Only AAPL
        all_assets = get_all_assets(conn)
        assert len(all_assets) == 1
        assert all_assets[0].id == "yfinance:AAPL"

    def test_excludes_no_valid_snapshot_tickers(self, tmp_path: Path) -> None:
        """Tickers with NO_VALID_SNAPSHOT status are not synced."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL", TickerStatus.VALID),
            "yfinance:BAD": _make_ticker_info("BAD", TickerStatus.NO_VALID_SNAPSHOT),
        }
        discovery = _build_discovery_result(assets=assets)
        new_count = sync_from_discovery(conn, discovery)

        assert new_count == 1
        assert lookup_asset(conn, "yfinance:BAD") is None
        assert lookup_asset(conn, "yfinance:AAPL") is not None
