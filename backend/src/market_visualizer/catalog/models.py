"""Pydantic models for dataset catalog metadata.

All models use Pydantic v2 ``BaseModel`` with strict type validation.
Physical filesystem paths are never exposed — only logical relative roots.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DatasetType(StrEnum):
    """Categories of supported dataset kinds."""

    OHLCV = "ohlcv"
    # Future: MACRO, FUNDAMENTALS, ON_CHAIN, etc.


class PriceAdjustment(StrEnum):
    """How equity prices have been adjusted."""

    SPLIT_AND_DIVIDEND_ADJUSTED = "split_and_dividend_adjusted"
    UNSPLIT_ADJUSTED = "unsplit_adjusted"
    NOT_ADJUSTED = "not_adjusted"


class DatasetStatus(StrEnum):
    """Catalog availability status for a dataset."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    NOT_CONFIGURED = "not_configured"
    INSUFFICIENT_DATA = "insufficient_data"


class Frequency(StrEnum):
    """Observation frequency / granularity of dataset bars."""

    MINUTE_1 = "1m"
    MINUTE_5 = "5m"
    MINUTE_15 = "15m"
    MINUTE_30 = "30m"
    HOUR_1 = "1h"
    DAILY = "1d"
    WEEKLY = "1w"
    MONTHLY = "1m"


class FieldSchema(BaseModel):
    """A single column schema within a dataset.

    Attributes:
        name: Column name (as stored in the Parquet file).
        data_type: DuckDB / SQL type identifier.
        description: Human-readable description of the column.
        required: Whether the column is mandatory for queries.
    """

    name: str = Field(..., min_length=1)
    data_type: str = Field(..., min_length=1)
    description: str = ""
    required: bool = True

    model_config = {"extra": "forbid"}


class DateSemantics(BaseModel):
    """Timezone and calendar conventions for the dataset's date column.

    Attributes:
        timezone: IANA timezone name for deriving trading dates.
        trading_date_format: Output format convention (ISO ``YYYY-MM-DD``).
    """

    timezone: str = Field(..., min_length=1)
    trading_date_format: str = "YYYY-MM-DD"

    model_config = {"extra": "forbid"}

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        """Ensure the timezone looks like a valid IANA identifier."""
        if "/" not in v or len(v) < 3:
            raise ValueError(
                f"Invalid IANA timezone identifier: {v!r}. Expected format like 'America/New_York'."
            )
        return v


class OHLCVFieldSchema(BaseModel):
    """Predefined OHLCV field names with defaults.

    This is a convenience holder — not itself validated by DatasetDefinition.
    It provides a stable mapping for dataset-specific query adapters.
    """

    open: str = Field(default="Open", min_length=1)
    high: str = Field(default="High", min_length=1)
    low: str = Field(default="Low", min_length=1)
    close: str = Field(default="Close", min_length=1)
    volume: str = Field(default="Volume", min_length=1)
    dividends: str = Field(default="Dividends", min_length=1)
    stock_splits: str = Field(default="Stock Splits", min_length=1)
    date: str = Field(default="Date", min_length=1)


class DatasetDefinition(BaseModel):
    """Complete metadata for one dataset.

    Logical identity (``id``, ``relative_root``) is kept separate from any
    physical host filesystem path — the latter is never exposed through
    the API.

    Attributes:
        id: Stable, machine-readable dataset identifier (e.g. ``yfinance-eq-ohlcv``).
        name: Human-readable display name.
        description: Longer description of what the dataset contains.
        dataset_type: High-level category (OHLCV, macro, etc.).
        frequency: Observation granularity (``1d``, ``1h``, etc.).
        price_adjustment: How equity prices are adjusted (OHLCV only).
        entity_type: What kind of entities this dataset covers (``equity``, etc.).
        fields: Expected column schemas.
        ohlcv_fields: OHLCV-specific column name mapping (OHLCV datasets only).
        date_semantics: Timezone / trading-date conventions.
        relative_root: Logical path prefix under the market-data lake (no host paths).
        provenance: Source / provider name.
        currency: Primary currency (e.g. ``USD``).
        status: Catalog availability status.
        coverage_start: Earliest possible trading date (inclusive).
        coverage_end: Latest known trading date (inclusive, discovery-driven).
    """

    id: str = Field(..., min_length=1, pattern=r"^[a-z0-9][a-z0-9\-_]*$")
    name: str = Field(..., min_length=1)
    description: str
    dataset_type: DatasetType
    frequency: Frequency
    price_adjustment: PriceAdjustment | None = None
    entity_type: str = Field(..., min_length=1)
    fields: list[FieldSchema] = Field(..., min_length=1)
    ohlcv_fields: OHLCVFieldSchema | None = None
    date_semantics: DateSemantics
    relative_root: str = Field(..., min_length=1)
    provenance: str = Field(..., min_length=1)
    currency: str | None = None
    status: DatasetStatus = DatasetStatus.ACTIVE
    coverage_start: str | None = None
    coverage_end: str | None = None

    model_config = {"extra": "forbid"}

    @field_validator("fields")
    @classmethod
    def validate_fields_not_empty(cls, v: list[FieldSchema]) -> list[FieldSchema]:
        """Ensure at least one field is defined."""
        if not v:
            raise ValueError("Dataset must define at least one field schema.")
        required = [f for f in v if f.required]
        if not required:
            raise ValueError("At least one field must be marked as required.")
        return v

    @field_validator("relative_root")
    @classmethod
    def validate_relative_root(cls, v: str) -> str:
        """Ensure relative_root is a safe logical path (no host-path leakage)."""
        if v.startswith("/") or v.startswith("\\"):
            raise ValueError(
                "relative_root must be a logical relative path, "
                "not an absolute host filesystem path."
            )
        return v


