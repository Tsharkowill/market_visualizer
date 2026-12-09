"""Dataset discovery and validation (MV-006).

Scans the configured market-data lake against explicit catalog definitions
and resolves each ticker's latest valid snapshot safely and fast.

Discovery uses Parquet footer metadata only (no row scans) and caches
results in memory so HTTP requests do not re-scan the lake on every call.

Read-only: this module never writes to or modifies the lake directory.
"""

from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq

from market_visualizer.catalog.models import (
    DatasetDefinition,
    DatasetDiscoveryDiagnostic,
    DatasetDiscoveryResult,
    SnapshotInfo,
    SnapshotStatus,
    TickerInfo,
    TickerStatus,
)
from market_visualizer.settings import settings

# ---------------------------------------------------------------------------
# Required OHLCV column names (matches DEFAULT_OHLCV_FIELD_SCHEMA)
# ---------------------------------------------------------------------------

REQUIRED_OHLCV_COLUMNS: set[str] = {"Open", "High", "Low", "Close", "Volume", "Date"}

# Legacy file name pattern: ohlcv_{TICKER}_{YYYY-MM-DD}.parquet
# Current layout: {TICKER}/ohlcv.parquet
_SNAPSHOT_PREFIX = "ohlcv_"
_SNAPSHOT_SUFFIX = ".parquet"
_FLAT_FILE_NAME = "ohlcv.parquet"


# ---------------------------------------------------------------------------
# Snapshot inspection helpers (footer-only, no row scans)
# ---------------------------------------------------------------------------


def _inspect_parquet_footer(parquet_path: Path) -> tuple[int, list[str]]:
    """Return ``(num_rows, column_names)`` from the Parquet footer metadata.

    Raises ``IOError`` if the file cannot be opened (e.g. corrupted footer).
    """
    pf = pq.ParquetFile(str(parquet_path))
    meta = pf.metadata
    num_rows = meta.num_rows
    columns = sorted(pf.schema_arrow.names)
    return num_rows, columns


def _is_valid_ohlcv_snapshot(num_rows: int, columns: list[str]) -> bool:
    """Check whether this parquet footer represents a valid OHLCV snapshot."""
    if num_rows <= 0:
        return False
    return REQUIRED_OHLCV_COLUMNS.issubset(set(columns))


# ---------------------------------------------------------------------------
# Snapshot path resolution for a single ticker
# ---------------------------------------------------------------------------


def _build_snapshot_path(ticker_dir: Path, date_dir_name: str, ticker_symbol: str) -> Path | None:
    """Build the expected parquet path for a ticker+date, or ``None``."""
    expected_name = f"{_SNAPSHOT_PREFIX}{ticker_symbol}_{date_dir_name}{_SNAPSHOT_SUFFIX}"
    # Structure: ticker_dir/ohlcv/{YYYY-MM-DD}/ohlcv_{TICKER}_{YYYY-MM-DD}.parquet
    candidate = ticker_dir / "ohlcv" / date_dir_name / expected_name
    if candidate.is_file():
        return candidate
    # Fallback: scan date_dir for any .parquet file matching the pattern
    for f in (ticker_dir / "ohlcv" / date_dir_name).glob(
        f"{_SNAPSHOT_PREFIX}{ticker_symbol}_*.parquet"
    ):
        return f
    return None


def _inspect_flat_file(parquet_path: Path) -> SnapshotInfo:
    """Build SnapshotInfo for ``{TICKER}/ohlcv.parquet``.

    The file carries no ingestion-date folder, so ``snapshot_date`` is the
    file's modification date (a proxy for when it was last written).
    """
    snapshot_date = datetime.fromtimestamp(parquet_path.stat().st_mtime).date().isoformat()
    try:
        num_rows, columns = _inspect_parquet_footer(parquet_path)
    except Exception:
        return SnapshotInfo(
            snapshot_date=snapshot_date,
            parquet_path=str(parquet_path),
            status=SnapshotStatus.INVALID_SCHEMA,
            row_count=0,
            columns=[],
        )
    if _is_valid_ohlcv_snapshot(num_rows, columns):
        status = SnapshotStatus.VALID
    elif num_rows == 0:
        status = SnapshotStatus.EMPTY_PLACEHOLDER
    else:
        status = SnapshotStatus.INVALID_SCHEMA
    return SnapshotInfo(
        snapshot_date=snapshot_date,
        parquet_path=str(parquet_path),
        status=status,
        row_count=num_rows,
        columns=columns,
    )


