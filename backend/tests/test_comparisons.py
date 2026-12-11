"""Golden test suite for MV-016 — Cross-asset comparison analytics.

Deterministic — uses tiny inline fixtures, never requires ~/market_data.
Tests inner/outer_null alignment, base_100/cumulative_return/raw normalization,
pairwise return correlation, rolling correlation, zero-overlap handling,
mixed-currency warnings, dropped-date warnings, and partial overlap.
"""

from __future__ import annotations

import pytest

from market_visualizer.analytics.comparisons.alignment import (
    AlignmentResult,
    align_series,
)
from market_visualizer.analytics.comparisons.correlations import (
    compute_return_correlation,
    compute_rolling_correlation,
)
from market_visualizer.analytics.comparisons.engine import (
    WarningCode,
    compare_assets,
)
from market_visualizer.analytics.comparisons.models import (
    ComparisonAlignment,
    ComparisonSeries,
    ComparisonSeriesMetadata,
    CorrelationMatrixEntry,
    Normalization,
)
from market_visualizer.analytics.comparisons.normalization import (
    normalize_series,
)
from market_visualizer.analytics.models import PriceObservation

# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


def _obs(dates: list[str], closes: list[float]) -> list[PriceObservation]:
    """Helper to build a PriceObservation list."""
    return [PriceObservation(trading_date=d, close=c) for d, c in zip(dates, closes)]


def _make_comparison_series(
    dates: list[str],
    closes: list[float],
    asset_id: str = "yfinance:TEST",
    currency: str | None = "USD",
    exchange: str = "NYSE",
) -> ComparisonSeries:
    """Build a ComparisonSeries with standard metadata."""
    return ComparisonSeries(
        asset_id=asset_id,
        series=_obs(dates, closes),
        metadata=ComparisonSeriesMetadata(
            currency=currency,
            exchange=exchange,
            snapshot_date="2024-01-10",
            dataset_id="yfinance-eq-ohlcv",
            frequency="1d",
            price_adjustment="split_and_dividend_adjusted",
        ),
    )


def _make_us_series(count: int = 10) -> ComparisonSeries:
    """US equity (USD) with N daily bars."""
    dates = [f"2024-01-{i + 1:02d}" for i in range(count)]
    closes = [100.0 + i * 0.5 for i in range(count)]
    return _make_comparison_series(dates, closes, asset_id="yfinance:US")


def _make_to_series(count: int = 10) -> ComparisonSeries:
    """TSX equity (CAD) with N daily bars minus 2024-01-03."""
    dates = [f"2024-01-{i + 1:02d}" for i in range(count)]
    dates = [d for d in dates if d != "2024-01-03"]
    closes = [100.0 + i * 0.5 for i in range(count)]
    # Remove the close corresponding to 2024-01-03
    closes = [c for _, c in zip(dates, [100.0 + i * 0.5 for i in range(count)])]
    return _make_comparison_series(
        dates, closes, asset_id="yfinance:TO", currency="CAD", exchange="TSX"
    )


# ===========================================================================
# ALIGNMENT TESTS
# ===========================================================================


