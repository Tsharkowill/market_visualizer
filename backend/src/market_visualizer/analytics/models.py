"""Typed input/output models for analytics primitives.

All models are pure-Python domain objects — no FastAPI or HTTP dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class PriceObservation:
    """A single (trading_date, close) pair.

    Attributes:
        trading_date: ISO ``YYYY-MM-DD`` exchange-local trading date.
        close: Closing price (adjusted close for ``yfinance-eq-ohlcv``).
    """

    trading_date: str
    close: float


@dataclass(frozen=True, slots=True)
class ReturnsResult:
    """Result of the ``returns`` primitive.

    Attributes:
        values: Per-bar simple or log returns as decimal fractions; ``None`` for
            warmup / undefined positions. First element is always ``None``.
        method: Which computation was used (``"simple"`` or ``"log"``).
        unit: ``"fraction"`` or ``"log_return"``.
    """

    values: list[float | None]
    method: Literal["simple", "log"] = "simple"
    unit: Literal["fraction", "log_return"] = "fraction"


@dataclass(frozen=True, slots=True)
class SmaResult:
    """Result of the SMA primitive.

    Attributes:
        values: Rolling simple moving average; ``None`` for warmup rows.
        window: Window size used.
        unit: ``"price"``.
    """

    values: list[float | None]
    window: int
    unit: str = "price"


@dataclass(frozen=True, slots=True)
class EmaResult:
    """Result of the EMA primitive.

    Attributes:
        values: Exponential moving average; ``None`` for warmup rows.
        window: Window size used.
        alpha: Computed smoothing factor ``2 / (window + 1)``.
        unit: ``"price"``.
    """

    values: list[float | None]
    window: int
    alpha: float
    unit: str = "price"


@dataclass(frozen=True, slots=True)
class RsiResult:
    """Result of the RSI primitive.

    Attributes:
        values: RSI values per bar; ``None`` for warmup rows. Range ``0.0``–``100.0``.
        window: Window size used.
        unit: ``"index_0_100"``.
    """

    values: list[float | None]
    window: int
    unit: str = "index_0_100"


@dataclass(frozen=True, slots=True)
class RollingVolatilityResult:
    """Result of the rolling-volatility primitive.

    Attributes:
        values: Rolling sample standard deviation of simple returns; ``None`` for
            warmup rows.
        window: Window size used.
        annualization_factor: ``None`` (daily) or ``252`` (annualized).
        unit: ``"fraction_annualized"`` or ``"fraction_per_period"``.
    """

    values: list[float | None]
    window: int
    annualization_factor: int | None
    unit: Literal["fraction_annualized", "fraction_per_period"] = "fraction_annualized"


@dataclass(frozen=True, slots=True)
class DrawdownSummary:
    """Summary statistics from a drawdown series.

    Attributes:
        max_drawdown: Largest peak-to-trough decline (always ``<= 0.0``).
        peak_date: Date of the peak that produced the max drawdown.
        trough_date: Date of the trough that produced the max drawdown.
    """

    max_drawdown: float
    peak_date: str
    trough_date: str


@dataclass(frozen=True, slots=True)
class DrawdownResult:
    """Result of the drawdown primitive.

    Attributes:
        values: Per-bar drawdown values (``0.0`` at peaks, ``<= 0.0`` otherwise).
        summary: Peak-to-trough summary statistics.
        unit: ``"fraction"``.
    """

    values: list[float | None]
    summary: DrawdownSummary
    unit: str = "fraction"
