"""Data-access layer — read-only DuckDB adapters for market-data Parquet files.

Public API:
    - ``OHLCVBar``: typed internal result object (trading_date + OHLCV fields).
    - ``OHLCVQueryResult``: container with bars + snapshot/coverage metadata.
    - ``resolve_and_query_ohlcv()``: resolve asset → single snapshot → query DuckDB.
"""

from market_visualizer.data_access.models import OHLCVBar, OHLCVQueryResult
from market_visualizer.data_access.ohlcv import resolve_and_query_ohlcv

__all__ = ["OHLCVBar", "OHLCVQueryResult", "resolve_and_query_ohlcv"]
