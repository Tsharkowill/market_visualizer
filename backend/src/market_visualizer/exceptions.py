"""Structured error handling foundation — never exposes internals."""

from fastapi import HTTPException, status
from pydantic import BaseModel


class ErrorDetails(BaseModel):
    """Machine-readable error envelope."""

    code: str
    message: str
    details: dict | list | None = None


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