# ---------------------------------------------------------------------------
# Default OHLCV field schemas (used by ``yfinance-eq-ohlcv``)
# ---------------------------------------------------------------------------

DEFAULT_OHLCV_FIELD_SCHEMA: list[FieldSchema] = [
    FieldSchema(
        name="Open",
        data_type="DOUBLE",
        description="Opening price, split- and dividend-adjusted.",
        required=True,
    ),
    FieldSchema(
        name="High",
        data_type="DOUBLE",
        description="Highest price during the bar, split- and dividend-adjusted.",
        required=True,
    ),
    FieldSchema(
        name="Low",
        data_type="DOUBLE",
        description="Lowest price during the bar, split- and dividend-adjusted.",
        required=True,
    ),
    FieldSchema(
        name="Close",
        data_type="DOUBLE",
        description="Closing price, split- and dividend-adjusted.",
        required=True,
    ),
    FieldSchema(
        name="Volume",
        data_type="BIGINT",
        description="Number of shares traded during the bar.",
        required=True,
    ),
    FieldSchema(
        name="Dividends",
        data_type="DOUBLE",
        description="Dividend amount per share during the bar (usually 0.0).",
        required=False,
    ),
    FieldSchema(
        name="Stock Splits",
        data_type="DOUBLE",
        description="Stock split ratio during the bar (usually 0.0).",
        required=False,
    ),
    FieldSchema(
        name="Date",
        data_type="TIMESTAMP WITH TIME ZONE",
        description="Bar timestamp (00:00 exchange local time stored as TIMESTAMPTZ).",
        required=True,
    ),
]


DEFAULT_OHLCV_FIELD_MAPPING: OHLCVFieldSchema = OHLCVFieldSchema()


# ---------------------------------------------------------------------------
# Discovery models (MV-006)
# ---------------------------------------------------------------------------


class SnapshotStatus(StrEnum):
    """Resolution status for a discovered snapshot."""

    VALID = "valid"
    EMPTY_PLACEHOLDER = "empty_placeholder"
    INVALID_SCHEMA = "invalid_schema"


class TickerStatus(StrEnum):
    """Resolution status for a discovered ticker."""

    VALID = "valid"
    EMPTY = "empty"
    NO_VALID_SNAPSHOT = "no_valid_snapshot"


class SnapshotInfo(BaseModel):
    """Metadata about a resolved Parquet snapshot.

    Attributes:
        snapshot_date: The ``YYYY-MM-DD`` directory name (ingestion date).
        parquet_path: Relative path to the parquet file from the lake root.
        status: Whether the snapshot is valid or was skipped.
        row_count: Number of rows (0 for placeholders/invalid).
        columns: Column names found in the parquet footer.
    """

    snapshot_date: str
    parquet_path: str
    status: SnapshotStatus
    row_count: int
    columns: list[str]

    model_config = ConfigDict(frozen=True)


class TickerInfo(BaseModel):
    """Discovery result for a single ticker directory.

    Attributes:
        asset_id: Deterministic IDs (``yfinance:{TICKER}``).
        provider_symbol: Verbatim directory name (preserves `.TO` etc.).
        status: Whether the ticker yielded usable data.
        latest_valid_snapshot: The selected snapshot (``None`` if none valid).
        all_snapshots: Full ordered list of snapshot metadata (newest first).
    """

    asset_id: str
    provider_symbol: str
    status: TickerStatus
    latest_valid_snapshot: SnapshotInfo | None = None
    all_snapshots: list[SnapshotInfo] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class DatasetDiscoveryDiagnostic(BaseModel):
    """Structured diagnostics for discovery issues.

    Attributes:
        ticker: The provider symbol.
        severity: ``"warning"`` or ``"error"``.
        reason: Machine-readable reason code.
        detail: Human-readable description.
    """

    ticker: str
    severity: str = "warning"  # "warning" | "error"
    reason: str
    detail: str

    model_config = ConfigDict(frozen=True)


class DatasetDiscoveryResult(BaseModel):
    """Complete discovery result for one dataset.

    Attributes:
        dataset_id: The dataset ID being discovered.
        lake_root: The configured lake root path.
        total_tickers_scanned: Number of ticker directories inspected.
        valid_tickers: Number of tickers with at least one valid snapshot.
        empty_tickers: Number of tickers with zero valid snapshots.
        snapshots_discovered: Total snapshot files inspected across all tickers.
        empty_placeholders_skipped: Count of 0-row placeholder parquet files skipped.
        invalid_schemas_skipped: Count of files with missing required columns.
        assets: Mapping of asset_id → TickerInfo for valid tickers.
        diagnostics: Structured records of skipped/empty/invalid entries.
    """

    dataset_id: str
    lake_root: str
    total_tickers_scanned: int = 0
    valid_tickers: int = 0
    empty_tickers: int = 0
    snapshots_discovered: int = 0
    empty_placeholders_skipped: int = 0
    invalid_schemas_skipped: int = 0
    assets: dict[str, TickerInfo] = Field(default_factory=dict)
    diagnostics: list[DatasetDiscoveryDiagnostic] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)

    @property
    def availability(self) -> DatasetStatus:
        """Return the availability status based on discovery outcome."""
        if self.total_tickers_scanned == 0:
            return DatasetStatus.NOT_CONFIGURED
        if self.valid_tickers > 0:
            return DatasetStatus.ACTIVE
        return DatasetStatus.INSUFFICIENT_DATA
