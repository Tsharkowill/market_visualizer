"""Application service for computing single-asset analytical overlays (MV-015, MV-018).

No FastAPI or HTTP objects — importable directly from Python scripts/notebooks.
"""

from __future__ import annotations

from typing import Any

from market_visualizer.analytics.indicators import ema, sma
from market_visualizer.analytics.models import PriceObservation
from market_visualizer.application.ohlcv_service import get_ohlcv


def compute_ohlcv_indicators(
    asset_id: str,
    overlay_specs: list[dict[str, Any]],
    dataset_id: str = "yfinance-eq-ohlcv",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Fetch OHLCV bars and compute requested SMA/EMA overlay series.

    Args:
        asset_id: Canonical asset ID (e.g. ``yfinance:AAPL``).
        overlay_specs: List of ``{"type": "sma"|"ema", "window": int}`` dicts.
        dataset_id: Dataset to query (default: ``yfinance-eq-ohlcv``).
        start_date: Optional ISO ``YYYY-MM-DD`` start (inclusive).
        end_date: Optional ISO ``YYYY-MM-DD`` end (inclusive).

    Returns:
        OHLCV response dict extended with ``"overlays": dict[str, list[float | None]]``.
    """
    ohlcv_result = get_ohlcv(
        asset_id=asset_id,
        dataset_id=dataset_id,
        start_date=start_date,
        end_date=end_date,
    )

    bars = ohlcv_result["bars"]
    if not bars:
        return {
            **ohlcv_result,
            "overlays": {},
        }

    observations = [
        PriceObservation(trading_date=bar["trading_date"], close=bar["close"]) for bar in bars
    ]

    overlay_values: dict[str, list[float | None]] = {}
    for spec in overlay_specs:
        overlay_type = spec["type"]
        window = spec["window"]
        if overlay_type == "sma":
            overlay_values[f"sma_{window}"] = sma(observations, window=window).values
        elif overlay_type == "ema":
            overlay_values[f"ema_{window}"] = ema(observations, window=window).values

    return {
        **ohlcv_result,
        "overlays": overlay_values,
    }
