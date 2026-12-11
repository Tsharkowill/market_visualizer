"""Application service for provider classifications, tags, and collections (MV-013).

Provides CRUD operations and relationship management via SQLite —
importable directly from scripts, no FastAPI dependency.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from market_visualizer.assets.classification_tag_collection_models import (
    AssetTagAssignment,
    ClassificationList,
    ProviderClassification,
    Tag,
)

if TYPE_CHECKING:
    pass


class ResourceNotFoundError(ValueError):
    """Raised when a referenced asset, tag, or collection does not exist."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ResourceConflictError(ValueError):
    """Raised when creating or updating a resource violates uniqueness."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat()


def _slugify(name: str) -> str:
    """Normalize a tag or collection name to a URL-safe lowercase slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise ValueError("Name must contain at least one alphanumeric character.")
    return slug


def _asset_exists(conn: sqlite3.Connection, asset_id: str) -> bool:
    """Return True if *asset_id* exists in the canonical assets table."""
    row = conn.execute("SELECT 1 FROM assets WHERE id = ?", (asset_id,)).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# Provider classification helpers
# ---------------------------------------------------------------------------


def get_provider_classifications(
    conn: sqlite3.Connection,
    asset_id: str,
    scheme: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> ClassificationList:
    """Return provider classifications for a given asset, optionally filtered by scheme."""
    base_sql = "SELECT asset_id, scheme, value, provider, provenance, updated_at "
    base_sql += "FROM provider_classifications"
    conditions: list[str] = []
    params: list = []

    if asset_id:
        conditions.append("asset_id = ?")
        params.append(asset_id)
    if scheme:
        conditions.append("scheme = ?")
        params.append(scheme)

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    count_sql = f"SELECT COUNT(*) FROM provider_classifications{where_clause}"
    total_rows = conn.execute(count_sql, params).fetchone()[0]

    base_sql += where_clause
    base_sql += " ORDER BY scheme, value LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(base_sql, params).fetchall()

    classifications = [
        ProviderClassification(
            asset_id=r[0],
            scheme=r[1],
            value=r[2],
            provider=r[3],
            provenance=r[4],
            updated_at=r[5],
        )
        for r in rows
    ]

    total = total_rows
    return ClassificationList(
        classifications=classifications,
        pagination={
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total,
        },
    )


def get_all_provider_classifications(
    conn: sqlite3.Connection,
    scheme: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """Return provider classifications, optionally filtered by scheme."""
    base_sql = "SELECT asset_id, scheme, value, provider, provenance, updated_at "
    base_sql += "FROM provider_classifications"
    conditions: list[str] = []
    params: list = []

    if scheme:
        conditions.append("scheme = ?")
        params.append(scheme)

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    count_sql = f"SELECT COUNT(*) FROM provider_classifications{where_clause}"
    total_rows = conn.execute(count_sql, params).fetchone()[0]

    base_sql += where_clause
    base_sql += " ORDER BY asset_id, scheme, value LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(base_sql, params).fetchall()

    classifications = [
        {
            "asset_id": r[0],
            "scheme": r[1],
            "value": r[2],
            "provider": r[3],
            "provenance": r[4],
            "updated_at": r[5],
        }
        for r in rows
    ]

    return {
        "classifications": classifications,
        "pagination": {
            "total": total_rows,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total_rows,
        },
    }


# ---------------------------------------------------------------------------
# Tag helpers
# ---------------------------------------------------------------------------


def create_tag(conn: sqlite3.Connection, name: str, description: str | None = None) -> Tag:
    """Create a new tag with a normalized slug (idempotent on existing slug)."""
    cleaned_name = name.strip()
    slug = _slugify(cleaned_name)
    now = _now_iso()
    tag_id = slug  # use slug as ID

    existing_tag = conn.execute(
        "SELECT id, name, slug, description, created_at, updated_at FROM tags WHERE slug = ?",
        (slug,),
    ).fetchone()
    if existing_tag is not None:
        return Tag(
            id=existing_tag[0],
            name=existing_tag[1],
            slug=existing_tag[2],
            description=existing_tag[3],
            created_at=existing_tag[4],
            updated_at=existing_tag[5],
        )

    conn.execute(
        """
        INSERT INTO tags (id, name, slug, description, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (tag_id, cleaned_name, slug, description, now, now),
    )
    conn.commit()

    return Tag(
        id=tag_id,
        name=cleaned_name,
        slug=slug,
        description=description,
        created_at=now,
        updated_at=now,
    )


def get_tag(conn: sqlite3.Connection, tag_id: str) -> Tag | None:
    """Look up a tag by id/slug."""
    row = conn.execute(
        "SELECT id, name, slug, description, created_at, updated_at FROM tags WHERE id = ?",
        (tag_id,),
    ).fetchone()
    if row is None:
        return None
    return Tag(
        id=row[0],
        name=row[1],
        slug=row[2],
        description=row[3],
        created_at=row[4],
        updated_at=row[5],
    )


def list_tags(conn: sqlite3.Connection, limit: int = 100, offset: int = 0) -> dict:
    """List all tags with pagination."""
    total = conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
    sql = (
        "SELECT id, name, slug, description, created_at, updated_at "
        "FROM tags ORDER BY name LIMIT ? OFFSET ?"
    )
    rows = conn.execute(sql, (limit, offset)).fetchall()
    return {
        "tags": [
            {
                "id": r[0],
                "name": r[1],
                "slug": r[2],
                "description": r[3],
                "created_at": r[4],
                "updated_at": r[5],
            }
            for r in rows
        ],
        "pagination": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total,
        },
    }


def update_tag(
    conn: sqlite3.Connection,
    tag_id: str,
    name: str | None = None,
    description: str | None = None,
) -> Tag | None:
    """Update an existing tag's name or description."""
    existing = conn.execute(
        "SELECT id, name, slug, description, created_at, updated_at FROM tags WHERE id = ?",
        (tag_id,),
    ).fetchone()
    if existing is None:
        return None

    new_name = name.strip() if name is not None else existing[1]
    new_slug = _slugify(new_name) if name is not None else existing[2]
    new_description = description if description is not None else existing[3]
    now = _now_iso()

    if name is not None:
        conflict = conn.execute(
            "SELECT id FROM tags WHERE (slug = ? OR name = ?) AND id != ?",
            (new_slug, new_name, tag_id),
        ).fetchone()
        if conflict is not None:
            raise ResourceConflictError("TAG_ALREADY_EXISTS", f"Tag '{new_name}' already exists.")

    try:
        conn.execute(
            "UPDATE tags SET name = ?, slug = ?, description = ?, updated_at = ? WHERE id = ?",
            (new_name, new_slug, new_description, now, tag_id),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ResourceConflictError(
            "TAG_ALREADY_EXISTS", f"Tag '{new_name}' already exists."
        ) from exc

    return get_tag(conn, tag_id)


def delete_tag(conn: sqlite3.Connection, tag_id: str) -> bool:
    """Delete a tag and all its asset assignments (ON DELETE CASCADE)."""
    row = conn.execute(
        "SELECT id FROM tags WHERE id = ?",
        (tag_id,),
    ).fetchone()
    if row is None:
        return False

    conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    conn.commit()
    return True


def assign_tag_to_asset(conn: sqlite3.Connection, asset_id: str, tag_id: str) -> AssetTagAssignment:
    """Assign a tag to an asset (many-to-many)."""
    # Verify tag exists
    tag = get_tag(conn, tag_id)
    if tag is None:
        raise ResourceNotFoundError("TAG_NOT_FOUND", f"Tag '{tag_id}' not found.")

    # Verify asset exists
    if not _asset_exists(conn, asset_id):
        raise ResourceNotFoundError("ASSET_NOT_FOUND", f"Asset '{asset_id}' not found.")

    existing = conn.execute(
        "SELECT created_at FROM asset_tags WHERE asset_id = ? AND tag_id = ?",
        (asset_id, tag_id),
    ).fetchone()
    if existing is not None:
        return AssetTagAssignment(asset_id=asset_id, tag_id=tag_id, created_at=existing[0])

    now = _now_iso()
    conn.execute(
        """
        INSERT INTO asset_tags (asset_id, tag_id, created_at)
        VALUES (?, ?, ?)
        """,
        (asset_id, tag_id, now),
    )
    conn.commit()

    return AssetTagAssignment(asset_id=asset_id, tag_id=tag_id, created_at=now)


def remove_tag_from_asset(conn: sqlite3.Connection, asset_id: str, tag_id: str) -> bool:
    """Remove an asset-tag assignment."""
    cursor = conn.execute(
        "DELETE FROM asset_tags WHERE asset_id = ? AND tag_id = ?",
        (asset_id, tag_id),
    )
    conn.commit()
    return cursor.rowcount > 0


def get_tags_for_asset(conn: sqlite3.Connection, asset_id: str) -> list[Tag]:
    """Return all tags assigned to an asset."""
    rows = conn.execute(
        """
        SELECT t.id, t.name, t.slug, t.description, t.created_at, t.updated_at
        FROM tags t
        JOIN asset_tags at ON t.id = at.tag_id
        WHERE at.asset_id = ?
        ORDER BY t.name
        """,
        (asset_id,),
    ).fetchall()
    return [
        Tag(
            id=r[0],
            name=r[1],
            slug=r[2],
            description=r[3],
            created_at=r[4],
            updated_at=r[5],
        )
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Collection helpers
# ---------------------------------------------------------------------------


def create_collection(
    conn: sqlite3.Connection,
    name: str,
    description: str | None = None,
) -> dict:
    """Create a new collection."""
    cleaned_name = name.strip()
    coll_id = _slugify(cleaned_name)
    now = _now_iso()

    existing = conn.execute(
        "SELECT id FROM collections WHERE id = ? OR LOWER(name) = LOWER(?)",
        (coll_id, cleaned_name),
    ).fetchone()
    if existing is not None:
        raise ResourceConflictError(
            "COLLECTION_ALREADY_EXISTS", f"Collection '{cleaned_name}' already exists."
        )

    try:
        conn.execute(
            """
            INSERT INTO collections (id, name, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (coll_id, cleaned_name, description, now, now),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ResourceConflictError(
            "COLLECTION_ALREADY_EXISTS", f"Collection '{cleaned_name}' already exists."
        ) from exc

    return {
        "collection": {
            "id": coll_id,
            "name": cleaned_name,
            "description": description,
            "created_at": now,
            "updated_at": now,
        }
    }


def get_collection(conn: sqlite3.Connection, collection_id: str) -> dict | None:
    """Look up a collection by id."""
    row = conn.execute(
        "SELECT id, name, description, created_at, updated_at FROM collections WHERE id = ?",
        (collection_id,),
    ).fetchone()
    if row is None:
        return None

    items_rows = conn.execute(
        """
        SELECT asset_id, position, added_at
        FROM collection_items
        WHERE collection_id = ?
        ORDER BY position ASC
        """,
        (collection_id,),
    ).fetchall()

    return {
        "collection": {
            "id": row[0],
            "name": row[1],
            "description": row[2],
            "created_at": row[3],
            "updated_at": row[4],
        },
        "items": [
            {
                "asset_id": r[0],
                "position": r[1],
                "added_at": r[2],
            }
            for r in items_rows
        ],
    }


def list_collections(conn: sqlite3.Connection, limit: int = 100, offset: int = 0) -> dict:
    """List all collections with item counts."""
    total = conn.execute("SELECT COUNT(*) FROM collections").fetchone()[0]
    rows = conn.execute(
        """
        SELECT c.id, c.name, c.description, c.created_at, c.updated_at,
               COUNT(ci.asset_id) as item_count
        FROM collections c
        LEFT JOIN collection_items ci ON c.id = ci.collection_id
        GROUP BY c.id
        ORDER BY c.name
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()

    return {
        "collections": [
            {
                "id": r[0],
                "name": r[1],
                "description": r[2],
                "created_at": r[3],
                "updated_at": r[4],
                "item_count": r[5],
            }
            for r in rows
        ],
        "pagination": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total,
        },
    }


def update_collection(
    conn: sqlite3.Connection,
    collection_id: str,
    name: str | None = None,
    description: str | None = None,
) -> dict | None:
    """Update an existing collection."""
    existing = conn.execute(
        "SELECT id, name, description, created_at, updated_at FROM collections WHERE id = ?",
        (collection_id,),
    ).fetchone()
    if existing is None:
        return None

    new_name = name.strip() if name is not None else existing[1]
    if name is not None:
        _slugify(new_name)  # validate non-empty alphanumeric name
        conflict = conn.execute(
            "SELECT id FROM collections WHERE LOWER(name) = LOWER(?) AND id != ?",
            (new_name, collection_id),
        ).fetchone()
        if conflict is not None:
            raise ResourceConflictError(
                "COLLECTION_ALREADY_EXISTS", f"Collection '{new_name}' already exists."
            )

    new_description = description if description is not None else existing[2]
    now = _now_iso()

    try:
        conn.execute(
            "UPDATE collections SET name = ?, description = ?, updated_at = ? WHERE id = ?",
            (new_name, new_description, now, collection_id),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ResourceConflictError(
            "COLLECTION_ALREADY_EXISTS", f"Collection '{new_name}' already exists."
        ) from exc

    return get_collection(conn, collection_id)


def delete_collection(conn: sqlite3.Connection, collection_id: str) -> bool:
    """Delete a collection and all its items (ON DELETE CASCADE)."""
    row = conn.execute(
        "SELECT id FROM collections WHERE id = ?",
        (collection_id,),
    ).fetchone()
    if row is None:
        return False

    conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,))
    conn.commit()
    return True


def add_asset_to_collection(
    conn: sqlite3.Connection,
    collection_id: str,
    asset_id: str,
    position: int | None = None,
) -> dict:
    """Add an asset to a collection with an explicit position, or append at end."""
    # Verify collection exists
    collection = get_collection(conn, collection_id)
    if collection is None:
        raise ResourceNotFoundError(
            "COLLECTION_NOT_FOUND", f"Collection '{collection_id}' not found."
        )

    # Verify asset exists
    if not _asset_exists(conn, asset_id):
        raise ResourceNotFoundError("ASSET_NOT_FOUND", f"Asset '{asset_id}' not found.")

    now = _now_iso()

    try:
        if position is not None:
            # Reorder existing items at or after the insertion point (excluding this asset)
            conn.execute(
                """
                UPDATE collection_items
                SET position = position + 1
                WHERE collection_id = ? AND position >= ? AND asset_id != ?
                """,
                (collection_id, position, asset_id),
            )
        else:
            # Find the max position and append
            max_pos = conn.execute(
                "SELECT COALESCE(MAX(position), -1) FROM collection_items WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()[0]
            position = max_pos + 1

        conn.execute(
            """
            INSERT INTO collection_items (collection_id, asset_id, position, added_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(collection_id, asset_id) DO UPDATE SET
                position = excluded.position,
                added_at = excluded.added_at
            """,
            (collection_id, asset_id, position, now),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "collection_id": collection_id,
        "asset_id": asset_id,
        "position": position,
        "added_at": now,
    }


def remove_asset_from_collection(
    conn: sqlite3.Connection,
    collection_id: str,
    asset_id: str,
) -> bool:
    """Remove an asset from a collection."""
    cursor = conn.execute(
        "DELETE FROM collection_items WHERE collection_id = ? AND asset_id = ?",
        (collection_id, asset_id),
    )
    conn.commit()
    return cursor.rowcount > 0


def reorder_collection(
    conn: sqlite3.Connection,
    collection_id: str,
    asset_ids: list[str],
) -> dict:
    """Reorder all items in a collection by providing the desired asset_id sequence."""
    # Verify collection exists
    collection = get_collection(conn, collection_id)
    if collection is None:
        raise ResourceNotFoundError(
            "COLLECTION_NOT_FOUND", f"Collection '{collection_id}' not found."
        )

    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError("Duplicate asset IDs in reorder request.")

    existing_ids = {item["asset_id"] for item in collection["items"]}
    if set(asset_ids) != existing_ids:
        raise ValueError(
            "Reorder asset_ids must match the exact set of assets currently in the collection."
        )

    try:
        for position, asset_id in enumerate(asset_ids):
            conn.execute(
                """
                UPDATE collection_items
                SET position = ?
                WHERE collection_id = ? AND asset_id = ?
                """,
                (position, collection_id, asset_id),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return get_collection(conn, collection_id)


def get_collection_items(
    conn: sqlite3.Connection,
    collection_id: str,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List items in a collection, ordered by position."""
    collection = get_collection(conn, collection_id)
    if collection is None:
        return {
            "collection_id": collection_id,
            "items": [],
            "pagination": {"total": 0, "limit": limit, "offset": offset, "has_more": False},
        }

    total = len(collection["items"])
    items = collection["items"][offset : offset + limit]
    return {
        "collection_id": collection_id,
        "items": items,
        "pagination": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total,
        },
    }
