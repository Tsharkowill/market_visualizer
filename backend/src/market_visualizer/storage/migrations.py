"""Lightweight numbered SQL migration runner."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

# Migration directory lives alongside this module.
_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

# Ordered list of migration filenames (sorted by version prefix).
_MIGRATION_FILES: list[str] = sorted(
    f.name for f in _MIGRATIONS_DIR.iterdir() if f.suffix == ".sql"
)


def _get_installed_versions(conn: sqlite3.Connection) -> set:
    """Return the set of already-applied migration versions."""
    cursor = conn.execute("SELECT version FROM schema_migrations ORDER BY version")
    return {row[0] for row in cursor.fetchall()}


def _split_sql_statements(sql: str) -> list[str]:
    """Split a migration script into complete SQL statements."""
    statements: list[str] = []
    buffer: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        candidate = "\n".join(buffer)
        if sqlite3.complete_statement(candidate):
            statements.append(candidate.strip())
            buffer.clear()
    remainder = "\n".join(buffer).strip()
    if remainder:
        statements.append(remainder)
    return statements


def apply_migrations(conn: sqlite3.Connection) -> None:
    """Run any pending SQL migrations in version order.

    Creates the ``schema_migrations`` tracking table if missing,
    then executes every ``NNN_name.sql`` whose version is not yet recorded
    atomically within a transaction.
    """
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version   TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    conn.commit()

    installed = _get_installed_versions(conn)
    applied: list[str] = []

    for filename in _MIGRATION_FILES:
        version = filename.split("_")[0]  # e.g. "001"
        if version in installed:
            continue

        sql_path = _MIGRATIONS_DIR / filename
        with open(sql_path, encoding="utf-8") as f:
            sql = f.read().strip()

        statements = _split_sql_statements(sql)
        try:
            for stmt in statements:
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, datetime.now(UTC).isoformat()),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        applied.append(version)

    if applied:
        pass  # Silent — caller can log if desired.


# Convenience: load migration SQL without executing (for testing / introspection).


def get_migration_sql(filename: str) -> str:
    """Return the raw SQL text of a named migration file."""
    sql_path = _MIGRATIONS_DIR / filename
    return sql_path.read_text(encoding="utf-8").strip()
