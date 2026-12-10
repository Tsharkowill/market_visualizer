"""Tests for MV-014 asset filtering and bounded pagination.

Covers:
- Bounded pagination (limit default 50, max 200)
- Classification filters (exchange, currency, country)
- Tag filters (comma-separated slugs, AND logic)
- Collection filter
- Combined search + classification/tag/collection filters

Uses a temp Parquet lake for discovery + SQLite seeding for classifications/tags/collections.
"""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from market_visualizer.main import app
from market_visualizer.settings import settings

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> str:
    return "2025-01-15T00:00:00+00:00"


def _ny_ts(ny_date: date) -> datetime:
    """00:00 America/New_York → UTC datetime (EST = UTC-5)."""
    return datetime(ny_date.year, ny_date.month, ny_date.day, 5, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def temp_lake_with_suffixes(tmp_path: Path) -> Path:
    """Create a market-data lake with ticker suffixes for classification testing.

    Structure::

        temp_lake/
        └── yfinance/
            ├── AAPL/      (US/USD)
            ├── MSFT/      (US/USD)
            ├── GOOG/      (US/USD)
            ├── MSFT.TO/   (CA/CAD/TSX)
            └── BHP.AX/    (AU/AUD/ASX)
    """
    lake_root = tmp_path / "lake"
    yfinance_root = lake_root / "yfinance"

    for ticker in ("AAPL", "MSFT", "GOOG", "MSFT.TO", "BHP.AX"):
        ticker_dir = yfinance_root / ticker
        ticker_dir.mkdir(parents=True, exist_ok=True)
        # Use flat layout (MV-001 invariants)
        pq_path = ticker_dir / "ohlcv.parquet"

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
        pq.write_table(table, pq_path)

    return lake_root


@pytest.fixture()
def client_with_classifications(
    monkeypatch: pytest.MonkeyPatch,
    temp_lake_with_suffixes: Path,
    tmp_path: Path,
):
    """FastAPI TestClient with temp lake + pre-seeded classifications, tags, collections."""
    from market_visualizer.catalog.discovery import _cache

    _cache.clear()
    monkeypatch.setattr(settings, "market_data_lake_path", str(temp_lake_with_suffixes))
    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "test.db"))

    with TestClient(app) as test_client:
        # After the lifespan hook runs, seed classifications, tags, and collections
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")

        # Seed classifications (sync_from_discovery creates these during lifespan)
        _sql_cls = (
            "INSERT OR REPLACE INTO provider_classifications "
            "(asset_id, scheme, value, provider, provenance, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)"
        )

        def _insert_class(asset, scheme, value, provenance):
            conn.execute(_sql_cls, (asset, scheme, value, "yfinance", provenance, _now()))

        _insert_class("yfinance:AAPL", "primary_exchange", "NASDAQ", "inferred")
        _insert_class("yfinance:AAPL", "currency", "USD", "inferred")
        _insert_class("yfinance:AAPL", "country", "US", "inferred")
        _insert_class("yfinance:MSFT", "primary_exchange", "NASDAQ", "inferred")
        _insert_class("yfinance:MSFT", "currency", "USD", "inferred")
        _insert_class("yfinance:MSFT", "country", "US", "inferred")
        _insert_class("yfinance:GOOG", "primary_exchange", "NASDAQ", "inferred")
        _insert_class("yfinance:GOOG", "currency", "USD", "inferred")
        _insert_class("yfinance:GOOG", "country", "US", "inferred")
        _insert_class("yfinance:MSFT.TO", "primary_exchange", "TSX", "symbol_suffix_rule")
        _insert_class("yfinance:MSFT.TO", "currency", "CAD", "symbol_suffix_rule")
        _insert_class("yfinance:MSFT.TO", "country", "CA", "symbol_suffix_rule")
        _insert_class("yfinance:BHP.AX", "primary_exchange", "ASX", "symbol_suffix_rule")
        _insert_class("yfinance:BHP.AX", "currency", "AUD", "symbol_suffix_rule")
        _insert_class("yfinance:BHP.AX", "country", "AU", "symbol_suffix_rule")

        # Seed tags
        _sql_tag = (
            "INSERT INTO tags (id, name, slug, description, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)"
        )
        conn.execute(_sql_tag, ("tech", "Tech", "tech", "Technology stocks", _now(), _now()))
        conn.execute(_sql_tag, ("energy", "Energy", "energy", "Energy stocks", _now(), _now()))

        # Assign tags
        conn.execute(
            "INSERT OR IGNORE INTO asset_tags (asset_id, tag_id, created_at) VALUES (?, ?, ?)",
            ("yfinance:AAPL", "tech", _now()),
        )
        conn.execute(
            "INSERT OR IGNORE INTO asset_tags (asset_id, tag_id, created_at) VALUES (?, ?, ?)",
            ("yfinance:MSFT", "tech", _now()),
        )
        conn.execute(
            "INSERT OR IGNORE INTO asset_tags (asset_id, tag_id, created_at) VALUES (?, ?, ?)",
            ("yfinance:GOOG", "tech", _now()),
        )

        # Seed collection
        _sql_coll = (
            "INSERT INTO collections (id, name, description, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
        )
        conn.execute(_sql_coll, ("my-watchlist", "My Watchlist", None, _now(), _now()))
        _sql_ci = (
            "INSERT INTO collection_items (collection_id, asset_id, "
            "position, added_at) VALUES (?, ?, ?, ?)"
        )
        conn.execute(_sql_ci, ("my-watchlist", "yfinance:AAPL", 0, _now()))
        conn.execute(_sql_ci, ("my-watchlist", "yfinance:MSFT", 1, _now()))

        conn.commit()
        conn.close()
        yield test_client