class TestInnerAlignment:
    """Tests for alignment='inner' — intersection of trading dates."""

    def test_inner_exact_overlap(self) -> None:
        """When both series share all dates, inner alignment returns all dates."""
        us = _make_us_series(10)
        result = align_series(
            series=[us, us],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        assert len(result.trading_dates) == 10
        assert result.trading_dates == [f"2024-01-{i + 1:02d}" for i in range(10)]
        assert len(result.warnings) == 0

    def test_inner_tsx_vs_us_holiday(self) -> None:
        """US vs TSX with one holiday misalignment.

        TSX is missing 2024-01-03. Inner alignment must drop it.
        Expected dates: 01-01, 01-02, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, 01-10.
        """
        us = _make_us_series(10)
        to = _make_to_series(10)
        result = align_series(
            series=[us, to],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        assert "2024-01-03" not in result.trading_dates
        assert len(result.trading_dates) == 9

    def test_inner_dropped_dates_warning(self) -> None:
        """Inner alignment with holiday misalignment must emit DROPPED_NON_COMMON_DATES warning."""
        us = _make_us_series(10)
        to = _make_to_series(10)
        result = align_series(
            series=[us, to],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        dropped = [w for w in result.warnings if w.code == WarningCode.DROPPED_NON_COMMON_DATES]
        assert len(dropped) == 1
        assert dropped[0].details["excluded_count"] == 1

    def test_inner_zero_overlap(self) -> None:
        """Zero overlap → empty dates, NO_COMMON_DATES warning."""
        s1 = _make_comparison_series(
            ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
            [100.0, 101.0, 102.0, 103.0, 104.0],
        )
        s2 = _make_comparison_series(
            ["2024-02-01", "2024-02-02", "2024-02-03", "2024-02-04", "2024-02-05"],
            [50.0, 51.0, 52.0, 53.0, 54.0],
        )
        result = align_series(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-02-28",
        )
        assert len(result.trading_dates) == 0
        common = [w for w in result.warnings if w.code == WarningCode.NO_COMMON_DATES]
        assert len(common) == 1


class TestOuterNullAlignment:
    """Tests for alignment='outer_null' — sorted union with null gaps."""

    def test_outer_null_exact_overlap(self) -> None:
        """Both series identical → outer_null has same dates, no nulls."""
        us = _make_us_series(10)
        result = align_series(
            series=[us, us],
            alignment=ComparisonAlignment.OUTER_NULL,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        assert len(result.trading_dates) == 10

    def test_outer_null_tsx_vs_us_holiday(self) -> None:
        """TSX missing 2024-01-03 → union includes it, US gets value, TSX gets null."""
        us = _make_us_series(10)
        to = _make_to_series(10)
        result = align_series(
            series=[us, to],
            alignment=ComparisonAlignment.OUTER_NULL,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        assert "2024-01-03" in result.trading_dates
        assert len(result.trading_dates) == 10
        idx_03 = result.trading_dates.index("2024-01-03")
        assert result.series_data[0][idx_03] is not None
        assert result.series_data[1][idx_03] is None

    def test_outer_null_no_forward_fill(self) -> None:
        """Outer-null must NOT forward-fill: nulls remain null (not previous value)."""
        us = _make_us_series(10)
        to = _make_to_series(10)
        result = align_series(
            series=[us, to],
            alignment=ComparisonAlignment.OUTER_NULL,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        idx_03 = result.trading_dates.index("2024-01-03")
        assert result.series_data[1][idx_03] is None


# ===========================================================================
# NORMALIZATION TESTS
# ===========================================================================


class TestNormalization:
    """Tests for base_100, cumulative_return, and raw normalization."""

    def _make_aligned_result(self) -> AlignmentResult:
        """Inner-aligned US vs TSX."""
        us = _make_us_series(10)
        to = _make_to_series(10)
        return align_series(
            series=[us, to],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )

    def test_base_100_first_value_is_100(self) -> None:
        """base_100: every series starts at 100.0 on the first common date."""
        aligned = self._make_aligned_result()
        results = normalize_series(
            alignment=aligned,
            normalization=Normalization.BASE_100,
        )
        for ns in results:
            assert ns.values[0] == pytest.approx(100.0)

    def test_base_100_subsequent_values(self) -> None:
        """base_100: correct relative values."""
        aligned = self._make_aligned_result()
        results = normalize_series(
            alignment=aligned,
            normalization=Normalization.BASE_100,
        )
        # US at 2024-01-02 (index 1): close=100.5, base=100.0 → 100 * 100.5/100.0 = 100.5
        assert results[0].values[1] == pytest.approx(100.5)

    def test_cumulative_return_first_value_is_zero(self) -> None:
        """cumulative_return: every series starts at 0.0 on the first common date."""
        aligned = self._make_aligned_result()
        results = normalize_series(
            alignment=aligned,
            normalization=Normalization.CUMULATIVE_RETURN,
        )
        for ns in results:
            assert ns.values[0] == pytest.approx(0.0)

    def test_cumulative_return_values(self) -> None:
        """cumulative_return: correct relative returns."""
        aligned = self._make_aligned_result()
        results = normalize_series(
            alignment=aligned,
            normalization=Normalization.CUMULATIVE_RETURN,
        )
        # US at 2024-01-02: (100.5 - 100.0) / 100.0 = 0.005
        assert results[0].values[1] == pytest.approx(0.005)

    def test_raw_returns_unmodified_prices(self) -> None:
        """raw: values are the original close prices."""
        aligned = self._make_aligned_result()
        results = normalize_series(
            alignment=aligned,
            normalization=Normalization.RAW,
        )
        assert results[0].values[0] == pytest.approx(100.0)
        assert results[0].values[1] == pytest.approx(100.5)

    def test_raw_with_nulls_preserved(self) -> None:
        """raw normalization must preserve nulls from outer_null alignment."""
        us = _make_us_series(10)
        to = _make_to_series(10)
        outer = align_series(
            series=[us, to],
            alignment=ComparisonAlignment.OUTER_NULL,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        results = normalize_series(alignment=outer, normalization=Normalization.RAW)
        idx_03 = outer.trading_dates.index("2024-01-03")
        assert results[1].values[idx_03] is None

    def test_base_100_with_nulls_in_base(self) -> None:
        """base_100: if first value is None → all None."""
        dates = [f"2024-01-{i + 1:02d}" for i in range(5)]
        s1 = _make_comparison_series(
            dates,
            [None, 101.0, 102.0, 103.0, 104.0],  # first value is None
            currency="USD",
        )
        s2 = _make_comparison_series(
            dates,
            [50.0, 51.0, 52.0, 53.0, 54.0],
            currency="USD",
        )
        inner = align_series(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            start_date="2024-01-01",
            end_date="2024-01-05",
        )
        results = normalize_series(alignment=inner, normalization=Normalization.BASE_100)
        # s1 has None at index 0 → all None
        assert results[0].values[0] is None


# ===========================================================================
# CORRELATION TESTS
# ===========================================================================


class TestReturnCorrelation:
    """Tests for pairwise Pearson return correlation."""

    def _make_comparison_series_from_closes(self, closes: list[float]) -> ComparisonSeries:
        """Helper: dates 2024-01-01..N, given close values."""
        dates = [f"2024-01-{i + 1:02d}" for i in range(len(closes))]
        return _make_comparison_series(dates, closes)

    def test_perfect_correlation(self) -> None:
        """Two identical series → correlation = 1.0."""
        s1 = self._make_comparison_series_from_closes(
            [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0, 109.0]
        )
        s2 = self._make_comparison_series_from_closes(
            [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0, 109.0]
        )
        matrix = compute_return_correlation(s1, s2)
        assert matrix.entries[0][0] == pytest.approx(1.0)
        assert matrix.entries[0][1] == pytest.approx(1.0)
        assert matrix.entries[1][0] == pytest.approx(1.0)
        assert matrix.entries[1][1] == pytest.approx(1.0)

    def test_perfect_negative_correlation(self) -> None:
        """Two series with perfectly negatively correlated returns → -1.0.

        Construct s2 so that each return equals the negative of s1's return:
        s1: 100 → 101 → 102 → ... (returns ~+1%, +1%, ...)
        s2: 100 → 99.01 → 98.03 → ... (returns ~-1%, -1%, ...)
        """
        s1_prices = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0, 109.0]
        # Build s2 so that return_i = -return_i(s1)
        # return = (new - old) / old → new = old * (1 + return)
        # For return = -s1_return: new = old * (1 - s1_return) = old * (2 - s1_price_ratio)
        s2_prices = [100.0]
        for i in range(len(s1_prices) - 1):
            r1 = (s1_prices[i + 1] - s1_prices[i]) / s1_prices[i]
            s2_prices.append(s2_prices[-1] * (1.0 - r1))
        s2 = self._make_comparison_series_from_closes(s2_prices)
        s1 = self._make_comparison_series_from_closes(s1_prices)
        matrix = compute_return_correlation(s1, s2)
        assert matrix.entries[0][1] == pytest.approx(-1.0)
        assert matrix.entries[1][0] == pytest.approx(-1.0)

    def test_diagonal_is_one_when_variance_positive(self) -> None:
        """Diagonal entries = 1.0 when series has positive variance."""
        s1 = self._make_comparison_series_from_closes([100.0, 101.0, 102.0, 103.0, 104.0])
        matrix = compute_return_correlation(s1, s1)
        assert matrix.entries[0][0] == pytest.approx(1.0)

    def test_zero_variance_series(self) -> None:
        """Flat series → correlation = None (zero variance)."""
        flat = self._make_comparison_series_from_closes([50.0, 50.0, 50.0, 50.0, 50.0])
        s1 = self._make_comparison_series_from_closes([100.0, 101.0, 102.0, 103.0, 104.0])
        matrix = compute_return_correlation(s1, flat)
        assert matrix.entries[0][1] is None
        assert matrix.entries[1][0] is None
        assert matrix.entries[1][1] is None

    def test_fewer_than_two_valid_returns(self) -> None:
        """If a series has only one return (2 bars), correlation is None."""
        s1 = self._make_comparison_series_from_closes([100.0, 101.0])
        s2 = self._make_comparison_series_from_closes([200.0, 201.0])
        matrix = compute_return_correlation(s1, s2)
        assert matrix.entries[0][1] is None

    def test_partial_null_returns_ignored(self) -> None:
        """Correlation on aligned returns should handle nulls via list-wise deletion."""
        s1 = self._make_comparison_series_from_closes([100.0, 101.0, 100.0, 101.0, 103.0])
        s2 = self._make_comparison_series_from_closes([100.0, 102.0, 103.0, 104.0, 109.0])
        matrix = compute_return_correlation(s1, s2)
        assert matrix.entries[0][1] is not None
        assert -1.0 <= matrix.entries[0][1] <= 1.0

    def test_correlation_matrix_dimensions(self) -> None:
        """3-asset correlation matrix should be 3x3."""
        s1 = self._make_comparison_series_from_closes([100.0, 101.0, 102.0, 103.0, 104.0])
        s2 = self._make_comparison_series_from_closes([200.0, 201.0, 202.0, 203.0, 204.0])
        s3 = self._make_comparison_series_from_closes([300.0, 301.0, 302.0, 303.0, 304.0])
        matrix = compute_return_correlation(s1, s2, s3)
        assert len(matrix.entries) == 3
        for row in matrix.entries:
            assert len(row) == 3

    def test_symmetric_matrix(self) -> None:
        """Correlation matrix should be symmetric: C[i][j] == C[j][i]."""
        s1 = self._make_comparison_series_from_closes([100.0, 101.0, 102.0, 103.0, 104.0])
        s2 = self._make_comparison_series_from_closes([200.0, 201.0, 203.0, 202.0, 204.0])
        matrix = compute_return_correlation(s1, s2)
        assert matrix.entries[0][1] == pytest.approx(matrix.entries[1][0])


class TestRollingCorrelation:
    """Tests for rolling Pearson return correlation."""

    def _make_from_closes(self, closes: list[float]) -> ComparisonSeries:
        dates = [f"2024-01-{i + 1:02d}" for i in range(len(closes))]
        return _make_comparison_series(dates, closes)

    def test_rolling_correlation_basic(self) -> None:
        """Rolling window=3 on 6-bar series produces expected number of outputs."""
        s1 = self._make_from_closes([100.0, 101.0, 102.0, 103.0, 104.0, 105.0])
        s2 = self._make_from_closes([100.0, 101.0, 102.0, 103.0, 104.0, 105.0])
        result = compute_rolling_correlation(s1, s2, window=3)
        assert len(result.entries) == 6
        assert len(result.dates) == 6

    def test_rolling_correlation_window_parameter(self) -> None:
        """Window must be >= 2."""
        s1 = self._make_from_closes([100.0, 101.0, 102.0, 103.0, 104.0])
        s2 = self._make_from_closes([200.0, 201.0, 202.0, 203.0, 204.0])
        with pytest.raises(ValueError, match="window must be >= 2"):
            compute_rolling_correlation(s1, s2, window=1)

    def test_rolling_correlation_output_structure(self) -> None:
        """Rolling correlation output is a list of pairwise entries per date."""
        s1 = self._make_from_closes([100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0])
        s2 = self._make_from_closes([100.0, 101.0, 103.0, 102.0, 104.0, 105.0, 107.0])
        result = compute_rolling_correlation(s1, s2, window=3)
        assert len(result.dates) == 7
        assert len(result.entries) == 7
        for row in result.entries:
            assert isinstance(row, list)


# ===========================================================================
# END-TO-END ENGINE TESTS
# ===========================================================================


class TestCompareAssets:
    """End-to-end tests for the compare_assets engine."""

    def _make_series(
        self,
        dates: list[str],
        closes: list[float],
        currency: str | None = "USD",
        exchange: str = "NYSE",
        asset_id: str = "yfinance:TEST",
    ) -> ComparisonSeries:
        return _make_comparison_series(
            dates, closes, asset_id=asset_id, currency=currency, exchange=exchange
        )

    def test_compare_two_usd_assets(self) -> None:
        """Compare two USD assets — no currency warnings."""
        s1 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [100.0, 101.0, 102.0, 103.0, 101.0, 100.0, 99.0, 101.0, 103.0, 105.0],
            asset_id="yfinance:AAPL",
        )
        s2 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [200.0, 201.0, 202.0, 203.0, 201.0, 200.0, 199.0, 201.0, 203.0, 205.0],
            asset_id="yfinance:MSFT",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        assert len(result.series_data) == 2
        assert result.correlation_matrix is not None
        assert len(result.warnings) == 0

    def test_compare_usd_cad_mixed_currency_warning(self) -> None:
        """USD + CAD assets → MIXED_CURRENCIES warning."""
        s_usd = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [100.0, 101.0, 102.0, 103.0, 101.0, 100.0, 99.0, 101.0, 103.0, 105.0],
            currency="USD",
            exchange="NYSE",
            asset_id="yfinance:AAPL",
        )
        s_cad = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [135.0, 136.0, 137.0, 138.0, 136.0, 135.0, 134.0, 136.0, 138.0, 140.0],
            currency="CAD",
            exchange="TSX",
            asset_id="yfinance:RY.TO",
        )
        result = compare_assets(
            series=[s_usd, s_cad],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        mixed = [w for w in result.warnings if w.code == WarningCode.MIXED_CURRENCIES]
        assert len(mixed) == 1
        assert "USD" in mixed[0].message or "CAD" in mixed[0].message

    def test_compare_unknown_currency_warning(self) -> None:
        """Asset with currency=None → UNKNOWN_CURRENCY warning."""
        s_usd = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [100.0, 101.0, 102.0, 103.0, 101.0, 100.0, 99.0, 101.0, 103.0, 105.0],
            currency="USD",
            asset_id="yfinance:AAPL",
        )
        s_unknown = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [50.0, 51.0, 52.0, 53.0, 51.0, 50.0, 49.0, 51.0, 53.0, 55.0],
            currency=None,
            asset_id="yfinance:UNK",
        )
        result = compare_assets(
            series=[s_usd, s_unknown],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        unknown = [w for w in result.warnings if w.code == WarningCode.UNKNOWN_CURRENCY]
        assert len(unknown) == 1

    def test_compare_zero_overlap_no_common_dates(self) -> None:
        """Zero date overlap → NO_COMMON_DATES warning, empty series."""
        s1 = self._make_series(
            ["2024-01-01", "2024-01-02", "2024-01-03"],
            [100.0, 101.0, 102.0],
            asset_id="yfinance:AAPL",
        )
        s2 = self._make_series(
            ["2024-02-01", "2024-02-02", "2024-02-03"],
            [200.0, 201.0, 202.0],
            asset_id="yfinance:MSFT",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-02-28",
        )
        no_common = [w for w in result.warnings if w.code == WarningCode.NO_COMMON_DATES]
        assert len(no_common) == 1
        assert len(result.series_data) == 2
        for sd in result.series_data:
            assert len(sd.values) == 0

    def test_compare_asset_bounds_min_two(self) -> None:
        """compare_assets requires at least 2 series."""
        s1 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(5)],
            [100.0, 101.0, 102.0, 103.0, 104.0],
        )
        with pytest.raises(ValueError, match="at least 2"):
            compare_assets(
                series=[s1],
                alignment=ComparisonAlignment.INNER,
                normalization=Normalization.BASE_100,
                start_date="2024-01-01",
                end_date="2024-01-05",
            )

    def test_compare_asset_bounds_max_ten(self) -> None:
        """compare_assets rejects more than 10 series."""
        ten_series = [
            self._make_series(
                [f"2024-01-{i + 1:02d}" for i in range(5)],
                [100.0, 101.0, 102.0, 103.0, 104.0],
            )
            for _ in range(11)
        ]
        with pytest.raises(ValueError, match="maximum 10"):
            compare_assets(
                series=ten_series,
                alignment=ComparisonAlignment.INNER,
                normalization=Normalization.BASE_100,
                start_date="2024-01-01",
                end_date="2024-01-05",
            )

    def test_compare_with_rolling_correlation(self) -> None:
        """compare_assets with rolling_correlation_window returns rolling data."""
        s1 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(20)],
            [100.0 + i for i in range(20)],
            asset_id="yfinance:AAPL",
        )
        s2 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(20)],
            [200.0 + i for i in range(20)],
            asset_id="yfinance:MSFT",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-20",
            rolling_correlation_window=5,
        )
        assert result.rolling_correlation is not None
        assert len(result.rolling_correlation.dates) == 20
        assert result.rolling_correlation.dates[0] == "2024-01-01"

    def test_compare_preserves_metadata(self) -> None:
        """compare_assets preserves per-series currency, exchange, snapshot_date."""
        s1 = _make_comparison_series(
            [f"2024-01-{i + 1:02d}" for i in range(5)],
            [100.0, 101.0, 102.0, 103.0, 104.0],
            asset_id="yfinance:US",
            currency="USD",
            exchange="NYSE",
        )
        s2 = _make_comparison_series(
            [f"2024-01-{i + 1:02d}" for i in range(5)],
            [200.0, 201.0, 202.0, 203.0, 204.0],
            asset_id="yfinance:NASDAQ",
            currency="USD",
            exchange="NASDAQ",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-05",
        )
        # Metadata should be preserved in the result with both asset_ids
        assert len(result.metadata_map) == 2
        assert "yfinance:US" in result.metadata_map
        assert "yfinance:NASDAQ" in result.metadata_map

    def test_compare_dropped_non_common_dates_warning_inner(self) -> None:
        """Inner alignment with non-common dates → DROPPED_NON_COMMON_DATES warning."""
        s1 = self._make_series(
            [f"2024-01-{i + 1:02d}" for i in range(10)],
            [100.0 + i for i in range(10)],
            asset_id="yfinance:AAPL",
        )
        s2 = self._make_series(
            [d for d in [f"2024-01-{i + 1:02d}" for i in range(10)] if d != "2024-01-03"],
            [100.0 + i for i in range(9)],
            asset_id="yfinance:MSFT",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        dropped = [w for w in result.warnings if w.code == WarningCode.DROPPED_NON_COMMON_DATES]
        assert len(dropped) == 1
        assert dropped[0].details["excluded_count"] == 1


# ===========================================================================
# PARTIAL DATE OVERLAP WARNINGS
# ===========================================================================


class TestPartialOverlapWarning:
    """Tests for PARTIAL_DATE_OVERLAP warnings."""

    def _make_series(
        self,
        dates: list[str],
        closes: list[float],
        asset_id: str = "yfinance:TEST",
    ) -> ComparisonSeries:
        return _make_comparison_series(dates, closes, asset_id=asset_id)

    def test_partial_overlap_start(self) -> None:
        """When common dates start after requested start_date → PARTIAL_DATE_OVERLAP."""
        s1 = self._make_series(
            ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
            [100.0, 101.0, 102.0, 103.0, 104.0],
            asset_id="yfinance:AAPL",
        )
        s2 = self._make_series(
            ["2024-01-03", "2024-01-04", "2024-01-05", "2024-01-06", "2024-01-07"],
            [200.0, 201.0, 202.0, 203.0, 204.0],
            asset_id="yfinance:MSFT",
        )
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2024-01-10",
        )
        partial = [w for w in result.warnings if w.code == WarningCode.PARTIAL_DATE_OVERLAP]
        assert len(partial) >= 1
        # Common dates: 01-03, 01-04, 01-05 (3 dates)
        assert len(result.series_data[0].values) == 3