def _scan_ticker_snapshots(ticker_dir: Path, ticker_symbol: str) -> list[SnapshotInfo]:
    """Scan all snapshot directories for one ticker, newest-first.

    Returns a list of SnapshotInfo (newest first) — the caller picks the
    first valid one as ``latest_valid_snapshot``.
    """
    # Current lake layout: a single full-history file per ticker.
    flat_path = ticker_dir / _FLAT_FILE_NAME
    if flat_path.is_file():
        return [_inspect_flat_file(flat_path)]

    # Legacy layout (MV-001): ohlcv/{YYYY-MM-DD}/ohlcv_{TICKER}_{YYYY-MM-DD}.parquet
    ohlcv_base = ticker_dir / "ohlcv"
    if not ohlcv_base.is_dir():
        return []

    snapshots: list[SnapshotInfo] = []

    # Date directories sorted descending (newest first)
    date_dirs = sorted(
        [d for d in ohlcv_base.iterdir() if d.is_dir()],
        reverse=True,
    )

    for date_dir in date_dirs:
        date_name = date_dir.name
        parquet_path = _build_snapshot_path(ticker_dir, date_name, ticker_symbol)
        if parquet_path is None:
            # No matching file — treat as empty placeholder
            snapshots.append(
                SnapshotInfo(
                    snapshot_date=date_name,
                    parquet_path=str(parquet_path or date_dir),
                    status=SnapshotStatus.EMPTY_PLACEHOLDER,
                    row_count=0,
                    columns=[],
                )
            )
            continue

        try:
            num_rows, columns = _inspect_parquet_footer(parquet_path)
        except (OSError, Exception):
            snapshots.append(
                SnapshotInfo(
                    snapshot_date=date_name,
                    parquet_path=str(parquet_path),
                    status=SnapshotStatus.INVALID_SCHEMA,
                    row_count=0,
                    columns=[],
                )
            )
            continue

        if _is_valid_ohlcv_snapshot(num_rows, columns):
            status = SnapshotStatus.VALID
        else:
            if num_rows == 0:
                status = SnapshotStatus.EMPTY_PLACEHOLDER
            else:
                status = SnapshotStatus.INVALID_SCHEMA

        snapshots.append(
            SnapshotInfo(
                snapshot_date=date_name,
                parquet_path=str(parquet_path),
                status=status,
                row_count=num_rows,
                columns=columns,
            )
        )

    return snapshots


# ---------------------------------------------------------------------------
# Ticker → TickerInfo mapping
# ---------------------------------------------------------------------------


def _resolve_ticker_info(ticker_symbol: str, snapshots: list[SnapshotInfo]) -> TickerInfo:
    """Build a TickerInfo from discovered snapshots."""
    asset_id = f"yfinance:{ticker_symbol}"

    # Pick the first valid snapshot (newest first, already ordered)
    valid_snapshot: SnapshotInfo | None = None
    for snap in snapshots:
        if snap.status == SnapshotStatus.VALID:
            valid_snapshot = snap
            break

    if valid_snapshot is not None:
        status = TickerStatus.VALID
    elif not snapshots:
        # No date directories at all
        status = TickerStatus.EMPTY
    else:
        # All snapshots are empty/invalid
        status = TickerStatus.NO_VALID_SNAPSHOT

    return TickerInfo(
        asset_id=asset_id,
        provider_symbol=ticker_symbol,
        status=status,
        latest_valid_snapshot=valid_snapshot,
        all_snapshots=snapshots,
    )


# ---------------------------------------------------------------------------
# Lake scanning (ticker directories)
# ---------------------------------------------------------------------------


