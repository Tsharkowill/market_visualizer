#!/usr/bin/env python3
"""Generate initial tag assignments from yfinance metadata and lake discovery.

Combines:
1. Unambiguous symbol suffix rules (``.TO`` -> ``tsx-canadian``).
2. ``yfinance`` ``quote_type`` / ``sector`` / ``industry`` mappings.
3. Curated ticker overrides for cross-sector themes (e.g. ``ai-infrastructure``,
   ``cybersecurity``, ``glp1-metabolic``, ``royalty-streaming``).

All generated slugs are validated against ``data/tag_taxonomy.json``.

Usage:
    cd backend && uv run python ../scripts/generate_tag_assignments.py \\
        --metadata ../data/yfinance_metadata.json \\
        --output ../data/tag_assignments.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_SRC = _REPO_ROOT / "backend" / "src"
_DEFAULT_TAXONOMY = _REPO_ROOT / "data" / "tag_taxonomy.json"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from market_visualizer.catalog.discovery import discover_dataset  # noqa: E402
from market_visualizer.catalog.models import TickerStatus  # noqa: E402
from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV  # noqa: E402

# Normalize both em-dash ('—') and spaced hyphen (' - ') used by Yahoo Finance.
_INDUSTRY_TO_TAGS: dict[str, list[str]] = {
    "Biotechnology": ["biotech-rd"],
    "Drug Manufacturers - General": ["pharma-large-cap"],
    "Drug Manufacturers - Specialty & Generic": ["pharma-large-cap"],
    "Diagnostics & Research": ["life-sciences-tools"],
    "Medical Instruments & Supplies": ["medtech-devices"],
    "Medical Devices": ["medtech-devices"],
    "Healthcare Plans": ["healthcare-providers"],
    "Medical Care Facilities": ["healthcare-providers"],
    "Oil & Gas E&P": ["oil-gas-upstream"],
    "Oil & Gas Integrated": ["oil-gas-integrated"],
    "Oil & Gas Midstream": ["oil-gas-midstream", "toll-booth-moat"],
    "Oil & Gas Refining & Marketing": ["oil-gas-refining"],
    "Oil & Gas Equipment & Services": ["oilfield-services"],
    "Uranium": ["nuclear-uranium"],
    "Utilities - Renewable": ["renewable-power"],
    "Solar": ["renewable-power"],
    "Gold": ["gold-silver-miners"],
    "Silver": ["gold-silver-miners"],
    "Other Precious Metals & Mining": ["gold-silver-miners"],
    "Copper": ["copper-base-metals"],
    "Other Industrial Metals & Mining": ["copper-base-metals"],
    "Aluminum": ["copper-base-metals"],
    "Steel": ["steel-iron-coal"],
    "Coking Coal": ["steel-iron-coal"],
    "Thermal Coal": ["steel-iron-coal"],
    "Banks - Regional": ["banks-lending"],
    "Banks - Diversified": ["banks-lending"],
    "Insurance - Property & Casualty": ["insurance-underwriting"],
    "Insurance - Life": ["insurance-underwriting"],
    "Insurance - Specialty": ["insurance-underwriting"],
    "Insurance - Diversified": ["insurance-underwriting"],
    "Insurance - Reinsurance": ["insurance-underwriting"],
    "Asset Management": ["asset-wealth-mgmt"],
    "Financial Data & Stock Exchanges": ["exchanges-market-infra", "toll-booth-moat"],
    "Credit Services": ["fintech-payments"],
    "Semiconductors": ["semis-design-fabless"],
    "Semiconductor Equipment & Materials": ["semis-equipment-foundry"],
    "Software - Infrastructure": ["enterprise-saas", "recurring-revenue"],
    "Software - Application": ["enterprise-saas", "recurring-revenue"],
    "Internet Content & Information": ["consumer-internet-media", "platform-marketplace"],
    "Internet Retail": ["consumer-internet-media", "platform-marketplace"],
    "Entertainment": ["consumer-internet-media"],
    "Electronic Gaming & Multimedia": ["consumer-internet-media"],
    "Telecom Services": ["telecom-carriers"],
    "Aerospace & Defense": ["defense-aerospace"],
    "Railroads": ["railroads-freight", "toll-booth-moat"],
    "Integrated Freight & Logistics": ["railroads-freight"],
    "Trucking": ["railroads-freight"],
    "Electrical Equipment & Parts": ["grid-electrification"],
    "Building Materials": ["building-materials-epc"],
    "Engineering & Construction": ["building-materials-epc"],
    "Specialty Chemicals": ["specialty-chemicals-ag"],
    "Agricultural Inputs": ["specialty-chemicals-ag"],
    "Packaged Foods": ["consumer-staples-brands"],
    "Beverages - Non-Alcoholic": ["consumer-staples-brands"],
    "Beverages - Brewers": ["consumer-staples-brands"],
    "Beverages - Wineries & Distilleries": ["consumer-staples-brands"],
    "Household & Personal Products": ["consumer-staples-brands"],
    "Tobacco": ["consumer-staples-brands"],
    "Discount Stores": ["retail-restaurants"],
    "Grocery Stores": ["retail-restaurants"],
    "Restaurants": ["retail-restaurants"],
    "Specialty Retail": ["retail-restaurants"],
    "Home Improvement Retail": ["retail-restaurants"],
    "Apparel Manufacturing": ["luxury-apparel"],
    "Apparel Retail": ["luxury-apparel"],
    "Footwear & Accessories": ["luxury-apparel"],
    "Luxury Goods": ["luxury-apparel"],
    "Utilities - Regulated Electric": ["regulated-utilities"],
    "Utilities - Regulated Gas": ["regulated-utilities"],
    "Utilities - Regulated Water": ["regulated-utilities"],
    "Utilities - Diversified": ["regulated-utilities"],
}

# Curated cross-sector or sub-theme tags that Yahoo's single industry misses.
_CURATED_SYMBOL_TAGS: dict[str, list[str]] = {
    # AI Infrastructure & Semis
    "NVDA": ["ai-infrastructure", "semis-design-fabless"],
    "AVGO": ["ai-infrastructure", "semis-design-fabless"],
    "AMD": ["ai-infrastructure", "semis-design-fabless"],
    "ANET": ["ai-infrastructure"],
    "VRT": ["ai-infrastructure", "grid-electrification"],
    "SMCI": ["ai-infrastructure"],
    "MRVL": ["ai-infrastructure", "semis-design-fabless"],
    "TSM": ["ai-infrastructure", "semis-equipment-foundry"],
    "ASML": ["semis-equipment-foundry", "toll-booth-moat"],
    # Cybersecurity
    "CRWD": ["cybersecurity", "enterprise-saas", "recurring-revenue"],
    "PANW": ["cybersecurity", "enterprise-saas", "recurring-revenue"],
    "FTNT": ["cybersecurity"],
    "ZS": ["cybersecurity", "enterprise-saas", "recurring-revenue"],
    "NET": ["cybersecurity", "enterprise-saas", "recurring-revenue"],
    "S": ["cybersecurity", "enterprise-saas", "recurring-revenue"],
    # Healthcare sub-themes
    "LLY": ["glp1-metabolic", "pharma-large-cap"],
    "NVO": ["glp1-metabolic", "pharma-large-cap", "adr-international"],
    "MRNA": ["vaccines-immunology", "biotech-rd"],
    "BNTX": ["vaccines-immunology", "biotech-rd", "adr-international"],
    "NVAX": ["vaccines-immunology", "biotech-rd"],
    "PFE": ["vaccines-immunology", "pharma-large-cap"],
    "MRK": ["vaccines-immunology", "pharma-large-cap"],
    "GSK": ["vaccines-immunology", "pharma-large-cap", "adr-international"],
    "SNY": ["vaccines-immunology", "pharma-large-cap", "adr-international"],
    "ISRG": ["medtech-devices", "industrial-automation", "recurring-revenue"],
    "TMO": ["life-sciences-tools", "recurring-revenue"],
    "DHR": ["life-sciences-tools", "recurring-revenue"],
    "ILMN": ["life-sciences-tools"],
    "UNH": ["healthcare-providers"],
    "HCA": ["healthcare-providers"],
    # Nuclear / Uranium
    "CCJ": ["nuclear-uranium"],
    "CCO.TO": ["nuclear-uranium", "tsx-canadian"],
    "NXE": ["nuclear-uranium"],
    "NXE.TO": ["nuclear-uranium", "tsx-canadian"],
    "DNN": ["nuclear-uranium"],
    "DML.TO": ["nuclear-uranium", "tsx-canadian"],
    "UEC": ["nuclear-uranium"],
    "CEG": ["nuclear-uranium"],
    "VST": ["nuclear-uranium"],
    # Royalty & Streaming
    "FNV": ["royalty-streaming", "gold-silver-miners"],
    "FNV.TO": ["royalty-streaming", "gold-silver-miners", "tsx-canadian"],
    "WPM": ["royalty-streaming", "gold-silver-miners"],
    "WPM.TO": ["royalty-streaming", "gold-silver-miners", "tsx-canadian"],
    "RGLD": ["royalty-streaming", "gold-silver-miners"],
    "OR": ["royalty-streaming", "gold-silver-miners"],
    "OR.TO": ["royalty-streaming", "gold-silver-miners", "tsx-canadian"],
    "TFPM": ["royalty-streaming", "gold-silver-miners"],
    "TFPM.TO": ["royalty-streaming", "gold-silver-miners", "tsx-canadian"],
    # Lithium & Battery Metals
    "ALB": ["lithium-battery-metals", "specialty-chemicals-ag"],
    "SQM": ["lithium-battery-metals", "specialty-chemicals-ag", "adr-international"],
    "LAC": ["lithium-battery-metals"],
    "LAC.TO": ["lithium-battery-metals", "tsx-canadian"],
    "MP": ["lithium-battery-metals"],
    # Fintech & Toll Booths
    "V": ["fintech-payments", "toll-booth-moat"],
    "MA": ["fintech-payments", "toll-booth-moat"],
    "PYPL": ["fintech-payments", "platform-marketplace"],
    "SQ": ["fintech-payments"],
    "SPGI": ["exchanges-market-infra", "toll-booth-moat", "recurring-revenue"],
    "MCO": ["exchanges-market-infra", "toll-booth-moat", "recurring-revenue"],
    "CME": ["exchanges-market-infra", "toll-booth-moat"],
    "ICE": ["exchanges-market-infra", "toll-booth-moat"],
}


def _normalize_industry(industry: str) -> str:
    return industry.replace("—", " - ").replace("–", " - ").strip()


def load_valid_slugs(taxonomy_path: Path) -> set[str]:
    """Load allowed tag slugs from ``data/tag_taxonomy.json``."""
    payload = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    return {str(entry["slug"]) for entry in payload.get("tags", [])}


def infer_tags_for_asset(
    symbol: str,
    meta: dict[str, Any] | None = None,
) -> list[str]:
    """Return sorted, deduplicated tag slugs for a single asset."""
    tags: set[str] = set()
    meta = meta or {}

    if symbol.endswith(".TO"):
        tags.add("tsx-canadian")

    quote_type = (meta.get("quote_type") or "").upper()
    if quote_type == "ETF":
        tags.add("etf")

    sector = (meta.get("sector") or "").strip()
    industry = _normalize_industry(meta.get("industry") or "")

    if (
        sector == "Real Estate"
        or industry.startswith("REIT -")
        or industry.startswith("Real Estate")
    ):
        tags.add("reits-real-estate")

    if industry in _INDUSTRY_TO_TAGS:
        tags.update(_INDUSTRY_TO_TAGS[industry])

    if symbol in _CURATED_SYMBOL_TAGS:
        tags.update(_CURATED_SYMBOL_TAGS[symbol])

    return sorted(tags)


def generate_assignments(
    *,
    metadata_by_asset: dict[str, dict[str, Any]],
    valid_slugs: set[str],
) -> dict[str, list[str]]:
    """Build ``asset_id -> [tag_slug, ...]`` for all assets with >= 1 inferred tag."""
    assignments: dict[str, list[str]] = {}
    for asset_id in sorted(metadata_by_asset):
        meta = metadata_by_asset[asset_id]
        symbol = str(meta.get("symbol") or asset_id.split(":", 1)[-1])
        tags = infer_tags_for_asset(symbol, meta)
        unknown = [t for t in tags if t not in valid_slugs]
        if unknown:
            raise ValueError(f"Generated unknown tag slug(s) {unknown} not in taxonomy.")
        if tags:
            assignments[asset_id] = tags
    return assignments


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate tag_assignments.json from yfinance metadata and/or lake discovery."
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=None,
        help="Optional metadata JSON produced by fetch_yfinance_classifications.py",
    )
    parser.add_argument(
        "--lake",
        type=Path,
        default=None,
        help="Optional read-only lake root to discover tickers when --metadata is omitted",
    )
    parser.add_argument(
        "--taxonomy",
        type=Path,
        default=_DEFAULT_TAXONOMY,
        help="Path to tag_taxonomy.json (default: data/tag_taxonomy.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_REPO_ROOT / "data" / "tag_assignments.json",
        help="Output assignments JSON path (default: data/tag_assignments.json)",
    )
    args = parser.parse_args()

    valid_slugs = load_valid_slugs(args.taxonomy)
    metadata_by_asset: dict[str, dict[str, Any]] = {}

    if args.metadata is not None:
        if not args.metadata.exists():
            raise SystemExit(f"Metadata file not found: {args.metadata}")
        metadata_by_asset = json.loads(args.metadata.read_text(encoding="utf-8"))

    if args.lake is not None:
        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=args.lake, force_refresh=True)
        for asset_id, info in result.assets.items():
            if info.status == TickerStatus.VALID and asset_id not in metadata_by_asset:
                metadata_by_asset[asset_id] = {"symbol": info.provider_symbol}

    if args.metadata is None and args.lake is None:
        raise SystemExit("Provide --metadata PATH and/or --lake PATH.")

    assignments = generate_assignments(
        metadata_by_asset=metadata_by_asset,
        valid_slugs=valid_slugs,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(assignments, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(assignments)} asset tag assignments to {args.output}")


if __name__ == "__main__":
    main()
