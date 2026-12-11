"""API routes for provider classifications, tags, and collections (MV-013).

- GET  /api/v1/classifications          — list all (optionally filter by scheme)
- GET  /api/v1/classifications/{asset_id} — list classifications for an asset
- GET  /api/v1/tags                      — list all tags
- POST /api/v1/tags                      — create a tag
- GET  /api/v1/tags/{tag_id}             — get a tag
- PUT  /api/v1/tags/{tag_id}             — update a tag
- DELETE /api/v1/tags/{tag_id}           — delete a tag
- POST /api/v1/assets/{asset_id}/tags    — assign tag to asset
- DELETE /api/v1/assets/{asset_id}/tags/{tag_id} — remove tag from asset
- GET  /api/v1/assets/{asset_id}/tags    — list tags for an asset
- GET  /api/v1/collections               — list collections
- POST /api/v1/collections               — create a collection
- GET  /api/v1/collections/{collection_id} — get a collection
- PUT  /api/v1/collections/{collection_id} — update a collection
- DELETE /api/v1/collections/{collection_id} — delete a collection
- POST /api/v1/collections/{collection_id}/items — add asset to collection
- DELETE /api/v1/collections/{collection_id}/items/{asset_id} — remove asset
- PUT  /api/v1/collections/{collection_id}/reorder — reorder collection items
"""

from fastapi import APIRouter, HTTPException, Query

from market_visualizer.application import classification_tag_collection_service
from market_visualizer.application.classification_tag_collection_service import (
    ResourceConflictError,
    ResourceNotFoundError,
)
from market_visualizer.assets.classification_tag_collection_models import (
    AssetTagAssignment,
    AssetTagListResponse,
    ClassificationList,
    CollectionCreate,
    CollectionEnvelope,
    CollectionItemAddedResponse,
    CollectionListResponse,
    CollectionUpdate,
    CollectionWithItems,
    Tag,
    TagCreate,
    TagListResponse,
    TagUpdate,
)
from market_visualizer.exceptions import ErrorDetails, map_error
from market_visualizer.settings import settings
from market_visualizer.storage.connection import connection_scope

router = APIRouter(prefix="/api/v1", tags=["classifications", "tags", "collections"])

# ---------------------------------------------------------------------------
# Error mapping
# ---------------------------------------------------------------------------


def _error_response(error: ErrorDetails, status_code: int = 500) -> dict:
    """Build the standard error envelope."""
    return {"error": error.model_dump()}


# ---------------------------------------------------------------------------
# Provider Classifications
# ---------------------------------------------------------------------------


@router.get(
    "/classifications",
    response_model=ClassificationList,
    summary="List all provider classifications",
)
async def list_classifications_endpoint(
    scheme: str | None = Query(
        None,
        description="Filter by classification scheme: exchange|country|currency|sector|industry.",
    ),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return a paginated list of provider classifications."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.get_all_provider_classifications(
                conn, scheme=scheme, limit=limit, offset=offset
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.get(
    "/classifications/{asset_id}",
    response_model=ClassificationList,
    summary="List provider classifications for an asset",
)
async def list_asset_classifications_endpoint(
    asset_id: str,
    scheme: str | None = Query(
        None,
        description="Filter by classification scheme.",
    ),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return provider classifications for a specific asset."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.get_provider_classifications(
                conn, asset_id=asset_id, scheme=scheme, limit=limit, offset=offset
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


@router.get(
    "/tags",
    response_model=TagListResponse,
    summary="List all tags",
)
async def list_tags_endpoint(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return a paginated list of all tags."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.list_tags(
                conn, limit=limit, offset=offset
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.post(
    "/tags",
    response_model=Tag,
    status_code=201,
    summary="Create a new tag",
)
async def create_tag_endpoint(body: TagCreate):
    """Create a new tag with a normalized slug."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            tag = classification_tag_collection_service.create_tag(
                conn, name=body.name, description=body.description
            )
    except ResourceConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return tag


@router.get(
    "/tags/{tag_id}",
    response_model=Tag,
    summary="Get a tag by id",
)
async def get_tag_endpoint(tag_id: str):
    """Look up a tag by its slug/id."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            tag = classification_tag_collection_service.get_tag(conn, tag_id=tag_id)
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if tag is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="TAG_NOT_FOUND",
                    message=f"Tag '{tag_id}' not found.",
                )
            ),
        )
    return tag


@router.put(
    "/tags/{tag_id}",
    response_model=Tag,
    summary="Update a tag",
)
async def update_tag_endpoint(tag_id: str, body: TagUpdate):
    """Update a tag's name or description."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            tag = classification_tag_collection_service.update_tag(
                conn, tag_id=tag_id, name=body.name, description=body.description
            )
    except ResourceConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if tag is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="TAG_NOT_FOUND",
                    message=f"Tag '{tag_id}' not found.",
                )
            ),
        )
    return tag


@router.delete(
    "/tags/{tag_id}",
    status_code=204,
    summary="Delete a tag",
)
async def delete_tag_endpoint(tag_id: str):
    """Delete a tag and all its asset assignments."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            deleted = classification_tag_collection_service.delete_tag(conn, tag_id=tag_id)
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="TAG_NOT_FOUND",
                    message=f"Tag '{tag_id}' not found.",
                )
            ),
        )


