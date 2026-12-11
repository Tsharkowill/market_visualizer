"""Pairwise return correlation calculations (MV-016).

Pure-Python, no FastAPI dependency.
Computes Pearson correlation on aligned simple returns.
"""

from __future__ import annotations

import math

from market_visualizer.analytics.comparisons.alignment import _extract_aligned_returns
from market_visualizer.analytics.comparisons.models import (
    ComparisonSeries,
    PairwiseCorrelationMatrix,
    RollingCorrelationSeries,
)


def compute_return_correlation(
    *series: ComparisonSeries | list[float | None],
    asset_ids: list[str] | None = None,
) -> PairwiseCorrelationMatrix:
    """Compute pairwise Pearson correlation on aligned simple returns.

    Accepts either ``ComparisonSeries`` objects (extracts close prices) or
    raw ``list[float | None]`` aligned value lists.

    Returns a symmetric matrix where:
    - Diagonal entries are ``1.0`` if the series has positive variance, else ``None``.
    - Off-diagonal entries are ``None`` if fewer than 2 valid overlapping return
      pairs exist, or either series has zero variance.

    Args:
        *series: Two or more series (``ComparisonSeries`` or ``list[float | None]``).
        asset_ids: Optional explicit asset IDs corresponding to *series*.

    Returns:
        ``PairwiseCorrelationMatrix``.

    Raises:
        ValueError: If fewer than 2 series are provided.
    """
    # Normalize inputs: extract close values or use directly
    close_values: list[list[float | None]] = []
    resolved_ids: list[str] = []

    for s in series:
        if isinstance(s, ComparisonSeries):
            resolved_ids.append(s.asset_id)
            close_values.append([obs.close for obs in s.series])
        else:
            close_values.append(s)

    if len(close_values) < 2:
        raise ValueError("At least 2 series are required for correlation.")

    n = len(close_values)
    final_ids = (
        list(asset_ids)
        if asset_ids is not None
        else (resolved_ids if len(resolved_ids) == n else [f"asset_{i}" for i in range(n)])
    )

    # Compute simple returns for each series
    all_returns: list[list[float | None]] = [
        _extract_aligned_returns(closes) for closes in close_values
    ]

    # Build the correlation matrix
    entries: list[list[float | None]] = [[None] * n for _ in range(n)]

    for i in range(n):
        for j in range(n):
            if i == j:
                entries[i][j] = _compute_self_correlation(all_returns[i])
            elif j > i:
                corr = _pearson_correlation(all_returns[i], all_returns[j])
                entries[i][j] = corr
                entries[j][i] = corr

    return PairwiseCorrelationMatrix(asset_ids=final_ids, entries=entries)


