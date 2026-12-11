"""Calendar alignment logic for cross-asset comparison (MV-016).

Pure-Python, no FastAPI dependency.
"""

from __future__ import annotations

import math

from market_visualizer.analytics.comparisons.models import (
    AlignmentResult,
    ComparisonAlignment,
    ComparisonSeries,
    ComparisonWarning,
    WarningCode,
)

MAX_ALIGNED_DATES = 20_000


def align_series(
    series: list[ComparisonSeries],
    alignment: ComparisonAlignment,
    start_date: str | None = None,
    end_date: str | None = None,
) -> AlignmentResult:
    """Align multiple price series to a common calendar.

    Args:
        series: List of ``ComparisonSeries`` to align.
        alignment: ``"inner"`` (intersection) or ``"outer_null"`` (union with nulls).
        start_date: Optional inclusive start date (ISO YYYY-MM-DD).
        end_date: Optional inclusive end date (ISO YYYY-MM-DD).

    Returns:
        ``AlignmentResult`` with aligned trading dates, values, and warnings.
    """
    if len(series) < 2:
        raise ValueError("Alignment requires at least 2 series.")
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError(f"start_date ({start_date}) must not be after end_date ({end_date}).")

    # 1. Extract date → close mapping for each series, validating order/finiteness
    series_maps: list[dict[str, float]] = []
    for s in series:
        m: dict[str, float] = {}
        prev_date: str | None = None
        for obs in s.series:
            if obs.close is not None and not math.isfinite(obs.close):
                raise ValueError(
                    f"Series '{s.asset_id}' contains non-finite close price on {obs.trading_date}."
                )
            if prev_date is not None and obs.trading_date <= prev_date:
                raise ValueError(
                    f"Series '{s.asset_id}' must be sorted ascending with unique trading dates "
                    f"(found '{prev_date}' followed by '{obs.trading_date}')."
                )
            prev_date = obs.trading_date
            if start_date is not None and obs.trading_date < start_date:
                continue
            if end_date is not None and obs.trading_date > end_date:
                continue
            m[obs.trading_date] = obs.close
        series_maps.append(m)

    # 2. Determine the aligned date set
    all_dates = set()
    for m in series_maps:
        all_dates.update(m.keys())

    if not all_dates:
        return AlignmentResult(
            trading_dates=[],
            series_data=[[] for _ in series_maps],
            warnings=[
                ComparisonWarning(
                    code=WarningCode.NO_COMMON_DATES,
                    message="No trading dates are shared by all requested assets.",
                )
            ],
            total_excluded_dates=0,
        )

    if alignment == ComparisonAlignment.INNER:
        # Intersection: dates present in ALL series
        aligned_dates_set = set(series_maps[0].keys())
        for m in series_maps[1:]:
            aligned_dates_set.intersection_update(m.keys())

        # Count excluded (dates in some but not all)
        all_in_some = set()
        for m in series_maps:
            all_in_some.update(m.keys())
        excluded_count = len(all_in_some - aligned_dates_set)

        if not aligned_dates_set:
            return AlignmentResult(
                trading_dates=[],
                series_data=[[] for _ in series_maps],
                warnings=[
                    ComparisonWarning(
                        code=WarningCode.NO_COMMON_DATES,
                        message="No trading dates are shared by all requested assets.",
                    )
                ],
                total_excluded_dates=excluded_count,
            )

        if excluded_count > 0:
            warnings = [
                ComparisonWarning(
                    code=WarningCode.DROPPED_NON_COMMON_DATES,
                    message=f"Dropped {excluded_count} non-common date(s) due to inner alignment.",
                    details={"excluded_count": excluded_count},
                )
            ]
        else:
            warnings = []
    else:
        # OUTER_NULL: sorted union
        aligned_dates_set = set(all_dates)
        excluded_count = 0
        warnings = []

    # 3. Sort aligned dates and enforce row cap
    trading_dates = sorted(aligned_dates_set)
    if len(trading_dates) > MAX_ALIGNED_DATES:
        raise ValueError(
            f"Aligned series exceeds maximum of {MAX_ALIGNED_DATES} dates "
            f"(got {len(trading_dates)}). Narrow start_date/end_date."
        )

    # 4. Build aligned value lists
    series_data: list[list[float | None]] = []
    for m in series_maps:
        aligned_vals: list[float | None] = []
        for d in trading_dates:
            if d in m:
                val = m[d]
                aligned_vals.append(val if (val is not None and math.isfinite(val)) else None)
            else:
                aligned_vals.append(None)
        series_data.append(aligned_vals)

    # 5. Check partial overlap (independently for start_date and end_date)
    if trading_dates:
        if start_date is not None and trading_dates[0] > start_date:
            warnings.append(
                ComparisonWarning(
                    code=WarningCode.PARTIAL_DATE_OVERLAP,
                    message=(
                        f"Common overlap starts at {trading_dates[0]} "
                        f"(requested start: {start_date})."
                    ),
                    details={"actual_start": trading_dates[0], "requested_start": start_date},
                )
            )
        if end_date is not None and trading_dates[-1] < end_date:
            warnings.append(
                ComparisonWarning(
                    code=WarningCode.PARTIAL_DATE_OVERLAP,
                    message=(
                        f"Common overlap ends at {trading_dates[-1]} (requested end: {end_date})."
                    ),
                    details={"actual_end": trading_dates[-1], "requested_end": end_date},
                )
            )

    return AlignmentResult(
        trading_dates=trading_dates,
        series_data=series_data,
        warnings=warnings,
        total_excluded_dates=excluded_count,
    )


def _extract_aligned_returns(
    aligned_vals: list[float | None],
) -> list[float | None]:
    """Compute simple returns from an aligned value list.

    Returns list with None at index 0 and for any position where
    current or previous value is None, or previous <= 0.

    Args:
        aligned_vals: List of aligned values (float | None).

    Returns:
        Simple returns list (same length as aligned_vals).
    """
    n = len(aligned_vals)
    if n == 0:
        return []

    returns_list: list[float | None] = [None]

    for t in range(1, n):
        curr = aligned_vals[t]
        prev = aligned_vals[t - 1]

        if curr is None or prev is None:
            returns_list.append(None)
        elif prev <= 0:
            returns_list.append(None)
        else:
            returns_list.append((curr / prev) - 1.0)

    return returns_list
