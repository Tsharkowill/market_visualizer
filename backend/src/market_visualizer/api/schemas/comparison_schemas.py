"""Pydantic schemas for the cross-asset comparison endpoint (MV-016).

Defines the request/response contract for /api/v1/comparison.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class PriceObservationSchema(BaseModel):
    """A single price observation for a comparison series."""

    trading_date: str = Field(..., description="Exchange-local trading date (YYYY-MM-DD).")
    close: float = Field(..., description="Closing price.")
    open: float | None = Field(None, description="Opening price (optional).")
    high: float | None = Field(None, description="Highest price (optional).")
    low: float | None = Field(None, description="Lowest price (optional).")
    volume: int | None = Field(None, description="Volume (optional).")


class SeriesMetadataSchema(BaseModel):
    """Per-series metadata for comparison."""

    currency: str | None = Field(None, description="Currency code (e.g. 'USD', 'CAD').")
    exchange: str = Field("", description="Exchange name (e.g. 'NYSE', 'TSX').")
    snapshot_date: str = Field("", description="Snapshot date (YYYY-MM-DD).")
    dataset_id: str = Field("yfinance-eq-ohlcv", description="Dataset identifier.")
    frequency: str = Field("1d", description="Observation frequency.")
    price_adjustment: str = Field(
        "split_and_dividend_adjusted",
        description="Price adjustment type.",
    )


class ComparisonSeriesSchema(BaseModel):
    """One asset series for comparison."""

    asset_id: str = Field(..., description="Canonical asset identifier.")
    series: list[PriceObservationSchema] = Field(..., description="List of price observations.")
    metadata: SeriesMetadataSchema = Field(
        default_factory=SeriesMetadataSchema,
        description="Per-series metadata.",
    )


class ComparisonRequest(BaseModel):
    """Request body for the comparison endpoint.

    Attributes:
        series: 2–10 assets to compare.
        alignment: ``"inner"`` (intersection) or ``"outer_null"`` (union with nulls).
        normalization: ``"base_100"``, ``"cumulative_return"``, or ``"raw"``.
        start_date: Optional ISO ``YYYY-MM-DD`` start (inclusive).
        end_date: Optional ISO ``YYYY-MM-DD`` end (inclusive).
        rolling_correlation_window: Optional window size (>= 2) for rolling correlation.
    """

    series: list[ComparisonSeriesSchema] = Field(
        ...,
        description="List of series to compare (2-10 assets).",
        min_length=2,
        max_length=10,
    )
    alignment: Literal["inner", "outer_null"] = Field(
        "inner",
        description="Calendar alignment: 'inner' (intersection) or 'outer_null' (union).",
    )
    normalization: Literal["base_100", "cumulative_return", "raw"] = Field(
        "base_100",
        description="Normalization method: 'base_100', 'cumulative_return', or 'raw'.",
    )
    start_date: str | None = Field(None, description="Optional inclusive start date (YYYY-MM-DD).")
    end_date: str | None = Field(None, description="Optional inclusive end date (YYYY-MM-DD).")
    rolling_correlation_window: int | None = Field(
        None,
        ge=2,
        description="Optional rolling window size (>= 2) for correlation.",
    )


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------


class NormalizedSeriesSchema(BaseModel):
    """A normalized comparison series in the response."""

    asset_id: str = Field(..., description="Canonical asset identifier.")
    values: list[float | None] = Field(..., description="Normalized values (float or None).")
    currency: str | None = Field(None, description="Currency code.")
    exchange: str = Field(..., description="Exchange name.")
    snapshot_date: str = Field(..., description="Snapshot date.")
    trading_dates: list[str] = Field(
        ..., description="Aligned trading dates (same length as values)."
    )


class CorrelationMatrixSchema(BaseModel):
    """Pairwise Pearson correlation matrix on aligned simple returns."""

    asset_ids: list[str] = Field(..., description="Asset IDs in matrix order.")
    entries: list[list[float | None]] = Field(
        ...,
        description="Symmetric correlation matrix (None where not computable).",
    )


class RollingCorrelationSchema(BaseModel):
    """Rolling pairwise Pearson correlation over time."""

    dates: list[str] = Field(..., description="Trading dates for each window.")
    asset_ids: list[str] = Field(..., description="Asset IDs in matrix order.")
    entries: list[list[list[float | None]]] = Field(
        ...,
        description="Per-date correlation matrices.",
    )


class ComparisonWarningSchema(BaseModel):
    """A structured warning emitted during comparison."""

    code: str = Field(..., description="Machine-readable warning code.")
    message: str = Field(..., description="Safe human-readable message.")
    details: dict[str, Any] | None = Field(None, description="Optional structured details.")


class ComparisonResponse(BaseModel):
    """Full comparison response.

    Attributes:
        series_data: Normalized and aligned series.
        correlation_matrix: Pairwise Pearson correlation matrix (or null).
        rolling_correlation: Per-date correlation matrices (or null).
        warnings: Structured warnings (currencies, overlaps, etc.).
        metadata_map: Per-asset metadata grouped by asset_id.
        alignment: The alignment strategy used.
        normalization: The normalization method used.
    """

    series_data: list[NormalizedSeriesSchema] = Field(
        ..., description="Normalized comparison series."
    )
    correlation_matrix: CorrelationMatrixSchema | None = Field(
        None, description="Pairwise return correlation matrix."
    )
    rolling_correlation: RollingCorrelationSchema | None = Field(
        None, description="Rolling correlation (if window specified)."
    )
    warnings: list[ComparisonWarningSchema] = Field(
        default_factory=list, description="Structured warnings."
    )
    metadata_map: dict[str, list[dict[str, Any]]] = Field(
        default_factory=dict, description="Per-asset metadata."
    )
    alignment: str = Field(..., description="Calendar alignment strategy used.")
    normalization: str = Field(..., description="Normalization method used.")
