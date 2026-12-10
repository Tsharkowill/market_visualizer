"""Golden test suite for MV-015 analytics primitives.

Deterministic — uses tiny inline fixtures, never requires ~/market_data.
Tests warmup, flat-series, zero/negative-price, and invalid-window edge cases.
"""

from __future__ import annotations

import math

import pytest

from market_visualizer.analytics.indicators import (
    drawdown,
    ema,
    returns,
    rolling_volatility,
    rsi,
    sma,
)
from market_visualizer.analytics.models import PriceObservation

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _obs(dates: list[str], closes: list[float]) -> list[PriceObservation]:
    """Helper to build a PriceObservation list."""
    return [PriceObservation(trading_date=d, close=c) for d, c in zip(dates, closes)]


@pytest.fixture()
def daily_prices() -> list[PriceObservation]:
    """25 days of realistic ascending + descending price data."""
    return _obs(
        dates=[f"2024-01-{i + 1:02d}" for i in range(25)],
        closes=[
            100.0,
            101.0,
            99.0,
            102.0,
            103.0,
            101.5,
            100.0,
            98.0,
            97.0,
            99.0,
            100.5,
            102.0,
            103.5,
            105.0,
            104.0,
            102.5,
            101.0,
            100.0,
            99.0,
            98.5,
            97.0,
            96.0,
            97.5,
            99.0,
            100.5,
        ],
    )


@pytest.fixture()
def flat_series() -> list[PriceObservation]:
    """Flat (constant) price series."""
    return _obs(
        dates=[f"2024-01-{i + 1:02d}" for i in range(30)],
        closes=[50.0] * 30,
    )


@pytest.fixture()
def ascending_prices() -> list[PriceObservation]:
    """Strictly ascending prices — good for testing EMA/RSI."""
    return _obs(
        dates=[f"2024-01-{i + 1:02d}" for i in range(20)],
        closes=[float(10 + i) for i in range(20)],  # 10, 11, 12, ... 29
    )


# ===========================================================================
# 1. RETURNS
# ===========================================================================


class TestReturns:
    def test_first_element_is_none(self, daily_prices: list[PriceObservation]) -> None:
        result = returns(daily_prices)
        assert result.values[0] is None

    def test_simple_returns_values(self, daily_prices: list[PriceObservation]) -> None:
        result = returns(daily_prices, method="simple")
        # Index 1: (101 / 100) - 1 = 0.01
        assert result.values[1] == pytest.approx(0.01)
        # Index 2: (99 / 101) - 1 ≈ -0.0198
        assert result.values[2] == pytest.approx(99 / 101 - 1, rel=1e-10)

    def test_log_returns_values(self, daily_prices: list[PriceObservation]) -> None:
        result = returns(daily_prices, method="log")
        # Index 1: log(101/100)
        assert result.values[1] == pytest.approx(math.log(101 / 100))

    def test_returns_zero_previous_price(self) -> None:
        series = _obs(["2024-01-01", "2024-01-02"], [0.0, 10.0])
        result = returns(series)
        assert result.values[1] is None

    def test_returns_negative_previous_price(self) -> None:
        series = _obs(["2024-01-01", "2024-01-02"], [-5.0, 10.0])
        result = returns(series)
        assert result.values[1] is None

    def test_log_returns_nonpositive(self) -> None:
        series = _obs(["2024-01-01", "2024-01-02", "2024-01-03"], [10.0, 0.0, 5.0])
        result = returns(series, method="log")
        assert result.values[1] is None  # p[1]=0
        assert result.values[2] is None  # p[1]=0 again (p_prev for index 2)

    def test_returns_method_unit(self, daily_prices: list[PriceObservation]) -> None:
        assert returns(daily_prices, method="simple").unit == "fraction"
        assert returns(daily_prices, method="log").unit == "log_return"

    def test_returns_invalid_method(self, daily_prices: list[PriceObservation]) -> None:
        with pytest.raises(ValueError, match="Unknown returns method"):
            returns(daily_prices, method="invalid")  # type: ignore[arg-type]

    def test_returns_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = returns(daily_prices, method="simple")
        for v in result.values:
            if v is not None:
                assert not math.isnan(v), "NaN found at index"
                assert not math.isinf(v), "Inf found at index"

    def test_returns_unsorted_dates(self) -> None:
        series = _obs(["2024-01-02", "2024-01-01"], [10.0, 11.0])
        with pytest.raises(ValueError, match="sorted"):
            returns(series)


