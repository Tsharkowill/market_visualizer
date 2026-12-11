"""Application service for workspace/visualization configuration CRUD (MV-017).

Provides CRUD operations via SQLite — importable directly from scripts,
no FastAPI dependency.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from market_visualizer.workspaces.models import (
    validate_visualization_config,
    validate_workspace_layout,
)

if TYPE_CHECKING:
    pass

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat()


def _generate_id() -> str:
    """Generate a deterministic UUID-based ID string."""
    return f"mv_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------------------
# Visualization config helpers
# ---------------------------------------------------------------------------


def create_visualization_config(
    conn: sqlite3.Connection,
    title: str,
    config_dict: dict,
) -> dict:
    """Create a new visualization config, validating the config dict.

    Args:
        conn: SQLite connection (transactions enabled).
        title: Human-readable title.
        config_dict: Dict to validate and serialize as JSON.

    Returns:
        Dict representation of the created config.

    Raises:
        ValueError: On invalid config or title.
    """
    if not title or not title.strip():
        raise ValueError("Title is required.")

    # Validate config shape and schema_version
    validated = validate_visualization_config(config_dict)
    config_json = validated.model_dump_json()

    now = _now_iso()
    viz_id = _generate_id()

    conn.execute(
        """
        INSERT INTO visualization_configs
            (id, title, kind, schema_version, config_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (viz_id, title, validated.kind, 1, config_json, now, now),
    )
    conn.commit()

    return {
        "id": viz_id,
        "title": title,
        "kind": validated.kind,
        "schema_version": 1,
        "config": config_dict,
        "created_at": now,
        "updated_at": now,
    }


def get_visualization_config(conn: sqlite3.Connection, viz_id: str) -> dict | None:
    """Look up a visualization config by id."""
    row = conn.execute(
        """
        SELECT id, title, kind, schema_version, config_json, created_at, updated_at
        FROM visualization_configs
        WHERE id = ?
        """,
        (viz_id,),
    ).fetchone()
    if row is None:
        return None

    return {
        "id": row[0],
        "title": row[1],
        "kind": row[2],
        "schema_version": row[3],
        "config": json.loads(row[4]),
        "created_at": row[5],
        "updated_at": row[6],
    }


