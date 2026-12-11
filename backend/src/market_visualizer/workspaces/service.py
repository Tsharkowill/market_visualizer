"""Application service for workspace/visualization configuration CRUD (MV-017).

Provides CRUD operations via SQLite — importable directly from scripts,
no FastAPI dependency. Validates schema_version == 1 on both write and read.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime

from market_visualizer.workspaces.models import (
    validate_visualization_config,
    validate_workspace_layout,
)


class InvalidConfigError(ValueError):
    """Raised when a stored visualization config or workspace layout fails read validation."""


class ResourceInUseError(ValueError):
    """Raised when attempting to delete a visualization config still referenced by workspaces."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat()


def _generate_id() -> str:
    """Generate a UUID-based ID string."""
    return f"mv_{uuid.uuid4().hex[:12]}"


def _deserialize_and_validate_viz_row(row: tuple) -> dict:
    """Deserialize and validate a visualization_configs row on read."""
    viz_id, title, kind, schema_version, config_json, created_at, updated_at = row
    if schema_version != 1:
        raise InvalidConfigError(
            f"Visualization config '{viz_id}' has unsupported schema_version: {schema_version}."
        )
    try:
        raw_config = json.loads(config_json)
    except json.JSONDecodeError as exc:
        raise InvalidConfigError(
            f"Visualization config '{viz_id}' contains malformed JSON."
        ) from exc
    try:
        validated = validate_visualization_config(raw_config)
    except ValueError as exc:
        raise InvalidConfigError(
            f"Visualization config '{viz_id}' failed validation: {exc}"
        ) from exc

    return {
        "id": viz_id,
        "title": title,
        "kind": validated.kind,
        "schema_version": 1,
        "config": validated.model_dump(mode="json"),
        "created_at": created_at,
        "updated_at": updated_at,
    }


def _deserialize_and_validate_workspace_row(row: tuple) -> dict:
    """Deserialize and validate a workspaces row on read."""
    ws_id, name, description, schema_version, layout_json, created_at, updated_at = row
    if schema_version != 1:
        raise InvalidConfigError(
            f"Workspace '{ws_id}' has unsupported schema_version: {schema_version}."
        )
    try:
        raw_layout = json.loads(layout_json)
    except json.JSONDecodeError as exc:
        raise InvalidConfigError(f"Workspace '{ws_id}' contains malformed layout JSON.") from exc
    try:
        validated_layout = validate_workspace_layout(raw_layout)
    except ValueError as exc:
        raise InvalidConfigError(f"Workspace '{ws_id}' layout failed validation: {exc}") from exc

    return {
        "id": ws_id,
        "name": name,
        "description": description,
        "schema_version": 1,
        "layout": validated_layout.model_dump(mode="json"),
        "created_at": created_at,
        "updated_at": updated_at,
    }


# ---------------------------------------------------------------------------
# Visualization config helpers
# ---------------------------------------------------------------------------


def create_visualization_config(
    conn: sqlite3.Connection,
    title: str,
    config_dict: dict,
) -> dict:
    """Create a new visualization config, validating the config dict."""
    if not title or not title.strip():
        raise ValueError("Title is required.")

    cleaned_title = title.strip()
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
        (viz_id, cleaned_title, validated.kind, 1, config_json, now, now),
    )
    conn.commit()

    return {
        "id": viz_id,
        "title": cleaned_title,
        "kind": validated.kind,
        "schema_version": 1,
        "config": validated.model_dump(mode="json"),
        "created_at": now,
        "updated_at": now,
    }


def get_visualization_config(conn: sqlite3.Connection, viz_id: str) -> dict | None:
    """Look up and validate a visualization config by id."""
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

    return _deserialize_and_validate_viz_row(row)


def list_visualization_configs(
    conn: sqlite3.Connection,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all visualization configs with pagination (validated on read)."""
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
        "visualization_configs": [_deserialize_and_validate_viz_row(r) for r in rows],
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

    if title is not None and not title.strip():
        raise ValueError("Title cannot be empty or whitespace.")

    new_title = title.strip() if title is not None else existing[1]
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


def _find_workspaces_referencing_viz(conn: sqlite3.Connection, viz_id: str) -> list[str]:
    """Return IDs of workspaces whose layout panels reference *viz_id*."""
    referencing: list[str] = []
    rows = conn.execute("SELECT id, layout_json FROM workspaces").fetchall()
    for ws_id, layout_json in rows:
        try:
            layout = json.loads(layout_json)
        except json.JSONDecodeError:
            continue
        panels = layout.get("panels", []) if isinstance(layout, dict) else []
        if any(isinstance(p, dict) and p.get("visualization_id") == viz_id for p in panels):
            referencing.append(ws_id)
    return referencing


def delete_visualization_config(conn: sqlite3.Connection, viz_id: str) -> bool:
    """Delete a visualization config if it is not referenced by any workspace."""
    row = conn.execute("SELECT id FROM visualization_configs WHERE id = ?", (viz_id,)).fetchone()
    if row is None:
        return False

    referencing = _find_workspaces_referencing_viz(conn, viz_id)
    if referencing:
        raise ResourceInUseError(
            f"Visualization config '{viz_id}' is still referenced by workspace(s): {referencing}."
        )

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
    """Create a new workspace inside a transaction."""
    if not name or not name.strip():
        raise ValueError("Workspace name is required.")

    cleaned_name = name.strip()
    validated_layout = validate_workspace_layout(layout_dict)

    now = _now_iso()
    ws_id = _generate_id()
    layout_json = validated_layout.model_dump_json()

    try:
        broken_refs = _validate_panels_reference_viz(
            conn,
            [p.model_dump() for p in validated_layout.panels],
        )
        if broken_refs:
            raise ValueError(f"Visualization IDs not found in visualization_configs: {broken_refs}")

        conn.execute(
            """
            INSERT INTO workspaces
                (id, name, description, schema_version, layout_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (ws_id, cleaned_name, description, 1, layout_json, now, now),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "id": ws_id,
        "name": cleaned_name,
        "description": description,
        "schema_version": 1,
        "layout": validated_layout.model_dump(mode="json"),
        "created_at": now,
        "updated_at": now,
    }


def get_workspace(conn: sqlite3.Connection, ws_id: str) -> dict | None:
    """Look up and validate a workspace by id."""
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

    return _deserialize_and_validate_workspace_row(row)


def list_workspaces(
    conn: sqlite3.Connection,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all workspaces with pagination (validated on read)."""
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
        "workspaces": [_deserialize_and_validate_workspace_row(r) for r in rows],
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
    """Update an existing workspace inside a transaction."""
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

    if name is not None and not name.strip():
        raise ValueError("Workspace name cannot be empty or whitespace.")

    new_name = name.strip() if name is not None else existing[1]
    new_description = description if description is not None else existing[2]
    now = _now_iso()

    try:
        if layout_dict is not None:
            validated_layout = validate_workspace_layout(layout_dict)
            broken_refs = _validate_panels_reference_viz(
                conn,
                [p.model_dump() for p in validated_layout.panels],
            )
            if broken_refs:
                raise ValueError(
                    f"Visualization IDs not found in visualization_configs: {broken_refs}"
                )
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
    except Exception:
        conn.rollback()
        raise

    return get_workspace(conn, ws_id)


def delete_workspace(conn: sqlite3.Connection, ws_id: str) -> bool:
    """Delete a workspace."""
    row = conn.execute("SELECT id FROM workspaces WHERE id = ?", (ws_id,)).fetchone()
    if row is None:
        return False

    conn.execute("DELETE FROM workspaces WHERE id = ?", (ws_id,))
    conn.commit()
    return True
