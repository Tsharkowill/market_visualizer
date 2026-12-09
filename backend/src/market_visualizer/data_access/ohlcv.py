"""DuckDB read-only query adapter for OHLCV equity data.

Resolves an ``asset_id`` (e.g. ``yfinance:AAPL``) through the catalog
discovery to a **single validated Parquet snapshot path**, then executes
a safe parameterized DuckDB query against it.

Safe invariants:
- Never globs ``**/*.parquet`` — always resolves to one file.
- Derives trading dates with ``("Date" AT TIME ZONE 'America/New_York')::DATE``.
- Enforces a max row limit (default 20 000).
- Returns typed internal objects with coverage metadata.
- Source lake files remain unmodified (read-only access).
"""

import re
from datetime import date
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from market_visualizer.catalog.discovery import get_discovery_result, refresh_discovery
from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV
from market_visualizer.data_access.exceptions import (
    AssetNotFoundError,
    DataAccessError,
    InvalidDateRangeError,
    SnapshotResolutionError,
)
from market_visualizer.data_access.models import OHLCVBar, OHLCVQueryResult

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_MAX_ROW_LIMIT: int = 20_000

# Pattern to extract ticker from asset_id (``yfinance:{TICKER}``)
_ASSET_ID_PATTERN: re.Pattern[str] = re.compile(r"^yfinance:(.+)$")


def _extract_ticker(asset_id: str) -> str:
    """Extract the provider symbol from a namespaced asset_id.

    Raises ``AssetNotFoundError`` if the asset_id does not match the
    expected ``yfinance:{TICKER}`` pattern.
    """
    match = _ASSET_ID_PATTERN.match(asset_id)
    if match is None:
        raise AssetNotFoundError(asset_id)
    return match.group(1)


def _resolve_snapshot_path(
    asset_id: str,
    lake_root: str,
    dataset_id: str = YFINANCE_EQ_OHLCV.id,
) -> tuple[str, str, int]:
    """Resolve *asset_id* to a single validated snapshot Parquet path.

    Returns ``(parquet_path, snapshot_date, row_count)`` for the latest
    valid snapshot, or raises ``SnapshotResolutionError`` / ``AssetNotFoundError``.

    Discovery is run (cached) on first access so callers never need to
    supply raw paths.
    """
    ticker = _extract_ticker(asset_id)

    # Ensure discovery is populated
    refresh_discovery(dataset_id, lake_root=Path(lake_root))
    result = get_discovery_result(dataset_id)
    if result is None:
        raise SnapshotResolutionError(asset_id, "Discovery cache empty.")

    ticker_info = result.assets.get(asset_id)
    if ticker_info is not None:
        # Asset found and registered — may still have no valid snapshot
        snapshot = ticker_info.latest_valid_snapshot
        if snapshot is None:
            raise SnapshotResolutionError(
                asset_id,
                f"Ticker has no valid snapshot (status: {ticker_info.status.value}).",
            )
        return (snapshot.parquet_path, snapshot.snapshot_date, snapshot.row_count)

    # Asset not in discovery map. Check if the ticker directory exists.
    # If it does, the ticker exists but has no valid snapshots → SnapshotResolutionError.
    # If it doesn't, the ticker is unknown → AssetNotFoundError.
    relative_root = YFINANCE_EQ_OHLCV.relative_root
    if "{TICKER}" in relative_root:
        relative_root = relative_root.replace("{TICKER}", "")
    ticker_dir = Path(lake_root) / relative_root / ticker

    if ticker_dir.is_dir():
        raise SnapshotResolutionError(
            asset_id,
            "Ticker directory exists but no valid snapshot found.",
        )

    raise AssetNotFoundError(asset_id)


# ---------------------------------------------------------------------------
# DuckDB SQL template — safe, parameterized, no user-supplied identifiers
# ---------------------------------------------------------------------------

_OHLCV_QUERY_TEMPLATE = """\
SELECT
  {date_expr} AS trading_date,
  "Open" AS open,
  "High" AS high,
  "Low" AS low,
  "Close" AS close,
  "Volume" AS volume,
  COALESCE("Dividends", 0.0) AS dividends,
  COALESCE("Stock Splits", 0.0) AS stock_splits
FROM read_parquet($parquet_path)
{where_clause}
ORDER BY trading_date ASC
LIMIT $max_rows
"""

_OHLCV_WITH_DATE_FILTER = """\
WHERE {date_expr} BETWEEN $start_date AND $end_date
"""


_TZ_AWARE_DATE_EXPR = "(\"Date\" AT TIME ZONE 'America/New_York')::DATE"
_PLAIN_DATE_EXPR = '"Date"::DATE'


def _trading_date_expr(parquet_path: str) -> str:
    """Pick the trading-date SQL expression from the file's ``Date`` type.

    - tz-aware timestamps (legacy lake): convert to exchange-local date.
    - plain ``DATE`` / naive timestamps (current lake): already the trading date.
    """
    date_type = pq.read_schema(parquet_path).field("Date").type
    if pa.types.is_timestamp(date_type) and date_type.tz is not None:
        return _TZ_AWARE_DATE_EXPR
    return _PLAIN_DATE_EXPR


