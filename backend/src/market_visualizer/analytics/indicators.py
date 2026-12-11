"""Pure-Python analytical primitives (MV-015).

Zero FastAPI dependencies — importable directly from scripts/notebooks.
Mathematical semantics are locked per ``docs/DESIGN_M4_M6.md §5``.
"""

from __future__ import annotations

import math
from typing import Literal

from market_visualizer.analytics.models import (
    DrawdownResult,
    DrawdownSummary,
    EmaResult,
    PriceObservation,
    ReturnsResult,
    RollingVolatilityResult,
    RsiResult,
    SmaResult,
)


def _validate_series(series: list[PriceObservation], *, min_length: int = 1) -> None:
    """Validate series constraints shared across primitives."""
    if len(series) < min_length:
        raise ValueError(
            f"Series must contain at least {min_length} observation(s), got {len(series)}."
        )
    for idx, obs in enumerate(series):
        if not math.isfinite(obs.close):
            raise ValueError(
                f"Series contains non-finite close price at index {idx} ({obs.trading_date})."
            )
    # Check sorted ascending by trading_date, no duplicates
    for i in range(1, len(series)):
        if series[i].trading_date <= series[i - 1].trading_date:
            raise ValueError(
                f"Series must be sorted ascending by trading_date. "
                f"Found '{series[i - 1].trading_date}' followed by "
                f"'{series[i].trading_date}' at index {i}."
            )


def _validate_window(window: int, *, min_value: int = 1) -> None:
    """Validate window parameter."""
    if window < min_value:
        raise ValueError(f"window must be >= {min_value}, got {window}.")


def _extract_prices(series: list[PriceObservation]) -> list[float]:
    """Extract close prices as a plain float list."""
    return [obs.close for obs in series]


def _extract_dates(series: list[PriceObservation]) -> list[str]:
    """Extract trading dates as a plain str list."""
    return [obs.trading_date for obs in series]


# ---------------------------------------------------------------------------
# 1. Returns
# ---------------------------------------------------------------------------


def returns(
    series: list[PriceObservation],
    method: Literal["simple", "log"] = "simple",
) -> ReturnsResult:
    """Compute simple or log returns from a price series.

    Index 0 is always ``None``. Returns ``None`` when the previous price is
    non-positive (or either price is ``None`` after projection, though
    projection is not implemented here — raw float values).

    Args:
        series: Sorted price observations (ascending ``trading_date``).
        method: ``"simple"`` or ``"log"``.

    Returns:
        Typed result with ``values``, ``method``, and ``unit``.

    Raises:
        ValueError: On unsorted/duplicate dates or invalid parameters.
    """
    _validate_series(series)
    if method not in ("simple", "log"):
        raise ValueError(f"Unknown returns method: {method!r}")

    prices = _extract_prices(series)
    unit = "fraction" if method == "simple" else "log_return"

    values: list[float | None] = [None]  # index 0 always None

    for t in range(1, len(prices)):
        p_curr = prices[t]
        p_prev = prices[t - 1]

        if method == "simple":
            if p_prev <= 0:
                values.append(None)
            else:
                values.append((p_curr / p_prev) - 1.0)
        else:  # log
            if p_curr <= 0 or p_prev <= 0:
                values.append(None)
            else:
                values.append(math.log(p_curr / p_prev))

    return ReturnsResult(values=values, method=method, unit=unit)


# ---------------------------------------------------------------------------
# 2. SMA (Simple Moving Average)
# ---------------------------------------------------------------------------


def sma(
    series: list[PriceObservation],
    window: int,
) -> SmaResult:
    """Compute the simple moving average.

    Args:
        series: Sorted price observations.
        window: Window size (``>= 1``).

    Returns:
        Typed result with ``values``, ``window``, and ``unit="price"``.

    Raises:
        ValueError: On unsorted dates or ``window < 1``.
    """
    _validate_series(series)
    _validate_window(window, min_value=1)

    prices = _extract_prices(series)
    if len(prices) < window:
        return SmaResult(values=[None] * len(prices), window=window)

    warmup = window - 1  # indices 0..window-2 are None; first valid at window-1
    values: list[float | None] = [None] * warmup

    # First valid value at index ``window - 1`` (0-based)
    for t in range(warmup, len(prices)):
        window_vals = prices[t - window + 1 : t + 1]
        if any(v is None for v in window_vals):  # safety, won't happen with raw floats
            values.append(None)
        else:
            values.append(sum(window_vals) / window)

    return SmaResult(values=values, window=window)


# ---------------------------------------------------------------------------
# 3. EMA (Exponential Moving Average)
# ---------------------------------------------------------------------------


def ema(
    series: list[PriceObservation],
    window: int,
) -> EmaResult:
    """Compute the exponential moving average.

    Seeded with the SMA of the first ``window`` bars at index ``window - 1``
    (TradingView / TA-Lib convention).

    Args:
        series: Sorted price observations.
        window: Window size (``>= 1``).

    Returns:
        Typed result with ``values``, ``window``, ``alpha``, and ``unit="price"``.

    Raises:
        ValueError: On unsorted dates or ``window < 1``.
    """
    _validate_series(series)
    _validate_window(window, min_value=1)

    prices = _extract_prices(series)
    alpha = 2.0 / (window + 1.0)
    if len(prices) < window:
        return EmaResult(values=[None] * len(prices), window=window, alpha=alpha)

    values: list[float | None] = [None] * window

    # Seed: SMA of first ``window`` bars at index ``window - 1``
    seed_sum = sum(prices[0:window])
    values[window - 1] = seed_sum / window

    # Propagate
    for t in range(window, len(prices)):
        values.append(alpha * prices[t] + (1.0 - alpha) * values[t - 1])  # type: ignore[arg-type]

    return EmaResult(values=values, window=window, alpha=alpha)


