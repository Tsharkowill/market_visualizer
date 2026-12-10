"""Asset list and OHLCV query endpoints.

- GET /api/v1/assets
- GET /api/v1/assets/{asset_id}/ohlcv
"""

from fastapi import APIRouter, HTTPException, Query

from market_visualizer.api.schemas import (
    OHLCVResponse,
    PaginatedAssets,
)
from market_visualizer.application import asset_service, ohlcv_service
from market_visualizer.exceptions import ErrorDetails, map_error
from market_visualizer.settings import settings

router = APIRouter(prefix="/api/v1", tags=["assets"])

# Mapping of domain error codes to HTTP status codes (API_CONTRACTS.md §5)
_ERROR_TO_STATUS: dict[str, int] = {
    "DATASET_NOT_FOUND": 404,
    "ASSET_NOT_FOUND": 404,
    "SNAPSHOT_RESOLUTION_ERROR": 404,
    "INVALID_DATE_RANGE": 422,
    "DATA_ACCESS_ERROR": 503,
    "DUCKDB_ERROR": 500,
    "INTERNAL_ERROR": 500,
    "BAD_REQUEST": 400,
    "VALIDATION_ERROR": 422,
}


def _error_response(error: ErrorDetails, status_code: int = 500) -> dict:
    """Build the standard error envelope for HTTPException detail."""
    return {"error": error.model_dump()}


def _status_for_error(error: ErrorDetails) -> int:
    """Return the HTTP status code for a domain error."""
    return _ERROR_TO_STATUS.get(error.code, 500)


@router.get(
    "/assets",
    response_model=PaginatedAssets,
    summary="List assets for a dataset",
)
async def list_assets_endpoint(
    dataset_id: str = Query(
        "yfinance-eq-ohlcv",
        description="Dataset to list assets for.",
    ),
    q: str | None = Query(
        None,
        description="Search query — filters by provider_symbol (case-insensitive substring).",
    ),
    limit: int = Query(
        50,
        ge=1,
        le=200,
        description="Maximum assets to return (max 200).",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Number of assets to skip.",
    ),
    # Provider classification filters
    exchange: str | None = Query(
        None,
        description="Filter by exchange (provider classification primary_exchange).",
    ),
    currency: str | None = Query(
        None,
        description="Filter by currency (provider classification).",
    ),
    country: str | None = Query(
        None,
        description="Filter by country (provider classification).",
    ),
    sector: str | None = Query(
        None,
        description="Filter by sector (provider classification, pass-through).",
    ),
    industry: str | None = Query(
        None,
        description="Filter by industry (provider classification, pass-through).",
    ),
    # Custom tag filter (comma-separated tag slugs, AND logic)
    tag_slugs: str | None = Query(
        None,
        description="Filter by tag slugs (comma-separated, AND logic).",
    ),
    # Collection filter
    collection_id: str | None = Query(
        None,
        description="Only include assets in this collection.",
    ),
) -> PaginatedAssets:
    """Return a paginated, searchable, filterable list of discovered assets."""
    try:
        result = asset_service.list_assets(
            dataset_id=dataset_id,
            q=q,
            limit=limit,
            offset=offset,
            exchange=exchange,
            currency=currency,
            country=country,
            sector=sector,
            industry=industry,
            tag_slugs=tag_slugs,
            collection_id=collection_id,
            sqlite_db_path=settings.sqlite_db_path,
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if "error" in result and result["error"] == "DATASET_NOT_FOUND":
        not_found = ErrorDetails(
            code="DATASET_NOT_FOUND",
            message=f"Dataset '{dataset_id}' is not registered.",
            details={"dataset_id": dataset_id},
        )
        raise HTTPException(status_code=404, detail=_error_response(not_found))

    return PaginatedAssets(**result)


@router.get(
    "/assets/{asset_id}/ohlcv",
    response_model=OHLCVResponse,
    summary="Get OHLCV data for an asset",
)
async def get_ohlcv_endpoint(
    asset_id: str,
    dataset_id: str = Query(
        "yfinance-eq-ohlcv",
        description="Dataset to query.",
    ),
    start_date: str | None = Query(
        None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Start date (inclusive, ISO YYYY-MM-DD).",
    ),
    end_date: str | None = Query(
        None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="End date (inclusive, ISO YYYY-MM-DD).",
    ),
    max_rows: int | None = Query(
        None,
        ge=1,
        le=100_000,
        description="Maximum row limit.",
    ),
) -> OHLCVResponse:
    """Return OHLCV bars for an asset with metadata."""
    try:
        result = ohlcv_service.get_ohlcv(
            asset_id=asset_id,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
            max_rows=max_rows,
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(
            status_code=_status_for_error(error),
            detail=_error_response(error),
        )

    return OHLCVResponse(**result)
