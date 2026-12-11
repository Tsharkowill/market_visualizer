"""Tests for workspace/visualization configuration (MV-017).

Uses temporary SQLite databases (tmp_path) — never requires ~/market_data.
Tests cover:
- Visualization config validation (price_time_series, asset_comparison)
- Workspace layout validation (columns, span, FK references)
- CRUD endpoints (create, read, update, delete)
- Error paths (invalid schema version, broken FK refs, malformed JSON)
- SQLite persistence and foreign-key enforcement
- No market-data rows in SQLite
"""

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from market_visualizer.main import app
from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import apply_migrations
from market_visualizer.workspaces.models import (
    AssetComparisonConfig,
    DatePreset,
    DateRange,
    Overlay,
    OverlayType,
    PriceTimeSeriesConfig,
    WorkspaceLayout,
    validate_visualization_config,
    validate_workspace_layout,
)
from market_visualizer.workspaces.service import (
    create_visualization_config,
    create_workspace,
    delete_visualization_config,
    delete_workspace,
    get_visualization_config,
    get_workspace,
    list_visualization_configs,
    list_workspaces,
    update_visualization_config,
    update_workspace,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def tmp_db(tmp_path: Path):
    """Return a path to a fresh temporary SQLite database."""
    return str(tmp_path / "test_mv017.db")


@pytest.fixture()
def fresh_conn(tmp_db: str):
    """Return a SQLite connection with migrations applied."""
    conn = get_connection(tmp_db)
    apply_migrations(conn)
    return conn


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """FastAPI TestClient with a temporary SQLite DB."""
    from market_visualizer.settings import settings

    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "test.db"))
    from market_visualizer.catalog.discovery import _cache

    _cache.clear()
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Model validation tests — DateRange
# ---------------------------------------------------------------------------


class TestDateRange:
    """Validate DateRange model behavior."""

    def test_preset_only_valid(self) -> None:
        dr = DateRange(preset=DatePreset.ONE_Y)
        dr.validate()

    def test_explicit_dates_valid(self) -> None:
        dr = DateRange(start_date="2025-01-01", end_date="2025-12-31")
        dr.validate()

    def test_explicit_dates_equal(self) -> None:
        dr = DateRange(start_date="2025-06-15", end_date="2025-06-15")
        dr.validate()

    def test_start_after_end_rejected(self) -> None:
        dr = DateRange(start_date="2025-12-31", end_date="2025-01-01")
        with pytest.raises(ValueError, match="start_date"):
            dr.validate()

    def test_mixed_preset_and_dates_rejected(self) -> None:
        dr = DateRange(preset=DatePreset.ONE_Y, start_date="2025-01-01", end_date="2025-12-31")
        with pytest.raises(ValueError, match="Cannot specify both"):
            dr.validate()

    def test_start_without_end_rejected(self) -> None:
        dr = DateRange(start_date="2025-01-01")
        with pytest.raises(ValueError, match="end_date is also required"):
            dr.validate()

    def test_end_without_start_rejected(self) -> None:
        dr = DateRange(end_date="2025-12-31")
        with pytest.raises(ValueError, match="start_date is also required"):
            dr.validate()


# ---------------------------------------------------------------------------
# Model validation tests — Visualization Config
# ---------------------------------------------------------------------------


class TestPriceTimeSeriesConfig:
    """Validate price_time_series config."""

    def test_valid_config(self) -> None:
        config = PriceTimeSeriesConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_id="yfinance:AAPL",
            date_range=DateRange(preset=DatePreset.ONE_Y),
            overlays=[Overlay(type=OverlayType.SMA, window=20)],
        )
        assert config.kind == "price_time_series"
        assert config.schema_version == 1
        assert len(config.overlays) == 1

    def test_no_overlays_valid(self) -> None:
        config = PriceTimeSeriesConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_id="yfinance:MSFT",
            date_range=DateRange(preset=DatePreset.SIX_M),
        )
        assert config.overlays == []

    def test_invalid_schema_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="schema_version"):
            PriceTimeSeriesConfig(
                schema_version=2,
                dataset_id="yfinance-eq-ohlcv",
                asset_id="yfinance:AAPL",
                date_range=DateRange(preset=DatePreset.ONE_Y),
            )

    def test_from_dict_valid(self) -> None:
        data = {
            "schema_version": 1,
            "kind": "price_time_series",
            "dataset_id": "yfinance-eq-ohlcv",
            "asset_id": "yfinance:AAPL",
            "date_range": {"preset": "1Y"},
            "overlays": [{"type": "ema", "window": 50}],
        }
        config = PriceTimeSeriesConfig.model_validate(data)
        assert config.kind == "price_time_series"
        assert len(config.overlays) == 1
        assert config.overlays[0].type == OverlayType.EMA


