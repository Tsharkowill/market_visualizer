"""Canonical asset registry (MV-012).

Provides SQLite-backed canonical asset identity, provider symbol mappings,
and idempotent upsert from catalog discovery results.
"""

from market_visualizer.assets.models import AssetInfo, AssetProviderMapping
from market_visualizer.assets.registry import (
    get_all_assets,
    lookup_asset,
    lookup_by_provider,
    sync_from_discovery,
)

__all__ = [
    "AssetInfo",
    "AssetProviderMapping",
    "get_all_assets",
    "lookup_asset",
    "lookup_by_provider",
    "sync_from_discovery",
]
