"""Pydantic response schemas for the dataset, asset, and OHLCV endpoints.

These define the contract between the backend and the frontend.
All schemas are serializable to JSON.
"""

from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Error envelope (Section 5 of API_CONTRACTS.md)
# ---------------------------------------------------------------------------


class ErrorDetail(BaseModel):
    """Machine-readable error envelope."""

    code: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Safe human-readable error message.")
    details: dict[str, Any] | list[Any] | None = Field(
        None, description="Optional additional error details."
    )


# ---------------------------------------------------------------------------
# Dataset schemas
# ---------------------------------------------------------------------------


class DatasetSummary(BaseModel):
    """Minimal dataset info for the list endpoint."""

    dataset_id: str = Field(..., description="Stable dataset identifier.")
    name: str = Field(..., description="Human-readable display name.")
    description: str = Field(..., description="Longer description of the dataset.")
    dataset_type: str = Field(..., description="Category (e.g. 'ohlcv').")
    frequency: str = Field(..., description="Observation granularity (e.g. '1d').")
    availability: str = Field(..., description="Discovery availability status.")
    total_assets: int = Field(..., description="Number of valid assets discovered.")


class DatasetDetail(BaseModel):
    """Full dataset metadata + discovery summary."""

    dataset_id: str = Field(..., description="Stable dataset identifier.")
    name: str = Field(..., description="Human-readable display name.")
    description: str = Field(..., description="Longer description of the dataset.")
    dataset_type: str = Field(..., description="Category (e.g. 'ohlcv').")
    frequency: str = Field(..., description="Observation granularity (e.g. '1d').")
    price_adjustment: str | None = Field(
        None, description="Price adjustment type (e.g. 'split_and_dividend_adjusted')."
    )
    entity_type: str = Field(..., description="Entity category (e.g. 'equity').")
    status: str = Field(..., description="Catalog status.")
    provenance: str = Field(..., description="Data source provider name.")
    currency: str | None = Field(None, description="Primary currency code.")
    coverage_start: str | None = Field(None, description="Earliest trading date (inclusive).")
    coverage_end: str | None = Field(None, description="Latest trading date (inclusive).")
    fields: list[dict[str, Any]] = Field(..., description="Column schema definitions.")
    date_semantics: dict[str, str] = Field(
        ..., description="Timezone and trading-date conventions."
    )
    availability: str = Field(..., description="Discovery availability status.")
    total_assets: int = Field(..., description="Number of valid assets discovered.")
    total_tickers_scanned: int = Field(..., description="Total ticker directories inspected.")
    empty_tickers: int = Field(..., description="Tickers with no valid snapshots.")
    snapshots_discovered: int = Field(..., description="Total snapshot files inspected.")
    diagnostics_summary: dict[str, Any] = Field(
        ..., description="Structured diagnostics (counts only, no paths)."
    )


# ---------------------------------------------------------------------------
# Asset schemas
# ---------------------------------------------------------------------------


class AssetInfo(BaseModel):
    """Single asset info for the list endpoint."""

    asset_id: str = Field(..., description="Canonical asset identifier.")
    provider_symbol: str = Field(
        ..., description="Verbatim provider symbol (e.g. 'AAPL', 'AAPL.TO')."
    )
    dataset_id: str = Field(..., description="Dataset this asset belongs to.")
    latest_snapshot_date: str | None = Field(
        None, description="Ingestion date of the latest valid snapshot."
    )
    latest_snapshot_row_count: int = Field(0, description="Row count in the latest valid snapshot.")


class PaginatedAssets(BaseModel):
    """Paginated asset list response."""

    assets: list[AssetInfo] = Field(..., description="List of asset info objects.")
    pagination: dict[str, Any] = Field(
        ...,
        description="Pagination metadata.",
    )


class PaginationInfo(BaseModel):
    """Pagination metadata."""

    total: int = Field(..., description="Total matching assets.")
    limit: int = Field(..., description="Requested page size.")
    offset: int = Field(..., description="Current offset.")
    has_more: bool = Field(..., description="Whether more assets exist beyond this page.")


# ---------------------------------------------------------------------------
# OHLCV schemas
# ---------------------------------------------------------------------------


class OHLCVBar(BaseModel):
    """A single daily OHLCV bar."""

    trading_date: str = Field(..., description="Exchange-local trading date (YYYY-MM-DD).")
    open: float = Field(..., description="Opening price.")
    high: float = Field(..., description="Highest price.")
    low: float = Field(..., description="Lowest price.")
    close: float = Field(..., description="Closing price.")
    volume: int = Field(..., description="Number of shares traded.")
    dividends: float = Field(0.0, description="Dividend amount per share.")
    stock_splits: float = Field(0.0, description="Stock split ratio.")


class OHLCVCoverage(BaseModel):
    """Coverage metadata for an OHLCV response."""

    row_count: int = Field(..., description="Number of bars returned.")
    coverage_start: str | None = Field(None, description="Earliest trading_date in the response.")
    coverage_end: str | None = Field(None, description="Latest trading_date in the response.")
    snapshot_date: str = Field(..., description="Ingestion date of the snapshot queried.")
    truncated: bool | None = Field(
        None, description="Whether the response was truncated by the row limit."
    )


class OHLCVResponse(BaseModel):
    """Full OHLCV response with metadata."""

    asset_id: str = Field(..., description="Canonical asset identifier.")
    provider_symbol: str = Field(..., description="Verbatim provider symbol.")
    dataset_id: str = Field(..., description="Dataset queried.")
    frequency: str = Field(..., description="Observation frequency.")
    price_adjustment: str | None = Field(None, description="Price adjustment type.")
    currency: str | None = Field(None, description="Currency code.")
    exchange_timezone: str = Field(..., description="Exchange timezone (IANA).")
    bars: list[OHLCVBar] = Field(..., description="Ordered OHLCV bars (ascending by trading_date).")
    coverage: OHLCVCoverage = Field(..., description="Coverage metadata.")
