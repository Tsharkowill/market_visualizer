#!/usr/bin/env python3
"""Idempotently seed canonical tags, asset-tag assignments, and classifications.

Usage:
    cd backend && uv run python ../scripts/seed_tags.py [--db PATH]
        [--taxonomy ../data/tag_taxonomy.json]
        [--assignments PATH]
        [--classifications PATH]
        [--update-descriptions]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_SRC = _REPO_ROOT / "backend" / "src"
_DEFAULT_TAXONOMY = _REPO_ROOT / "data" / "tag_taxonomy.json"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from market_visualizer.application.classification_tag_collection_service import (  # noqa: E402
    _slugify,
    assign_tag_to_asset,
    create_tag,
    get_tag,
    update_tag,
)
from market_visualizer.settings import settings  # noqa: E402
from market_visualizer.storage import apply_migrations, get_connection  # noqa: E402

_ALLOWED_SCHEMES = frozenset({"exchange", "country", "currency", "sector", "industry"})


@dataclass(frozen=True)
class SeedSummary:
    """Counts from a seed_tags run."""

    tags_created: int = 0
    tags_existing: int = 0
    tags_updated: int = 0
    assignments_added: int = 0
    assignments_skipped_unknown_asset: int = 0
    classifications_upserted: int = 0
    classifications_skipped_unknown_asset: int = 0


def _asset_exists(conn: sqlite3.Connection, asset_id: str) -> bool:
    row = conn.execute("SELECT 1 FROM assets WHERE id = ?", (asset_id,)).fetchone()
    return row is not None


def seed_taxonomy(
    conn: sqlite3.Connection,
    taxonomy_path: Path,
    *,
    update_descriptions: bool = False,
) -> tuple[int, int, int]:
    """Upsert tags from a taxonomy JSON file into ``tags``.

    Returns ``(created, existing, updated)``.
    """
    payload = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    entries = payload.get("tags", [])
    if not isinstance(entries, list):
        raise ValueError("Taxonomy JSON must contain a 'tags' list.")

    created = 0
    existing = 0
    updated = 0

    for entry in entries:
        name = str(entry["name"]).strip()
        slug = str(entry["slug"]).strip()
        description = entry.get("description")
        if _slugify(name) != slug:
            raise ValueError(
                f"Taxonomy entry '{name}' has slug '{slug}', expected '{_slugify(name)}'."
            )

        current = get_tag(conn, slug)
        if current is None:
            create_tag(conn, name=name, description=description)
            created += 1
        else:
            existing += 1
            if update_descriptions and current.description != description:
                update_tag(conn, current.id, description=description)
                updated += 1

    return created, existing, updated


def seed_assignments(
    conn: sqlite3.Connection,
    assignments_path: Path,
) -> tuple[int, int]:
    """Assign tags to assets from JSON (``{asset_id: [slug, ...]}`` or ``{"assignments": ...}``).

    Returns ``(added, skipped_unknown_asset)``.
    """
    payload = json.loads(assignments_path.read_text(encoding="utf-8"))
    mapping = payload.get("assignments", payload) if isinstance(payload, dict) else {}
    if not isinstance(mapping, dict):
        raise ValueError("Assignments JSON must map asset_id -> list of tag slugs.")

    added = 0
    skipped = 0

    for asset_id, tag_slugs in mapping.items():
        if not _asset_exists(conn, asset_id):
            skipped += 1
            continue
        for slug in tag_slugs:
            already = conn.execute(
                "SELECT 1 FROM asset_tags WHERE asset_id = ? AND tag_id = ?",
                (asset_id, slug),
            ).fetchone()
            assign_tag_to_asset(conn, asset_id=asset_id, tag_id=slug)
            if already is None:
                added += 1

    return added, skipped


def seed_classifications(
    conn: sqlite3.Connection,
    classifications_path: Path,
) -> tuple[int, int]:
    """Upsert provider_classifications from a JSON list of classification records.

    Returns ``(upserted, skipped_unknown_asset)``.
    """
    payload = json.loads(classifications_path.read_text(encoding="utf-8"))
    records = payload.get("classifications", payload) if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise ValueError("Classifications JSON must be a list of classification objects.")

    now = datetime.now(UTC).isoformat()
    upserted = 0
    skipped = 0

    for rec in records:
        asset_id = str(rec["asset_id"])
        scheme = str(rec["scheme"])
        value = str(rec["value"]).strip()
        provider = str(rec.get("provider", "yfinance"))
        provenance = str(rec.get("provenance", "seed_import"))

        if scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"Unsupported classification scheme '{scheme}'.")
        if not value:
            continue
        if not _asset_exists(conn, asset_id):
            skipped += 1
            continue

        conn.execute(
            """
            INSERT INTO provider_classifications (
                asset_id, scheme, value, provider, provenance, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(asset_id, scheme, provider) DO UPDATE SET
                value = excluded.value,
                provenance = excluded.provenance,
                updated_at = excluded.updated_at
            """,
            (asset_id, scheme, value, provider, provenance, now),
        )
        upserted += 1

    conn.commit()
    return upserted, skipped


def run_seed(
    *,
    db_path: str | Path,
    taxonomy_path: Path | None = _DEFAULT_TAXONOMY,
    assignments_path: Path | None = None,
    classifications_path: Path | None = None,
    update_descriptions: bool = False,
) -> SeedSummary:
    """Run migrations and apply requested seed files idempotently."""
    conn = get_connection(db_path)
    try:
        apply_migrations(conn)
        t_created = t_existing = t_updated = 0
        if taxonomy_path is not None:
            t_created, t_existing, t_updated = seed_taxonomy(
                conn,
                taxonomy_path,
                update_descriptions=update_descriptions,
            )

        a_added = a_skipped = 0
        if assignments_path is not None:
            a_added, a_skipped = seed_assignments(conn, assignments_path)

        c_upserted = c_skipped = 0
        if classifications_path is not None:
            c_upserted, c_skipped = seed_classifications(conn, classifications_path)

        return SeedSummary(
            tags_created=t_created,
            tags_existing=t_existing,
            tags_updated=t_updated,
            assignments_added=a_added,
            assignments_skipped_unknown_asset=a_skipped,
            classifications_upserted=c_upserted,
            classifications_skipped_unknown_asset=c_skipped,
        )
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed tags, asset-tag assignments, and provider classifications into SQLite."
    )
    parser.add_argument(
        "--db",
        default=settings.sqlite_db_path,
        help="Path to SQLite database (default: SQLITE_DB_PATH / APP_DATA_DIR)",
    )
    parser.add_argument(
        "--taxonomy",
        type=Path,
        default=_DEFAULT_TAXONOMY,
        help="Path to tag taxonomy JSON (default: data/tag_taxonomy.json)",
    )
    parser.add_argument(
        "--assignments",
        type=Path,
        default=None,
        help="Optional JSON file mapping asset_id -> [tag_slug, ...]",
    )
    parser.add_argument(
        "--classifications",
        type=Path,
        default=None,
        help="Optional JSON file with sector/industry provider_classifications records",
    )
    parser.add_argument(
        "--update-descriptions",
        action="store_true",
        help="Update descriptions on existing tags when taxonomy descriptions change",
    )
    args = parser.parse_args()

    summary = run_seed(
        db_path=args.db,
        taxonomy_path=args.taxonomy,
        assignments_path=args.assignments,
        classifications_path=args.classifications,
        update_descriptions=args.update_descriptions,
    )
    print(
        f"Seed complete: tags(created={summary.tags_created}, existing={summary.tags_existing}, "
        f"updated={summary.tags_updated}), assignments(added={summary.assignments_added}, "
        f"skipped_unknown_asset={summary.assignments_skipped_unknown_asset}), "
        f"classifications(upserted={summary.classifications_upserted}, "
        f"skipped_unknown_asset={summary.classifications_skipped_unknown_asset})"
    )


if __name__ == "__main__":
    main()
