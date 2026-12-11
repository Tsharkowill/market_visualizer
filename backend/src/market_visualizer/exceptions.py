"""Structured error handling foundation — never exposes internals."""

from fastapi import HTTPException, status
from pydantic import BaseModel


class ErrorDetails(BaseModel):
    """Machine-readable error envelope payload."""

    code: str
    message: str
    details: dict | list | None = None


class ErrorEnvelope(BaseModel):
    """Standard /api/v1 error envelope."""

    error: ErrorDetails


def status_for_error(error: ErrorDetails) -> int:
    """Map an application ErrorDetails code to an HTTP status code."""
    code = error.code
    if code in (
        "ASSET_NOT_FOUND",
        "DATASET_NOT_FOUND",
        "NOT_FOUND",
        "SNAPSHOT_RESOLUTION_ERROR",
    ):
        return 404
    if code in ("BAD_REQUEST", "INVALID_ASSET_ID"):
        return 400
    if code in ("CONFLICT",):
        return 409
    if code in ("INVALID_DATE_RANGE", "VALIDATION_ERROR", "INVALID_CONFIG"):
        return 422
    if code in ("LAKE_UNAVAILABLE", "DATA_ACCESS_ERROR"):
        return 503
    return 500


def raise_not_found(resource: str, identifier: str) -> None:
    """Raise a 404 HTTPException with a safe message."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=ErrorDetails(
            code="NOT_FOUND",
            message=f"{resource} not found: {identifier}",
        ).model_dump(),
    )


def raise_bad_request(message: str) -> None:
    """Raise a 400 HTTPException with a safe message."""
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=ErrorDetails(
            code="BAD_REQUEST",
            message=message,
        ).model_dump(),
    )


def map_error(exc: Exception) -> ErrorDetails:
    """Map an application exception to a safe error envelope.

    Domain-level exceptions (from ``data_access/exceptions``) get a specific
    HTTP status code.  Unknown errors default to 500 with a safe message.

    Never leaks: host paths, SQL, stack traces, or raw exception args.
    """
    from market_visualizer.data_access.exceptions import (
        AssetNotFoundError,
        DataAccessError,
        InvalidDateRangeError,
        SnapshotResolutionError,
    )

    if isinstance(exc, InvalidDateRangeError):
        return ErrorDetails(
            code="INVALID_DATE_RANGE",
            message="The provided date range is invalid. "
            "Ensure start_date ≤ end_date and both are in ISO YYYY-MM-DD format.",
        )
    if isinstance(exc, AssetNotFoundError):
        return ErrorDetails(
            code="ASSET_NOT_FOUND",
            message=str(exc),
            details=exc.details,
        )
    if isinstance(exc, SnapshotResolutionError):
        return ErrorDetails(
            code="SNAPSHOT_RESOLUTION_ERROR",
            message=str(exc),
            details=exc.details,
        )
    if isinstance(exc, DataAccessError):
        code = getattr(exc, "code", "DATA_ACCESS_ERROR")
        safe_message = "Failed to query market data." if code == "DUCKDB_ERROR" else str(exc)
        return ErrorDetails(
            code=code,
            message=safe_message,
            details=getattr(exc, "details", None),
        )
    # Catch-all — never expose internals
    return ErrorDetails(
        code="INTERNAL_ERROR",
        message="An unexpected error occurred.",
    )