class TestAssetComparisonConfig:
    """Validate asset_comparison config."""

    def test_valid_config(self) -> None:
        config = AssetComparisonConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_ids=["yfinance:AAPL", "yfinance:MSFT"],
            date_range=DateRange(preset=DatePreset.ONE_Y),
            alignment="inner",
            normalization="base_100",
        )
        assert config.kind == "asset_comparison"
        assert len(config.asset_ids) == 2

    def test_min_asset_ids(self) -> None:
        config = AssetComparisonConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_ids=["yfinance:A", "yfinance:B"],
            date_range=DateRange(preset=DatePreset.FIVE_Y),
        )
        assert len(config.asset_ids) == 2

    def test_max_asset_ids(self) -> None:
        ids = [f"yfinance:ASSET{i}" for i in range(10)]
        config = AssetComparisonConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_ids=ids,
            date_range=DateRange(preset=DatePreset.MAX),
        )
        assert len(config.asset_ids) == 10

    def test_too_few_asset_ids_rejected(self) -> None:
        with pytest.raises(Exception):  # Pydantic validation error
            AssetComparisonConfig(
                schema_version=1,
                dataset_id="yfinance-eq-ohlcv",
                asset_ids=["yfinance:A"],
                date_range=DateRange(preset=DatePreset.ONE_Y),
            )

    def test_too_many_asset_ids_rejected(self) -> None:
        ids = [f"yfinance:ASSET{i}" for i in range(11)]
        with pytest.raises(Exception):  # Pydantic validation error
            AssetComparisonConfig(
                schema_version=1,
                dataset_id="yfinance-eq-ohlcv",
                asset_ids=ids,
                date_range=DateRange(preset=DatePreset.ONE_Y),
            )

    def test_explicit_dates(self) -> None:
        config = AssetComparisonConfig(
            schema_version=1,
            dataset_id="yfinance-eq-ohlcv",
            asset_ids=["yfinance:AAPL", "yfinance:GOOG"],
            date_range=DateRange(start_date="2024-01-01", end_date="2024-12-31"),
            alignment="outer_null",
            normalization="cumulative_return",
        )
        assert config.alignment.value == "outer_null"
        assert config.normalization.value == "cumulative_return"

    def test_invalid_schema_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="schema_version"):
            AssetComparisonConfig(
                schema_version=0,
                dataset_id="yfinance-eq-ohlcv",
                asset_ids=["yfinance:A", "yfinance:B"],
                date_range=DateRange(preset=DatePreset.ONE_Y),
            )


class TestValidateVisualizationConfig:
    """Test the validate_visualization_config dispatch function."""

    def test_price_time_series_dispatch(self) -> None:
        data = {
            "schema_version": 1,
            "kind": "price_time_series",
            "dataset_id": "yfinance-eq-ohlcv",
            "asset_id": "yfinance:AAPL",
            "date_range": {"preset": "1Y"},
        }
        result = validate_visualization_config(data)
        assert isinstance(result, PriceTimeSeriesConfig)

    def test_asset_comparison_dispatch(self) -> None:
        data = {
            "schema_version": 1,
            "kind": "asset_comparison",
            "dataset_id": "yfinance-eq-ohlcv",
            "asset_ids": ["yfinance:AAPL", "yfinance:MSFT"],
            "date_range": {"preset": "6M"},
        }
        result = validate_visualization_config(data)
        assert isinstance(result, AssetComparisonConfig)

    def test_unsupported_schema_version_rejected(self) -> None:
        data = {
            "schema_version": 99,
            "kind": "price_time_series",
            "dataset_id": "yfinance-eq-ohlcv",
            "asset_id": "yfinance:AAPL",
            "date_range": {"preset": "1Y"},
        }
        with pytest.raises(ValueError, match="Unsupported schema_version"):
            validate_visualization_config(data)

    def test_unsupported_kind_rejected(self) -> None:
        data = {
            "schema_version": 1,
            "kind": "candlestick_chart",
            "dataset_id": "yfinance-eq-ohlcv",
            "asset_id": "yfinance:AAPL",
            "date_range": {"preset": "1Y"},
        }
        with pytest.raises(ValueError, match="Unsupported kind"):
            validate_visualization_config(data)


