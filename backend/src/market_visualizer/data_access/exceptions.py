"""Domain-specific exceptions for the data-access layer.

These are not HTTP exceptions — they are raised by query adapters and
caught upstream (application services → API routes → HTTP error envelope).
"""


class DataAccessError(Exception):
    """Base class for data-access domain errors."""

    def __init__(self, code: str, message: str, details: dict | list | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


class AssetNotFoundError(DataAccessError):
    """The asset_id could not be resolved to any known snapshot."""

    def __init__(self, asset_id: str) -> None:
        super().__init__(
            code="ASSET_NOT_FOUND",
            message=f"Asset not found: {asset_id}",
            details={"asset_id": asset_id},
        )


class InvalidDateRangeError(DataAccessError):
    """The provided start_date / end_date are invalid (inverted or empty)."""

    def __init__(self, start_date: str | None, end_date: str | None) -> None:
        if start_date and end_date:
            detail_msg = f"start_date ({start_date}) must not be after end_date ({end_date})."
        elif not start_date and not end_date:
            detail_msg = "Both start_date and end_date are required when specified together."
        else:
            detail_msg = "Both start_date and end_date must be provided together (or neither)."
        super().__init__(
            code="INVALID_DATE_RANGE",
            message=detail_msg,
            details={"start_date": start_date, "end_date": end_date},
        )


class SnapshotResolutionError(DataAccessError):
    """The asset exists but has no valid snapshot to query."""

    def __init__(self, asset_id: str, reason: str = "") -> None:
        detail_msg = f"No valid snapshot found for asset {asset_id}."
        if reason:
            detail_msg += f" Reason: {reason}."
        super().__init__(
            code="SNAPSHOT_RESOLUTION_ERROR",
            message=detail_msg,
            details={"asset_id": asset_id, "reason": reason},
        )