# ===========================================================================
# 2. SMA
# ===========================================================================


class TestSma:
    def test_sma_warmup(self, daily_prices: list[PriceObservation]) -> None:
        result = sma(daily_prices, window=3)
        # Spec: indices 0..window-2 are None. For window=3, indices 0,1 are None.
        assert result.values[0] is None
        assert result.values[1] is None
        # First valid value at index 2 (window - 1)
        assert result.values[2] is not None

    def test_sma_first_value(self, daily_prices: list[PriceObservation]) -> None:
        result = sma(daily_prices, window=3)
        # First valid at index 2: SMA of [100, 101, 99]
        expected = (100 + 101 + 99) / 3
        assert result.values[2] == pytest.approx(expected)

    def test_sma_window_1(self, daily_prices: list[PriceObservation]) -> None:
        result = sma(daily_prices, window=1)
        # No warmup; every value equals the price
        for t in range(len(daily_prices)):
            assert result.values[t] == pytest.approx(daily_prices[t].close)

    def test_sma_invalid_window(self, daily_prices: list[PriceObservation]) -> None:
        with pytest.raises(ValueError, match="window must be >= 1"):
            sma(daily_prices, window=0)
        with pytest.raises(ValueError, match="window must be >= 1"):
            sma(daily_prices, window=-1)

    def test_sma_flat_series(self, flat_series: list[PriceObservation]) -> None:
        result = sma(flat_series, window=5)
        for t in range(4):
            assert result.values[t] is None
        assert result.values[4] == pytest.approx(50.0)

    def test_sma_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = sma(daily_prices, window=5)
        for v in result.values:
            if v is not None:
                assert not math.isnan(v)
                assert not math.isinf(v)

    def test_sma_result_model(self, daily_prices: list[PriceObservation]) -> None:
        result = sma(daily_prices, window=10)
        assert result.window == 10
        assert result.unit == "price"


# ===========================================================================
# 3. EMA
# ===========================================================================


class TestEma:
    def test_ema_warmup(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=3)
        assert result.values[0] is None
        assert result.values[1] is None
        # First valid at window-1 = 2
        assert result.values[2] is not None
        # Index 3 should be EMA-computed
        assert result.values[3] is not None

    def test_ema_seed(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=3)
        # Seed is SMA of first 3 values: (100 + 101 + 99) / 3
        expected_seed = (100 + 101 + 99) / 3
        assert result.values[2] == pytest.approx(expected_seed)

    def test_ema_alpha(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=10)
        expected_alpha = 2.0 / (10 + 1)
        assert result.alpha == pytest.approx(expected_alpha)

    def test_ema_window_1(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=1)
        # alpha = 2/2 = 1.0, so ema[t] = p[t] for all t >= 0
        for t in range(len(daily_prices)):
            assert result.values[t] == pytest.approx(daily_prices[t].close)

    def test_ema_invalid_window(self, daily_prices: list[PriceObservation]) -> None:
        with pytest.raises(ValueError, match="window must be >= 1"):
            ema(daily_prices, window=0)

    def test_ema_flat_series(self, flat_series: list[PriceObservation]) -> None:
        result = ema(flat_series, window=5)
        for t in range(4):
            assert result.values[t] is None
        assert result.values[4] == pytest.approx(50.0)
        assert result.values[5] == pytest.approx(50.0)

    def test_ema_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=5)
        for v in result.values:
            if v is not None:
                assert not math.isnan(v)
                assert not math.isinf(v)

    def test_ema_result_model(self, daily_prices: list[PriceObservation]) -> None:
        result = ema(daily_prices, window=7)
        assert result.window == 7
        assert result.unit == "price"


# ===========================================================================
# 4. RSI
# ===========================================================================