# ---------------------------------------------------------------------------
# Model validation tests — Workspace Layout
# ---------------------------------------------------------------------------


class TestWorkspaceLayout:
    """Validate WorkspaceLayout model behavior."""

    def test_valid_single_column(self) -> None:
        layout = WorkspaceLayout(
            schema_version=1,
            type="stack",
            columns=1,
            panels=[
                {"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1},
            ],
        )
        layout.validate()

    def test_valid_two_columns(self) -> None:
        layout = WorkspaceLayout(
            schema_version=1,
            type="stack",
            columns=2,
            panels=[
                {"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 2},
                {"panel_id": "p2", "visualization_id": "v2", "order": 1, "span": 1},
            ],
        )
        layout.validate()

    def test_span_exceeds_columns_rejected(self) -> None:
        layout = WorkspaceLayout(
            schema_version=1,
            type="stack",
            columns=1,
            panels=[
                {"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 2},
            ],
        )
        with pytest.raises(ValueError, match="span"):
            layout.validate()

    def test_invalid_schema_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="Unsupported schema_version"):
            validate_workspace_layout(
                {
                    "schema_version": 2,
                    "type": "stack",
                    "columns": 1,
                    "panels": [{"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1}],
                }
            )

    def test_columns_2_rejected(self) -> None:
        with pytest.raises(ValueError, match="Field required|columns"):
            WorkspaceLayout(
                schema_version=1,
                type="stack",
                columns=3,
                panels=[{"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1}],
            )

    def test_empty_panels_rejected(self) -> None:
        with pytest.raises(Exception):  # Pydantic validation error
            WorkspaceLayout(
                schema_version=1,
                type="stack",
                columns=1,
                panels=[],
            )


class TestValidateWorkspaceLayout:
    """Test the validate_workspace_layout helper."""

    def test_valid_layout(self) -> None:
        data = {
            "schema_version": 1,
            "type": "stack",
            "columns": 2,
            "panels": [
                {"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1},
            ],
        }
        result = validate_workspace_layout(data)
        assert isinstance(result, WorkspaceLayout)
        assert result.columns == 2

    def test_invalid_schema_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="Unsupported schema_version"):
            validate_workspace_layout(
                {
                    "schema_version": 5,
                    "type": "stack",
                    "columns": 1,
                    "panels": [{"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1}],
                }
            )


# ---------------------------------------------------------------------------
# Service layer tests
# ---------------------------------------------------------------------------


class TestVisualizationConfigService:
    """Test visualization config CRUD in the service layer."""

    def test_create_and_get(self, fresh_conn: sqlite3.Connection) -> None:
        result = create_visualization_config(
            fresh_conn,
            title="AAPL Daily Chart",
            config_dict={
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
                "overlays": [{"type": "sma", "window": 20}],
            },
        )
        assert result["title"] == "AAPL Daily Chart"
        assert result["kind"] == "price_time_series"
        assert result["schema_version"] == 1

        retrieved = get_visualization_config(fresh_conn, result["id"])
        assert retrieved is not None
        assert retrieved["title"] == "AAPL Daily Chart"
        assert retrieved["config"]["kind"] == "price_time_series"

    def test_create_asset_comparison(self, fresh_conn: sqlite3.Connection) -> None:
        result = create_visualization_config(
            fresh_conn,
            title="AAPL vs MSFT",
            config_dict={
                "schema_version": 1,
                "kind": "asset_comparison",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_ids": ["yfinance:AAPL", "yfinance:MSFT"],
                "date_range": {"preset": "6M"},
                "alignment": "inner",
                "normalization": "base_100",
            },
        )
        assert result["kind"] == "asset_comparison"
        retrieved = get_visualization_config(fresh_conn, result["id"])
        assert retrieved is not None
        assert len(retrieved["config"]["asset_ids"]) == 2

    def test_create_invalid_config_rejected(self, fresh_conn: sqlite3.Connection) -> None:
        with pytest.raises(ValueError, match="schema_version"):
            create_visualization_config(
                fresh_conn,
                title="Bad Config",
                config_dict={
                    "schema_version": 2,
                    "kind": "price_time_series",
                    "dataset_id": "yfinance-eq-ohlcv",
                    "asset_id": "yfinance:AAPL",
                    "date_range": {"preset": "1Y"},
                },
            )

    def test_create_invalid_kind_rejected(self, fresh_conn: sqlite3.Connection) -> None:
        with pytest.raises(ValueError, match="Unsupported kind"):
            create_visualization_config(
                fresh_conn,
                title="Bad Kind",
                config_dict={
                    "schema_version": 1,
                    "kind": "candlestick",
                    "dataset_id": "yfinance-eq-ohlcv",
                    "asset_id": "yfinance:AAPL",
                    "date_range": {"preset": "1Y"},
                },
            )

    def test_get_nonexistent_returns_none(self, fresh_conn: sqlite3.Connection) -> None:
        result = get_visualization_config(fresh_conn, "nonexistent-id")
        assert result is None

    def test_update_config(self, fresh_conn: sqlite3.Connection) -> None:
        result = create_visualization_config(
            fresh_conn,
            title="Original Title",
            config_dict={
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            },
        )
        updated = update_visualization_config(fresh_conn, result["id"], title="Updated Title")
        assert updated is not None
        assert updated["title"] == "Updated Title"

    def test_update_config_new_shape(self, fresh_conn: sqlite3.Connection) -> None:
        result = create_visualization_config(
            fresh_conn,
            title="Original",
            config_dict={
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            },
        )
        updated = update_visualization_config(
            fresh_conn,
            result["id"],
            config_dict={
                "schema_version": 1,
                "kind": "asset_comparison",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_ids": ["yfinance:AAPL", "yfinance:MSFT"],
                "date_range": {"preset": "6M"},
            },
        )
        assert updated is not None
        assert updated["kind"] == "asset_comparison"

    def test_update_nonexistent_returns_none(self, fresh_conn: sqlite3.Connection) -> None:
        result = update_visualization_config(fresh_conn, "nonexistent-id", title="New")
        assert result is None

    def test_delete_config(self, fresh_conn: sqlite3.Connection) -> None:
        result = create_visualization_config(
            fresh_conn,
            title="To Delete",
            config_dict={
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            },
        )
        assert delete_visualization_config(fresh_conn, result["id"]) is True
        assert delete_visualization_config(fresh_conn, result["id"]) is False

    def test_list_configs(self, fresh_conn: sqlite3.Connection) -> None:
        create_visualization_config(
            fresh_conn,
            "Config 1",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        create_visualization_config(
            fresh_conn,
            "Config 2",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:B",
                "date_range": {"preset": "1Y"},
            },
        )
        result = list_visualization_configs(fresh_conn, limit=100, offset=0)
        assert result["pagination"]["total"] == 2
        assert len(result["visualization_configs"]) == 2


# ---------------------------------------------------------------------------
# Service layer tests — Workspaces
# ---------------------------------------------------------------------------


class TestWorkspaceService:
    """Test workspace CRUD in the service layer."""

    def test_create_workspace_with_valid_refs(self, fresh_conn: sqlite3.Connection) -> None:
        # First create a viz config
        viz = create_visualization_config(
            fresh_conn,
            "AAPL Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            },
        )
        result = create_workspace(
            fresh_conn,
            name="My Workspace",
            description="A test workspace",
            layout_dict={
                "schema_version": 1,
                "type": "stack",
                "columns": 2,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 2},
                ],
            },
        )
        assert result["name"] == "My Workspace"
        assert result["schema_version"] == 1
        assert len(result["layout"]["panels"]) == 1

    def test_create_workspace_broken_ref_rejected(self, fresh_conn: sqlite3.Connection) -> None:
        with pytest.raises(ValueError, match="Visualization IDs not found"):
            create_workspace(
                fresh_conn,
                name="Bad Workspace",
                description=None,
                layout_dict={
                    "schema_version": 1,
                    "type": "stack",
                    "columns": 1,
                    "panels": [
                        {
                            "panel_id": "p1",
                            "visualization_id": "nonexistent-viz-id",
                            "order": 0,
                            "span": 1,
                        },
                    ],
                },
            )

    def test_get_workspace(self, fresh_conn: sqlite3.Connection) -> None:
        viz = create_visualization_config(
            fresh_conn,
            "Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        result = create_workspace(
            fresh_conn,
            name="WS1",
            description="test",
            layout_dict={
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        retrieved = get_workspace(fresh_conn, result["id"])
        assert retrieved is not None
        assert retrieved["name"] == "WS1"
        assert retrieved["layout"]["columns"] == 1

    def test_get_nonexistent_returns_none(self, fresh_conn: sqlite3.Connection) -> None:
        assert get_workspace(fresh_conn, "nonexistent-id") is None

    def test_update_workspace(self, fresh_conn: sqlite3.Connection) -> None:
        viz = create_visualization_config(
            fresh_conn,
            "Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        result = create_workspace(
            fresh_conn,
            name="Original",
            description="old",
            layout_dict={
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        updated = update_workspace(fresh_conn, result["id"], name="Updated", description="new")
        assert updated is not None
        assert updated["name"] == "Updated"
        assert updated["description"] == "new"

    def test_update_workspace_broken_ref_rejected(self, fresh_conn: sqlite3.Connection) -> None:
        viz = create_visualization_config(
            fresh_conn,
            "Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        result = create_workspace(
            fresh_conn,
            name="Original",
            description=None,
            layout_dict={
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        with pytest.raises(ValueError, match="Visualization IDs not found"):
            update_workspace(
                fresh_conn,
                result["id"],
                layout_dict={
                    "schema_version": 1,
                    "type": "stack",
                    "columns": 1,
                    "panels": [
                        {"panel_id": "p2", "visualization_id": "new-bad-viz", "order": 0, "span": 1}
                    ],
                },
            )

    def test_delete_workspace(self, fresh_conn: sqlite3.Connection) -> None:
        viz = create_visualization_config(
            fresh_conn,
            "Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        result = create_workspace(
            fresh_conn,
            name="ToDelete",
            description=None,
            layout_dict={
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        assert delete_workspace(fresh_conn, result["id"]) is True
        assert delete_workspace(fresh_conn, result["id"]) is False

    def test_list_workspaces(self, fresh_conn: sqlite3.Connection) -> None:
        viz = create_visualization_config(
            fresh_conn,
            "Chart",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        create_workspace(
            fresh_conn,
            "WS1",
            "desc1",
            {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        create_workspace(
            fresh_conn,
            "WS2",
            "desc2",
            {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )
        result = list_workspaces(fresh_conn, limit=100, offset=0)
        assert result["pagination"]["total"] == 2
        assert len(result["workspaces"]) == 2

    def test_no_market_data_in_sqlite(self, fresh_conn: sqlite3.Connection) -> None:
        """Verify workspace tables don't store any market-data rows."""
        tables = {
            row[0]
            for row in fresh_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "visualization_configs" in tables
        assert "workspaces" in tables
        # No OHLCV or market_data tables
        assert not any("ohlcv" in t or "market_data" in t for t in tables)


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


class TestVisualizationConfigAPI:
    """Test visualization config CRUD via HTTP endpoints."""

    def test_create_price_time_series(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
                "overlays": [{"type": "sma", "window": 20}],
            }
        )
        response = client.post(
            "/api/v1/visualization-configs",
            params={"title": "AAPL Chart", "kind": "price_time_series", "config": config_json},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["kind"] == "price_time_series"
        assert data["schema_version"] == 1
        viz_id = data["id"]

        # Retrieve it
        resp = client.get(f"/api/v1/visualization-configs/{viz_id}")
        assert resp.status_code == 200
        assert resp.json()["title"] == "AAPL Chart"

    def test_create_asset_comparison(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "asset_comparison",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_ids": ["yfinance:AAPL", "yfinance:MSFT"],
                "date_range": {"preset": "6M"},
                "alignment": "inner",
                "normalization": "base_100",
            }
        )
        response = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Comparison", "kind": "asset_comparison", "config": config_json},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["kind"] == "asset_comparison"
        assert data["config"]["asset_ids"] == ["yfinance:AAPL", "yfinance:MSFT"]

    def test_create_invalid_schema_version_returns_422(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 2,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            }
        )
        response = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Bad", "kind": "price_time_series", "config": config_json},
        )
        assert response.status_code == 422
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_create_invalid_kind_returns_422(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "candlestick",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:AAPL",
                "date_range": {"preset": "1Y"},
            }
        )
        response = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Bad Kind", "kind": "candlestick", "config": config_json},
        )
        assert response.status_code == 422
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_create_malformed_json_returns_422(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Bad JSON", "kind": "price_time_series", "config": "{not json"},
        )
        assert response.status_code == 422
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_get_nonexistent_returns_404(self, client: TestClient) -> None:
        response = client.get("/api/v1/visualization-configs/nonexistent-id")
        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "VISUALIZATION_CONFIG_NOT_FOUND"

    def test_list_configs(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            }
        )
        client.post(
            "/api/v1/visualization-configs",
            params={"title": "List Test", "kind": "price_time_series", "config": config_json},
        )
        response = client.get("/api/v1/visualization-configs")
        assert response.status_code == 200
        data = response.json()
        assert "visualization_configs" in data
        assert "pagination" in data

    def test_delete_config(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            }
        )
        create_resp = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Delete Me", "kind": "price_time_series", "config": config_json},
        )
        viz_id = create_resp.json()["id"]
        delete_resp = client.delete(f"/api/v1/visualization-configs/{viz_id}")
        assert delete_resp.status_code == 204
        get_resp = client.get(f"/api/v1/visualization-configs/{viz_id}")
        assert get_resp.status_code == 404

    def test_update_config(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            }
        )
        create_resp = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Original", "kind": "price_time_series", "config": config_json},
        )
        viz_id = create_resp.json()["id"]
        update_resp = client.put(
            f"/api/v1/visualization-configs/{viz_id}", params={"title": "Updated"}
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["title"] == "Updated"

    def test_update_invalid_config_returns_422(self, client: TestClient) -> None:
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            }
        )
        create_resp = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Original", "kind": "price_time_series", "config": config_json},
        )
        viz_id = create_resp.json()["id"]
        bad_config = json.dumps(
            {
                "schema_version": 99,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            }
        )
        update_resp = client.put(
            f"/api/v1/visualization-configs/{viz_id}",
            params={"config": bad_config},
        )
        assert update_resp.status_code == 422
        body = update_resp.json()
        # Service-layer validation errors return the error envelope
        assert "error" in body
        assert body["error"]["code"] == "VALIDATION_ERROR"


class TestWorkspaceAPI:
    """Test workspace CRUD via HTTP endpoints."""

    def _create_viz(self, client: TestClient, kind: str, **kwargs) -> str:
        """Helper to create a viz config and return its ID."""
        config_json = json.dumps(
            {
                "schema_version": 1,
                "kind": kind,
                "dataset_id": "yfinance-eq-ohlcv",
                **kwargs,
            }
        )
        resp = client.post(
            "/api/v1/visualization-configs",
            params={"title": "Test Viz", "kind": kind, "config": config_json},
        )
        assert resp.status_code == 201
        return resp.json()["id"]

    def test_create_workspace(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:AAPL", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "My Workspace",
            "description": "A test workspace",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1},
                ],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "My Workspace"
        assert data["schema_version"] == 1

    def test_create_workspace_broken_ref_returns_422(self, client: TestClient) -> None:
        payload = {
            "name": "Bad Workspace",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {
                        "panel_id": "p1",
                        "visualization_id": "nonexistent-viz",
                        "order": 0,
                        "span": 1,
                    },
                ],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 422
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_create_workspace_invalid_layout_schema_returns_422(self, client: TestClient) -> None:
        payload = {
            "name": "Bad Layout",
            "layout": {
                "schema_version": 99,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1},
                ],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 422
        body = response.json()
        # Pydantic returns detail array for validation errors
        assert "detail" in body

    def test_get_workspace(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "Get Test",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1}],
            },
        }
        create_resp = client.post("/api/v1/workspaces", json=payload)
        ws_id = create_resp.json()["id"]
        get_resp = client.get(f"/api/v1/workspaces/{ws_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["name"] == "Get Test"

    def test_get_nonexistent_returns_404(self, client: TestClient) -> None:
        response = client.get("/api/v1/workspaces/nonexistent-id")
        assert response.status_code == 404
        body = response.json()
        assert body["error"]["code"] == "WORKSPACE_NOT_FOUND"

    def test_list_workspaces(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "List Test",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1}],
            },
        }
        client.post("/api/v1/workspaces", json=payload)
        response = client.get("/api/v1/workspaces")
        assert response.status_code == 200
        data = response.json()
        assert "workspaces" in data
        assert "pagination" in data
        assert data["pagination"]["total"] >= 1

    def test_update_workspace(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "Original",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1}],
            },
        }
        create_resp = client.post("/api/v1/workspaces", json=payload)
        ws_id = create_resp.json()["id"]
        update_resp = client.put(
            f"/api/v1/workspaces/{ws_id}", json={"name": "Updated", "description": "new desc"}
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["name"] == "Updated"

    def test_update_workspace_broken_ref_returns_422(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "Original",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1}],
            },
        }
        create_resp = client.post("/api/v1/workspaces", json=payload)
        ws_id = create_resp.json()["id"]
        update_resp = client.put(
            f"/api/v1/workspaces/{ws_id}",
            json={
                "layout": {
                    "schema_version": 1,
                    "type": "stack",
                    "columns": 1,
                    "panels": [
                        {"panel_id": "p2", "visualization_id": "broken-viz", "order": 0, "span": 1}
                    ],
                }
            },
        )
        assert update_resp.status_code == 422
        body = update_resp.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_delete_workspace(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "Delete Me",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 1}],
            },
        }
        create_resp = client.post("/api/v1/workspaces", json=payload)
        ws_id = create_resp.json()["id"]
        delete_resp = client.delete(f"/api/v1/workspaces/{ws_id}")
        assert delete_resp.status_code == 204
        get_resp = client.get(f"/api/v1/workspaces/{ws_id}")
        assert get_resp.status_code == 404

    def test_workspace_panels_span_exceeds_columns(self, client: TestClient) -> None:
        viz_id = self._create_viz(
            client, "price_time_series", asset_id="yfinance:A", date_range={"preset": "1Y"}
        )
        payload = {
            "name": "Bad Span",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": viz_id, "order": 0, "span": 2}],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 422
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_error_envelope_format(self, client: TestClient) -> None:
        """Verify error responses return 422 for validation failures."""
        # Invalid workspace create
        payload = {
            "name": "Bad",
            "layout": {
                "schema_version": 99,
                "type": "stack",
                "columns": 1,
                "panels": [{"panel_id": "p1", "visualization_id": "v1", "order": 0, "span": 1}],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 422
        body = response.json()
        assert "detail" in body  # Pydantic validation error format

    def test_broken_viz_ref_returns_422(self, client: TestClient) -> None:
        """Broken viz refs in workspace panels return VALIDATION_ERROR."""
        payload = {
            "name": "Bad Ref",
            "layout": {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": "nonexistent-viz", "order": 0, "span": 1}
                ],
            },
        }
        response = client.post("/api/v1/workspaces", json=payload)
        assert response.status_code == 422
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# SQLite persistence — data survives connection close
# ---------------------------------------------------------------------------


class TestSQLitePersistence:
    """Verify data persists correctly in SQLite."""

    def test_data_survives_reconnect(self, tmp_db: str) -> None:
        """Write data with one connection, read with a new connection."""
        conn1 = get_connection(tmp_db)
        apply_migrations(conn1)
        viz_id = create_visualization_config(
            conn1,
            "Survive",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )["id"]
        conn1.close()

        conn2 = get_connection(tmp_db)
        result = get_visualization_config(conn2, viz_id)
        assert result is not None
        assert result["title"] == "Survive"
        conn2.close()

    def test_workspace_data_survives_reconnect(self, tmp_db: str) -> None:
        """Write workspace data, reconnect and verify."""
        conn1 = get_connection(tmp_db)
        apply_migrations(conn1)
        viz = create_visualization_config(
            conn1,
            "Viz",
            {
                "schema_version": 1,
                "kind": "price_time_series",
                "dataset_id": "yfinance-eq-ohlcv",
                "asset_id": "yfinance:A",
                "date_range": {"preset": "1Y"},
            },
        )
        ws_id = create_workspace(
            conn1,
            "Persist",
            None,
            {
                "schema_version": 1,
                "type": "stack",
                "columns": 1,
                "panels": [
                    {"panel_id": "p1", "visualization_id": viz["id"], "order": 0, "span": 1}
                ],
            },
        )["id"]
        conn1.close()

        conn2 = get_connection(tmp_db)
        result = get_workspace(conn2, ws_id)
        assert result is not None
        assert result["name"] == "Persist"
        conn2.close()