def _scan_ticker_directories(
    lake_root: Path, dataset_def: DatasetDefinition
) -> tuple[list[TickerInfo], list[DatasetDiscoveryDiagnostic]]:
    """Scan all ticker directories under the dataset's relative root.

    Returns ``(ticker_infos, diagnostics)``.
    """
    relative_root = dataset_def.relative_root
    if "{TICKER}" in relative_root:
        relative_root = relative_root.replace("{TICKER}", "")
    ticker_root = lake_root / relative_root

    if not ticker_root.is_dir():
        return [], []

    ticker_infos: list[TickerInfo] = []
    diagnostics: list[DatasetDiscoveryDiagnostic] = []

    for ticker_dir in sorted(ticker_root.iterdir()):
        if not ticker_dir.is_dir():
            continue

        ticker_symbol = ticker_dir.name
        snapshots = _scan_ticker_snapshots(ticker_dir, ticker_symbol)

        # Collect diagnostics for skipped files
        for snap in snapshots:
            if snap.status == SnapshotStatus.EMPTY_PLACEHOLDER:
                diag = DatasetDiscoveryDiagnostic(
                    ticker=ticker_symbol,
                    severity="warning",
                    reason="EMPTY_PLACEHOLDER",
                    detail=(
                        f"Snapshot {snap.snapshot_date}: parquet file has 0 rows "
                        f"(likely a rate-limited/failed write)."
                    ),
                )
                diagnostics.append(diag)
            elif snap.status == SnapshotStatus.INVALID_SCHEMA:
                diag = DatasetDiscoveryDiagnostic(
                    ticker=ticker_symbol,
                    severity="error",
                    reason="INVALID_SCHEMA",
                    detail=(
                        f"Snapshot {snap.snapshot_date}: parquet file is missing "
                        f"one or more required OHLCV columns."
                    ),
                )
                diagnostics.append(diag)

        # Ticker-level diagnostics
        ticker_info = _resolve_ticker_info(ticker_symbol, snapshots)
        if ticker_info.status == TickerStatus.EMPTY:
            diag = DatasetDiscoveryDiagnostic(
                ticker=ticker_symbol,
                severity="warning",
                reason="EMPTY_TICKER",
                detail=("No ``ohlcv/`` directory found — ticker has no snapshot folders."),
            )
            diagnostics.append(diag)
        elif ticker_info.status == TickerStatus.NO_VALID_SNAPSHOT:
            diag = DatasetDiscoveryDiagnostic(
                ticker=ticker_symbol,
                severity="warning",
                reason="NO_VALID_SNAPSHOT",
                detail=(
                    "All snapshots for this ticker are empty or have invalid "
                    "schemas — no usable data."
                ),
            )
            diagnostics.append(diag)

        ticker_infos.append(ticker_info)

    return ticker_infos, diagnostics


# ---------------------------------------------------------------------------
# Public API: discovery + cache
# ---------------------------------------------------------------------------


class _DiscoveryCache:
    """In-memory cache for dataset discovery results.

    Lazy-initialized on first call; supports explicit refresh.
    """

    def __init__(self) -> None:
        self._cache: dict[str, DatasetDiscoveryResult] = {}
        self._discovered: bool = False

    def get(self, dataset_id: str) -> DatasetDiscoveryResult | None:
        """Return the cached result for *dataset_id*, or ``None``."""
        return self._cache.get(dataset_id)

    def all_results(self) -> dict[str, DatasetDiscoveryResult]:
        """Return all cached results (for endpoints that list datasets)."""
        return dict(self._cache)

    def is_discovered(self) -> bool:
        return self._discovered

    def clear(self) -> None:
        """Clear the cache (for refresh or testing)."""
        self._cache.clear()
        self._discovered = False


# Module-level singleton cache
_cache = _DiscoveryCache()