class TestRsi:
    def test_rsi_warmup(self, daily_prices: list[PriceObservation]) -> None:
        result = rsi(daily_prices, window=14)
        # Indices 0..window-1 are None, so 0..13 are None
        for i in range(14):
            assert result.values[i] is None
        # First valid at index 14
        assert result.values[14] is not None

    def test_rsi_flat_series(self, flat_series: list[PriceObservation]) -> None:
        """Flat series → avg_gain=0, avg_loss=0 → RSI=50.0."""
        result = rsi(flat_series, window=10)
        for i in range(10):
            assert result.values[i] is None
        assert result.values[10] == pytest.approx(50.0)
        # All subsequent should also be 50.0
        for i in range(11, len(result.values)):
            assert result.values[i] == pytest.approx(50.0)

    def test_rsi_all_up_moves(self) -> None:
        """Strictly increasing prices → avg_loss=0, avg_gain>0 → RSI=100.0."""
        series = _obs(
            dates=[f"2024-01-{i + 1:02d}" for i in range(20)],
            closes=[float(10 + i) for i in range(20)],  # 10, 11, ..., 29
        )
        result = rsi(series, window=5)
        # First valid at index 5
        assert result.values[5] == pytest.approx(100.0)
        # All subsequent should also be 100.0
        for i in range(6, len(result.values)):
            assert result.values[i] == pytest.approx(100.0)

    def test_rsi_default_window(self, daily_prices: list[PriceObservation]) -> None:
        result = rsi(daily_prices)
        assert result.window == 14

    def test_rsi_result(self, daily_prices: list[PriceObservation]) -> None:
        """Spot-check an RSI value on known data."""
        result = rsi(daily_prices, window=5)
        # Window 5: need gains/losses for deltas[0..4] (prices[1..5])
        # Prices: 100, 101, 99, 102, 103, 101.5
        # Deltas: 1, -2, 3, 1, -1.5
        # Gains: 1, 0, 3, 1, 0 → sum = 5
        # Losses: 0, 2, 0, 0, 1.5 → sum = 3.5
        # avg_gain = 5/5 = 1.0, avg_loss = 3.5/5 = 0.7
        # rs = 1.0/0.7 ≈ 1.4286
        expected_rsi = 100.0 - (100.0 / (1.0 + 1.0 / 0.7))
        assert result.values[5] == pytest.approx(expected_rsi, rel=1e-10)

    def test_rsi_invalid_window(self, daily_prices: list[PriceObservation]) -> None:
        with pytest.raises(ValueError, match="window must be >= 1"):
            rsi(daily_prices, window=0)

    def test_rsi_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = rsi(daily_prices, window=14)
        for v in result.values:
            if v is not None:
                assert not math.isnan(v)
                assert not math.isinf(v)
                assert 0.0 <= v <= 100.0, f"RSI value {v} out of range [0, 100]"

    def test_rsi_result_model(self, daily_prices: list[PriceObservation]) -> None:
        result = rsi(daily_prices, window=10)
        assert result.window == 10
        assert result.unit == "index_0_100"


# ===========================================================================
# 5. ROLLING VOLATILITY
# ===========================================================================


class TestRollingVolatility:
    def test_rollvol_warmup(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices, window=5)
        for i in range(5):
            assert result.values[i] is None
        assert result.values[5] is not None

    def test_rollvol_annualized(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices, window=10, annualization_factor=252)
        assert result.annualization_factor == 252
        assert result.unit == "fraction_annualized"

    def test_rollvol_daily(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices, window=10, annualization_factor=None)
        assert result.annualization_factor is None
        assert result.unit == "fraction_per_period"

    def test_rollvol_invalid_window(self, daily_prices: list[PriceObservation]) -> None:
        with pytest.raises(ValueError, match="window must be >= 2"):
            rolling_volatility(daily_prices, window=1)

    def test_rollvol_default_window(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices)
        assert result.window == 20

    def test_rollvol_flat_series(self, flat_series: list[PriceObservation]) -> None:
        """Flat series → all returns are 0 → std=0."""
        result = rolling_volatility(flat_series, window=5)
        for i in range(5):
            assert result.values[i] is None
        # All returns are 0, so std = 0
        for i in range(5, len(result.values)):
            assert result.values[i] == pytest.approx(0.0)

    def test_rollvol_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices, window=5)
        for v in result.values:
            if v is not None:
                assert not math.isnan(v)
                assert not math.isinf(v)

    def test_rollvol_result_model(self, daily_prices: list[PriceObservation]) -> None:
        result = rolling_volatility(daily_prices, window=7)
        assert result.window == 7


# ===========================================================================
# 6. DRAWDOWN
# ===========================================================================


