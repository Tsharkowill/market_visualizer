"""Tests for scripts/fetch_yfinance_classifications.py and scripts/generate_tag_assignments.py."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from fetch_yfinance_classifications import build_classification_records  # noqa: E402
from generate_tag_assignments import (  # noqa: E402
    _CURATED_SYMBOL_TAGS,
    _INDUSTRY_TO_TAGS,
    generate_assignments,
    infer_tags_for_asset,
    load_valid_slugs,
)

_TAXONOMY_PATH = _REPO_ROOT / "data" / "tag_taxonomy.json"


def test_all_mapping_tables_use_valid_taxonomy_slugs() -> None:
    valid_slugs = load_valid_slugs(_TAXONOMY_PATH)
    for industry, slugs in _INDUSTRY_TO_TAGS.items():
        for slug in slugs:
            assert slug in valid_slugs, f"Unknown slug {slug!r} in industry {industry!r}"
    for symbol, slugs in _CURATED_SYMBOL_TAGS.items():
        for slug in slugs:
            assert slug in valid_slugs, f"Unknown slug {slug!r} for symbol {symbol!r}"


def test_infer_tags_for_to_etf_and_reit() -> None:
    assert infer_tags_for_asset("XGD.TO", {"quote_type": "ETF"}) == ["etf", "tsx-canadian"]
    assert infer_tags_for_asset(
        "PLD",
        {"sector": "Real Estate", "industry": "REIT—Industrial"},
    ) == ["reits-real-estate"]


def test_infer_tags_combines_industry_and_curated_overrides() -> None:
    tags = infer_tags_for_asset(
        "CCO.TO",
        {"sector": "Energy", "industry": "Uranium"},
    )
    assert tags == ["nuclear-uranium", "tsx-canadian"]

    nvda_tags = infer_tags_for_asset(
        "NVDA",
        {"sector": "Technology", "industry": "Semiconductors"},
    )
    assert nvda_tags == ["ai-infrastructure", "semis-design-fabless"]


def test_generate_assignments_skips_unmatched_and_validates() -> None:
    valid_slugs = load_valid_slugs(_TAXONOMY_PATH)
    metadata = {
        "yfinance:AAPL": {
            "symbol": "AAPL",
            "quote_type": "EQUITY",
            "sector": "Technology",
            "industry": "Consumer Electronics",
        },
        "yfinance:FNV.TO": {
            "symbol": "FNV.TO",
            "quote_type": "EQUITY",
            "sector": "Basic Materials",
            "industry": "Gold",
        },
    }
    assignments = generate_assignments(metadata_by_asset=metadata, valid_slugs=valid_slugs)
    assert "yfinance:AAPL" not in assignments
    assert assignments["yfinance:FNV.TO"] == [
        "gold-silver-miners",
        "royalty-streaming",
        "tsx-canadian",
    ]


def test_build_classification_records_skips_empty_values() -> None:
    records = build_classification_records(
        {
            "yfinance:NEM": {"symbol": "NEM", "sector": "Basic Materials", "industry": "Gold"},
            "yfinance:SPY": {"symbol": "SPY", "sector": None, "industry": ""},
        }
    )
    assert records == [
        {
            "asset_id": "yfinance:NEM",
            "scheme": "sector",
            "value": "Basic Materials",
            "provider": "yfinance",
            "provenance": "yfinance_info_seed",
        },
        {
            "asset_id": "yfinance:NEM",
            "scheme": "industry",
            "value": "Gold",
            "provider": "yfinance",
            "provenance": "yfinance_info_seed",
        },
    ]
