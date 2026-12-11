"""Application service for OHLCV queries.

Wraps the data-access layer to return a serializable dict for the API response.

No FastAPI or HTTP objects — importable from any Python client.
"""

from datetime import date
from pathlib import Path

from market_visualizer.assets.registry import (
    lookup_asset,
    resolve_canonical_to_provider,
)
from market_visualizer.catalog.registry import get_dataset_definition
from market_visualizer.data_access.exceptions import (
    AssetNotFoundError,
    DataAccessError,
    InvalidDateRangeError,
)
from market_visualizer.data_access.ohlcv import (
    resolve_and_query_ohlcv,
)
from market_visualizer.settings import settings
from market_visualizer.storage.connection import connection_scope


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

    # Resolve canonical asset_id through the SQLite registry (if DB is initialized)
    asset_meta = None
    query_asset_id = asset_id
    if settings.sqlite_db_path and Path(settings.sqlite_db_path).exists():
        import sqlite3

        try:
            with connection_scope(settings.sqlite_db_path) as db_conn:
                asset_meta = lookup_asset(db_conn, asset_id)
                mapping = resolve_canonical_to_provider(db_conn, asset_id, dataset_id)
                if mapping is not None:
                    provider, provider_symbol, is_active = mapping
                    if not is_active:
                        raise AssetNotFoundError(asset_id, dataset_id)
                    query_asset_id = f"{provider}:{provider_symbol}"
        except sqlite3.OperationalError:
            # Tables may not be migrated in isolated unit tests that don't use SQLite
            pass

    # Execute query through data-access layer
    lake_root = settings.market_data_lake_path
    row_limit = max_rows if max_rows is not None else 20_000

    result = resolve_and_query_ohlcv(
        asset_id=query_asset_id,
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

    # Prefer registry metadata over derived suffix-based inference
    currency = None
    if asset_meta and asset_meta.currency:
        currency = asset_meta.currency
    else:
        currency = _currency_for(result.provider_symbol, ds_def.currency)

    primary_exchange = None
    if asset_meta and asset_meta.primary_exchange:
        primary_exchange = asset_meta.primary_exchange

    return {
        "asset_id": asset_id,
        "provider_symbol": result.provider_symbol,
        "dataset_id": dataset_id,
        "frequency": ds_def.frequency.value,
        "price_adjustment": ds_def.price_adjustment.value if ds_def.price_adjustment else None,
        "currency": currency,
        "primary_exchange": primary_exchange,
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


_CURRENCY_SUFFIX_MAP: dict[str, str] = {
    ".TO": "CAD",
    ".V": "CAD",
    ".L": "GBP",
    ".F": "EUR",
    ".DE": "EUR",
    ".AX": "AUD",
    ".JP": "JPY",
    ".N": "USD",
}


def _currency_for(provider_symbol: str, default: str | None) -> str | None:
    """Derive currency from a provider symbol suffix or fall back to the dataset default.

    Args:
        provider_symbol: Verbatim symbol (e.g. ``AAUC.TO``, ``AAPL``).
        default: Dataset-level default currency.

    Returns:
        Currency code or ``None``.
    """
    for suffix, currency in sorted(_CURRENCY_SUFFIX_MAP.items(), key=len, reverse=True):
        if provider_symbol.endswith(suffix):
            return currency
    return default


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
