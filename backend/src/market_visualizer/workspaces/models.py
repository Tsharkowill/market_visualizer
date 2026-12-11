"""Pydantic models for versioned visualization/workspace configuration (MV-017).

All models validate schema_version == 1 on both write and read.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


def _ensure_schema_version_one(data: Any) -> Any:
    """Reject missing, boolean, or unsupported schema_version before validation."""
    if isinstance(data, dict):
        sv = data.get("schema_version")
        if isinstance(sv, bool) or sv != 1:
            raise ValueError(f"Unsupported schema_version: {sv}. Only version 1 is supported.")
    return data


# ---------------------------------------------------------------------------
# Date range
# ---------------------------------------------------------------------------


class DateRange(BaseModel):
    """Either a preset or explicit start/end dates.

    Validates that either ``preset`` or both ``start_date`` and ``end_date``
    are provided (mutually exclusive), dates are valid ISO ``YYYY-MM-DD``,
    and ``start_date <= end_date``.
    """

    model_config = ConfigDict(extra="forbid")

    preset: DatePreset | None = None
    start_date: str | None = None
    end_date: str | None = None

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date_format(cls, v: str | None) -> str | None:
        """Ensure date strings are valid ISO YYYY-MM-DD calendar dates."""
        if v is None:
            return v
        if len(v) != 10 or v[4] != "-" or v[7] != "-":
            raise ValueError("Date must be in YYYY-MM-DD format.")
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError(f"Invalid calendar date '{v}': must be YYYY-MM-DD.") from exc
        return v

    @model_validator(mode="after")
    def _validate_constraints(self) -> DateRange:
        """Validate cross-field constraints."""
        if self.preset is not None and (self.start_date is not None or self.end_date is not None):
            raise ValueError("Cannot specify both 'preset' and explicit 'start_date'/'end_date'.")
        if self.preset is None and self.start_date is None and self.end_date is None:
            raise ValueError("Must specify either 'preset' or both 'start_date' and 'end_date'.")
        if self.start_date and self.end_date is None:
            raise ValueError("When start_date is provided, end_date is also required.")
        if self.start_date is None and self.end_date:
            raise ValueError("When end_date is provided, start_date is also required.")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError(
                f"start_date ({self.start_date}) must be <= end_date ({self.end_date})."
            )
        return self


# ---------------------------------------------------------------------------
# Overlays (for price_time_series)
# ---------------------------------------------------------------------------


class Overlay(BaseModel):
    """A technical-overlay specification."""

    model_config = ConfigDict(extra="forbid")

    type: OverlayType
    window: int = Field(..., ge=1)

    @field_validator("window", mode="before")
    @classmethod
    def _reject_bool_window(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("Overlay window must be a positive integer, not bool.")
        return v


# ---------------------------------------------------------------------------
# Visualization config models
# ---------------------------------------------------------------------------


class PriceTimeSeriesConfig(BaseModel):
    """Configuration for kind='price_time_series'."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["price_time_series"] = "price_time_series"
    schema_version: Literal[1] = Field(..., description="Schema version — must be 1.")
    dataset_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    date_range: DateRange
    overlays: list[Overlay] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        return _ensure_schema_version_one(data)