# ---------------------------------------------------------------------------
# Pagination tests
# ---------------------------------------------------------------------------


class TestPaginationBounds:
    """Bounded pagination: default 50, max 200."""

    def test_default_limit_is_50(self, client_with_classifications):
        """Default limit is 50."""
        resp = client_with_classifications.get("/api/v1/assets")
        assert resp.status_code == 200
        data = resp.json()
        assert data["pagination"]["limit"] == 50

    def test_limit_200_max(self, client_with_classifications):
        """limit=200 is accepted (max)."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 200})
        assert resp.status_code == 200
        assert resp.json()["pagination"]["limit"] == 200

    def test_limit_over_200_rejected(self, client_with_classifications):
        """limit > 200 returns 422."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 201})
        assert resp.status_code == 422

    def test_limit_under_1_rejected(self, client_with_classifications):
        """limit < 1 returns 422."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 0})
        assert resp.status_code == 422

    def test_has_more_true(self, client_with_classifications):
        """has_more is True when total > limit + offset."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 2, "offset": 0})
        assert resp.json()["pagination"]["has_more"] is True

    def test_has_more_false_at_end(self, client_with_classifications):
        """has_more is False when we've consumed all results."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 50, "offset": 0})
        assert resp.json()["pagination"]["has_more"] is False

    def test_offset_works(self, client_with_classifications):
        """Different offsets return different page slices."""
        resp1 = client_with_classifications.get("/api/v1/assets", params={"limit": 2, "offset": 0})
        resp2 = client_with_classifications.get("/api/v1/assets", params={"limit": 2, "offset": 2})
        ids1 = {a["asset_id"] for a in resp1.json()["assets"]}
        ids2 = {a["asset_id"] for a in resp2.json()["assets"]}
        assert len(ids1 & ids2) == 0  # No overlap


# ---------------------------------------------------------------------------
# Classification filter tests
# ---------------------------------------------------------------------------


class TestClassificationFilters:
    """Filter by exchange, currency, country."""

    def test_filter_by_exchange(self, client_with_classifications):
        """exchange filter returns only matching assets."""
        resp = client_with_classifications.get("/api/v1/assets", params={"exchange": "TSX"})
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:MSFT.TO" in ids
        assert "yfinance:AAPL" not in ids

    def test_filter_by_currency(self, client_with_classifications):
        """currency filter returns only matching assets."""
        resp = client_with_classifications.get("/api/v1/assets", params={"currency": "CAD"})
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:MSFT.TO" in ids
        assert "yfinance:AAPL" not in ids

    def test_filter_by_country(self, client_with_classifications):
        """country filter returns only matching assets."""
        resp = client_with_classifications.get("/api/v1/assets", params={"country": "CA"})
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:MSFT.TO" in ids
        assert "yfinance:AAPL" not in ids

    def test_combined_exchange_and_currency(self, client_with_classifications):
        """Multiple classification filters are ANDed."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={"exchange": "NASDAQ", "country": "US"},
        )
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:AAPL" in ids
        assert "yfinance:MSFT" in ids
        assert "yfinance:GOOG" in ids
        assert "yfinance:MSFT.TO" not in ids


# ---------------------------------------------------------------------------
# Tag filter tests
# ---------------------------------------------------------------------------