def compute_rolling_correlation(
    *series: ComparisonSeries | list[float | None],
    window: int = 20,
    asset_ids: list[str] | None = None,
    dates: list[str] | None = None,
) -> RollingCorrelationSeries:
    """Compute pairwise rolling Pearson correlation on aligned simple returns.

    Enforces strict full-window warmup: indices ``0 .. window - 1`` emit
    all-``None`` matrices (first valid matrix is at index ``window``, which
    covers the first ``window`` returns ``r[1 .. window]``).

    Args:
        *series: Two or more series (``ComparisonSeries`` or ``list[float | None]``).
        window: Rolling window size (must be ``>= 2``).
        asset_ids: Optional explicit asset IDs corresponding to *series*.
        dates: Optional aligned trading dates corresponding to the series values.

    Returns:
        ``RollingCorrelationSeries`` with per-date correlation matrices.

    Raises:
        ValueError: If fewer than 2 series, or ``window < 2``.
    """
    if window < 2:
        raise ValueError(f"window must be >= 2, got {window}.")

    # Normalize inputs
    close_values: list[list[float | None]] = []
    resolved_ids: list[str] = []
    resolved_dates: list[str] | None = None

    for s in series:
        if isinstance(s, ComparisonSeries):
            resolved_ids.append(s.asset_id)
            close_values.append([obs.close for obs in s.series])
            if resolved_dates is None:
                resolved_dates = [obs.trading_date for obs in s.series]
        else:
            close_values.append(s)

    if len(close_values) < 2:
        raise ValueError("At least 2 series are required for rolling correlation.")

    n_assets = len(close_values)
    n_dates = min(len(c) for c in close_values)
    final_ids = (
        list(asset_ids)
        if asset_ids is not None
        else (
            resolved_ids
            if len(resolved_ids) == n_assets
            else [f"asset_{i}" for i in range(n_assets)]
        )
    )

    if dates is not None:
        final_dates = list(dates[:n_dates])
    elif resolved_dates is not None and len(resolved_dates) >= n_dates:
        final_dates = list(resolved_dates[:n_dates])
    else:
        final_dates = [f"date_{i}" for i in range(n_dates)]

    # Compute returns for each series
    all_returns: list[list[float | None]] = [
        _extract_aligned_returns(closes[:n_dates]) for closes in close_values
    ]

    # Compute rolling correlation at each date (strict full-window warmup)
    entries_per_date: list[list[list[float | None]]] = []

    for t in range(n_dates):
        if t < window:
            entries_per_date.append([[None] * n_assets for _ in range(n_assets)])
            continue

        window_start = t - window + 1
        window_rets = [all_returns[i][window_start : t + 1] for i in range(n_assets)]

        window_matrix: list[list[float | None]] = [[None] * n_assets for _ in range(n_assets)]
        for i in range(n_assets):
            for j in range(n_assets):
                if i == j:
                    window_matrix[i][j] = _compute_self_correlation(window_rets[i])
                elif j > i:
                    corr = _pearson_correlation(window_rets[i], window_rets[j])
                    window_matrix[i][j] = corr
                    window_matrix[j][i] = corr

        entries_per_date.append(window_matrix)

    return RollingCorrelationSeries(
        dates=final_dates,
        asset_ids=final_ids,
        entries=entries_per_date,
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _compute_returns_from_prices(prices: list[float | None]) -> list[float | None]:
    """Compute simple returns from a list of close prices."""
    return _extract_aligned_returns(prices)


def _extract_valid_pairs(
    rets_i: list[float | None],
    rets_j: list[float | None],
) -> list[tuple[float, float]]:
    """Extract overlapping valid return pairs from two return lists.

    Args:
        rets_i: Returns for series i.
        rets_j: Returns for series j.

    Returns:
        List of (return_i, return_j) tuples where both are not None.
    """
    pairs: list[tuple[float, float]] = []
    for r_i, r_j in zip(rets_i, rets_j):
        if r_i is not None and r_j is not None:
            pairs.append((r_i, r_j))
    return pairs


def _pearson_correlation(
    rets_i: list[float | None],
    rets_j: list[float | None],
) -> float | None:
    """Compute Pearson correlation between two return lists.

    Returns None if fewer than 2 valid overlapping pairs exist,
    or if either series has zero variance.

    Args:
        rets_i: Simple returns for series i.
        rets_j: Simple returns for series j.

    Returns:
        Pearson correlation coefficient in [-1.0, 1.0], or None.
    """
    pairs = _extract_valid_pairs(rets_i, rets_j)

    if len(pairs) < 2:
        return None

    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]

    # Check for zero variance
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)

    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)

    if var_x == 0.0 or var_y == 0.0:
        return None

    # Pearson correlation
    numerator = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(len(xs)))
    denominator = math.sqrt(var_x * var_y)

    if denominator == 0.0:
        return None

    return max(-1.0, min(1.0, numerator / denominator))


def _compute_self_correlation(
    rets: list[float | None],
) -> float | None:
    """Compute self-correlation (diagonal entry).

    Returns 1.0 if positive variance, None otherwise.
    """
    valid = [r for r in rets if r is not None]

    if len(valid) < 2:
        return None

    mean = sum(valid) / len(valid)
    variance = sum((r - mean) ** 2 for r in valid)

    if variance == 0.0:
        return None

    return 1.0