# ---------------------------------------------------------------------------
# Asset-Tag assignments
# ---------------------------------------------------------------------------


@router.post(
    "/assets/{asset_id}/tags/{tag_id}",
    response_model=AssetTagAssignment,
    status_code=201,
    summary="Assign a tag to an asset",
)
async def assign_tag_endpoint(asset_id: str, tag_id: str):
    """Assign an existing tag to an asset (many-to-many)."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            assignment = classification_tag_collection_service.assign_tag_to_asset(
                conn, asset_id=asset_id, tag_id=tag_id
            )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return assignment


@router.delete(
    "/assets/{asset_id}/tags/{tag_id}",
    status_code=204,
    summary="Remove a tag from an asset",
)
async def remove_tag_endpoint(asset_id: str, tag_id: str):
    """Remove an asset-tag assignment."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            classification_tag_collection_service.remove_tag_from_asset(
                conn, asset_id=asset_id, tag_id=tag_id
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))


@router.get(
    "/assets/{asset_id}/tags",
    response_model=AssetTagListResponse,
    summary="List tags assigned to an asset",
)
async def list_asset_tags_endpoint(asset_id: str):
    """Return all tags assigned to an asset."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            tags = classification_tag_collection_service.get_tags_for_asset(conn, asset_id=asset_id)
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return AssetTagListResponse(tags=tags)


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


@router.get(
    "/collections",
    response_model=CollectionListResponse,
    summary="List all collections",
)
async def list_collections_endpoint(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return a paginated list of collections."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.list_collections(
                conn, limit=limit, offset=offset
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.post(
    "/collections",
    response_model=CollectionEnvelope,
    status_code=201,
    summary="Create a new collection",
)
async def create_collection_endpoint(body: CollectionCreate):
    """Create a new saved collection."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.create_collection(
                conn, name=body.name, description=body.description
            )
    except ResourceConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.get(
    "/collections/{collection_id}",
    response_model=CollectionWithItems,
    summary="Get a collection with items",
)
async def get_collection_endpoint(collection_id: str):
    """Look up a collection and its ordered items."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.get_collection(
                conn, collection_id=collection_id
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="COLLECTION_NOT_FOUND",
                    message=f"Collection '{collection_id}' not found.",
                )
            ),
        )
    return result


@router.put(
    "/collections/{collection_id}",
    response_model=CollectionWithItems,
    summary="Update a collection",
)
async def update_collection_endpoint(collection_id: str, body: CollectionUpdate):
    """Update a collection's name or description."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.update_collection(
                conn,
                collection_id=collection_id,
                name=body.name,
                description=body.description,
            )
    except ResourceConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="COLLECTION_NOT_FOUND",
                    message=f"Collection '{collection_id}' not found.",
                )
            ),
        )
    return result


@router.delete(
    "/collections/{collection_id}",
    status_code=204,
    summary="Delete a collection",
)
async def delete_collection_endpoint(collection_id: str):
    """Delete a collection and all its items."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            deleted = classification_tag_collection_service.delete_collection(
                conn, collection_id=collection_id
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="COLLECTION_NOT_FOUND",
                    message=f"Collection '{collection_id}' not found.",
                )
            ),
        )


# ---------------------------------------------------------------------------
# Collection items
# ---------------------------------------------------------------------------


@router.post(
    "/collections/{collection_id}/items",
    response_model=CollectionItemAddedResponse,
    status_code=201,
    summary="Add an asset to a collection",
)
async def add_collection_item_endpoint(
    collection_id: str,
    asset_id: str = Query(..., min_length=1, description="Canonical asset ID to add."),
    position: int | None = Query(
        None,
        ge=0,
        description="Explicit position (insert at end if omitted).",
    ),
):
    """Add an asset to a collection with optional position."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.add_asset_to_collection(
                conn, collection_id=collection_id, asset_id=asset_id, position=position
            )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.delete(
    "/collections/{collection_id}/items/{asset_id}",
    status_code=204,
    summary="Remove an asset from a collection",
)
async def remove_collection_item_endpoint(collection_id: str, asset_id: str):
    """Remove an asset from a collection."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            classification_tag_collection_service.remove_asset_from_collection(
                conn, collection_id=collection_id, asset_id=asset_id
            )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))


@router.put(
    "/collections/{collection_id}/reorder",
    response_model=CollectionWithItems,
    summary="Reorder all items in a collection",
)
async def reorder_collection_endpoint(
    collection_id: str,
    asset_ids: list[str] = Query(..., min_length=1, description="Ordered list of asset IDs."),
):
    """Reorder collection items by providing the desired sequence of asset IDs."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = classification_tag_collection_service.reorder_collection(
                conn, collection_id=collection_id, asset_ids=asset_ids
            )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=_error_response(ErrorDetails(code=exc.code, message=exc.message)),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="VALIDATION_ERROR", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result
