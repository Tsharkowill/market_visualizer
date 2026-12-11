"""Canonical asset registry — SQLite-backed identity resolution (MV-012).

Provides:
- Lookup by canonical ``asset_id``.
- Lookup by ``(provider, provider_symbol)``.
- Idempotent upsert of discovered assets from catalog discovery results.
- Provider classification rules (``.TO`` → TSX/CA/CAD, etc.).

The registry is **read-only** for external callers — it only writes during
explicit ``sync_from_discovery`` calls triggered at startup or catalog refresh.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from market_visualizer.assets.models import AssetInfo, AssetProviderMapping

if TYPE_CHECKING:
    from market_visualizer.catalog.models import DatasetDiscoveryResult

# ---------------------------------------------------------------------------
# Provider classification rules (deterministic suffix → metadata)
# ---------------------------------------------------------------------------

# .TO → TSX, Canada, CAD
# .V → TSX Venture, Canada, CAD
# .L → London Stock Exchange, UK, GBP
# .F → Frankfurt, Germany, EUR (less common for yfinance)
# .DE → Deutsche Börse, Germany, EUR
_PROVIDER_SUFFIX_RULES: dict[str, dict[str, str]] = {
    ".TO": {"primary_exchange": "TSX", "currency": "CAD", "country": "CA"},
    ".V": {"primary_exchange": "TSXV", "currency": "CAD", "country": "CA"},
    ".L": {"primary_exchange": "LSE", "currency": "GBP", "country": "GB"},
    ".F": {"primary_exchange": "FRA", "currency": "EUR", "country": "DE"},
    ".DE": {"primary_exchange": "FRA", "currency": "EUR", "country": "DE"},
    ".AX": {"primary_exchange": "ASX", "currency": "AUD", "country": "AU"},
    ".JP": {"primary_exchange": "TSE", "currency": "JPY", "country": "JP"},
    ".N": {"primary_exchange": "NYSE", "currency": "USD", "country": "US"},
}


def _classify_provider_symbol(
    provider_symbol: str,
    default_currency: str | None = None,
    provenance: str = "inferred_unsuffixed_yfinance",
) -> dict:
    """Derive exchange/country/currency from the provider symbol suffix.

    Known suffixes (e.g. ``.TO``, ``.L``, ``.AX``) map to concrete
    exchange/country/currency values.  Unsuffixed symbols receive the
    *dataset* default currency (typically ``USD`` for ``yfinance``) but
    deliberately do **not** fabricate an exchange — ``primary_exchange``
    is left ``None``.

    Returns a dict with keys ``primary_exchange``, ``currency``, ``country``
    (values may be ``None`` when the suffix is unambiguous or the info is
    explicitly set to ``None``).
    """
    result: dict[str, str | None] = {}

    # Check known suffixes (longest match first)
    sorted_suffixes = sorted(_PROVIDER_SUFFIX_RULES.keys(), key=len, reverse=True)
    for suffix in sorted_suffixes:
        if provider_symbol.endswith(suffix):
            result.update(_PROVIDER_SUFFIX_RULES[suffix])
            # Use the dataset default currency only if the rule didn't set one
            if result.get("currency") is None and default_currency:
                result["currency"] = default_currency
            return result

    # Unsuffixed symbols → dataset default currency, country 'US'.
    # We do NOT set primary_exchange to avoid fabricating an exchange.
    if default_currency:
        result["currency"] = default_currency
        result["country"] = "US"
    # Do NOT set primary_exchange for unsuffixed — leave NULL
    return result


# ---------------------------------------------------------------------------
# SQLite helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat()


def _upsert_asset(
    conn: sqlite3.Connection,
    asset: AssetInfo,
) -> None:
    """Insert or update an asset record, preserving existing manual metadata on re-sync."""
    conn.execute(
        """
        INSERT INTO assets (
            id, display_name, asset_type,
            primary_exchange, currency, country,
            created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            display_name = assets.display_name,
            primary_exchange = COALESCE(assets.primary_exchange, excluded.primary_exchange),
            currency = COALESCE(assets.currency, excluded.currency),
            country = COALESCE(assets.country, excluded.country),
            updated_at = excluded.updated_at
        """,
        (
            asset.id,
            asset.display_name,
            asset.asset_type,
            asset.primary_exchange,
            asset.currency,
            asset.country,
            asset.created_at,
            asset.updated_at,
        ),
    )


def _upsert_mapping(
    conn: sqlite3.Connection,
    mapping: AssetProviderMapping,
) -> None:
    """Insert or update a provider mapping idempotently."""
    conn.execute(
        """
        INSERT INTO asset_provider_mappings
            (provider, provider_symbol, dataset_id, asset_id, is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(provider, provider_symbol, dataset_id) DO UPDATE SET
            asset_id = excluded.asset_id,
            is_active = excluded.is_active,
            updated_at = excluded.updated_at
        """,
        (
            mapping.provider,
            mapping.provider_symbol,
            mapping.dataset_id,
            mapping.asset_id,
            1 if mapping.is_active else 0,
            mapping.created_at,
            mapping.updated_at,
        ),
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def lookup_asset(conn: sqlite3.Connection, asset_id: str) -> AssetInfo | None:
    """Look up a canonical asset by its ``asset_id``.

    Returns ``None`` if not found.
    """
    row = conn.execute(
        """
        SELECT id, display_name, asset_type,
               primary_exchange, currency, country,
               created_at, updated_at
        FROM assets WHERE id = ?
        """,
        (asset_id,),
    ).fetchone()
    if row is None:
        return None
    return AssetInfo(
        id=row[0],
        display_name=row[1],
        asset_type=row[2],
        primary_exchange=row[3],
        currency=row[4],
        country=row[5],
        created_at=row[6],
        updated_at=row[7],
    )


def lookup_by_provider(
    conn: sqlite3.Connection,
    provider: str,
    provider_symbol: str,
    dataset_id: str,
) -> AssetInfo | None:
    """Look up a canonical asset by ``(provider, provider_symbol, dataset_id)``.

    Returns ``None`` if no mapping exists.
    """
    row = conn.execute(
        """
        SELECT a.id, a.display_name, a.asset_type, a.primary_exchange, a.currency, a.country,
               a.created_at, a.updated_at
        FROM asset_provider_mappings m
        JOIN assets a ON a.id = m.asset_id
        WHERE m.provider = ? AND m.provider_symbol = ? AND m.dataset_id = ?
        """,
        (provider, provider_symbol, dataset_id),
    ).fetchone()
    if row is None:
        return None
    return AssetInfo(
        id=row[0],
        display_name=row[1],
        asset_type=row[2],
        primary_exchange=row[3],
        currency=row[4],
        country=row[5],
        created_at=row[6],
        updated_at=row[7],
    )


def get_all_assets(conn: sqlite3.Connection) -> list[AssetInfo]:
    """Return all canonical assets."""
    rows = conn.execute(
        """
        SELECT id, display_name, asset_type,
               primary_exchange, currency, country,
               created_at, updated_at
        FROM assets ORDER BY id
        """
    ).fetchall()
    return [
        AssetInfo(
            id=r[0],
            display_name=r[1],
            asset_type=r[2],
            primary_exchange=r[3],
            currency=r[4],
            country=r[5],
            created_at=r[6],
            updated_at=r[7],
        )
        for r in rows
    ]


def resolve_provider_symbol(
    conn: sqlite3.Connection,
    provider: str,
    provider_symbol: str,
    dataset_id: str,
) -> str | None:
    """Resolve a ``(provider, provider_symbol, dataset_id)`` triple to a canonical ``asset_id``.

    Returns the canonical ``asset_id`` string (e.g. ``yfinance:AAPL``) or
    ``None`` if no mapping exists.
    """
    row = conn.execute(
        """
        SELECT asset_id FROM asset_provider_mappings
        WHERE provider = ? AND provider_symbol = ? AND dataset_id = ?
        """,
        (provider, provider_symbol, dataset_id),
    ).fetchone()
    return row[0] if row is not None else None


def resolve_canonical_to_provider(
    conn: sqlite3.Connection,
    asset_id: str,
    dataset_id: str,
) -> tuple[str, str, bool] | None:
    """Resolve a canonical ``asset_id`` to ``(provider, provider_symbol, is_active)``.

    Prefers an active mapping when multiple exist. Returns ``None`` if no mapping
    exists in ``asset_provider_mappings``.
    """
    row = conn.execute(
        """
        SELECT provider, provider_symbol, is_active
        FROM asset_provider_mappings
        WHERE asset_id = ? AND dataset_id = ?
        ORDER BY is_active DESC, updated_at DESC
        LIMIT 1
        """,
        (asset_id, dataset_id),
    ).fetchone()
    if row is None:
        return None
    return (row[0], row[1], bool(row[2]))


def sync_from_discovery(
    conn: sqlite3.Connection,
    discovery_result: DatasetDiscoveryResult,
    default_currency: str | None = None,
) -> int:
    """Idempotently upsert discovered assets into SQLite.

    Scans the discovery result and creates canonical assets + provider
    mappings.  On re-sync, existing records are updated without clobbering
    user-assigned data or higher-fidelity enriched provider classifications.

    Args:
        conn: Active SQLite connection (with FK + WAL enabled).
        discovery_result: Discovery result from catalog discovery.
        default_currency: Fallback currency for unsuffixed symbols
            (e.g. ``"USD"`` for ``yfinance-eq-ohlcv``).

    Returns:
        Number of new assets inserted.
    """
    from market_visualizer.catalog.models import TickerStatus

    dataset_id = discovery_result.dataset_id

    new_count = 0
    now = _now_iso()

    try:
        for asset_id, ticker_info in discovery_result.assets.items():
            if ticker_info.status != TickerStatus.VALID:
                continue

            # Derive classification from the provider symbol
            classification = _classify_provider_symbol(
                ticker_info.provider_symbol, default_currency
            )

            asset = AssetInfo(
                id=asset_id,
                display_name=ticker_info.provider_symbol,
                asset_type="equity",
                primary_exchange=classification.get("primary_exchange"),
                currency=classification.get("currency"),
                country=classification.get("country"),
                created_at=now,
                updated_at=now,
            )

            # Upsert the asset
            existing = lookup_asset(conn, asset_id)
            if existing is None:
                new_count += 1
            _upsert_asset(conn, asset)

            # Upsert the provider mapping
            mapping = AssetProviderMapping(
                provider="yfinance",
                provider_symbol=ticker_info.provider_symbol,
                dataset_id=dataset_id,
                asset_id=asset_id,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            _upsert_mapping(conn, mapping)

        # Auto-populate provider classifications from suffix rules
        now = _now_iso()
        for asset_id, ticker_info in discovery_result.assets.items():
            if ticker_info.status != TickerStatus.VALID:
                continue
            classification = _classify_provider_symbol(
                ticker_info.provider_symbol, default_currency
            )
            for raw_scheme, value in classification.items():
                if value is None:
                    continue
                scheme = "exchange" if raw_scheme == "primary_exchange" else raw_scheme
                provenance = (
                    "symbol_suffix_rule"
                    if ticker_info.provider_symbol.endswith(tuple(_PROVIDER_SUFFIX_RULES.keys()))
                    else "inferred_unsuffixed_yfinance"
                )
                conn.execute(
                    """
                    INSERT INTO provider_classifications
                        (asset_id, scheme, value, provider, provenance, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(asset_id, scheme, provider) DO UPDATE SET
                        value = excluded.value,
                        provenance = excluded.provenance,
                        updated_at = excluded.updated_at
                    WHERE provider_classifications.provenance IN (
                        'symbol_suffix_rule',
                        'inferred_unsuffixed_yfinance'
                    )
                    """,
                    (
                        asset_id,
                        scheme,
                        value,
                        "yfinance",
                        provenance,
                        now,
                    ),
                )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return new_count
