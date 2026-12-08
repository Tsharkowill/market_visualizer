"""Dataset list and detail endpoints.

- GET /api/v1/datasets
- GET /api/v1/datasets/{dataset_id}
"""

from fastapi import APIRouter, HTTPException

from market_visualizer.api.schemas import (
    DatasetDetail,
    DatasetSummary,
)
from market_visualizer.application import catalog_service
from market_visualizer.exceptions import ErrorDetails, map_error

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


def _error_response(error: ErrorDetails, status_code: int = 500) -> dict:
    """Build the standard error envelope for HTTPException detail."""
    return {"error": error.model_dump()}


@router.get("", response_model=list[DatasetSummary], summary="List all datasets")
async def list_datasets_endpoint() -> list[DatasetSummary]:
    """Return a summary of all registered datasets with availability."""
    try:
        datasets = catalog_service.list_datasets()
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return [DatasetSummary(**ds) for ds in datasets]


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetail,
    summary="Get dataset detail",
)
async def get_dataset_detail_endpoint(dataset_id: str) -> DatasetDetail:
    """Return full metadata and discovery summary for a dataset."""
    try:
        detail = catalog_service.get_dataset_detail(dataset_id)
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if detail is None:
        not_found = ErrorDetails(
            code="DATASET_NOT_FOUND",
            message=f"Dataset '{dataset_id}' is not registered.",
            details={"dataset_id": dataset_id},
        )
        raise HTTPException(status_code=404, detail=_error_response(not_found))

    return DatasetDetail(**detail)
