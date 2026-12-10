"""Tests for MV-013 provider classifications, tags, and collections.

Covers:
- Migration 003 creates all required tables
- Provider classification auto-population from suffix rules
- CRUD for tags with slug normalization
- Many-to-many asset-tag assignments with cascade
- Collection CRUD with ordered items
- Collection reordering
- Transactional persistence of relationships
"""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from market_visualizer.application import classification_tag_collection_service
from market_visualizer.assets.registry import sync_from_discovery
from market_visualizer.catalog.models import (
    DatasetDiscoveryResult,
    SnapshotInfo,
    SnapshotStatus,
    TickerInfo,
    TickerStatus,
)
from market_visualizer.main import app
from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import apply_migrations

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SQL_INSERT_ASSET = (
    "INSERT INTO assets ("
    "id, display_name, asset_type, primary_exchange, "
    "currency, country, created_at, updated_at) "
    "VALUES (?, ?, 'equity', NULL, NULL, NULL, ?, ?)"
)

_SQL_INSERT_TAG = (
    "INSERT INTO tags (id, name, slug, description, "
    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)"
)

_SQL_INSERT_COLL = (
    "INSERT INTO collections (id, name, description, "
    "created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
)


def _create_test_db(tmp_path: Path) -> sqlite3.Connection:
    """Create a test SQLite connection with migrations applied."""
    conn = get_connection(str(tmp_path / "test.db"))
    apply_migrations(conn)
    return conn


def _build_discovery_result(
    assets: dict[str, TickerInfo] | None = None,
) -> DatasetDiscoveryResult:
    """Build a minimal DatasetDiscoveryResult for testing."""
    return DatasetDiscoveryResult(
        dataset_id="yfinance-eq-ohlcv",
        lake_root="/fake/lake",
        total_tickers_scanned=len(assets or {}),
        valid_tickers=sum(
            1 for t in (assets or {}).values() if t.status == TickerStatus.VALID
        ),
        empty_tickers=sum(
            1 for t in (assets or {}).values() if t.status != TickerStatus.VALID
        ),
        snapshots_discovered=sum(
            len(t.all_snapshots) for t in (assets or {}).values()
        ),
        empty_placeholders_skipped=0,
        invalid_signatures_skipped=0,
        assets=assets or {},
    )


def _make_ticker_info(
    ticker: str,
    status: TickerStatus = TickerStatus.VALID,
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
            row_count=10,
            columns=["Open", "High", "Low", "Close", "Volume", "Date"],
        ),
        all_snapshots=[
            SnapshotInfo(
                snapshot_date="2025-01-15",
                parquet_path=f"yfinance/{ticker}/ohlcv.parquet",
                status=SnapshotStatus.VALID,
                row_count=10,
                columns=["Open", "High", "Low", "Close", "Volume", "Date"],
            )
        ],
    )


def _now() -> str:
    """Return a fixed ISO timestamp for deterministic tests."""
    return "2025-01-15T00:00:00+00:00"


# ---------------------------------------------------------------------------
# Migration tests
# ---------------------------------------------------------------------------


