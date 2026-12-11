"""Application service for cross-asset comparison (MV-016).

Wraps the comparison analytics engine to return serializable dicts for the API.

No FastAPI or HTTP objects — importable from any Python client.
"""

from market_visualizer.analytics.comparisons.engine import (
    compare_assets,
)
from market_visualizer.analytics.comparisons.models import (
    ComparisonAlignment,
    ComparisonSeries,
    ComparisonSeriesMetadata,
    Normalization,
)


def compare_assets_service(
    series: list[dict],
    alignment: str = "inner",
    normalization: str = "base_100",
    start_date: str | None = None,
    end_date: str | None = None,
    rolling_correlation_window: int | None = None,
) -> dict:
    """Compare multiple assets on aligned daily calendars.

    This is the main application service entry point for cross-asset
    comparison. It receives serialised series dicts from the API layer,
    constructs ``ComparisonSeries`` objects, runs the comparison engine,
    and returns a serialisable result dict.

    Args:
        series: List of series dicts, each with keys:
            ``asset_id``, ``series`` (list of PriceObservation dicts),
            ``metadata`` dict (currency, exchange, snapshot_date).
        alignment: ``"inner"`` (intersection) or ``"outer_null"`` (union with nulls).
        normalization: ``"base_100"``, ``"cumulative_return"``, or ``"raw"``.
        start_date: Optional ISO ``YYYY-MM-DD`` start (inclusive).
        end_date: Optional ISO ``YYYY-MM-DD`` end (inclusive).
        rolling_correlation_window: Optional window size (>= 2) for rolling correlation.

    Returns:
        A dict with ``series_data``, ``correlation_matrix``, ``rolling_correlation``,
        ``warnings``, ``metadata_map``, ``alignment``, and ``normalization``.

    Raises:
        ValueError: If fewer than 2 or more than 10 series, or invalid window.
    """
    # Convert dicts to ComparisonSeries objects
    comp_series_list: list[ComparisonSeries] = []
    for s in series:
        obs_list = []
        for obs in s.get("series", []):
            from market_visualizer.analytics.models import PriceObservation

            obs_list.append(
                PriceObservation(
                    trading_date=obs["trading_date"],
                    close=obs["close"],
                    open=obs.get("open"),
                    high=obs.get("high"),
                    low=obs.get("low"),
                    volume=obs.get("volume"),
                )
            )
        meta_dict = s.get("metadata", {})
        comp_series_list.append(
            ComparisonSeries(
                asset_id=s["asset_id"],
                series=obs_list,
                metadata=ComparisonSeriesMetadata(
                    currency=meta_dict.get("currency"),
                    exchange=meta_dict.get("exchange", ""),
                    snapshot_date=meta_dict.get("snapshot_date", ""),
                    dataset_id=meta_dict.get("dataset_id", "yfinance-eq-ohlcv"),
                    frequency=meta_dict.get("frequency", "1d"),
                    price_adjustment=meta_dict.get(
                        "price_adjustment", "split_and_dividend_adjusted"
                    ),
                ),
            )
        )

    # Run the comparison engine
    result = compare_assets(
        series=comp_series_list,
        alignment=ComparisonAlignment.INNER
        if alignment == "inner"
        else ComparisonAlignment.OUTER_NULL,
        normalization=Normalization.BASE_100
        if normalization == "base_100"
        else Normalization.CUMULATIVE_RETURN
        if normalization == "cumulative_return"
        else Normalization.RAW,
        start_date=start_date,
        end_date=end_date,
        rolling_correlation_window=rolling_correlation_window,
    )

    # Convert result to serializable dict
    series_data = []
    for ns in result.series_data:
        series_data.append(
            {
                "asset_id": ns.asset_id,
                "values": ns.values,
                "currency": ns.currency,
                "exchange": ns.exchange,
                "snapshot_date": ns.snapshot_date,
                "trading_dates": ns.trading_dates,
            }
        )

    # Convert correlation matrix
    corr_matrix = None
    if result.correlation_matrix:
        corr_matrix = {
            "asset_ids": result.correlation_matrix.asset_ids,
            "entries": result.correlation_matrix.entries,
        }

    # Convert rolling correlation
    rolling_corr = None
    if result.rolling_correlation:
        rolling_corr = {
            "dates": result.rolling_correlation.dates,
            "asset_ids": result.rolling_correlation.asset_ids,
            "entries": result.rolling_correlation.entries,
        }

    # Convert warnings
    warnings = []
    for w in result.warnings:
        warnings.append(
            {
                "code": w.code.value,
                "message": w.message,
                "details": w.details,
            }
        )

    # Convert metadata_map
    metadata_map = {}
    for asset_id, meta_list in result.metadata_map.items():
        metadata_map[asset_id] = [
            {
                "currency": m.currency,
                "exchange": m.exchange,
                "snapshot_date": m.snapshot_date,
                "dataset_id": m.dataset_id,
                "frequency": m.frequency,
                "price_adjustment": m.price_adjustment,
            }
            for m in meta_list
        ]

    return {
        "series_data": series_data,
        "correlation_matrix": corr_matrix,
        "rolling_correlation": rolling_corr,
        "warnings": warnings,
        "metadata_map": metadata_map,
        "alignment": alignment,
        "normalization": normalization,
    }