def list_visualization_configs(
    conn: sqlite3.Connection,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all visualization configs with pagination."""
    total = conn.execute("SELECT COUNT(*) FROM visualization_configs").fetchone()[0]
    rows = conn.execute(
        """
        SELECT id, title, kind, schema_version, config_json, created_at, updated_at
        FROM visualization_configs
        ORDER BY updated_at DESC
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()

    return {
        "visualization_configs": [
            {
                "id": r[0],
                "title": r[1],
                "kind": r[2],
                "schema_version": r[3],
                "config": json.loads(r[4]),
                "created_at": r[5],
                "updated_at": r[6],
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


def update_visualization_config(
    conn: sqlite3.Connection,
    viz_id: str,
    title: str | None = None,
    config_dict: dict | None = None,
) -> dict | None:
    """Update an existing visualization config."""
    existing = conn.execute(
        """
        SELECT id, title, kind, schema_version, config_json, created_at, updated_at
        FROM visualization_configs
        WHERE id = ?
        """,
        (viz_id,),
    ).fetchone()
    if existing is None:
        return None

    new_title = title if title is not None else existing[1]
    now = _now_iso()

    if config_dict is not None:
        validated = validate_visualization_config(config_dict)
        new_kind = validated.kind
        config_json = validated.model_dump_json()
    else:
        new_kind = existing[2]
        config_json = existing[4]

    conn.execute(
        """
        UPDATE visualization_configs
        SET title = ?, kind = ?, config_json = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_title, new_kind, config_json, now, viz_id),
    )
    conn.commit()

    return get_visualization_config(conn, viz_id)


def delete_visualization_config(conn: sqlite3.Connection, viz_id: str) -> bool:
    """Delete a visualization config."""
    row = conn.execute("SELECT id FROM visualization_configs WHERE id = ?", (viz_id,)).fetchone()
    if row is None:
        return False

    conn.execute("DELETE FROM visualization_configs WHERE id = ?", (viz_id,))
    conn.commit()
    return True


# ---------------------------------------------------------------------------
# Workspace helpers
# ---------------------------------------------------------------------------


def _validate_panels_reference_viz(
    conn: sqlite3.Connection,
    panels: list,
) -> list[str]:
    """Validate that every panel's visualization_id references an existing viz.

    Returns a list of non-existent viz_ids (empty if all valid).
    """
    viz_ids = [p["visualization_id"] for p in panels]
    placeholders = ",".join("?" for _ in viz_ids)
    rows = conn.execute(
        f"SELECT id FROM visualization_configs WHERE id IN ({placeholders})",
        viz_ids,
    ).fetchall()
    existing_ids = {r[0] for r in rows}
    return [vid for vid in viz_ids if vid not in existing_ids]


def create_workspace(
    conn: sqlite3.Connection,
    name: str,
    description: str | None,
    layout_dict: dict,
) -> dict:
    """Create a new workspace.

    Validates layout shape, schema_version, and that all panel
    visualization_ids reference existing visualization_configs.

    Returns:
        Dict representation of the created workspace.

    Raises:
        ValueError: On invalid layout, schema_version, or broken references.
    """
    if not name or not name.strip():
        raise ValueError("Workspace name is required.")

    # Validate layout
    validated_layout = validate_workspace_layout(layout_dict)

    # Check panels reference existing visualization configs
    broken_refs = _validate_panels_reference_viz(
        conn,
        [p.model_dump() for p in validated_layout.panels],
    )
    if broken_refs:
        raise ValueError(f"Visualization IDs not found in visualization_configs: {broken_refs}")

    now = _now_iso()
    ws_id = _generate_id()
    layout_json = validated_layout.model_dump_json()

    conn.execute(
        """
        INSERT INTO workspaces
            (id, name, description, schema_version, layout_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (ws_id, name, description, 1, layout_json, now, now),
    )
    conn.commit()

    return {
        "id": ws_id,
        "name": name,
        "description": description,
        "schema_version": 1,
        "layout": validated_layout.model_dump(),
        "created_at": now,
        "updated_at": now,
    }


def get_workspace(conn: sqlite3.Connection, ws_id: str) -> dict | None:
    """Look up a workspace by id."""
    row = conn.execute(
        """
        SELECT id, name, description, schema_version, layout_json, created_at, updated_at
        FROM workspaces
        WHERE id = ?
        """,
        (ws_id,),
    ).fetchone()
    if row is None:
        return None

    return {
        "id": row[0],
        "name": row[1],
        "description": row[2],
        "schema_version": row[3],
        "layout": json.loads(row[4]),
        "created_at": row[5],
        "updated_at": row[6],
    }


def list_workspaces(
    conn: sqlite3.Connection,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all workspaces with pagination."""
    total = conn.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0]
    rows = conn.execute(
        """
        SELECT id, name, description, schema_version, layout_json, created_at, updated_at
        FROM workspaces
        ORDER BY updated_at DESC
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()

    return {
        "workspaces": [
            {
                "id": r[0],
                "name": r[1],
                "description": r[2],
                "schema_version": r[3],
                "layout": json.loads(r[4]),
                "created_at": r[5],
                "updated_at": r[6],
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


def update_workspace(
    conn: sqlite3.Connection,
    ws_id: str,
    name: str | None = None,
    description: str | None = None,
    layout_dict: dict | None = None,
) -> dict | None:
    """Update an existing workspace."""
    existing = conn.execute(
        """
        SELECT id, name, description, schema_version, layout_json, created_at, updated_at
        FROM workspaces
        WHERE id = ?
        """,
        (ws_id,),
    ).fetchone()
    if existing is None:
        return None

    new_name = name if name is not None else existing[1]
    new_description = description if description is not None else existing[2]
    now = _now_iso()

    if layout_dict is not None:
        validated_layout = validate_workspace_layout(layout_dict)
        # Check panels reference existing visualization configs
        broken_refs = _validate_panels_reference_viz(
            conn,
            [p.model_dump() for p in validated_layout.panels],
        )
        if broken_refs:
            raise ValueError(f"Visualization IDs not found in visualization_configs: {broken_refs}")
        layout_json = validated_layout.model_dump_json()
    else:
        layout_json = existing[4]

    conn.execute(
        """
        UPDATE workspaces
        SET name = ?, description = ?, layout_json = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_name, new_description, layout_json, now, ws_id),
    )
    conn.commit()

    return get_workspace(conn, ws_id)


def delete_workspace(conn: sqlite3.Connection, ws_id: str) -> bool:
    """Delete a workspace."""
    row = conn.execute("SELECT id FROM workspaces WHERE id = ?", (ws_id,)).fetchone()
    if row is None:
        return False

    conn.execute("DELETE FROM workspaces WHERE id = ?", (ws_id,))
    conn.commit()
    return True
