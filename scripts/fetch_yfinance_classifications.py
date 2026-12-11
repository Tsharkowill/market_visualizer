#!/usr/bin/env python3
"""Offline, resumable script to fetch sector/industry metadata via yfinance.

Reads valid tickers from the configured market-data lake (read-only) using
catalog discovery, queries ``yfinance.Ticker(symbol).info``, and writes:
1. A classifications JSON file compatible with ``scripts/seed_tags.py --classifications``.
2. A metadata JSON file (symbol, short_name, quote_type, sector, industry) for
   tag assignment generation.

Usage:
    cd backend && MARKET_DATA_LAKE_PATH=~/market_data \\
        uv run --with yfinance python ../scripts/fetch_yfinance_classifications.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_SRC = _REPO_ROOT / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from market_visualizer.catalog.discovery import discover_dataset  # noqa: E402
from market_visualizer.catalog.models import TickerStatus  # noqa: E402
from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV  # noqa: E402
from market_visualizer.settings import settings  # noqa: E402


def discover_valid_tickers(lake_root: Path) -> list[tuple[str, str]]:
    """Return sorted ``(asset_id, symbol)`` pairs for valid lake tickers."""
    result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root, force_refresh=True)
    pairs = [
        (asset_id, info.provider_symbol)
        for asset_id, info in result.assets.items()
        if info.status == TickerStatus.VALID
    ]
    pairs.sort(key=lambda item: item[0])
    return pairs


def build_classification_records(
    metadata_by_asset: dict[str, dict[str, Any]],
    *,
    provenance: str = "yfinance_info_seed",
) -> list[dict[str, str]]:
    """Convert metadata dict into ``seed_tags.py --classifications`` records."""
    records: list[dict[str, str]] = []
    for asset_id in sorted(metadata_by_asset):
        meta = metadata_by_asset[asset_id]
        for scheme in ("sector", "industry"):
            value = (meta.get(scheme) or "").strip()
            if value:
                records.append(
                    {
                        "asset_id": asset_id,
                        "scheme": scheme,
                        "value": value,
                        "provider": "yfinance",
                        "provenance": provenance,
                    }
                )
    return records


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fetch_all(
    *,
    lake_root: Path,
    classifications_out: Path,
    metadata_out: Path,
    sleep_seconds: float = 0.15,
    limit: int | None = None,
    resume: bool = True,
) -> dict[str, dict[str, Any]]:
    """Fetch yfinance metadata for discovered tickers with checkpointing."""
    try:
        import yfinance as yf  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "yfinance is not installed. Run with: uv run --with yfinance python ..."
        ) from exc

    pairs = discover_valid_tickers(lake_root)
    if limit is not None:
        pairs = pairs[:limit]

    metadata_by_asset: dict[str, dict[str, Any]] = {}
    if resume and metadata_out.exists():
        loaded = json.loads(metadata_out.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            metadata_by_asset = loaded

    fetched = 0
    errors = 0
    total = len(pairs)

    for idx, (asset_id, symbol) in enumerate(pairs, start=1):
        existing_entry = metadata_by_asset.get(asset_id)
        if existing_entry is not None and not existing_entry.get("error"):
            continue

        did_fetch = False
        try:
            info = yf.Ticker(symbol).info or {}
            metadata_by_asset[asset_id] = {
                "symbol": symbol,
                "short_name": info.get("shortName") or info.get("longName"),
                "quote_type": info.get("quoteType"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
            }
            fetched += 1
            did_fetch = True
        except Exception as exc:  # noqa: BLE001
            metadata_by_asset[asset_id] = {
                "symbol": symbol,
                "short_name": None,
                "quote_type": None,
                "sector": None,
                "industry": None,
                "error": str(exc),
            }
            errors += 1

        if did_fetch and fetched % 50 == 0:
            _write_json(metadata_out, metadata_by_asset)
            _write_json(classifications_out, build_classification_records(metadata_by_asset))
            print(f"[{idx}/{total}] checkpoint saved (fetched={fetched}, errors={errors})")

        if sleep_seconds > 0:
            time.sleep(sleep_seconds)

    _write_json(metadata_out, metadata_by_asset)
    records = build_classification_records(metadata_by_asset)
    _write_json(classifications_out, records)
    print(
        f"Done: total_assets={len(metadata_by_asset)}, newly_fetched={fetched}, "
        f"errors={errors}, classification_records={len(records)}"
    )
    return metadata_by_asset


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch sector/industry metadata for lake tickers using yfinance."
    )
    parser.add_argument(
        "--lake",
        type=Path,
        default=Path(settings.market_data_lake_path),
        help="Read-only market data lake path (default: MARKET_DATA_LAKE_PATH)",
    )
    parser.add_argument(
        "--classifications-out",
        type=Path,
        default=_REPO_ROOT / "data" / "yfinance_classifications.json",
        help="Output JSON for seed_tags.py --classifications",
    )
    parser.add_argument(
        "--metadata-out",
        type=Path,
        default=_REPO_ROOT / "data" / "yfinance_metadata.json",
        help="Output metadata cache JSON (supports --resume)",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.15,
        help="Seconds to sleep between Yahoo requests (default: 0.15)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of tickers to process (useful for testing)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Re-fetch all tickers instead of resuming from existing metadata-out",
    )
    args = parser.parse_args()

    fetch_all(
        lake_root=args.lake,
        classifications_out=args.classifications_out,
        metadata_out=args.metadata_out,
        sleep_seconds=args.sleep,
        limit=args.limit,
        resume=not args.no_resume,
    )


if __name__ == "__main__":
    main()
