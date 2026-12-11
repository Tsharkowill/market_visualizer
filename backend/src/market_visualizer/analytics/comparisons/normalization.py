"""Normalization logic for cross-asset comparison (MV-016).

Pure-Python, no FastAPI dependency.
"""

from __future__ import annotations

from market_visualizer.analytics.comparisons.alignment import _extract_aligned_returns
from market_visualizer.analytics.comparisons.models import (
    AlignmentResult,
    Normalization,
    NormalizedSeries,
)


def normalize_series(
    alignment: AlignmentResult,
    normalization: Normalization,
) -> list[NormalizedSeries]:
    """Normalize aligned series for comparison.

    Args:
        alignment: Result of ``align_series``.
        normalization: ``"base_100"``, ``"cumulative_return"``, or ``"raw"``.

    Returns:
        List of ``NormalizedSeries``, one per asset.
    """
    if len(alignment.series_data) == 0:
        return []

    n_assets = len(alignment.series_data)
    len(alignment.trading_dates)
    results: list[NormalizedSeries] = []

    for i in range(n_assets):
        raw_values = alignment.series_data[i]
        asset_id = f"asset_{i}"  # Will be overridden by the engine with real asset_id

        if normalization == Normalization.RAW:
            normalized_values = list(raw_values)
        else:
            normalized_values = _normalize_with_base(
                raw_values, alignment.trading_dates, normalization
            )

        results.append(
            NormalizedSeries(
                asset_id=asset_id,
                values=normalized_values,
                currency=None,  # Set by engine
                exchange="",  # Set by engine
                snapshot_date="",  # Set by engine
                trading_dates=list(alignment.trading_dates),
            )
        )

    return results


def _normalize_with_base(
    raw_values: list[float | None],
    trading_dates: list[str],
    normalization: Normalization,
) -> list[float | None]:
    """Normalize series using the first common non-null date as baseline.

    For base_100: 100.0 * (value / base_value)
    For cumulative_return: (value / base_value) - 1.0

    Args:
        raw_values: Aligned values (float | None).
        trading_dates: Aligned trading dates.
        normalization: Normalization type.

    Returns:
        Normalized values (float | None), same length as raw_values.
    """
    # Find the first non-null value index
    base_value: float | None = None

    for idx, val in enumerate(raw_values):
        if val is not None:
            base_value = val
            break

    if base_value is None or base_value <= 0:
        # No valid base → all values are None
        return [None] * len(raw_values)

    results: list[float | None] = []

    for idx, val in enumerate(raw_values):
        if val is None or val <= 0:
            results.append(None)
        else:
            if normalization == Normalization.BASE_100:
                results.append(100.0 * (val / base_value))
            else:  # CUMULATIVE_RETURN
                results.append((val / base_value) - 1.0)

    return results


def _extract_aligned_returns_for_normalization(
    aligned_vals: list[float | None],
) -> list[float | None]:
    """Compute simple returns from an aligned value list.

    This is a duplicate of alignment._extract_aligned_returns but kept here
    for normalization module independence. In practice, alignment module owns
    the canonical implementation.
    """
    return _extract_aligned_returns(aligned_vals)
