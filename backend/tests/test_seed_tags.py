"""Tests for data/tag_taxonomy.json and scripts/seed_tags.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from seed_tags import run_seed  # noqa: E402

from market_visualizer.application.classification_tag_collection_service import (  # noqa: E402
    _slugify,
    get_provider_classifications,
    get_tags_for_asset,
    list_tags,
)
from market_visualizer.storage import apply_migrations, get_connection  # noqa: E402

_TAXONOMY_PATH = _REPO_ROOT / "data" / "tag_taxonomy.json"


def _seed_asset(db_path: Path, asset_id: str, display_name: str) -> None:
    conn = get_connection(db_path)
    try:
        apply_migrations(conn)
        conn.execute(
            """
            INSERT INTO assets (id, display_name, asset_type, created_at, updated_at)
            VALUES (?, ?, 'equity', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')
            """,
            (asset_id, display_name),
        )
        conn.commit()
    finally:
        conn.close()


def test_taxonomy_file_is_valid_and_unique() -> None:
    payload = json.loads(_TAXONOMY_PATH.read_text(encoding="utf-8"))
    tags = payload["tags"]
    assert len(tags) >= 40

    slugs: set[str] = set()
    names: set[str] = set()
    for entry in tags:
        name = entry["name"]
        slug = entry["slug"]
        assert entry["description"].strip()
        assert _slugify(name) == slug
        assert slug not in slugs
        assert name not in names
        slugs.add(slug)
        names.add(name)


def test_seed_taxonomy_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"

    first = run_seed(db_path=db_path, taxonomy_path=_TAXONOMY_PATH)
    expected_count = len(json.loads(_TAXONOMY_PATH.read_text(encoding="utf-8"))["tags"])
    assert first.tags_created == expected_count
    assert first.tags_existing == 0

    second = run_seed(db_path=db_path, taxonomy_path=_TAXONOMY_PATH)
    assert second.tags_created == 0
    assert second.tags_existing == expected_count

    conn = get_connection(db_path)
    try:
        listed = list_tags(conn, limit=200)
        assert listed["pagination"]["total"] == expected_count
    finally:
        conn.close()


def test_seed_assignments_and_classifications(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    _seed_asset(db_path, "yfinance:AAPL", "AAPL")
    _seed_asset(db_path, "yfinance:NEM", "NEM")

    assignments_file = tmp_path / "assignments.json"
    assignments_file.write_text(
        json.dumps(
            {
                "yfinance:AAPL": ["consumer-internet-media", "recurring-revenue"],
                "yfinance:UNKNOWN": ["etf"],
            }
        ),
        encoding="utf-8",
    )

    classifications_file = tmp_path / "classifications.json"
    classifications_file.write_text(
        json.dumps(
            [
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
                {
                    "asset_id": "yfinance:MISSING",
                    "scheme": "sector",
                    "value": "Technology",
                },
            ]
        ),
        encoding="utf-8",
    )

    summary = run_seed(
        db_path=db_path,
        taxonomy_path=_TAXONOMY_PATH,
        assignments_path=assignments_file,
        classifications_path=classifications_file,
    )
    assert summary.assignments_added == 2
    assert summary.assignments_skipped_unknown_asset == 1
    assert summary.classifications_upserted == 2
    assert summary.classifications_skipped_unknown_asset == 1

    # Re-run is idempotent for assignments
    rerun = run_seed(
        db_path=db_path,
        taxonomy_path=_TAXONOMY_PATH,
        assignments_path=assignments_file,
        classifications_path=classifications_file,
    )
    assert rerun.assignments_added == 0

    conn = get_connection(db_path)
    try:
        aapl_tags = {t.slug for t in get_tags_for_asset(conn, "yfinance:AAPL")}
        assert aapl_tags == {"consumer-internet-media", "recurring-revenue"}

        nem_cls = get_provider_classifications(conn, "yfinance:NEM")
        assert {(c.scheme, c.value, c.provenance) for c in nem_cls.classifications} == {
            ("sector", "Basic Materials", "yfinance_info_seed"),
            ("industry", "Gold", "yfinance_info_seed"),
        }
    finally:
        conn.close()


def test_seed_rejects_invalid_classification_scheme(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    _seed_asset(db_path, "yfinance:AAPL", "AAPL")

    bad_file = tmp_path / "bad_cls.json"
    bad_file.write_text(
        json.dumps([{"asset_id": "yfinance:AAPL", "scheme": "bogus", "value": "X"}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unsupported classification scheme"):
        run_seed(db_path=db_path, taxonomy_path=None, classifications_path=bad_file)
