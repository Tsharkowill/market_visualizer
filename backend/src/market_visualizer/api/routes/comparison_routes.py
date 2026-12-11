"""FastAPI routes for the cross-asset comparison endpoint (MV-016).

Thin route layer — validates requests, calls application service, maps
responses/errors. Never puts analytics logic in the route.
"""

from fastapi import APIRouter, HTTPException

from market_visualizer.api.schemas import ErrorDetail
from market_visualizer.api.schemas.comparison_schemas import (
    ComparisonRequest,
    ComparisonResponse,
    ComparisonWarningSchema,
    CorrelationMatrixSchema,
    NormalizedSeriesSchema,
    RollingCorrelationSchema,
)
from market_visualizer.application.comparison_service import (
    compare_assets_service,
)
from market_visualizer.exceptions import ErrorEnvelope

router = APIRouter(prefix="/api/v1", tags=["comparison"])


@router.post(
    "/comparison",
    response_model=ComparisonResponse,
    responses={
        400: {"model": ErrorEnvelope, "description": "Bad request (invalid input)."},
        422: {"model": ErrorEnvelope, "description": "Validation error (malformed series)."},
    },
    summary="Compare multiple assets on aligned daily calendars",
    description=(
        "Compare 2–10 assets using calendar alignment (inner or outer_null), "
        "normalization (base_100, cumulative_return, or raw), and pairwise "
        "Pearson return correlation. "
        "Supports optional rolling correlation window."
    ),
)
def compare_assets_endpoint(request: ComparisonRequest) -> ComparisonResponse:
    """Compare multiple assets on aligned daily calendars.

    - Accepts 2-10 assets with daily price series
    - Aligns by trading date (inner intersection or outer union with nulls)
    - Normalizes using base_100 (default), cumulative_return, or raw
    - Computes pairwise Pearson return correlation
    - Supports optional rolling correlation window
    - Emits structured warnings for mixed currencies, partial overlaps, etc.
    """
    try:
        result = compare_assets_service(
            series=[s.model_dump() for s in request.series],
            alignment=request.alignment,
            normalization=request.normalization,
            start_date=request.start_date,
            end_date=request.end_date,
            rolling_correlation_window=request.rolling_correlation_window,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=ErrorDetail(
                code="VALIDATION_ERROR",
                message=str(exc),
            ).model_dump(),
        ) from exc

    # Build response from serializable dict
    series_data = [NormalizedSeriesSchema(**s) for s in result["series_data"]]

    corr_matrix = None
    if result["correlation_matrix"]:
        corr_matrix = CorrelationMatrixSchema(**result["correlation_matrix"])

    rolling_corr = None
    if result["rolling_correlation"]:
        rolling_corr = RollingCorrelationSchema(**result["rolling_correlation"])

    warnings = [ComparisonWarningSchema(**w) for w in result.get("warnings", [])]

    return ComparisonResponse(
        series_data=series_data,
        correlation_matrix=corr_matrix,
        rolling_correlation=rolling_corr,
        warnings=warnings,
        metadata_map=result.get("metadata_map", {}),
        alignment=result["alignment"],
        normalization=result["normalization"],
    )
