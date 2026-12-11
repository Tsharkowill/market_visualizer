"""API routes for analytics / indicators (MV-015, MV-018).

Thin route layer — validates requests, calls application service, maps
responses/errors. Never puts analytical logic in the route.

Endpoints:
- POST /api/v1/analytics/indicators  — compute SMA/EMA overlays for an asset
"""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field

from market_visualizer.api.schemas import OHLCVResponse
from market_visualizer.application.analytics_service import compute_ohlcv_indicators
from market_visualizer.exceptions import ErrorDetails, map_error, status_for_error

router = APIRouter(prefix="/api/v1", tags=["analytics"])


class OHLCVIndicatorResponse(OHLCVResponse):
    """OHLCV response extended with aligned indicator overlay series."""

    overlays: dict[str, list[float | None]] = Field(
        default_factory=dict,
        description="Map of overlay key (e.g. 'sma_20', 'ema_50') to aligned values.",
    )


def _error_response(error: ErrorDetails) -> dict:
    """Build the standard error envelope."""
    return {"error": error.model_dump()}


@router.post(
    "/analytics/indicators",
    response_model=OHLCVIndicatorResponse,
    summary="Compute indicators (SMA/EMA) for an asset",
)
async def indicators_endpoint(
    asset_id: str = Query(..., description="Canonical asset ID (e.g. yfinance:AAPL)."),
    dataset_id: str = Query("yfinance-eq-ohlcv", description="Dataset ID."),
    start_date: str | None = Query(None, description="Start date (YYYY-MM-DD)."),
    end_date: str | None = Query(None, description="End date (YYYY-MM-DD)."),
    overlays: str = Query(
        ...,
        description='JSON array of overlay specs: [{"type": "sma"|"ema", "window": int}].',
    ),
) -> OHLCVIndicatorResponse:
    """Compute SMA/EMA overlays for a given asset and date range.

    Returns the OHLCV bars plus computed overlay values aligned to the same dates.
    """
    try:
        parsed: Any = json.loads(overlays)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=f"Malformed JSON in overlays: {exc}",
                )
            ),
        )

    if not isinstance(parsed, list):
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message="overlays must be a JSON array of overlay specs.",
                )
            ),
        )

    overlay_specs: list[dict[str, Any]] = []
    for spec in parsed:
        if not isinstance(spec, dict):
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message="Each overlay spec must be a JSON object.",
                    )
                ),
            )
        overlay_type = spec.get("type")
        if overlay_type not in ("sma", "ema"):
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message=(
                            f"Unsupported overlay type: {overlay_type!r}. Must be 'sma' or 'ema'."
                        ),
                    )
                ),
            )
        window = spec.get("window")
        if isinstance(window, bool) or not isinstance(window, int) or window < 1:
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message=f"Overlay window must be a positive integer, got: {window}.",
                    )
                ),
            )
        overlay_specs.append({"type": overlay_type, "window": window})

    try:
        result = compute_ohlcv_indicators(
            asset_id=asset_id,
            overlay_specs=overlay_specs,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(
            status_code=status_for_error(error),
            detail=_error_response(error),
        )

    return OHLCVIndicatorResponse(**result)
