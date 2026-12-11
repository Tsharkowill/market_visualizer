"""Pydantic models for versioned visualization/workspace configuration (MV-017).

All models validate schema_version == 1 on both write and read.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class DatePreset(StrEnum):
    """Supported date-range presets."""

    ONE_M = "1M"
    THREE_M = "3M"
    SIX_M = "6M"
    ONE_Y = "1Y"
    FIVE_Y = "5Y"
    MAX = "MAX"


class OverlayType(StrEnum):
    """Supported overlay types for price_time_series."""

    SMA = "sma"
    EMA = "ema"


class Alignment(StrEnum):
    """Calendar alignment for asset_comparison."""

    INNER = "inner"
    OUTER_NULL = "outer_null"


class Normalization(StrEnum):
    """Normalization modes for asset_comparison."""

    BASE_100 = "base_100"
    CUMULATIVE_RETURN = "cumulative_return"
    RAW = "raw"


# ---------------------------------------------------------------------------
# Date range
# ---------------------------------------------------------------------------


class DateRange(BaseModel):
    """Either a preset or explicit start/end dates.

    Validates that when both start_date and end_date are provided,
    start_date <= end_date.
    """

    preset: DatePreset | None = None
    start_date: str | None = None
    end_date: str | None = None

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date_format(cls, v: str | None) -> str | None:
        """Ensure date strings match YYYY-MM-DD format."""
        if v is None:
            return v
        if len(v) != 10 or v[4] != "-" or v[7] != "-":
            raise ValueError("Date must be in YYYY-MM-DD format.")
        return v

    def validate(self) -> DateRange:
        """Validate cross-field constraints."""
        if self.preset is not None and (self.start_date is not None or self.end_date is not None):
            raise ValueError("Cannot specify both 'preset' and explicit 'start_date'/'end_date'.")
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise ValueError(
                    f"start_date ({self.start_date}) must be <= end_date ({self.end_date})."
                )
        if self.start_date and self.end_date is None:
            raise ValueError("When start_date is provided, end_date is also required.")
        if self.start_date is None and self.end_date:
            raise ValueError("When end_date is provided, start_date is also required.")
        return self


# ---------------------------------------------------------------------------
# Overlays (for price_time_series)
# ---------------------------------------------------------------------------


class Overlay(BaseModel):
    """A technical-overlay specification."""

    type: OverlayType
    window: int = Field(..., ge=1)


# ---------------------------------------------------------------------------
# Visualization config models
# ---------------------------------------------------------------------------


class PriceTimeSeriesConfig(BaseModel):
    """Configuration for kind='price_time_series'."""

    kind: str = "price_time_series"
    schema_version: int = Field(..., description="Schema version — must be 1.")
    dataset_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    date_range: DateRange
    overlays: list[Overlay] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        """Ensure schema_version is exactly 1 before construction."""
        if isinstance(data, dict):
            if data.get("schema_version") != 1:
                raise ValueError(
                    f"Unsupported schema_version: {data.get('schema_version')}. "
                    "Only version 1 is supported."
                )
        return data


class AssetComparisonConfig(BaseModel):
    """Configuration for kind='asset_comparison'."""

    kind: str = "asset_comparison"
    schema_version: int = Field(..., description="Schema version — must be 1.")
    dataset_id: str = Field(..., min_length=1)
    asset_ids: list[str] = Field(..., min_length=2, max_length=10)
    date_range: DateRange
    alignment: Alignment = Alignment.INNER
    normalization: Normalization = Normalization.BASE_100

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        """Ensure schema_version is exactly 1 before construction."""
        if isinstance(data, dict):
            if data.get("schema_version") != 1:
                raise ValueError(
                    f"Unsupported schema_version: {data.get('schema_version')}. "
                    "Only version 1 is supported."
                )
        return data


def validate_visualization_config(
    data: dict[str, Any],
) -> PriceTimeSeriesConfig | AssetComparisonConfig:
    """Validate a visualization config dict by kind and schema_version.

    Raises ValueError with a descriptive message on failure.
    """
    schema_version = data.get("schema_version")
    if schema_version != 1:
        raise ValueError(
            f"Unsupported schema_version: {schema_version}. Only version 1 is supported."
        )

    kind = data.get("kind")
    if kind == "price_time_series":
        return PriceTimeSeriesConfig.model_validate(data)
    elif kind == "asset_comparison":
        return AssetComparisonConfig.model_validate(data)
    else:
        raise ValueError(
            f"Unsupported kind: '{kind}'. Must be 'price_time_series' or 'asset_comparison'."
        )


# ---------------------------------------------------------------------------
# Workspace layout
# ---------------------------------------------------------------------------


class Panel(BaseModel):
    """A single panel inside a workspace layout."""

    panel_id: str = Field(..., min_length=1)
    visualization_id: str = Field(..., min_length=1)
    order: int = Field(..., ge=0)
    span: int = Field(..., ge=1, le=2)
    config: dict[str, Any] = Field(default_factory=dict, description="Panel configuration (asset, date range, overlays, etc.).")


class WorkspaceLayout(BaseModel):
    """Workspace layout with ordered panels in 1- or 2-column stack."""

    schema_version: int = Field(..., description="Schema version — must be 1.")
    type: str = "stack"
    columns: int = Field(..., ge=1, le=2)
    panels: list[Panel] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        """Ensure schema_version is exactly 1 before construction."""
        if isinstance(data, dict):
            if data.get("schema_version") != 1:
                raise ValueError(
                    f"Unsupported schema_version: {data.get('schema_version')}. "
                    "Only version 1 is supported."
                )
        return data

    def validate(self) -> WorkspaceLayout:
        """Validate cross-field constraints (span <= columns)."""
        for panel in self.panels:
            if panel.span > self.columns:
                raise ValueError(
                    f"Panel '{panel.panel_id}' span ({panel.span}) exceeds columns ({self.columns})"
                )
        return self


class WorkspaceCreate(BaseModel):
    """Request body for creating a workspace."""

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    layout: WorkspaceLayout


class WorkspaceUpdate(BaseModel):
    """Request body for updating a workspace."""

    name: str | None = Field(None, min_length=1, max_length=200, description="New name.")
    description: str | None = Field(None, max_length=500, description="New description.")
    layout: WorkspaceLayout | None = Field(None, description="New layout (optional).")


def validate_workspace_layout(data: dict[str, Any]) -> WorkspaceLayout:
    """Validate a workspace layout dict for schema_version and constraints.

    Raises ValueError with a descriptive message on failure.
    """
    schema_version = data.get("schema_version")
    if schema_version != 1:
        raise ValueError(
            f"Unsupported schema_version: {schema_version}. Only version 1 is supported."
        )
    layout = WorkspaceLayout.model_validate(data)
    layout.validate()
    return layout