def _validate_iso_date(date_str: str) -> date:
    """Validate that *date_str* is a well-formed ISO ``YYYY-MM-DD`` date.

    Returns a ``datetime.date`` object. Raises ``InvalidDateRangeError``
    if the string is malformed.
    """
    pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    if not pattern.match(date_str):
        raise InvalidDateRangeError(date_str, None)
    try:
        return date.fromisoformat(date_str)
    except ValueError as exc:
        raise InvalidDateRangeError(date_str, None) from exc


def resolve_and_query_ohlcv(
    asset_id: str,
    lake_root: str,
    start_date: str | None = None,
    end_date: str | None = None,
    max_row_limit: int = DEFAULT_MAX_ROW_LIMIT,
    dataset_id: str = YFINANCE_EQ_OHLCV.id,
) -> OHLCVQueryResult:
    """Resolve an asset to a single snapshot and query OHLCV data via DuckDB.

    This is the **only** public entry point for OHLCV reads through
    DuckDB. It handles asset resolution, date validation, query execution,
    and result construction.

    Args:
        asset_id: Deterministic namespaced asset ID (e.g. ``yfinance:AAPL``).
        lake_root: Read-only path to the market-data lake.
        start_date: Optional ISO ``YYYY-MM-DD`` start date (inclusive).
        end_date: Optional ISO ``YYYY-MM-DD`` end date (inclusive).
        max_row_limit: Maximum rows to return (default 20 000).
        dataset_id: Catalog dataset ID to discover against.

    Returns:
        ``OHLCVQueryResult`` with bars ordered ascending by ``trading_date``
        and coverage/snapshot metadata.

    Raises:
        AssetNotFoundError: asset_id is unknown or not registered.
        InvalidDateRangeError: start_date > end_date or malformed dates.
        SnapshotResolutionError: no valid snapshot found for the asset.
        DataAccessError: underlying DuckDB or I/O error.
    """
    if max_row_limit <= 0:
        max_row_limit = DEFAULT_MAX_ROW_LIMIT

    # --- Validate date range ---
    if start_date is not None and end_date is not None:
        start = _validate_iso_date(start_date)
        end = _validate_iso_date(end_date)
        if start > end:
            raise InvalidDateRangeError(start_date, end_date)
    elif start_date is not None or end_date is not None:
        raise InvalidDateRangeError(start_date, end_date)

    # --- Resolve snapshot ---
    parquet_path, snapshot_date, total_rows = _resolve_snapshot_path(
        asset_id, lake_root, dataset_id
    )

    # --- Determine if we have a date filter ---
    has_date_filter = start_date is not None and end_date is not None
    try:
        date_expr = _trading_date_expr(parquet_path)
    except (OSError, pa.ArrowException, KeyError) as exc:
        raise DataAccessError(
            code="PARQUET_READ_ERROR",
            message=f"Could not read Parquet schema for asset {asset_id}.",
            details={"asset_id": asset_id},
        ) from exc
    where_clause = _OHLCV_WITH_DATE_FILTER.format(date_expr=date_expr) if has_date_filter else ""

    # --- Execute query ---
    try:
        conn = duckdb.connect()
        try:
            # Use absolute path for DuckDB (safe — resolved by this module, not caller)
            abs_path = str(__import__("pathlib").Path(parquet_path).resolve())

            if has_date_filter:
                sql = _OHLCV_QUERY_TEMPLATE.format(date_expr=date_expr, where_clause=where_clause)
                rows = conn.execute(
                    sql,
                    parameters={
                        "parquet_path": abs_path,
                        "start_date": start,
                        "end_date": end,
                        "max_rows": max_row_limit,
                    },
                ).fetchall()
            else:
                sql = _OHLCV_QUERY_TEMPLATE.format(date_expr=date_expr, where_clause="")
                rows = conn.execute(
                    sql,
                    parameters={"parquet_path": abs_path, "max_rows": max_row_limit},
                ).fetchall()
        finally:
            conn.close()
    except duckdb.Error as exc:
        raise DataAccessError(
            code="DUCKDB_ERROR",
            message=f"DuckDB query failed for asset {asset_id}: {exc}",
            details={"asset_id": asset_id},
        ) from exc

    # --- Convert to typed bars ---
    bars: list[OHLCVBar] = []
    for row in rows:
        bar = OHLCVBar(
            trading_date=row[0].isoformat() if row[0] is not None else "",
            open=float(row[1]) if row[1] is not None else 0.0,
            high=float(row[2]) if row[2] is not None else 0.0,
            low=float(row[3]) if row[3] is not None else 0.0,
            close=float(row[4]) if row[4] is not None else 0.0,
            volume=int(row[5]) if row[5] is not None else 0,
            dividends=float(row[6]) if row[6] is not None else 0.0,
            stock_splits=float(row[7]) if row[7] is not None else 0.0,
        )
        bars.append(bar)

    # --- Build metadata ---
    coverage_start = bars[0].trading_date if bars else None
    coverage_end = bars[-1].trading_date if bars else None

    # Resolve provider_symbol from asset_id for metadata
    provider_symbol = _extract_ticker(asset_id)

    return OHLCVQueryResult(
        bars=bars,
        asset_id=asset_id,
        provider_symbol=provider_symbol,
        snapshot_path=parquet_path,
        snapshot_date=snapshot_date,
        total_rows_in_snapshot=total_rows,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        max_row_limit=max_row_limit,
    )
