"""Regression tests for bugs and spec gaps found during MV-011..MV-019 code review."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from market_visualizer.analytics.comparisons.engine import compare_assets
from market_visualizer.analytics.comparisons.models import (
    ComparisonAlignment,
    ComparisonSeries,
    ComparisonSeriesMetadata,
    Normalization,
    WarningCode,
)
from market_visualizer.analytics.indicators import ema, rolling_volatility, rsi, sma
from market_visualizer.analytics.models import PriceObservation
from market_visualizer.application import classification_tag_collection_service
from market_visualizer.assets.registry import lookup_asset, sync_from_discovery
from market_visualizer.catalog.models import (
    DatasetDiscoveryResult,
    SnapshotInfo,
    TickerInfo,
    TickerStatus,
)
from market_visualizer.main import app
from market_visualizer.storage import apply_migrations, connection_scope
from market_visualizer.workspaces.models import DateRange, Panel
from market_visualizer.workspaces.service import (
    InvalidConfigError,
    ResourceInUseError,
    create_visualization_config,
    create_workspace,
    delete_visualization_config,
    get_visualization_config,
    get_workspace,
)


def _obs(pairs: list[tuple[str, float]]) -> list[PriceObservation]:
    return [PriceObservation(trading_date=d, close=c) for d, c in pairs]


def _meta(currency: str | None = "USD", exchange: str = "NYSE") -> ComparisonSeriesMetadata:
    return ComparisonSeriesMetadata(
        currency=currency,
        exchange=exchange,
        snapshot_date="2024-01-31",
        dataset_id="yfinance-eq-ohlcv",
        frequency="1d",
        price_adjustment="split_and_dividend_adjusted",
    )


class TestIndicatorRegressions:
    """Short-series warmup, non-finite inputs, and annualization bounds."""

    def test_short_series_warmup_lengths_and_no_bogus_ema_seed(self) -> None:
        series = _obs([("2024-01-01", 10.0), ("2024-01-02", 20.0), ("2024-01-03", 30.0)])
        assert sma(series, window=5).values == [None, None, None]
        assert ema(series, window=5).values == [None, None, None]
        assert rsi(series, window=5).values == [None, None, None]
        assert rsi(series, window=3).values == [None, None, None]
        assert rolling_volatility(series, window=5).values == [None, None, None]
        assert rolling_volatility(series, window=3).values == [None, None, None]

    def test_non_finite_close_rejected(self) -> None:
        series = _obs([("2024-01-01", 10.0), ("2024-01-02", math.nan)])
        with pytest.raises(ValueError, match="non-finite"):
            sma(series, window=2)

    def test_non_positive_annualization_factor_rejected(self) -> None:
        series = _obs([("2024-01-01", 10.0), ("2024-01-02", 11.0)])
        with pytest.raises(ValueError, match="annualization_factor"):
            rolling_volatility(series, window=2, annualization_factor=0)
        with pytest.raises(ValueError, match="annualization_factor"):
            rolling_volatility(series, window=2, annualization_factor=-10)


class TestComparisonRegressions:
    """Aligned correlations, start_date-only overlap, shared baseline t0, rolling warmup."""

    def test_correlations_use_aligned_dates_and_real_rolling_dates(self) -> None:
        # US trades on 01-02 (holiday in CA); on common dates 01-01, 01-03, 01-04, 01-05
        # both move in exact lockstep (+10%, +10%, +10%).
        s_us = ComparisonSeries(
            asset_id="yfinance:AAPL",
            series=_obs(
                [
                    ("2024-01-01", 100.0),
                    ("2024-01-02", 50.0),  # non-common date
                    ("2024-01-03", 110.0),
                    ("2024-01-04", 121.0),
                    ("2024-01-05", 133.1),
                    ("2024-01-08", 120.0),
                ]
            ),
            metadata=_meta("USD", "NYSE"),
        )
        s_ca = ComparisonSeries(
            asset_id="yfinance:RY.TO",
            series=_obs(
                [
                    ("2024-01-01", 200.0),
                    ("2024-01-03", 220.0),
                    ("2024-01-04", 242.0),
                    ("2024-01-05", 266.2),
                    ("2024-01-08", 240.0),
                ]
            ),
            metadata=_meta("CAD", "TSX"),
        )
        result = compare_assets(
            series=[s_us, s_ca],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            rolling_correlation_window=3,
        )
        assert result.correlation_matrix is not None
        assert result.correlation_matrix.entries[0][1] == pytest.approx(1.0, abs=1e-9)
        assert result.rolling_correlation is not None
        assert result.rolling_correlation.dates == [
            "2024-01-01",
            "2024-01-03",
            "2024-01-04",
            "2024-01-05",
            "2024-01-08",
        ]
        # Strict warmup: indices 0..window-1 (0, 1, 2) must be all None
        for idx in range(3):
            assert result.rolling_correlation.entries[idx] == [[None, None], [None, None]]
        assert result.rolling_correlation.entries[3][0][1] == pytest.approx(1.0, abs=1e-9)

    def test_start_date_without_end_date_does_not_crash(self) -> None:
        s1 = ComparisonSeries(
            asset_id="yfinance:A",
            series=_obs([("2024-01-02", 100.0), ("2024-01-03", 105.0)]),
            metadata=_meta(),
        )
        s2 = ComparisonSeries(
            asset_id="yfinance:B",
            series=_obs([("2024-01-02", 200.0), ("2024-01-03", 210.0)]),
            metadata=_meta(),
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date=None,
        )
        assert any(w.code == WarningCode.PARTIAL_DATE_OVERLAP for w in result.warnings)

    def test_outer_null_uses_shared_common_baseline_t0(self) -> None:
        s1 = ComparisonSeries(
            asset_id="yfinance:A",
            series=_obs([("2024-01-01", 50.0), ("2024-01-02", 100.0), ("2024-01-03", 150.0)]),
            metadata=_meta(),
        )
        s2 = ComparisonSeries(
            asset_id="yfinance:B",
            series=_obs([("2024-01-02", 200.0), ("2024-01-03", 300.0)]),
            metadata=_meta(),
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.OUTER_NULL,
            normalization=Normalization.BASE_100,
        )
        # First common non-null date is 2024-01-02 (index 1), so both equal 100.0 at index 1
        assert result.series_data[0].values == [50.0, 100.0, 150.0]
        assert result.series_data[1].values == [None, 100.0, 150.0]


class TestRegistryAndTagsRegressions:
    """Sync preservation, exchange scheme, slug normalization, and reorder validation."""

    def test_sync_preserves_manual_metadata_and_enriched_classifications(
        self, tmp_path: Path
    ) -> None:
        db = str(tmp_path / "reg.db")
        discovery = DatasetDiscoveryResult(
            dataset_id="yfinance-eq-ohlcv",
            lake_root=str(tmp_path),
            status="available",
            assets={
                "yfinance:RY.TO": TickerInfo(
                    asset_id="yfinance:RY.TO",
                    provider_symbol="RY.TO",
                    status=TickerStatus.VALID,
                    latest_valid_snapshot=SnapshotInfo(
                        snapshot_date="2024-01-31",
                        parquet_path="yfinance/RY.TO/ohlcv.parquet",
                        status="valid",
                        row_count=10,
                        columns=["Date", "Open", "High", "Low", "Close", "Volume"],
                    ),
                )
            },
        )
        with connection_scope(db) as conn:
            apply_migrations(conn)
            sync_from_discovery(conn, discovery, default_currency="USD")

            # Verify scheme is 'exchange' (not 'primary_exchange')
            row = conn.execute(
                "SELECT value FROM provider_classifications "
                "WHERE asset_id = 'yfinance:RY.TO' AND scheme = 'exchange'"
            ).fetchone()
            assert row == ("TSX",)

            # Manually update display_name and insert higher-fidelity provenance
            conn.execute(
                "UPDATE assets SET display_name = 'Royal Bank of Canada' "
                "WHERE id = 'yfinance:RY.TO'"
            )
            conn.execute(
                """
                UPDATE provider_classifications
                SET value = 'TORONTO', provenance = 'yfinance_info_seed'
                WHERE asset_id = 'yfinance:RY.TO' AND scheme = 'exchange'
                """
            )
            conn.commit()

            # Re-sync must not clobber manual display_name or yfinance_info_seed
            sync_from_discovery(conn, discovery, default_currency="USD")
            asset = lookup_asset(conn, "yfinance:RY.TO")
            assert asset is not None
            assert asset.display_name == "Royal Bank of Canada"
            row_after = conn.execute(
                "SELECT value, provenance FROM provider_classifications "
                "WHERE asset_id = 'yfinance:RY.TO' AND scheme = 'exchange'"
            ).fetchone()
            assert row_after == ("TORONTO", "yfinance_info_seed")

    def test_tag_slugify_and_reorder_validation(self, tmp_path: Path) -> None:
        db = str(tmp_path / "tags.db")
        with connection_scope(db) as conn:
            apply_migrations(conn)
            conn.execute(
                "INSERT INTO assets (id, display_name, asset_type, created_at, updated_at) "
                "VALUES ('yfinance:AAPL', 'AAPL', 'equity', '2024-01-01', '2024-01-01')"
            )
            conn.execute(
                "INSERT INTO assets (id, display_name, asset_type, created_at, updated_at) "
                "VALUES ('yfinance:MSFT', 'MSFT', 'equity', '2024-01-01', '2024-01-01')"
            )
            conn.commit()

            tag = classification_tag_collection_service.create_tag(conn, "  R&D / Biotech  ")
            assert tag.name == "R&D / Biotech"
            assert tag.slug == "r-d-biotech"

            with pytest.raises(ValueError, match="alphanumeric"):
                classification_tag_collection_service.create_tag(conn, "   ")

            with pytest.raises(ValueError, match="Asset 'yfinance:NOPE' not found"):
                classification_tag_collection_service.assign_tag_to_asset(
                    conn, "yfinance:NOPE", tag.id
                )

            coll = classification_tag_collection_service.create_collection(conn, "Core List")
            coll_id = coll["collection"]["id"]
            a1 = classification_tag_collection_service.add_asset_to_collection(
                conn, coll_id, "yfinance:AAPL"
            )
            classification_tag_collection_service.add_asset_to_collection(
                conn, coll_id, "yfinance:MSFT"
            )

            # Reordering with missing or duplicate assets must fail
            with pytest.raises(ValueError, match="exact set"):
                classification_tag_collection_service.reorder_collection(
                    conn, coll_id, ["yfinance:AAPL"]
                )
            with pytest.raises(ValueError, match="Duplicate"):
                classification_tag_collection_service.reorder_collection(
                    conn, coll_id, ["yfinance:AAPL", "yfinance:AAPL"]
                )

            # Valid reorder preserves original added_at timestamp
            reordered = classification_tag_collection_service.reorder_collection(
                conn, coll_id, ["yfinance:MSFT", "yfinance:AAPL"]
            )
            assert [i["asset_id"] for i in reordered["items"]] == [
                "yfinance:MSFT",
                "yfinance:AAPL",
            ]
            aapl_item = next(i for i in reordered["items"] if i["asset_id"] == "yfinance:AAPL")
            assert aapl_item["added_at"] == a1["added_at"]


class TestWorkspaceAndEnvelopeRegressions:
    """DateRange/Panel validation, read-time validation, delete-in-use guard, and 422 envelope."""

    def test_date_range_and_panel_strict_validation(self) -> None:
        with pytest.raises(ValueError):
            DateRange()
        with pytest.raises(ValueError):
            DateRange(start_date="9999-99-99", end_date="9999-99-99")
        with pytest.raises(ValueError):
            Panel(
                panel_id="p1",
                visualization_id="v1",
                order=0,
                span=1,
                config={"bars": [1, 2, 3]},  # type: ignore[call-arg]
            )

    def test_read_time_validation_and_delete_referenced_viz(self, tmp_path: Path) -> None:
        db = str(tmp_path / "ws.db")
        with connection_scope(db) as conn:
            apply_migrations(conn)
            viz = create_visualization_config(
                conn,
                title="AAPL",
                config_dict={
                    "schema_version": 1,
                    "kind": "price_time_series",
                    "dataset_id": "yfinance-eq-ohlcv",
                    "asset_id": "yfinance:AAPL",
                    "date_range": {"preset": "1Y"},
                },
            )
            ws = create_workspace(
                conn,
                name="Main",
                description=None,
                layout_dict={
                    "schema_version": 1,
                    "type": "stack",
                    "columns": 1,
                    "panels": [
                        {
                            "panel_id": "p1",
                            "visualization_id": viz["id"],
                            "order": 0,
                            "span": 1,
                        }
                    ],
                },
            )

            # Deleting a viz still referenced by a workspace raises ResourceInUseError
            with pytest.raises(ResourceInUseError):
                delete_visualization_config(conn, viz["id"])

            # Corrupt schema_version directly in SQLite -> read must raise InvalidConfigError
            conn.execute(
                "UPDATE visualization_configs SET schema_version = 99 WHERE id = ?",
                (viz["id"],),
            )
            conn.execute(
                "UPDATE workspaces SET layout_json = ? WHERE id = ?",
                (json.dumps({"schema_version": 99}), ws["id"]),
            )
            conn.commit()

            with pytest.raises(InvalidConfigError):
                get_visualization_config(conn, viz["id"])
            with pytest.raises(InvalidConfigError):
                get_workspace(conn, ws["id"])

    def test_422_request_validation_uses_error_envelope(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from market_visualizer.settings import settings

        monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "env.db"))
        with TestClient(app) as client:
            r = client.get("/api/v1/assets/yfinance:AAPL/ohlcv/export?format=xlsx")
            assert r.status_code == 422
            body = r.json()
            assert body["error"]["code"] == "VALIDATION_ERROR"

            # Bool window rejected in analytics_routes
            r2 = client.post(
                "/api/v1/analytics/indicators",
                params={
                    "asset_id": "yfinance:AAPL",
                    "overlays": json.dumps([{"type": "sma", "window": True}]),
                },
            )
            assert r2.status_code == 422
            assert r2.json()["error"]["code"] == "VALIDATION_ERROR"
