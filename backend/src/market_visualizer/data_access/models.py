"""Typed internal result models for data-access queries.

These are application-domain objects — not HTTP response models — and
represent the canonical shape of query results returned to the
application layer.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class OHLCVBar:
    """A single daily OHLCV bar with exchange-local trading date.

    Attributes:
        trading_date: Exchange-local trading date as ISO ``YYYY-MM-DD``.
        open: Opening price.
        high: Highest price during the bar.
        low: Lowest price during the bar.
        close: Closing price.
        volume: Number of shares traded.
        dividends: Dividend amount per share (usually 0.0).
        stock_splits: Stock split ratio (usually 0.0).
    """

    trading_date: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    dividends: float = 0.0
    stock_splits: float = 0.0


@dataclass(frozen=True, slots=True)
class OHLCVQueryResult:
    """Result container for an OHLCV query with metadata.

    Attributes:
        bars: List of ``OHLCVBar`` objects ordered ascending by ``trading_date``.
        asset_id: The resolved asset identifier.
        provider_symbol: Verbatim provider symbol (e.g. ``AAPL``, ``AAPL.TO``).
        snapshot_path: The resolved Parquet file path that was queried.
        snapshot_date: Ingestion date of the snapshot used.
        total_rows_in_snapshot: Total rows in the resolved snapshot (before filtering).
        coverage_start: Earliest ``trading_date`` in the returned bars.
        coverage_end: Latest ``trading_date`` in the returned bars.
        max_row_limit: Enforced row limit (``None`` if unlimited).
    """

    bars: list[OHLCVBar]
    asset_id: str
    provider_symbol: str
    snapshot_path: str
    snapshot_date: str
    total_rows_in_snapshot: int
    coverage_start: str | None = None
    coverage_end: str | None = None
    max_row_limit: int | None = None
