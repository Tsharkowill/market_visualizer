"""Application services — use-case coordination.

These are pure-Python service functions called by FastAPI routes and
reusable by other Python clients (e.g. scripts, notebooks).

Dependency direction: application → catalog / data_access / assets
"""

from market_visualizer.application.asset_service import (
    list_assets,
)
from market_visualizer.application.catalog_service import (
    get_dataset_detail,
    list_datasets,
)
from market_visualizer.application.ohlcv_service import (
    get_ohlcv,
)

__all__ = [
    "list_datasets",
    "get_dataset_detail",
    "list_assets",
    "get_ohlcv",
]
