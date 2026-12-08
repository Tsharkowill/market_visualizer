"""Application service for asset listing and search.

Orchestrates catalog discovery to answer:
- Which assets exist for a dataset?
- Which assets match a search query (paginated)?

No FastAPI or HTTP objects — importable from any Python client.
"""

from market_visualizer.catalog.discovery import ensure_discovery, get_discovery_result
from market_visualizer.catalog.registry import get_dataset_definition


def list_assets(
    dataset_id: str = "yfinance-eq-ohlcv",
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """Return a paginated, searchable list of discovered assets.

    Args:
        dataset_id: The dataset to list assets for (default: ``yfinance-eq-ohlcv``).
        q: Optional search query — filters by ``provider_symbol`` (case-insensitive substring).
        limit: Maximum assets to return (default 100).
        offset: Number of assets to skip (default 0).

    Returns:
        A dict with ``assets`` (list of asset dicts) and ``pagination`` metadata.
    """
    # Validate dataset exists
    ds_def = get_dataset_definition(dataset_id)
    if ds_def is None:
        return {
            "assets": [],
            "pagination": {"total": 0, "limit": limit, "offset": offset, "has_more": False},
            "error": "DATASET_NOT_FOUND",
        }

    # Ensure discovery is populated
    ensure_discovery(dataset_id)
    discovery = get_discovery_result(dataset_id)
    if discovery is None:
        return {
            "assets": [],
            "pagination": {"total": 0, "limit": limit, "offset": offset, "has_more": False},
        }

    # Build the asset list from discovery
    all_assets = []
    for asset_id, ticker_info in discovery.assets.items():
        all_assets.append(
            {
                "asset_id": ticker_info.asset_id,
                "provider_symbol": ticker_info.provider_symbol,
                "dataset_id": dataset_id,
                "latest_snapshot_date": (
                    ticker_info.latest_valid_snapshot.snapshot_date
                    if ticker_info.latest_valid_snapshot
                    else None
                ),
                "latest_snapshot_row_count": (
                    ticker_info.latest_valid_snapshot.row_count
                    if ticker_info.latest_valid_snapshot
                    else 0
                ),
            }
        )

    # Apply search filter (case-insensitive substring match on provider_symbol)
    if q:
        q_lower = q.lower()
        all_assets = [a for a in all_assets if q_lower in a["provider_symbol"].lower()]

    total = len(all_assets)

    # Apply pagination
    paginated = all_assets[offset : offset + limit]
    has_more = (offset + limit) < total

    return {
        "assets": paginated,
        "pagination": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
        },
    }