class AssetComparisonConfig(BaseModel):
    """Configuration for kind='asset_comparison'."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["asset_comparison"] = "asset_comparison"
    schema_version: Literal[1] = Field(..., description="Schema version — must be 1.")
    dataset_id: str = Field(..., min_length=1)
    asset_ids: list[str] = Field(..., min_length=2, max_length=10)
    date_range: DateRange
    alignment: Alignment = Alignment.INNER
    normalization: Normalization = Normalization.BASE_100

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        return _ensure_schema_version_one(data)

    @field_validator("asset_ids")
    @classmethod
    def _validate_asset_ids(cls, v: list[str]) -> list[str]:
        if any(not aid or not aid.strip() for aid in v):
            raise ValueError("asset_ids must contain non-empty asset identifiers.")
        if len(v) != len(set(v)):
            raise ValueError("asset_ids must not contain duplicate identifiers.")
        return v


VisualizationConfigPayload = Annotated[
    PriceTimeSeriesConfig | AssetComparisonConfig,
    Field(discriminator="kind"),
]


def validate_visualization_config(
    data: dict[str, Any],
) -> PriceTimeSeriesConfig | AssetComparisonConfig:
    """Validate a visualization config dict by kind and schema_version.

    Raises ValueError with a descriptive message on failure.
    """
    if not isinstance(data, dict):
        raise ValueError("Visualization config must be a JSON object.")
    _ensure_schema_version_one(data)

    kind = data.get("kind")
    if kind == "price_time_series":
        return PriceTimeSeriesConfig.model_validate(data)
    if kind == "asset_comparison":
        return AssetComparisonConfig.model_validate(data)
    raise ValueError(
        f"Unsupported kind: '{kind}'. Must be 'price_time_series' or 'asset_comparison'."
    )


# ---------------------------------------------------------------------------
# Workspace layout
# ---------------------------------------------------------------------------


class Panel(BaseModel):
    """A single panel inside a workspace layout (reference-only, no embedded data)."""

    model_config = ConfigDict(extra="forbid")

    panel_id: str = Field(..., min_length=1)
    visualization_id: str = Field(..., min_length=1)
    order: int = Field(..., ge=0)
    span: int = Field(..., ge=1, le=2)


class WorkspaceLayout(BaseModel):
    """Workspace layout with ordered panels in 1- or 2-column stack."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = Field(..., description="Schema version — must be 1.")
    type: Literal["stack"] = "stack"
    columns: int = Field(..., ge=1, le=2)
    panels: list[Panel] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _check_schema_version(cls, data: Any) -> Any:
        return _ensure_schema_version_one(data)

    @model_validator(mode="after")
    def _validate_constraints(self) -> WorkspaceLayout:
        """Validate cross-field constraints (span <= columns, unique panel_ids)."""
        seen_ids: set[str] = set()
        for panel in self.panels:
            if panel.span > self.columns:
                raise ValueError(
                    f"Panel '{panel.panel_id}' span ({panel.span}) exceeds columns ({self.columns})"
                )
            if panel.panel_id in seen_ids:
                raise ValueError(f"Duplicate panel_id '{panel.panel_id}' in workspace layout.")
            seen_ids.add(panel.panel_id)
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


class WorkspacePagination(BaseModel):
    """Pagination metadata for workspace and visualization config lists."""

    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    has_more: bool


class VisualizationConfigResponse(BaseModel):
    """Stored visualization configuration returned by the API."""

    id: str
    title: str
    kind: Literal["price_time_series", "asset_comparison"]
    schema_version: Literal[1]
    config: VisualizationConfigPayload
    created_at: str
    updated_at: str


class VisualizationConfigListResponse(BaseModel):
    """Paginated list of visualization configurations."""

    visualization_configs: list[VisualizationConfigResponse]
    pagination: WorkspacePagination


class WorkspaceResponse(BaseModel):
    """Stored workspace returned by the API."""

    id: str
    name: str
    description: str | None = None
    schema_version: Literal[1]
    layout: WorkspaceLayout
    created_at: str
    updated_at: str


class WorkspaceListResponse(BaseModel):
    """Paginated list of workspaces."""

    workspaces: list[WorkspaceResponse]
    pagination: WorkspacePagination


def validate_workspace_layout(data: dict[str, Any]) -> WorkspaceLayout:
    """Validate a workspace layout dict for schema_version and constraints.

    Raises ValueError with a descriptive message on failure.
    """
    if not isinstance(data, dict):
        raise ValueError("Workspace layout must be a JSON object.")
    _ensure_schema_version_one(data)
    return WorkspaceLayout.model_validate(data)
