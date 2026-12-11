"""Normalization logic for cross-asset comparison (MV-016).

Pure-Python, no FastAPI dependency.
"""

from __future__ import annotations

from market_visualizer.analytics.comparisons.models import (
    AlignmentResult,
    Normalization,
    NormalizedSeries,
)


def find_common_baseline_index(series_data: list[list[float | None]]) -> int | None:
    """Return the first index where every series has a non-null positive value."""
    if not series_data or not series_data[0]:
        return None
    n_dates = len(series_data[0])
    for idx in range(n_dates):
        if all(
            idx < len(s) and s[idx] is not None and s[idx] > 0  # type: ignore[operator]
            for s in series_data
        ):
            return idx
    return None


def normalize_series(
    alignment: AlignmentResult,
    normalization: Normalization,
) -> list[NormalizedSeries]:
    """Normalize aligned series for comparison using a shared baseline date ``t0``.

    Per ``DESIGN_M4_M6.md §6``, baseline date ``t0`` is the first common
    non-null trading date across all requested assets.

    Args:
        alignment: Result of ``align_series``.
        normalization: ``"base_100"``, ``"cumulative_return"``, or ``"raw"``.

    Returns:
        List of ``NormalizedSeries``, one per asset.
    """
    if len(alignment.series_data) == 0:
        return []

    n_assets = len(alignment.series_data)
    t0_idx = (
        None
        if normalization == Normalization.RAW
        else find_common_baseline_index(alignment.series_data)
    )
    results: list[NormalizedSeries] = []

    for i in range(n_assets):
        raw_values = alignment.series_data[i]
        asset_id = f"asset_{i}"  # Will be overridden by the engine with real asset_id

        if normalization == Normalization.RAW:
            normalized_values = list(raw_values)
        else:
            base_value = raw_values[t0_idx] if t0_idx is not None else None
            normalized_values = _normalize_with_base(raw_values, base_value, normalization)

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
    base_value: float | None,
    normalization: Normalization,
) -> list[float | None]:
    """Normalize a single aligned series against a shared baseline value.

    For base_100: 100.0 * (value / base_value)
    For cumulative_return: (value / base_value) - 1.0
    """
    if base_value is None or base_value <= 0:
        return [None] * len(raw_values)

    results: list[float | None] = []
    for val in raw_values:
        if val is None or val <= 0:
            results.append(None)
        elif normalization == Normalization.BASE_100:
            results.append(100.0 * (val / base_value))
        else:  # CUMULATIVE_RETURN
            results.append((val / base_value) - 1.0)

    return results
