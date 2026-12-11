"""Typed models for cross-asset comparison analytics (MV-016).

Pure-Python, no FastAPI dependency. Importable directly from scripts/notebooks.

Some models use Pydantic BaseModel for JSON serialisation (CorrelationMatrixEntry,
ComparisonWarning). Others use plain dataclasses for internal use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import BaseModel

from market_visualizer.analytics.models import PriceObservation

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ComparisonAlignment(StrEnum):
    """Calendar alignment strategy."""

    INNER = "inner"
    """Intersection of trading dates across all assets."""
    OUTER_NULL = "outer_null"
    """Sorted union with null gaps on missing dates."""


class Normalization(StrEnum):
    """Normalization method for comparison series."""

    BASE_100 = "base_100"
    """Scale so first common non-null date = 100.0."""
    CUMULATIVE_RETURN = "cumulative_return"
    """Scale so first common non-null date = 0.0 (fraction)."""
    RAW = "raw"
    """Unmodified adjusted close prices."""


class WarningCode(StrEnum):
    """Structured warning codes emitted by comparison engines."""

    MIXED_CURRENCIES = "MIXED_CURRENCIES"
    """Assets in the comparison span multiple currencies."""
    UNKNOWN_CURRENCY = "UNKNOWN_CURRENCY"
    """One or more assets have an unknown (null) currency."""
    PARTIAL_DATE_OVERLAP = "PARTIAL_DATE_OVERLAP"
    """Common overlap starts later than requested start_date or ends earlier than end_date."""
    DROPPED_NON_COMMON_DATES = "DROPPED_NON_COMMON_DATES"
    """Dates present in some assets but not all were excluded under inner alignment."""
    NO_COMMON_DATES = "NO_COMMON_DATES"
    """No trading dates are shared by all requested assets."""


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ComparisonSeriesMetadata:
    """Per-series metadata preserved from the catalog.

    Attributes:
        currency: Currency code (e.g. ``"USD"``, ``"CAD"``, or ``None``).
        exchange: Exchange identifier (e.g. ``"NYSE"``, ``"TSX"``).
        snapshot_date: Ingestion date of the data snapshot.
        dataset_id: Dataset identifier (e.g. ``"yfinance-eq-ohlcv"``).
        frequency: Observation frequency (e.g. ``"1d"``).
        price_adjustment: Price adjustment type.
    """

    currency: str | None
    exchange: str
    snapshot_date: str
    dataset_id: str
    frequency: str
    price_adjustment: str | None


# ---------------------------------------------------------------------------
# Input model
# ---------------------------------------------------------------------------


@dataclass
class ComparisonSeries:
    """A single asset's price series with metadata for comparison.

    Attributes:
        asset_id: Canonical asset identifier.
        series: List of ``PriceObservation`` sorted ascending by ``trading_date``.
        metadata: Per-series catalog metadata.
    """

    asset_id: str
    series: list[PriceObservation]
    metadata: ComparisonSeriesMetadata


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ComparisonWarning:
    """A structured warning emitted during comparison.

    Attributes:
        code: Machine-readable warning code.
        message: Safe human-readable message.
        details: Optional structured details.
    """

    code: WarningCode
    message: str
    details: dict | None = None


@dataclass(slots=True)
class NormalizedSeries:
    """A normalized comparison series.

    Attributes:
        asset_id: Canonical asset identifier.
        values: Normalized values (float or None).
        currency: Currency code from metadata.
        exchange: Exchange from metadata.
        snapshot_date: Snapshot date from metadata.
        trading_dates: Aligned trading dates (same length as values).
    """

    asset_id: str
    values: list[float | None]
    currency: str | None = None
    exchange: str = ""
    snapshot_date: str = ""
    trading_dates: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class AlignmentResult:
    """Result of calendar alignment across multiple series.

    Attributes:
        trading_dates: Sorted list of aligned trading dates.
        series_data: Per-series aligned values (float | None), same length as trading_dates.
        warnings: Structured warnings (e.g., dropped dates, partial overlap).
        total_excluded_dates: Count of dates excluded by inner alignment.
    """

    trading_dates: list[str]
    series_data: list[list[float | None]]
    warnings: list[ComparisonWarning] = field(default_factory=list)
    total_excluded_dates: int = 0


@dataclass(frozen=True, slots=True)
class ComparisonResult:
    """Complete cross-asset comparison result.

    Attributes:
        series_data: Normalized series for each asset.
        correlation_matrix: Pairwise Pearson return correlation matrix.
        rolling_correlation: Optional rolling correlation data.
        warnings: Structured warnings.
        metadata_map: asset_id → list of per-series metadata.
        alignment: Alignment strategy used.
        normalization: Normalization strategy used.
    """

    series_data: list[NormalizedSeries]
    correlation_matrix: PairwiseCorrelationMatrix | None
    rolling_correlation: RollingCorrelationSeries | None
    warnings: list[ComparisonWarning]
    metadata_map: dict[str, list[ComparisonSeriesMetadata]]
    alignment: ComparisonAlignment
    normalization: Normalization


# ---------------------------------------------------------------------------
# Correlation models
# ---------------------------------------------------------------------------


class CorrelationMatrixEntry(BaseModel):
    """One cell in the pairwise correlation matrix.

    Attributes:
        asset_i: First asset ID.
        asset_j: Second asset ID.
        correlation: Pearson correlation on aligned simple returns, or None.
    """

    asset_i: str
    asset_j: str
    correlation: float | None = None


@dataclass(frozen=True, slots=True)
class PairwiseCorrelationMatrix:
    """Symmetric pairwise return correlation matrix.

    Attributes:
        asset_ids: Ordered list of asset IDs.
        entries: 2D symmetric matrix (list of lists of float | None).
    """

    asset_ids: list[str]
    entries: list[list[float | None]]


@dataclass(frozen=True, slots=True)
class RollingCorrelationSeries:
    """Rolling pairwise correlation over aligned returns.

    Attributes:
        dates: Trading dates (same length as entries).
        asset_ids: Ordered list of asset IDs.
        entries: Per-date 2D correlation matrix (same shape as PairwiseCorrelationMatrix).
    """

    dates: list[str]
    asset_ids: list[str]
    entries: list[list[list[float | None]]]
