"""Cross-asset comparison engine (MV-016).

Pure-Python, no FastAPI dependency.
Orchestrates alignment, normalization, and correlation.
"""

from __future__ import annotations

from market_visualizer.analytics.comparisons.alignment import (
    align_series,
)
from market_visualizer.analytics.comparisons.correlations import (
    compute_return_correlation,
    compute_rolling_correlation,
)
from market_visualizer.analytics.comparisons.models import (
    ComparisonAlignment,
    ComparisonResult,
    ComparisonSeries,
    ComparisonSeriesMetadata,
    ComparisonWarning,
    Normalization,
    PairwiseCorrelationMatrix,
    RollingCorrelationSeries,
    WarningCode,
)
from market_visualizer.analytics.comparisons.normalization import (
    find_common_baseline_index,
    normalize_series,
)


def compare_assets(
    series: list[ComparisonSeries],
    alignment: ComparisonAlignment,
    normalization: Normalization,
    start_date: str | None = None,
    end_date: str | None = None,
    rolling_correlation_window: int | None = None,
) -> ComparisonResult:
    """Compare multiple assets on aligned daily calendars.

    This is the main entry point for cross-asset comparison. It orchestrates:
    1. Bounds checking (2-10 assets, max 20000 aligned dates)
    2. Calendar alignment (inner or outer_null)
    3. Normalization (base_100, cumulative_return, or raw)
    4. Pairwise return correlation
    5. Optional rolling correlation
    6. Warning generation (mixed currencies, unknown currency, etc.)

    Args:
        series: List of ``ComparisonSeries`` to compare (2-10 assets).
        alignment: ``"inner"`` (intersection) or ``"outer_null"`` (union with nulls).
        normalization: ``"base_100"``, ``"cumulative_return"``, or ``"raw"``.
        start_date: Optional inclusive start date (ISO YYYY-MM-DD).
        end_date: Optional inclusive end date (ISO YYYY-MM-DD).
        rolling_correlation_window: Optional window size (>= 2) for rolling correlation.

    Returns:
        ``ComparisonResult`` with normalized series, correlation matrix, warnings.

    Raises:
        ValueError: If fewer than 2 or more than 10 series, or invalid window.
    """
    # --- Bounds & upfront parameter checking ---
    if len(series) < 2:
        raise ValueError("Comparison requires at least 2 series.")
    if len(series) > 10:
        raise ValueError("Comparison supports maximum 10 series.")
    asset_ids = [s.asset_id for s in series]
    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError("Comparison series must have unique asset_ids.")
    if rolling_correlation_window is not None and rolling_correlation_window < 2:
        raise ValueError(
            f"rolling_correlation_window must be >= 2, got {rolling_correlation_window}."
        )

    # --- 1. Calendar alignment ---
    alignment_result = align_series(
        series=series,
        alignment=alignment,
        start_date=start_date,
        end_date=end_date,
    )

    # --- 2. Normalization ---
    normalized = normalize_series(
        alignment=alignment_result,
        normalization=normalization,
    )

    # Attach real metadata to normalized series
    for norm, comp_series in zip(normalized, series):
        norm.asset_id = comp_series.asset_id
        norm.currency = comp_series.metadata.currency
        norm.exchange = comp_series.metadata.exchange
        norm.snapshot_date = comp_series.metadata.snapshot_date

    # --- 3. Warnings (alignment + common-date check for outer_null + currency) ---
    warnings = list(alignment_result.warnings)
    if (
        alignment == ComparisonAlignment.OUTER_NULL
        and alignment_result.trading_dates
        and find_common_baseline_index(alignment_result.series_data) is None
        and not any(w.code == WarningCode.NO_COMMON_DATES for w in warnings)
    ):
        warnings.append(
            ComparisonWarning(
                code=WarningCode.NO_COMMON_DATES,
                message="No trading dates are shared by all requested assets.",
            )
        )
    _add_currency_warnings(series, warnings)

    # --- 4. Pairwise return correlation (strictly on aligned series) ---
    correlation_matrix: PairwiseCorrelationMatrix | None = None
    rolling_corr: RollingCorrelationSeries | None = None

    if alignment_result.trading_dates:
        correlation_matrix = compute_return_correlation(
            *alignment_result.series_data,
            asset_ids=asset_ids,
        )

        if rolling_correlation_window is not None:
            rolling_corr = compute_rolling_correlation(
                *alignment_result.series_data,
                window=rolling_correlation_window,
                asset_ids=asset_ids,
                dates=alignment_result.trading_dates,
            )

    # --- 5. Build metadata_map ---
    metadata_map: dict[str, list[ComparisonSeriesMetadata]] = {}
    for comp_s in series:
        if comp_s.asset_id not in metadata_map:
            metadata_map[comp_s.asset_id] = []
        metadata_map[comp_s.asset_id].append(comp_s.metadata)

    return ComparisonResult(
        series_data=normalized,
        correlation_matrix=correlation_matrix,
        rolling_correlation=rolling_corr,
        warnings=warnings,
        metadata_map=metadata_map,
        alignment=alignment,
        normalization=normalization,
    )


def _add_currency_warnings(
    series: list[ComparisonSeries],
    warnings: list[ComparisonWarning],
) -> None:
    """Add currency-related warnings to the warning list.

    Checks for:
    - MIXED_CURRENCIES: multiple distinct non-null currencies
    - UNKNOWN_CURRENCY: any series with currency=None
    """
    currencies = set()
    has_unknown = False

    for s in series:
        curr = s.metadata.currency
        if curr is None:
            has_unknown = True
        else:
            currencies.add(curr)

    if has_unknown:
        warnings.append(
            ComparisonWarning(
                code=WarningCode.UNKNOWN_CURRENCY,
                message="One or more assets have an unknown (null) currency.",
                details={"count": sum(1 for s in series if s.metadata.currency is None)},
            )
        )

    if len(currencies) > 1:
        sorted_currencies = sorted(currencies)
        warnings.append(
            ComparisonWarning(
                code=WarningCode.MIXED_CURRENCIES,
                message=f"Assets span multiple currencies: {', '.join(sorted_currencies)}.",
                details={"currencies": sorted_currencies},
            )
        )