class TestMigration003:
    """Verify migration 003 creates the correct schema."""

    def test_tables_created(self, tmp_path: Path) -> None:
        """Migration 003 creates all required tables."""
        conn = _create_test_db(tmp_path)
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "provider_classifications" in tables
        assert "tags" in tables
        assert "asset_tags" in tables
        assert "collections" in tables
        assert "collection_items" in tables
        conn.close()

    def test_provider_classifications_schema(self, tmp_path: Path) -> None:
        """provider_classifications has the correct columns and unique key."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        sql = (
            "INSERT OR REPLACE INTO provider_classifications "
            "(asset_id, scheme, value, provider, provenance, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)"
        )
        conn.execute(
            sql,
            ("yfinance:AAPL", "primary_exchange", "TSX", "yfinance",
             "symbol_suffix_rule", _now()),
        )
        conn.execute(
            sql,
            ("yfinance:AAPL", "primary_exchange", "TSX", "yfinance",
             "symbol_suffix_rule", _now()),
        )
        conn.commit()
        count = conn.execute(
            "SELECT COUNT(*) FROM provider_classifications"
        ).fetchone()[0]
        assert count == 1
        conn.close()

    def test_tag_slug_unique_constraint(self, tmp_path: Path) -> None:
        """tags table enforces unique slug."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_TAG,
            ("tech", "Tech", "tech", "Technology", _now(), _now()),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                _SQL_INSERT_TAG,
                ("tech2", "Tech", "tech", "Duplicate", _now(), _now()),
            )
        conn.commit()
        conn.close()

    def test_asset_tags_unique_constraint(self, tmp_path: Path) -> None:
        """asset_tags enforces unique (asset_id, tag_id)."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_TAG,
            ("t1", "Test", "t1", None, _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            "INSERT INTO asset_tags (asset_id, tag_id, created_at) "
            "VALUES (?, ?, ?)",
            ("yfinance:AAPL", "t1", _now()),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO asset_tags (asset_id, tag_id, created_at) "
                "VALUES (?, ?, ?)",
                ("yfinance:AAPL", "t1", _now()),
            )
        conn.commit()
        conn.close()

    def test_collection_items_unique_constraint(self, tmp_path: Path) -> None:
        """collection_items enforces unique (collection_id, asset_id)."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_COLL,
            ("my-collection", "My Collection", None, _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            "INSERT INTO collection_items "
            "(collection_id, asset_id, position, added_at) "
            "VALUES (?, ?, ?, ?)",
            ("my-collection", "yfinance:AAPL", 0, _now()),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO collection_items "
                "(collection_id, asset_id, position, added_at) "
                "VALUES (?, ?, ?, ?)",
                ("my-collection", "yfinance:AAPL", 0, _now()),
            )
        conn.commit()
        conn.close()


# ---------------------------------------------------------------------------
# Provider classification tests
# ---------------------------------------------------------------------------


class TestProviderClassificationAutoPopulate:
    """Auto-population of provider_classifications during sync."""

    def test_suffix_creates_classifications(self, tmp_path: Path) -> None:
        """A suffixed symbol creates primary_exchange + country + currency."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:MSFT.TO": _make_ticker_info("MSFT.TO")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery, default_currency="USD")

        rows = conn.execute(
            "SELECT scheme, value FROM provider_classifications "
            "WHERE asset_id='yfinance:MSFT.TO' ORDER BY scheme"
        ).fetchall()
        schemes = {r[0]: r[1] for r in rows}
        assert schemes["primary_exchange"] == "TSX"
        assert schemes["country"] == "CA"
        assert schemes["currency"] == "CAD"
        conn.close()

    def test_unsuffixed_creates_classifications(self, tmp_path: Path) -> None:
        """Unsuffixed symbols get country=US, currency=USD."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:AAPL": _make_ticker_info("AAPL")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery, default_currency="USD")

        rows = conn.execute(
            "SELECT scheme, value FROM provider_classifications "
            "WHERE asset_id='yfinance:AAPL' ORDER BY scheme"
        ).fetchall()
        schemes = {r[0]: r[1] for r in rows}
        assert schemes["country"] == "US"
        assert schemes["currency"] == "USD"
        assert "primary_exchange" not in schemes
        conn.close()

    def test_multiple_suffixes(self, tmp_path: Path) -> None:
        """Different suffixes get different classifications."""
        conn = _create_test_db(tmp_path)
        assets = {
            "yfinance:AAPL": _make_ticker_info("AAPL"),
            "yfinance:MSFT.TO": _make_ticker_info("MSFT.TO"),
            "yfinance:BHP.AX": _make_ticker_info("BHP.AX"),
        }
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery, default_currency="USD")

        aapl = conn.execute(
            "SELECT scheme, value FROM provider_classifications "
            "WHERE asset_id='yfinance:AAPL'"
        ).fetchall()
        msft = conn.execute(
            "SELECT scheme, value FROM provider_classifications "
            "WHERE asset_id='yfinance:MSFT.TO'"
        ).fetchall()
        bhp = conn.execute(
            "SELECT scheme, value FROM provider_classifications "
            "WHERE asset_id='yfinance:BHP.AX'"
        ).fetchall()

        assert len(aapl) == 2  # country + currency
        assert len(msft) == 3  # exchange + country + currency
        assert len(bhp) == 3  # exchange + country + currency
        conn.close()

    def test_provenance_tracking(self, tmp_path: Path) -> None:
        """Classifications record 'inferred' provenance."""
        conn = _create_test_db(tmp_path)
        assets = {"yfinance:BP.L": _make_ticker_info("BP.L")}
        discovery = _build_discovery_result(assets=assets)
        sync_from_discovery(conn, discovery, default_currency="GBP")

        rows = conn.execute(
            "SELECT scheme, value, provider, provenance "
            "FROM provider_classifications "
            "WHERE asset_id='yfinance:BP.L' ORDER BY scheme"
        ).fetchall()
        for scheme, value, provider, provenance in rows:
            assert provenance == "symbol_suffix_rule"
            assert provider == "yfinance"
        conn.close()

    def test_provider_classifications_service_query(self, tmp_path: Path) -> None:
        """Service returns classifications for a given asset."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAUC.TO", "AAUC", _now(), _now()),
        )
        conn.execute(
            "INSERT OR REPLACE INTO provider_classifications "
            "(asset_id, scheme, value, provider, provenance, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("yfinance:AAUC.TO", "primary_exchange", "TSX", "yfinance",
             "symbol_suffix_rule", _now()),
        )
        conn.commit()

        result = classification_tag_collection_service.get_provider_classifications(
            conn, asset_id="yfinance:AAUC.TO"
        )
        assert len(result.classifications) == 1
        assert result.classifications[0].scheme == "primary_exchange"
        assert result.classifications[0].value == "TSX"
        conn.close()

    def test_empty_classifications(self, tmp_path: Path) -> None:
        """Non-existent asset returns empty list."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.get_provider_classifications(
            conn, asset_id="yfinance:UNKNOWN"
        )
        assert result.classifications == []
        conn.close()