class TestTagFilters:
    """Filter by tag slugs."""

    def test_filter_by_single_tag(self, client_with_classifications):
        """tag_slugs with one slug returns matching assets."""
        resp = client_with_classifications.get("/api/v1/assets", params={"tag_slugs": "tech"})
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:AAPL" in ids
        assert "yfinance:MSFT" in ids
        assert "yfinance:GOOG" in ids
        assert "yfinance:BHP.AX" not in ids

    def test_filter_by_multiple_tags_and(self, client_with_classifications):
        """Multiple tag_slugs use AND logic."""
        resp = client_with_classifications.get(
            "/api/v1/assets", params={"tag_slugs": "tech,energy"}
        )
        assert resp.status_code == 200
        # No assets have both tags, so result should be empty
        assert len(resp.json()["assets"]) == 0

    def test_filter_by_nonexistent_tag(self, client_with_classifications):
        """Filter by nonexistent tag returns empty."""
        resp = client_with_classifications.get(
            "/api/v1/assets", params={"tag_slugs": "nonexistent"}
        )
        assert resp.status_code == 200
        assert len(resp.json()["assets"]) == 0


# ---------------------------------------------------------------------------
# Collection filter tests
# ---------------------------------------------------------------------------


class TestCollectionFilter:
    """Filter to assets in a specific collection."""

    def test_filter_by_collection(self, client_with_classifications):
        """collection_id returns only assets in that collection."""
        resp = client_with_classifications.get(
            "/api/v1/assets", params={"collection_id": "my-watchlist"}
        )
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:AAPL" in ids
        assert "yfinance:MSFT" in ids
        assert "yfinance:GOOG" not in ids

    def test_filter_by_nonexistent_collection(self, client_with_classifications):
        """Filter by nonexistent collection returns empty."""
        resp = client_with_classifications.get(
            "/api/v1/assets", params={"collection_id": "nonexistent"}
        )
        assert resp.status_code == 200
        assert len(resp.json()["assets"]) == 0


# ---------------------------------------------------------------------------
# Combined filter tests
# ---------------------------------------------------------------------------


class TestCombinedFilters:
    """Combine search + classification + tag + collection filters."""

    def test_search_and_exchange(self, client_with_classifications):
        """Text search + exchange filter works together."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={"q": "msft", "exchange": "NASDAQ"},
        )
        assert resp.status_code == 200
        # "msft" substring matches MSFT (NASDAQ) but NOT MSFT.TO (TSX)
        # So we expect only MSFT in the result
        data = resp.json()
        assert len(data["assets"]) == 1
        assert data["assets"][0]["asset_id"] == "yfinance:MSFT"

    def test_search_and_tag(self, client_with_classifications):
        """Text search + tag filter works together."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={"q": "aapl", "tag_slugs": "tech"},
        )
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:AAPL" in ids
        assert len(ids) == 1

    def test_all_filters_combined(self, client_with_classifications):
        """Multiple filters combined (AND logic)."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={
                "q": "micro",
                "currency": "CAD",
                "tag_slugs": "tech",
                "collection_id": "my-watchlist",
            },
        )
        assert resp.status_code == 200
        # MSFT.TO is CAD + tech tag, but not in my-watchlist
        assert len(resp.json()["assets"]) == 0

    def test_no_filters_returns_all(self, client_with_classifications):
        """No filters returns all discovered assets (bounded by limit)."""
        resp = client_with_classifications.get("/api/v1/assets", params={"limit": 200})
        assert resp.status_code == 200
        assert resp.json()["pagination"]["total"] == 5

    def test_search_and_collection(self, client_with_classifications):
        """Search + collection filter: only matching assets in the collection."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={"q": "aapl", "collection_id": "my-watchlist"},
        )
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        assert "yfinance:AAPL" in ids
        assert len(ids) == 1

    def test_classification_and_collection(self, client_with_classifications):
        """Exchange + collection filter."""
        resp = client_with_classifications.get(
            "/api/v1/assets",
            params={"exchange": "NASDAQ", "collection_id": "my-watchlist"},
        )
        assert resp.status_code == 200
        ids = {a["asset_id"] for a in resp.json()["assets"]}
        # NASDAQ assets in my-watchlist: AAPL (MSFT is not NASDAQ in our seed)
        # Actually both AAPL and MSFT are in the watchlist, but only AAPL is NASDAQ
        # Wait: MSFT is also NASDAQ, so both should match
        assert "yfinance:AAPL" in ids
        assert "yfinance:MSFT" in ids
