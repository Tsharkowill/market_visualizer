"""Pydantic models for the canonical asset registry (MV-012)."""

from pydantic import BaseModel, ConfigDict, Field


class AssetInfo(BaseModel):
    """Canonical asset record.

    Attributes:
        id: Deterministic namespaced canonical ID (e.g. ``yfinance:AAPL``).
        display_name: Human-readable name.
        asset_type: Category (e.g. ``equity``, ``crypto``).
        primary_exchange: Exchange name (e.g. ``TSX``, ``NASDAQ``) or ``None``.
        currency: Currency code (e.g. ``USD``, ``CAD``) or ``None``.
        country: ISO 3166-1 alpha-2 country code or ``None``.
        created_at: ISO 8601 UTC timestamp of first creation.
        updated_at: ISO 8601 UTC timestamp of last update.
    """

    id: str = Field(..., min_length=1)
    display_name: str = Field(..., min_length=1)
    asset_type: str = Field(..., min_length=1)
    primary_exchange: str | None = None
    currency: str | None = None
    country: str | None = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(frozen=True)


class AssetProviderMapping(BaseModel):
    """Maps a provider's symbol to a canonical asset ID.

    Attributes:
        provider: Provider name (e.g. ``yfinance``).
        provider_symbol: Verbatim symbol from the provider (e.g. ``AAUC.TO``).
        dataset_id: Dataset the mapping belongs to.
        asset_id: Canonical asset ID this symbol maps to.
        is_active: Whether this mapping is currently active.
        created_at: ISO 8601 UTC timestamp.
        updated_at: ISO 8601 UTC timestamp.
    """

    provider: str
    provider_symbol: str
    dataset_id: str
    asset_id: str
    is_active: bool = True
    created_at: str
    updated_at: str

    model_config = ConfigDict(frozen=True)
