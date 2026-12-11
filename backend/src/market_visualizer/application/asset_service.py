"""Application service for asset listing and search.

Orchestrates catalog discovery to answer:
- Which assets exist for a dataset?
- Which assets match a search query (paginated)?

No FastAPI or HTTP objects — importable from any Python client.
"""

from market_visualizer.catalog.discovery import ensure_discovery, get_discovery_result
from market_visualizer.catalog.registry import get_dataset_definition
from market_visualizer.data_access.exceptions import DataAccessError
from market_visualizer.storage.connection import connection_scope


def list_assets(
    dataset_id: str = "yfinance-eq-ohlcv",
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
    exchange: str | None = None,
    currency: str | None = None,
    country: str | None = None,
    sector: str | None = None,
    industry: str | None = None,
    tag_slugs: str | None = None,
    collection_id: str | None = None,
    sqlite_db_path: str | None = None,
) -> dict:
    """Return a paginated, searchable list of discovered assets.

    Args:
        dataset_id: The dataset to list assets for (default: ``yfinance-eq-ohlcv``).
        q: Optional search query — filters by ``provider_symbol`` (case-insensitive substring).
        limit: Maximum assets to return (default 50, max 200).
        offset: Number of assets to skip (default 0).
        exchange: Filter by provider classification scheme ``primary_exchange``.
        currency: Filter by provider classification scheme ``currency``.
        country: Filter by provider classification scheme ``country``.
        sector: Pass-through for future ``sector`` scheme support.
        industry: Pass-through for future ``industry`` scheme support.
        tag_slugs: Comma-separated tag slugs to filter by (AND logic — asset must have all).
        collection_id: Only include assets that belong to this collection.
        sqlite_db_path: Path to the SQLite metadata database (for classification/tag/collection
                        filtering). Required when any of ``exchange``, ``currency``, ``country``,
                        ``tag_slugs``, or ``collection_id`` is provided.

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

    # --- Step 1: Identify candidate asset_ids from discovery ---
    candidate_ids: set[str] = set()
    for asset_id, ticker_info in discovery.assets.items():
        candidate_ids.add(ticker_info.asset_id)

    # --- Step 2: Apply database-backed filters (classification, tag, collection) ---
    needs_db = any(
        v is not None
        for v in [exchange, currency, country, sector, industry, tag_slugs, collection_id]
    )

    collection_positions: dict[str, int] | None = None

    if needs_db and sqlite_db_path:
        try:
            with connection_scope(sqlite_db_path) as conn:
                # --- Classification filters ---
                filters: list[str] = []
                params: list = []

                if exchange:
                    filters.append(
                        "(scheme = 'exchange' OR scheme = 'primary_exchange') AND value = ?"
                    )
                    params.append(exchange)
                if currency:
                    filters.append("scheme = 'currency' AND value = ?")
                    params.append(currency)
                if country:
                    filters.append("scheme = 'country' AND value = ?")
                    params.append(country)
                if sector:
                    filters.append("scheme = 'sector' AND value = ?")
                    params.append(sector)
                if industry:
                    filters.append("scheme = 'industry' AND value = ?")
                    params.append(industry)

                if filters:
                    base_select = "SELECT DISTINCT asset_id FROM provider_classifications WHERE "
                    filter_sql = base_select + filters[0]
                    if len(filters) > 1:
                        for f in filters[1:]:
                            filter_sql += (
                                f" INTERSECT SELECT DISTINCT asset_id "
                                f"FROM provider_classifications WHERE {f}"
                            )
                    filtered = {row[0] for row in conn.execute(filter_sql, params).fetchall()}
                    candidate_ids &= filtered

                # --- Tag filters (AND logic: asset must have ALL specified tags) ---
                if tag_slugs:
                    slug_list = [s.strip() for s in tag_slugs.split(",") if s.strip()]
                    if slug_list:
                        for tag_slug in slug_list:
                            tag_assets = {
                                row[0]
                                for row in conn.execute(
                                    """
                                    SELECT at.asset_id
                                    FROM asset_tags at
                                    JOIN tags t ON at.tag_id = t.id
                                    WHERE t.slug = ?
                                    """,
                                    (tag_slug,),
                                ).fetchall()
                            }
                            candidate_ids &= tag_assets

                # --- Collection filter (preserve position ASC order) ---
                if collection_id:
                    coll_rows = conn.execute(
                        """
                        SELECT asset_id, position
                        FROM collection_items
                        WHERE collection_id = ?
                        ORDER BY position ASC
                        """,
                        (collection_id,),
                    ).fetchall()
                    collection_positions = {row[0]: row[1] for row in coll_rows}
                    candidate_ids &= set(collection_positions.keys())
        except Exception as exc:
            raise DataAccessError(
                code="STORAGE_ERROR",
                message="Failed to query asset metadata.",
            ) from exc

    # If no candidates remain after filtering, return empty
    if not candidate_ids:
        return {
            "assets": [],
            "pagination": {"total": 0, "limit": limit, "offset": offset, "has_more": False},
        }

    # --- Step 3: Build asset info for candidate IDs, apply search ---
    # Build lookup from discovery
    discovery_lookup = {ti.asset_id: ti for ti in discovery.assets.values()}

    # Apply search filter (case-insensitive substring match on provider_symbol)
    if q:
        q_lower = q.lower()
        candidate_ids = {
            aid
            for aid in candidate_ids
            if (ti := discovery_lookup.get(aid)) is not None
            and q_lower in ti.provider_symbol.lower()
        }

    all_assets = []
    for asset_id in candidate_ids:
        ticker_info = discovery_lookup.get(asset_id)
        if ticker_info is None:
            continue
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

    # Sort deterministically: preserve collection order when filtering by collection,
    # otherwise sort by (provider_symbol, asset_id) for stable pagination.
    if collection_positions is not None:
        all_assets.sort(
            key=lambda item: (
                collection_positions.get(item["asset_id"], 10**9),
                item["provider_symbol"],
                item["asset_id"],
            )
        )
    else:
        all_assets.sort(key=lambda item: (item["provider_symbol"], item["asset_id"]))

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