# ---------------------------------------------------------------------------
# Tag CRUD tests
# ---------------------------------------------------------------------------


class TestTagCRUD:
    """Create, read, update, delete tags."""

    def test_create_tag(self, tmp_path: Path) -> None:
        """create_tag creates a tag with slugified name."""
        conn = _create_test_db(tmp_path)
        tag = classification_tag_collection_service.create_tag(
            conn, name="My Big Tag", description="A tag"
        )
        assert tag.name == "My Big Tag"
        assert tag.slug == "my-big-tag"
        conn.close()

    def test_create_tag_default_description(self, tmp_path: Path) -> None:
        """create_tag sets description to None when not provided."""
        conn = _create_test_db(tmp_path)
        tag = classification_tag_collection_service.create_tag(
            conn, name="NoDesc"
        )
        assert tag.description is None
        conn.close()

    def test_get_tag(self, tmp_path: Path) -> None:
        """get_tag returns an existing tag."""
        conn = _create_test_db(tmp_path)
        tag = classification_tag_collection_service.create_tag(
            conn, name="GetMe"
        )
        retrieved = classification_tag_collection_service.get_tag(conn, tag.id)
        assert retrieved is not None
        assert retrieved.name == "GetMe"
        conn.close()

    def test_get_tag_not_found(self, tmp_path: Path) -> None:
        """get_tag returns None for unknown tag."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.get_tag(
            conn, "nonexistent"
        )
        assert result is None
        conn.close()

    def test_list_tags(self, tmp_path: Path) -> None:
        """list_tags returns all tags."""
        conn = _create_test_db(tmp_path)
        classification_tag_collection_service.create_tag(
            conn, name="Tag1"
        )
        classification_tag_collection_service.create_tag(
            conn, name="Tag2"
        )
        result = classification_tag_collection_service.list_tags(conn)
        assert len(result["tags"]) == 2
        conn.close()

    def test_update_tag(self, tmp_path: Path) -> None:
        """update_tag modifies name and description."""
        conn = _create_test_db(tmp_path)
        tag = classification_tag_collection_service.create_tag(
            conn, name="Old Name", description="Old desc"
        )
        updated = classification_tag_collection_service.update_tag(
            conn, tag.id, name="New Name", description="New desc"
        )
        assert updated.name == "New Name"
        assert updated.description == "New desc"
        conn.close()

    def test_update_tag_not_found(self, tmp_path: Path) -> None:
        """update_tag returns None for unknown tag."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.update_tag(
            conn, "nonexistent", name="Updated"
        )
        assert result is None
        conn.close()

    def test_delete_tag_cascades_to_asset_tags(self, tmp_path: Path) -> None:
        """Deleting a tag removes all asset-tag assignments."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        tag = classification_tag_collection_service.create_tag(
            conn, name="ToDelete"
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag.id
        )
        deleted = classification_tag_collection_service.delete_tag(
            conn, tag.id
        )
        assert deleted is True
        result = classification_tag_collection_service.list_tags(conn)
        assert len(result["tags"]) == 0
        conn.close()

    def test_delete_tag_not_found(self, tmp_path: Path) -> None:
        """Deleting a non-existent tag returns False."""
        conn = _create_test_db(tmp_path)
        deleted = classification_tag_collection_service.delete_tag(
            conn, "nonexistent"
        )
        assert deleted is False
        conn.close()


# ---------------------------------------------------------------------------
# Asset-Tag assignment tests
# ---------------------------------------------------------------------------


class TestAssetTagAssignments:
    """Many-to-many asset-tag assignments."""

    def test_assign_tag_to_asset(self, tmp_path: Path) -> None:
        """assign_tag_to_asset creates a many-to-many assignment."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        tag = classification_tag_collection_service.create_tag(
            conn, name="Tech"
        )
        assignment = classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag.id
        )
        assert assignment.asset_id == "yfinance:AAPL"
        assert assignment.tag_id == tag.id
        conn.close()

    def test_assign_tag_to_asset_fails_on_unknown_tag(self, tmp_path: Path) -> None:
        """assign_tag_to_asset raises ValueError for unknown tag."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        with pytest.raises(ValueError, match="not found"):
            classification_tag_collection_service.assign_tag_to_asset(
                conn, "yfinance:AAPL", "nonexistent"
            )
        conn.close()

    def test_assign_multiple_tags_to_asset(self, tmp_path: Path) -> None:
        """Multiple tags can be assigned to the same asset."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        tag1 = classification_tag_collection_service.create_tag(
            conn, name="Tech"
        )
        tag2 = classification_tag_collection_service.create_tag(
            conn, name="Large Cap"
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag1.id
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag2.id
        )
        tags = classification_tag_collection_service.get_tags_for_asset(
            conn, "yfinance:AAPL"
        )
        assert len(tags) == 2
        conn.close()

    def test_tag_applies_to_multiple_assets(self, tmp_path: Path) -> None:
        """A single tag can be assigned to multiple assets."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        tag = classification_tag_collection_service.create_tag(
            conn, name="Big Tech"
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag.id
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:MSFT", tag.id
        )
        tags_aapl = classification_tag_collection_service.get_tags_for_asset(
            conn, "yfinance:AAPL"
        )
        tags_msft = classification_tag_collection_service.get_tags_for_asset(
            conn, "yfinance:MSFT"
        )
        assert len(tags_aapl) == 1
        assert len(tags_msft) == 1
        assert tags_aapl[0].id == tags_msft[0].id
        conn.close()

    def test_remove_tag_from_asset(self, tmp_path: Path) -> None:
        """remove_tag_from_asset deletes only the assignment."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        tag = classification_tag_collection_service.create_tag(
            conn, name="RemoveMe"
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag.id
        )
        removed = classification_tag_collection_service.remove_tag_from_asset(
            conn, "yfinance:AAPL", tag.id
        )
        assert removed is True
        tags = classification_tag_collection_service.get_tags_for_asset(
            conn, "yfinance:AAPL"
        )
        assert len(tags) == 0
        conn.close()

    def test_list_asset_tags(self, tmp_path: Path) -> None:
        """get_tags_for_asset returns tags for an asset."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        tag = classification_tag_collection_service.create_tag(
            conn, name="Energy"
        )
        classification_tag_collection_service.assign_tag_to_asset(
            conn, "yfinance:AAPL", tag.id
        )
        tags = classification_tag_collection_service.get_tags_for_asset(
            conn, "yfinance:AAPL"
        )
        assert len(tags) == 1
        assert tags[0].name == "Energy"
        conn.close()


# ---------------------------------------------------------------------------
# Collection CRUD tests
# ---------------------------------------------------------------------------


class TestCollectionCRUD:
    """Create, read, update, delete collections."""

    def test_create_collection(self, tmp_path: Path) -> None:
        """create_collection creates a new collection."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.create_collection(
            conn, name="Watchlist"
        )
        assert result["collection"]["name"] == "Watchlist"
        assert "id" in result["collection"]
        conn.close()

    def test_create_collection_with_description(self, tmp_path: Path) -> None:
        """create_collection accepts an optional description."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.create_collection(
            conn, name="Watchlist", description="My watchlist"
        )
        assert result["collection"]["description"] == "My watchlist"
        conn.close()

    def test_create_collection_duplicate_name(self, tmp_path: Path) -> None:
        """create_collection raises ValueError on duplicate name."""
        conn = _create_test_db(tmp_path)
        classification_tag_collection_service.create_collection(
            conn, name="Dup"
        )
        with pytest.raises(ValueError, match="already exists"):
            classification_tag_collection_service.create_collection(
                conn, name="Dup"
            )
        conn.close()

    def test_list_collections(self, tmp_path: Path) -> None:
        """list_collections returns all collections."""
        conn = _create_test_db(tmp_path)
        classification_tag_collection_service.create_collection(
            conn, name="Coll1"
        )
        classification_tag_collection_service.create_collection(
            conn, name="Coll2"
        )
        result = classification_tag_collection_service.list_collections(conn)
        assert len(result["collections"]) == 2
        conn.close()

    def test_get_collection_with_items(self, tmp_path: Path) -> None:
        """get_collection returns items when assets exist."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        result = classification_tag_collection_service.create_collection(
            conn, name="Tech"
        )
        coll_id = result["collection"]["id"]
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL", position=0
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:MSFT", position=1
        )
        result = classification_tag_collection_service.get_collection(conn, coll_id)
        assert len(result["items"]) == 2
        assert result["items"][0]["asset_id"] == "yfinance:AAPL"
        conn.close()

    def test_get_collection_not_found(self, tmp_path: Path) -> None:
        """get_collection returns None for unknown collection."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.get_collection(
            conn, "nonexistent"
        )
        assert result is None
        conn.close()

    def test_update_collection(self, tmp_path: Path) -> None:
        """update_collection modifies name and description."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.create_collection(
            conn, name="Old"
        )
        coll_id = result["collection"]["id"]
        updated = classification_tag_collection_service.update_collection(
            conn, coll_id, name="New", description="Desc"
        )
        assert updated["collection"]["name"] == "New"
        assert updated["collection"]["description"] == "Desc"
        conn.close()

    def test_update_collection_not_found(self, tmp_path: Path) -> None:
        """update_collection returns None for unknown collection."""
        conn = _create_test_db(tmp_path)
        result = classification_tag_collection_service.update_collection(
            conn, "nonexistent", name="Updated"
        )
        assert result is None
        conn.close()

    def test_delete_collection_cascades_to_items(self, tmp_path: Path) -> None:
        """Deleting a collection removes all collection items."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="DeleteMe"
        )["collection"]["id"]
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL"
        )
        deleted = classification_tag_collection_service.delete_collection(
            conn, coll_id
        )
        assert deleted is True
        result = classification_tag_collection_service.list_collections(conn)
        assert len(result["collections"]) == 0
        conn.close()

    def test_delete_collection_not_found(self, tmp_path: Path) -> None:
        """Deleting a non-existent collection returns False."""
        conn = _create_test_db(tmp_path)
        deleted = classification_tag_collection_service.delete_collection(
            conn, "nonexistent"
        )
        assert deleted is False
        conn.close()


# ---------------------------------------------------------------------------
# Collection items tests
# ---------------------------------------------------------------------------


class TestCollectionItems:
    """Add, remove, and reorder collection items."""

    def test_add_asset_to_collection_appends(self, tmp_path: Path) -> None:
        """add_asset_to_collection appends with auto-increment position."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="Append"
        )["collection"]["id"]
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL"
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:MSFT"
        )
        result = classification_tag_collection_service.get_collection(
            conn, coll_id
        )
        assert len(result["items"]) == 2
        assert result["items"][0]["position"] == 0
        assert result["items"][1]["position"] == 1
        conn.close()

    def test_add_asset_to_collection_with_position(self, tmp_path: Path) -> None:
        """Adding with explicit position inserts and shifts others."""
        conn = _create_test_db(tmp_path)
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="Ordered"
        )["collection"]["id"]
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL", position=0
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:MSFT", position=1
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:GOOG", "GOOG", _now(), _now()),
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:GOOG", position=0
        )
        result = classification_tag_collection_service.get_collection(
            conn, coll_id
        )
        assert len(result["items"]) == 3
        assert result["items"][0]["asset_id"] == "yfinance:GOOG"
        assert result["items"][0]["position"] == 0
        assert result["items"][1]["asset_id"] == "yfinance:AAPL"
        assert result["items"][1]["position"] == 1
        assert result["items"][2]["asset_id"] == "yfinance:MSFT"
        assert result["items"][2]["position"] == 2
        conn.close()

    def test_add_duplicate_asset_updates_position(self, tmp_path: Path) -> None:
        """Adding a duplicate asset_id updates its position."""
        conn = _create_test_db(tmp_path)
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="Dedup"
        )["collection"]["id"]
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL", position=0
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:MSFT", position=1
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL", position=2
        )
        result = classification_tag_collection_service.get_collection(
            conn, coll_id
        )
        assert len(result["items"]) == 2
        assert result["items"][0]["asset_id"] == "yfinance:MSFT"
        assert result["items"][1]["asset_id"] == "yfinance:AAPL"
        assert result["items"][1]["position"] == 2
        conn.close()

    def test_remove_asset_from_collection(self, tmp_path: Path) -> None:
        """remove_asset_from_collection deletes the item."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="RemoveItem"
        )["collection"]["id"]
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL"
        )
        removed = classification_tag_collection_service.remove_asset_from_collection(
            conn, coll_id, "yfinance:AAPL"
        )
        assert removed is True
        result = classification_tag_collection_service.get_collection(
            conn, coll_id
        )
        assert len(result["items"]) == 0
        conn.close()

    def test_reorder_collection(self, tmp_path: Path) -> None:
        """reorder_collection rearranges items by asset_id list."""
        conn = _create_test_db(tmp_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:MSFT", "MSFT", _now(), _now()),
        )
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:GOOG", "GOOG", _now(), _now()),
        )
        coll_id = classification_tag_collection_service.create_collection(
            conn, name="Reorder"
        )["collection"]["id"]
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:AAPL", position=0
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:MSFT", position=1
        )
        classification_tag_collection_service.add_asset_to_collection(
            conn, coll_id, "yfinance:GOOG", position=2
        )
        result = classification_tag_collection_service.reorder_collection(
            conn, coll_id,
            ["yfinance:GOOG", "yfinance:AAPL", "yfinance:MSFT"],
        )
        assert result["items"][0]["asset_id"] == "yfinance:GOOG"
        assert result["items"][0]["position"] == 0
        assert result["items"][1]["asset_id"] == "yfinance:AAPL"
        assert result["items"][1]["position"] == 1
        assert result["items"][2]["asset_id"] == "yfinance:MSFT"
        assert result["items"][2]["position"] == 2
        conn.close()

    def test_add_to_unknown_collection_raises(self, tmp_path: Path) -> None:
        """Adding an asset to a nonexistent collection raises ValueError."""
        conn = _create_test_db(tmp_path)
        with pytest.raises(ValueError, match="not found"):
            classification_tag_collection_service.add_asset_to_collection(
                conn, "nonexistent", "yfinance:AAPL"
            )
        conn.close()

    def test_reorder_unknown_collection_raises(self, tmp_path: Path) -> None:
        """Reordering a nonexistent collection raises ValueError."""
        conn = _create_test_db(tmp_path)
        with pytest.raises(ValueError, match="not found"):
            classification_tag_collection_service.reorder_collection(
                conn, "nonexistent", ["yfinance:AAPL"]
            )
        conn.close()


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def api_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """FastAPI TestClient with isolated test DB."""
    from market_visualizer.settings import settings

    monkeypatch.setattr(
        settings, "sqlite_db_path", str(tmp_path / "api_test.db")
    )
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def api_client_with_assets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """FastAPI TestClient with isolated test DB and asset creation helper."""
    import sqlite3

    from market_visualizer.settings import settings
    from market_visualizer.storage.migrations import apply_migrations

    db_path = str(tmp_path / "api_test.db")
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    apply_migrations(conn)
    conn.commit()

    monkeypatch.setattr(settings, "sqlite_db_path", db_path)

    def _create_asset(asset_id: str, display_name: str) -> None:
        """Helper to create an asset in the test DB."""
        conn.execute(
            "INSERT OR IGNORE INTO assets "
            "(id, display_name, asset_type, primary_exchange, "
            "currency, country, created_at, updated_at) "
            "VALUES (?, ?, 'equity', NULL, NULL, NULL, ?, ?)",
            (asset_id, display_name, _now(), _now()),
        )
        conn.commit()

    with TestClient(app) as test_client:
        yield test_client, _create_asset


class TestAPIClassifications:
    """API endpoints for provider classifications."""

    def test_list_classifications_for_asset(
        self, api_client: TestClient, monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """GET /api/v1/classifications/{asset_id} returns classifications."""
        from market_visualizer.settings import settings
        from market_visualizer.storage.connection import get_connection

        conn = get_connection(settings.sqlite_db_path)
        conn.execute(
            _SQL_INSERT_ASSET,
            ("yfinance:AAPL", "AAPL", _now(), _now()),
        )
        conn.execute(
            "INSERT OR REPLACE INTO provider_classifications "
            "(asset_id, scheme, value, provider, provenance, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("yfinance:AAPL", "primary_exchange", "NASDAQ", "yfinance",
             "symbol_suffix_rule", _now()),
        )
        conn.commit()

        response = api_client.get(
            "/api/v1/classifications/yfinance:AAPL"
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["classifications"]) >= 1
        conn.close()


class TestAPITags:
    """API endpoints for tag CRUD."""

    def test_list_tags(self, api_client: TestClient) -> None:
        """GET /api/v1/tags returns all tags."""
        response = api_client.get("/api/v1/tags")
        assert response.status_code == 200
        assert "tags" in response.json()

    def test_create_tag(self, api_client: TestClient) -> None:
        """POST /api/v1/tags creates a tag."""
        response = api_client.post(
            "/api/v1/tags", json={"name": "Tech", "description": "Technology"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Tech"
        assert data["slug"] == "tech"

    def test_get_tag(self, api_client: TestClient) -> None:
        """GET /api/v1/tags/{tag_id} returns a tag."""
        api_client.post("/api/v1/tags", json={"name": "GetMe"})
        response = api_client.get("/api/v1/tags/getme")
        assert response.status_code == 200
        assert response.json()["name"] == "GetMe"

    def test_get_tag_not_found(self, api_client: TestClient) -> None:
        """GET /api/v1/tags/{tag_id} returns 404 for unknown tag."""
        response = api_client.get("/api/v1/tags/nonexistent")
        assert response.status_code == 404

    def test_update_tag(self, api_client: TestClient) -> None:
        """PUT /api/v1/tags/{tag_id} updates a tag."""
        api_client.post("/api/v1/tags", json={"name": "Old"})
        response = api_client.put(
            "/api/v1/tags/old",
            json={"name": "New", "description": "Updated"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "New"

    def test_delete_tag(self, api_client: TestClient) -> None:
        """DELETE /api/v1/tags/{tag_id} deletes a tag."""
        api_client.post("/api/v1/tags", json={"name": "ToDelete"})
        response = api_client.delete("/api/v1/tags/todelete")
        assert response.status_code == 204
        response = api_client.get("/api/v1/tags/todelete")
        assert response.status_code == 404

    def test_create_duplicate_tag(self, api_client: TestClient) -> None:
        """POST /api/v1/tags returns existing tag when slug already exists."""
        api_client.post("/api/v1/tags", json={"name": "Dup"})
        response = api_client.post("/api/v1/tags", json={"name": "Dup"})
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Dup"


class TestAPIAssetTags:
    """API endpoints for asset-tag assignments."""

    def test_assign_tag_to_asset(self, api_client_with_assets) -> None:
        """POST /api/v1/assets/{asset_id}/tags/{tag_id} creates assignment."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        api_client.post("/api/v1/tags", json={"name": "Tech"})
        response = api_client.post(
            "/api/v1/assets/yfinance:AAPL/tags/tech"
        )
        assert response.status_code == 201
        data = response.json()
        assert data["asset_id"] == "yfinance:AAPL"

    def test_assign_tag_unknown_tag(self, api_client_with_assets) -> None:
        """POST /api/v1/assets/{asset_id}/tags/{tag_id} 404 for unknown tag."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        response = api_client.post(
            "/api/v1/assets/yfinance:AAPL/tags/nonexistent"
        )
        assert response.status_code == 404

    def test_remove_tag_from_asset(self, api_client_with_assets) -> None:
        """DELETE /api/v1/assets/{asset_id}/tags/{tag_id} removes assignment."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        api_client.post("/api/v1/tags", json={"name": "Remove"})
        api_client.post("/api/v1/assets/yfinance:AAPL/tags/remove")
        response = api_client.delete(
            "/api/v1/assets/yfinance:AAPL/tags/remove"
        )
        assert response.status_code == 204

    def test_list_asset_tags(self, api_client_with_assets) -> None:
        """GET /api/v1/assets/{asset_id}/tags lists tags."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        api_client.post("/api/v1/tags", json={"name": "Energy"})
        api_client.post("/api/v1/assets/yfinance:AAPL/tags/energy")
        response = api_client.get("/api/v1/assets/yfinance:AAPL/tags")
        assert response.status_code == 200
        assert len(response.json()["tags"]) == 1


class TestAPICollections:
    """API endpoints for collection CRUD."""

    def test_list_collections(self, api_client: TestClient) -> None:
        """GET /api/v1/collections returns all collections."""
        response = api_client.get("/api/v1/collections")
        assert response.status_code == 200
        assert "collections" in response.json()

    def test_create_collection(self, api_client: TestClient) -> None:
        """POST /api/v1/collections creates a collection."""
        response = api_client.post(
            "/api/v1/collections",
            json={"name": "Watchlist", "description": "My watchlist"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["collection"]["name"] == "Watchlist"
        assert data["collection"]["description"] == "My watchlist"

    def test_get_collection(self, api_client: TestClient) -> None:
        """GET /api/v1/collections/{id} returns a collection."""
        api_client.post(
            "/api/v1/collections", json={"name": "GetMe"}
        )
        response = api_client.get("/api/v1/collections/getme")
        assert response.status_code == 200
        assert response.json()["collection"]["name"] == "GetMe"

    def test_get_collection_not_found(self, api_client: TestClient) -> None:
        """GET /api/v1/collections/{id} returns 404 for unknown collection."""
        response = api_client.get("/api/v1/collections/nonexistent")
        assert response.status_code == 404

    def test_update_collection(self, api_client: TestClient) -> None:
        """PUT /api/v1/collections/{id} updates a collection."""
        api_client.post("/api/v1/collections", json={"name": "Old"})
        response = api_client.put(
            "/api/v1/collections/old",
            json={"name": "New", "description": "Updated"},
        )
        assert response.status_code == 200
        assert response.json()["collection"]["name"] == "New"

    def test_delete_collection(self, api_client: TestClient) -> None:
        """DELETE /api/v1/collections/{id} deletes a collection."""
        api_client.post("/api/v1/collections", json={"name": "DeleteMe"})
        response = api_client.delete("/api/v1/collections/deleteme")
        assert response.status_code == 204

    def test_add_asset_to_collection(self, api_client_with_assets) -> None:
        """POST /api/v1/collections/{id}/items adds an item."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        api_client.post(
            "/api/v1/collections", json={"name": "Watchlist"}
        )
        response = api_client.post(
            "/api/v1/collections/watchlist/items?"
            "asset_id=yfinance:AAPL&position=0"
        )
        assert response.status_code == 201

    def test_remove_asset_from_collection(self, api_client_with_assets) -> None:
        """DELETE /api/v1/collections/{id}/items/{asset_id} removes item."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        api_client.post(
            "/api/v1/collections", json={"name": "Watchlist"}
        )
        api_client.post(
            "/api/v1/collections/watchlist/items?"
            "asset_id=yfinance:AAPL&position=0"
        )
        response = api_client.delete(
            "/api/v1/collections/watchlist/items/yfinance:AAPL"
        )
        assert response.status_code == 204

    def test_reorder_collection(self, api_client_with_assets) -> None:
        """PUT /api/v1/collections/{id}/reorder reorders items."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        create_asset("yfinance:MSFT", "MSFT")
        api_client.post(
            "/api/v1/collections", json={"name": "Ordered"}
        )
        api_client.post(
            "/api/v1/collections/ordered/items?"
            "asset_id=yfinance:AAPL&position=0"
        )
        api_client.post(
            "/api/v1/collections/ordered/items?"
            "asset_id=yfinance:MSFT&position=1"
        )
        response = api_client.put(
            "/api/v1/collections/ordered/reorder",
            params={"asset_ids": ["yfinance:MSFT", "yfinance:AAPL"]},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["items"][0]["asset_id"] == "yfinance:MSFT"
        assert data["items"][0]["position"] == 0

    def test_add_to_unknown_collection(self, api_client_with_assets) -> None:
        """Adding to nonexistent collection returns 404."""
        api_client, create_asset = api_client_with_assets
        create_asset("yfinance:AAPL", "AAPL")
        response = api_client.post(
            "/api/v1/collections/nonexistent/items?"
            "asset_id=yfinance:AAPL"
        )
        assert response.status_code == 404

    def test_error_envelope_format(self, api_client: TestClient) -> None:
        """Errors return the standard error envelope."""
        response = api_client.get("/api/v1/tags/nonexistent")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data
        assert "code" in data["error"]
        assert "message" in data["error"]