# ===========================================================================
# CORRELATION MATRIX ENTRY TESTS
# ===========================================================================


class TestCorrelationMatrixEntry:
    """Tests for the CorrelationMatrixEntry model."""

    def test_entry_serialization(self) -> None:
        """CorrelationMatrixEntry serializes to dict correctly."""
        entry = CorrelationMatrixEntry(
            asset_i="yfinance:AAPL",
            asset_j="yfinance:MSFT",
            correlation=0.85,
        )
        d = entry.model_dump()
        assert d["asset_i"] == "yfinance:AAPL"
        assert d["asset_j"] == "yfinance:MSFT"
        assert d["correlation"] == 0.85

    def test_entry_none_serialization(self) -> None:
        """Entry with None correlation serializes correctly."""
        entry = CorrelationMatrixEntry(
            asset_i="yfinance:AAPL",
            asset_j="yfinance:MSFT",
            correlation=None,
        )
        d = entry.model_dump()
        assert d["correlation"] is None


# ===========================================================================
# ROW COUNT BOUNDS
# ===========================================================================


class TestRowBounds:
    """Tests for max aligned dates bound."""

    def _make_series(self, n: int = 15000, currency: str = "USD") -> ComparisonSeries:
        """Create a series with n daily bars using unique dates."""
        dates = [f"2024-{((i // 28) + 1):02d}-{((i % 28) + 1):02d}" for i in range(n)]
        closes = [100.0 + (i % 100) for i in range(n)]
        return _make_comparison_series(
            dates,
            closes,
            currency=currency,
            exchange="NYSE",
        )

    def test_within_bounds(self) -> None:
        """Two 500-date series should work fine (well within 20000 limit)."""
        from datetime import date, timedelta

        start = date(2024, 1, 1)
        valid_dates = [(start + timedelta(days=i)).isoformat() for i in range(500)]
        closes = [100.0 + i for i in range(len(valid_dates))]
        s1 = _make_comparison_series(valid_dates, closes, asset_id="yfinance:A", currency="USD")
        closes2 = [200.0 + i for i in range(len(valid_dates))]
        s2 = _make_comparison_series(valid_dates, closes2, asset_id="yfinance:B", currency="USD")
        result = compare_assets(
            series=[s1, s2],
            alignment=ComparisonAlignment.INNER,
            normalization=Normalization.BASE_100,
            start_date="2024-01-01",
            end_date="2025-12-31",
        )
        assert len(result.series_data[0].values) == 500