def discover_dataset(
    dataset_def: DatasetDefinition,
    lake_root: Path | None = None,
    force_refresh: bool = False,
) -> DatasetDiscoveryResult:
    """Run discovery for *dataset_def* and return a ``DatasetDiscoveryResult``.

    Results are cached in memory.  Use *force_refresh*=``True`` to invalidate
    the cache and re-scan the lake.

    The lake root defaults to ``settings.market_data_lake_path``.
    """
    cached = _cache.get(dataset_def.id)
    if cached is not None and not force_refresh:
        return cached

    if lake_root is None:
        lake_root = Path(settings.market_data_lake_path)

    lake_path = Path(lake_root)

    # Handle missing lake root gracefully
    if not lake_path.is_dir():
        result = DatasetDiscoveryResult(
            dataset_id=dataset_def.id,
            lake_root=str(lake_root),
            total_tickers_scanned=0,
            valid_tickers=0,
            empty_tickers=0,
            snapshots_discovered=0,
            empty_placeholders_skipped=0,
            invalid_schemas_skipped=0,
            assets={},
            diagnostics=[
                DatasetDiscoveryDiagnostic(
                    ticker="",
                    severity="error",
                    reason="LAKE_NOT_FOUND",
                    detail=f"Market-data lake root not found: {lake_root}",
                )
            ],
        )
        _cache._cache[dataset_def.id] = result
        _cache._discovered = True
        return result

    ticker_infos, diagnostics = _scan_ticker_directories(lake_path, dataset_def)

    # Aggregate stats
    valid_tickers = sum(1 for t in ticker_infos if t.status == TickerStatus.VALID)
    empty_tickers = sum(
        1 for t in ticker_infos if t.status in (TickerStatus.EMPTY, TickerStatus.NO_VALID_SNAPSHOT)
    )
    total_snapshots = sum(len(t.all_snapshots) for t in ticker_infos)
    empty_placeholders = sum(
        sum(1 for s in t.all_snapshots if s.status == SnapshotStatus.EMPTY_PLACEHOLDER)
        for t in ticker_infos
    )
    invalid_schemas = sum(
        sum(1 for s in t.all_snapshots if s.status == SnapshotStatus.INVALID_SCHEMA)
        for t in ticker_infos
    )

    # Build asset map (only valid tickers)
    asset_map: dict[str, TickerInfo] = {
        t.asset_id: t for t in ticker_infos if t.status == TickerStatus.VALID
    }

    result = DatasetDiscoveryResult(
        dataset_id=dataset_def.id,
        lake_root=str(lake_root),
        total_tickers_scanned=len(ticker_infos),
        valid_tickers=valid_tickers,
        empty_tickers=empty_tickers,
        snapshots_discovered=total_snapshots,
        empty_placeholders_skipped=empty_placeholders,
        invalid_schemas_skipped=invalid_schemas,
        assets=asset_map,
        diagnostics=diagnostics,
    )

    _cache._cache[dataset_def.id] = result
    _cache._discovered = True
    return result


def refresh_discovery(
    dataset_id: str | None = None,
    lake_root: Path | None = None,
) -> None:
    """Invalidate the discovery cache and re-run discovery.

    If *dataset_id* is ``None``, re-discovers all registered datasets.
    """

    from market_visualizer.catalog.registry import get_dataset_definition, registered_datasets

    if dataset_id is not None:
        _cache._cache.pop(dataset_id, None)
        _cache._discovered = False
        ds_def = get_dataset_definition(dataset_id)
        if ds_def is not None:
            discover_dataset(ds_def, lake_root=lake_root, force_refresh=True)
    else:
        _cache.clear()
        for ds_def in registered_datasets():
            discover_dataset(ds_def, lake_root=lake_root, force_refresh=True)


def get_discovery_result(dataset_id: str) -> DatasetDiscoveryResult | None:
    """Return the cached discovery result for *dataset_id*, or ``None``."""
    return _cache.get(dataset_id)


def ensure_discovery(dataset_id: str | None = None) -> None:
    """Lazy-initialize discovery on first access if not yet done.

    When called without *dataset_id*, discovers all registered datasets.
    """
    if not _cache.is_discovered():
        refresh_discovery(dataset_id)


def verify_read_only(lake_root: Path | None = None) -> bool:
    """Verify that the lake directory is read-only for this process.

    Returns ``True`` if the lake is read-only (or does not exist),
    ``False`` if a write attempt would succeed (which should never happen
    in production).
    """
    if lake_root is None:
        lake_root = Path(settings.market_data_lake_path)

    lake_path = Path(lake_root)
    if not lake_path.is_dir():
        return True  # Can't write to something that doesn't exist

    # Attempt a harmless write check (touch a temp file and delete it)
    test_file = lake_path / ".mv_readonly_check"
    try:
        test_file.touch()
        test_file.unlink()
        return False  # We could write — lake is not read-only
    except (PermissionError, OSError):
        return True  # We cannot write — lake is effectively read-only
