"""API routes for analytics / indicators (MV-015, MV-018).

Thin route layer — validates requests, calls application service, maps
responses/errors. Never puts analytical logic in the route.

Endpoints:
- POST /api/v1/analytics/indicators  — compute SMA/EMA overlays for an asset
"""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from market_visualizer.analytics.indicators import ema, sma
from market_visualizer.analytics.models import PriceObservation
from market_visualizer.application.ohlcv_service import get_ohlcv
from market_visualizer.exceptions import ErrorDetails, map_error
from market_visualizer.settings import settings
from market_visualizer.workspaces.models import DatePreset, OverlayType

router = APIRouter(prefix="/api/v1", tags=["analytics"])


def _error_response(error: ErrorDetails, status_code: int = 500) -> dict:
    """Build the standard error envelope."""
    return {"error": error.model_dump()}


def _build_observations(
    bars: list[dict[str, Any]],
) -> list[PriceObservation]:
    """Build PriceObservation list from OHLCV bars."""
    return [
        PriceObservation(trading_date=bar["trading_date"], close=bar["close"])
        for bar in bars
    ]


@router.post(
    "/analytics/indicators",
    response_model=dict,
    summary="Compute indicators (SMA/EMA) for an asset",
)
async def indicators_endpoint(
    asset_id: str = Query(..., description="Canonical asset ID (e.g. yfinance:AAPL)."),
    dataset_id: str = Query("yfinance-eq-ohlcv", description="Dataset ID."),
    start_date: str | None = Query(None, description="Start date (YYYY-MM-DD)."),
    end_date: str | None = Query(None, description="End date (YYYY-MM-DD)."),
    overlays: str = Query(
        ...,
        description="JSON array of overlay specs: [{\"type\": \"sma\"|\"ema\", \"window\": int}].",
    ),
):
    """Compute SMA/EMA overlays for a given asset and date range.

    Returns the OHLCV bars plus computed overlay values aligned to the same dates.
    """
    # Parse overlay specs
    try:
        overlay_specs: list[dict[str, Any]] = json.loads(overlays)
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

    # Validate overlay specs
    for spec in overlay_specs:
        if spec.get("type") not in ("sma", "ema"):
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message=f"Unsupported overlay type: {spec.get('type')!r}. Must be 'sma' or 'ema'.",
                    )
                ),
            )
        window = spec.get("window")
        if not isinstance(window, int) or window < 1:
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message=f"Overlay window must be a positive integer, got: {window}.",
                    )
                ),
            )

    # Fetch OHLCV data
    try:
        ohlcv_result = get_ohlcv(
            asset_id=asset_id,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    bars = ohlcv_result["bars"]
    if not bars:
        return {
            **ohlcv_result,
            "overlays": {},
        }

    # Build PriceObservations
    observations = _build_observations(bars)

    # Compute overlays
    overlay_values: dict[str, list[float | None]] = {}
    for spec in overlay_specs:
        overlay_type = OverlayType(spec["type"])
        window = spec["window"]

        if overlay_type == OverlayType.SMA:
            result = sma(observations, window=window)
            key = f"sma_{window}"
        elif overlay_type == OverlayType.EMA:
            result = ema(observations, window=window)
            key = f"ema_{window}"
        else:
            continue

        overlay_values[key] = result.values

    return {
        **ohlcv_result,
        "overlays": overlay_values,
    }