# ---------------------------------------------------------------------------
# 4. RSI (Relative Strength Index — Wilder's smoothing)
# ---------------------------------------------------------------------------


def rsi(
    series: list[PriceObservation],
    window: int = 14,
) -> RsiResult:
    """Compute Wilder's smoothed RSI.

    Args:
        series: Sorted price observations.
        window: RSI lookback window (``>= 1``, default 14).

    Returns:
        Typed result with ``values``, ``window``, and ``unit="index_0_100"``.

    Raises:
        ValueError: On unsorted dates or ``window < 1``.
    """
    _validate_series(series)
    _validate_window(window, min_value=1)

    prices = _extract_prices(series)
    if len(prices) <= window:
        return RsiResult(values=[None] * len(prices), window=window)

    values: list[float | None] = [None] * (window + 1)  # indices 0..window are None

    # Compute gains and losses
    gains: list[float] = []
    losses: list[float] = []
    for t in range(1, len(prices)):
        delta = prices[t] - prices[t - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    # Average gain/loss at index window
    avg_gain = sum(gains[0:window]) / window
    avg_loss = sum(losses[0:window]) / window

    if avg_loss == 0.0 and avg_gain == 0.0:
        values[window] = 50.0
    elif avg_loss == 0.0 and avg_gain > 0.0:
        values[window] = 100.0
    else:
        rs = avg_gain / avg_loss
        values[window] = 100.0 - (100.0 / (1.0 + rs))

    # Propagate with Wilder smoothing for t > window
    for i in range(window, len(gains)):
        avg_gain = (avg_gain * (window - 1) + gains[i]) / window
        avg_loss = (avg_loss * (window - 1) + losses[i]) / window

        if avg_loss == 0.0 and avg_gain == 0.0:
            values.append(50.0)
        elif avg_loss == 0.0 and avg_gain > 0.0:
            values.append(100.0)
        else:
            rs = avg_gain / avg_loss
            values.append(100.0 - (100.0 / (1.0 + rs)))

    return RsiResult(values=values, window=window)


# ---------------------------------------------------------------------------
# 5. Rolling Volatility
# ---------------------------------------------------------------------------


def rolling_volatility(
    series: list[PriceObservation],
    window: int = 20,
    annualization_factor: int | None = 252,
) -> RollingVolatilityResult:
    """Compute rolling sample standard deviation of simple returns.

    Args:
        series: Sorted price observations.
        window: Window size for rolling std (``>= 2``).
        annualization_factor: ``252`` for annualized, ``None`` for daily.

    Returns:
        Typed result with ``values``, ``window``, ``annualization_factor``,
        and appropriate ``unit``.

    Raises:
        ValueError: On unsorted dates or ``window < 2``.
    """
    _validate_series(series)
    _validate_window(window, min_value=2)
    if annualization_factor is not None and annualization_factor <= 0:
        raise ValueError(
            f"annualization_factor must be a positive integer or None, got {annualization_factor}."
        )

    unit = "fraction_annualized" if annualization_factor is not None else "fraction_per_period"
    if len(series) <= window:
        return RollingVolatilityResult(
            values=[None] * len(series),
            window=window,
            annualization_factor=annualization_factor,
            unit=unit,
        )

    # Compute simple returns first
    returns_result = returns(series, method="simple")
    rets = returns_result.values  # list[float | None]

    # First valid volatility at index ``window`` (needs window returns: rets[1..window])
    values: list[float | None] = [None] * window

    for t in range(window, len(rets)):
        window_rets = rets[t - window + 1 : t + 1]
        # Filter out None returns (shouldn't happen with valid prices, but be safe)
        valid = [r for r in window_rets if r is not None]
        if len(valid) < window:
            values.append(None)
        else:
            # Sample std with ddof=1
            mean = sum(valid) / len(valid)
            variance = sum((r - mean) ** 2 for r in valid) / (len(valid) - 1)
            std = math.sqrt(variance)

            if annualization_factor is not None:
                std *= math.sqrt(annualization_factor)

            values.append(std)

    unit = "fraction_annualized" if annualization_factor is not None else "fraction_per_period"
    return RollingVolatilityResult(
        values=values,
        window=window,
        annualization_factor=annualization_factor,
        unit=unit,
    )


# ---------------------------------------------------------------------------
# 6. Drawdown
# ---------------------------------------------------------------------------


def drawdown(
    series: list[PriceObservation],
) -> DrawdownResult:
    """Compute peak-to-trough drawdown on adjusted close prices.

    Args:
        series: Sorted price observations.

    Returns:
        Typed result with ``values``, ``summary``, and ``unit=\"fraction\"``.

    Raises:
        ValueError: On unsorted dates.
    """
    _validate_series(series)
    return _drawdown_with_tracking(_extract_prices(series), _extract_dates(series))


def _drawdown_with_tracking(prices: list[float], dates: list[str]) -> DrawdownResult:
    """Drawdown computation with proper peak date tracking."""
    values: list[float | None] = []
    running_peak = prices[0]
    peak_date = dates[0]
    max_dd = 0.0
    max_dd_peak_date = dates[0]
    max_dd_trough_date = dates[0]

    for t in range(len(prices)):
        p = prices[t]

        if p > running_peak:
            running_peak = p
            peak_date = dates[t]

        if p <= 0:
            values.append(None)
            continue

        dd = (p / running_peak) - 1.0
        values.append(dd)

        if dd < max_dd:
            max_dd = dd
            max_dd_peak_date = peak_date
            max_dd_trough_date = dates[t]

    summary = DrawdownSummary(
        max_drawdown=max_dd,
        peak_date=max_dd_peak_date,
        trough_date=max_dd_trough_date,
    )

    return DrawdownResult(values=values, summary=summary)
