"""Application service for OHLCV queries.

Wraps the data-access layer to return a serializable dict for the API response.

No FastAPI or HTTP objects — importable from any Python client.
"""

from datetime import date

from market_visualizer.catalog.registry import get_dataset_definition
from market_visualizer.data_access.exceptions import (
    DataAccessError,
    InvalidDateRangeError,
)
from market_visualizer.data_access.ohlcv import (
    resolve_and_query_ohlcv,
)
from market_visualizer.settings import settings


def _currency_for(provider_symbol: str, dataset_currency: str | None) -> str | None:
    """Currency only when unambiguous: ``.TO`` is CAD, suffix-less is the dataset default."""
    if provider_symbol.endswith(".TO"):
        return "CAD"
    if "." in provider_symbol:
        return None
    return dataset_currency


def get_ohlcv(
    asset_id: str,
    dataset_id: str = "yfinance-eq-ohlcv",
    start_date: str | None = None,
    end_date: str | None = None,
    max_rows: int | None = None,
) -> dict:
    """Return OHLCV bars for an asset with metadata.

    Args:
        asset_id: Canonical asset identifier (e.g. ``yfinance:AAPL``).
        dataset_id: Dataset to query (default: ``yfinance-eq-ohlcv``).
        start_date: Optional ISO ``YYYY-MM-DD`` start (inclusive).
        end_date: Optional ISO ``YYYY-MM-DD`` end (inclusive).
        max_rows: Optional max row limit (defaults to 20,000).

    Returns:
        A dict with ``asset_id``, ``bars``, ``coverage``, and metadata.

    Raises:
        DataAccessError: If asset not found, date range invalid, etc.
    """
    # Validate dataset exists
    ds_def = get_dataset_definition(dataset_id)
    if ds_def is None:
        raise DataAccessError(
            code="DATASET_NOT_FOUND",
            message=f"Dataset '{dataset_id}' is not registered.",
            details={"dataset_id": dataset_id},
        )

    # Validate date range
    if start_date is not None and end_date is not None:
        try:
            _validate_date_range(start_date, end_date)
        except ValueError as exc:
            raise InvalidDateRangeError(start_date, end_date) from exc
    elif start_date is not None or end_date is not None:
        raise InvalidDateRangeError(start_date, end_date)

    # Execute query through data-access layer
    lake_root = settings.market_data_lake_path
    row_limit = max_rows if max_rows is not None else 20_000

    result = resolve_and_query_ohlcv(
        asset_id=asset_id,
        lake_root=lake_root,
        start_date=start_date,
        end_date=end_date,
        max_row_limit=row_limit,
        dataset_id=dataset_id,
    )

    # Build serializable response
    bars = [
        {
            "trading_date": bar.trading_date,
            "open": bar.open,
            "high": bar.high,
            "low": bar.low,
            "close": bar.close,
            "volume": bar.volume,
            "dividends": bar.dividends,
            "stock_splits": bar.stock_splits,
        }
        for bar in result.bars
    ]

    return {
        "asset_id": result.asset_id,
        "provider_symbol": result.provider_symbol,
        "dataset_id": dataset_id,
        "frequency": ds_def.frequency.value,
        "price_adjustment": ds_def.price_adjustment.value if ds_def.price_adjustment else None,
        "currency": _currency_for(result.provider_symbol, ds_def.currency),
        "exchange_timezone": ds_def.date_semantics.timezone,
        "bars": bars,
        "coverage": {
            "row_count": len(result.bars),
            "coverage_start": result.coverage_start,
            "coverage_end": result.coverage_end,
            "snapshot_date": result.snapshot_date,
            "truncated": len(result.bars) >= result.max_row_limit if result.max_row_limit else None,
        },
    }


def _validate_date_range(start_date: str, end_date: str) -> tuple[date, date]:
    """Validate and parse a date range string.

    Returns (start_date, end_date) as date objects.
    Raises ValueError if malformed or inverted.
    """
    import re

    pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    if not pattern.match(start_date) or not pattern.match(end_date):
        raise ValueError("Dates must be in ISO YYYY-MM-DD format.")

    from datetime import date as _date

    start = _date.fromisoformat(start_date)
    end = _date.fromisoformat(end_date)

    if start > end:
        raise ValueError(f"start_date ({start_date}) must not be after end_date ({end_date}).")

    return start, end
