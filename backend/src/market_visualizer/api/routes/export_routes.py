"""Bounded data export endpoints (MV-019).

- GET /api/v1/assets/{asset_id}/ohlcv/export
- GET /api/v1/comparison/export

Thin route layer: validates the request, calls ``application.export_service``,
and maps errors to the standard envelope.
"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from market_visualizer.application import export_service
from market_visualizer.application.export_service import ExportResult, ExportValidationError
from market_visualizer.exceptions import ErrorDetails, map_error

router = APIRouter(prefix="/api/v1", tags=["export"])

_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
_FORMAT_PATTERN = "^(csv|parquet)$"


def _fail(status_code: int, error: ErrorDetails) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"error": error.model_dump()})


def _map_exception(exc: Exception) -> HTTPException:
    from market_visualizer.api.routes.assets_routes import _status_for_error

    if isinstance(exc, ExportValidationError):
        return _fail(
            422,
            ErrorDetails(code="VALIDATION_ERROR", message=str(exc), details=exc.details),
        )
    if isinstance(exc, ValueError):
        # Comparison-engine input errors (e.g. incompatible series).
        return _fail(400, ErrorDetails(code="INVALID_COMPARISON", message=str(exc)))
    error = map_error(exc)
    return _fail(_status_for_error(error), error)


def _to_response(result: ExportResult) -> Response:
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{result.filename}"',
            "X-MV-Dataset-Id": result.dataset_id,
            "X-MV-Row-Count": str(result.row_count),
            "X-MV-Truncated": "true" if result.truncated else "false",
        },
    )


@router.get(
    "/assets/{asset_id}/ohlcv/export",
    summary="Export bounded OHLCV (optional indicators) as CSV or Parquet",
    response_class=Response,
)
def export_ohlcv_endpoint(
    asset_id: str,
    format: str = Query("csv", pattern=_FORMAT_PATTERN, description="'csv' or 'parquet'."),
    dataset_id: str = Query("yfinance-eq-ohlcv", description="Dataset to query."),
    start_date: str | None = Query(None, pattern=_DATE_PATTERN),
    end_date: str | None = Query(None, pattern=_DATE_PATTERN),
    max_rows: int | None = Query(
        None, description=f"Row bound (1..{export_service.MAX_EXPORT_ROWS})."
    ),
    indicators: str | None = Query(
        None,
        description="Comma-separated, e.g. 'sma:20,ema:50,rsi:14,volatility:20,returns,drawdown'.",
    ),
) -> Response:
    """Download bounded OHLCV for one asset, with optional indicator columns."""
    try:
        result = export_service.export_ohlcv(
            asset_id=asset_id,
            fmt=format,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
            max_rows=max_rows,
            indicators=indicators,
        )
    except Exception as exc:
        raise _map_exception(exc) from exc
    return _to_response(result)


@router.get(
    "/comparison/export",
    summary="Export a bounded cross-asset comparison as CSV or Parquet",
    response_class=Response,
)
def export_comparison_endpoint(
    asset_ids: list[str] | None = Query(
        None, description=f"Repeat for each asset (2..{export_service.MAX_EXPORT_ASSETS})."
    ),
    format: str = Query("csv", pattern=_FORMAT_PATTERN, description="'csv' or 'parquet'."),
    dataset_id: str = Query("yfinance-eq-ohlcv", description="Dataset to query."),
    start_date: str | None = Query(None, pattern=_DATE_PATTERN),
    end_date: str | None = Query(None, pattern=_DATE_PATTERN),
    alignment: str = Query("inner", description="'inner' or 'outer_null'."),
    normalization: str = Query(
        "base_100", description="'base_100', 'cumulative_return', or 'raw'."
    ),
    max_rows: int | None = Query(
        None, description=f"Per-asset row bound (1..{export_service.MAX_EXPORT_ROWS})."
    ),
) -> Response:
    """Download a tidy long-format comparison for 2-10 assets."""
    try:
        result = export_service.export_comparison(
            asset_ids=asset_ids or [],
            fmt=format,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
            alignment=alignment,
            normalization=normalization,
            max_rows=max_rows,
        )
    except Exception as exc:
        raise _map_exception(exc) from exc
    return _to_response(result)
