"""Pydantic models for provider classifications, tags, and collections (MV-013)."""

from pydantic import BaseModel, ConfigDict, Field


class ProviderClassification(BaseModel):
    """A provenance-tracked provider classification for an asset.

    Attributes:
        asset_id: Canonical asset ID.
        scheme: Classification category ('exchange'|'country'|'currency'|'sector'|'industry').
        value: Classification value (e.g. 'TSX', 'CAD').
        provider: Source provider (e.g. 'yfinance').
        provenance: How this classification was derived.
        updated_at: ISO 8601 UTC timestamp.
    """

    asset_id: str = Field(..., min_length=1)
    scheme: str = Field(..., pattern="^(exchange|country|currency|sector|industry)$")
    value: str = Field(..., min_length=1)
    provider: str = Field(..., min_length=1)
    provenance: str = Field(..., min_length=1)
    updated_at: str

    model_config = ConfigDict(frozen=True)


class ClassificationList(BaseModel):
    """Paginated list of provider classifications for an asset."""

    classifications: list[ProviderClassification] = Field(
        ..., description="List of classifications."
    )
    pagination: dict = Field(..., description="Pagination metadata.")


class TagCreate(BaseModel):
    """Request body for creating a tag."""

    name: str = Field(..., min_length=1, max_length=100, description="Human-readable tag name.")
    description: str | None = Field(None, max_length=500, description="Optional description.")


class Tag(BaseModel):
    """A user-defined tag."""

    id: str = Field(..., min_length=1, description="Deterministic slug-based ID.")
    name: str = Field(..., min_length=1, description="Human-readable tag name.")
    slug: str = Field(..., min_length=1, description="Normalized lowercase slug.")
    description: str | None = Field(None, description="Optional description.")
    created_at: str
    updated_at: str

    model_config = ConfigDict(frozen=True)


class TagUpdate(BaseModel):
    """Request body for updating a tag's name or description."""

    name: str | None = Field(None, min_length=1, max_length=100, description="New name.")
    description: str | None = Field(None, max_length=500, description="New description.")


class AssetTagAssignment(BaseModel):
    """Represents an asset-tag assignment."""

    asset_id: str = Field(..., min_length=1)
    tag_id: str = Field(..., min_length=1)
    created_at: str

    model_config = ConfigDict(frozen=True)


class AssetTagListResponse(BaseModel):
    """Response listing all tags assigned to an asset."""

    tags: list[Tag] = Field(..., description="Tags assigned to this asset.")


class CollectionCreate(BaseModel):
    """Request body for creating a collection."""

    name: str = Field(..., min_length=1, max_length=200, description="Collection name.")
    description: str | None = Field(None, max_length=500, description="Optional description.")


class Collection(BaseModel):
    """A saved asset collection / watchlist."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str | None = Field(None)
    created_at: str
    updated_at: str

    model_config = ConfigDict(frozen=True)


class CollectionUpdate(BaseModel):
    """Request body for updating a collection."""

    name: str | None = Field(None, min_length=1, max_length=200, description="New name.")
    description: str | None = Field(None, max_length=500, description="New description.")


class CollectionItem(BaseModel):
    """An asset within a collection, with ordering."""

    asset_id: str = Field(..., min_length=1)
    position: int = Field(..., ge=0)
    added_at: str

    model_config = ConfigDict(frozen=True)


class CollectionWithItems(BaseModel):
    """A collection with its ordered items."""

    collection: Collection
    items: list[CollectionItem] = Field(..., description="Ordered collection items.")


class CollectionListItem(BaseModel):
    """A lightweight collection listing (without items)."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str | None = Field(None)
    created_at: str
    updated_at: str
    item_count: int = Field(..., ge=0)

    model_config = ConfigDict(frozen=True)


class PaginationMeta(BaseModel):
    """Standard pagination metadata."""

    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    has_more: bool


class TagListResponse(BaseModel):
    """Paginated list of tags."""

    tags: list[Tag]
    pagination: PaginationMeta


class CollectionEnvelope(BaseModel):
    """Single collection wrapper returned on create."""

    collection: Collection


class CollectionListResponse(BaseModel):
    """Paginated list of collections."""

    collections: list[CollectionListItem]
    pagination: PaginationMeta


class CollectionItemAddedResponse(BaseModel):
    """Response returned when adding an asset to a collection."""

    collection_id: str
    asset_id: str
    position: int = Field(..., ge=0)
    added_at: str