class TestDrawdown:
    def test_drawdown_first_value(self, daily_prices: list[PriceObservation]) -> None:
        result = drawdown(daily_prices)
        # First value: peak=100, price=100 → dd = 0
        assert result.values[0] == pytest.approx(0.0)

    def test_drawdown_negative(self, daily_prices: list[PriceObservation]) -> None:
        """All drawdown values should be <= 0."""
        result = drawdown(daily_prices)
        for v in result.values:
            if v is not None:
                assert v <= 0.0, f"Drawdown value {v} is positive"

    def test_drawdown_at_new_peak(self, daily_prices: list[PriceObservation]) -> None:
        """Price 105 at index 13 is a new peak → drawdown = 0."""
        result = drawdown(daily_prices)
        # Index 13 has price 105.0, which is the new peak
        assert result.values[13] == pytest.approx(0.0)

    def test_drawdown_max_drawdown(self, daily_prices: list[PriceObservation]) -> None:
        result = drawdown(daily_prices)
        assert result.summary.max_drawdown <= 0.0

    def test_drawdown_flat_series(self, flat_series: list[PriceObservation]) -> None:
        """Flat prices → always at peak → dd = 0 everywhere."""
        result = drawdown(flat_series)
        for v in result.values:
            assert v == pytest.approx(0.0)
        assert result.summary.max_drawdown == pytest.approx(0.0)

    def test_drawdown_summary_dates(self, daily_prices: list[PriceObservation]) -> None:
        """Check that peak and trough dates are valid strings."""
        result = drawdown(daily_prices)
        assert isinstance(result.summary.peak_date, str)
        assert isinstance(result.summary.trough_date, str)

    def test_drawdown_single_element(self) -> None:
        series = _obs(["2024-01-01"], [100.0])
        result = drawdown(series)
        assert result.values[0] == pytest.approx(0.0)
        assert result.summary.max_drawdown == pytest.approx(0.0)

    def test_drawdown_no_nan_inf(self, daily_prices: list[PriceObservation]) -> None:
        result = drawdown(daily_prices)
        for v in result.values:
            if v is not None:
                assert not math.isnan(v)
                assert not math.isinf(v)

    def test_drawdown_result_model(self, daily_prices: list[PriceObservation]) -> None:
        result = drawdown(daily_prices)
        assert result.unit == "fraction"


# ===========================================================================
# 7. GENERAL: No NaN / Inf across all primitives
# ===========================================================================


class TestNoNaNInf:
    def test_all_primitives_clean(self, daily_prices: list[PriceObservation]) -> None:
        """Quick sweep: none of the primitives produce NaN or Inf."""
        assert all(_is_clean(v) for v in returns(daily_prices, method="simple").values)
        assert all(_is_clean(v) for v in returns(daily_prices, method="log").values)
        assert all(_is_clean(v) for v in sma(daily_prices, window=5).values)
        assert all(_is_clean(v) for v in ema(daily_prices, window=5).values)
        assert all(_is_clean(v) for v in rsi(daily_prices, window=10).values)
        assert all(_is_clean(v) for v in rolling_volatility(daily_prices, window=5).values)
        assert all(_is_clean(v) for v in drawdown(daily_prices).values)

    def test_no_nan_inf_on_ascending(self, ascending_prices: list[PriceObservation]) -> None:
        assert all(_is_clean(v) for v in returns(ascending_prices).values)
        assert all(_is_clean(v) for v in ema(ascending_prices, window=3).values)
        assert all(_is_clean(v) for v in rsi(ascending_prices, window=5).values)
        assert all(_is_clean(v) for v in drawdown(ascending_prices).values)


def _is_clean(v: float | None) -> bool:
    """Return True if ``v`` is None or a finite number."""
    if v is None:
        return True
    return not (math.isnan(v) or math.isinf(v))


# ===========================================================================
# 8. INPUT VALIDATION
# ===========================================================================


class TestInputValidation:
    def test_unsorted_series(self) -> None:
        series = _obs(["2024-01-02", "2024-01-01"], [10.0, 11.0])
        with pytest.raises(ValueError):
            returns(series)
        with pytest.raises(ValueError):
            sma(series, window=2)
        with pytest.raises(ValueError):
            ema(series, window=2)
        with pytest.raises(ValueError):
            rsi(series)
        with pytest.raises(ValueError):
            rolling_volatility(series, window=2)
        with pytest.raises(ValueError):
            drawdown(series)
