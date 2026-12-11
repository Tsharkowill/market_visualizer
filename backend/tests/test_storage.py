"""Tests for the storage module — SQLite connection and migration runner.

All tests use temporary SQLite databases (tmp_path) — never the real application DB.
"""

from pathlib import Path

from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import (
    apply_migrations,
    get_migration_sql,
)

# ---------------------------------------------------------------------------
# Connection tests
# ---------------------------------------------------------------------------


def test_connection_creates_parent_dirs(tmp_path: Path) -> None:
    """get_connection creates missing parent directories."""
    db_path = str(tmp_path / "sub1" / "sub2" / "test.db")
    conn = get_connection(db_path)
    assert conn is not None
    assert Path(db_path).exists()
    conn.close()


def test_connection_foreign_keys_enabled(tmp_path: Path) -> None:
    """PRAGMA foreign_keys = ON is active."""
    conn = get_connection(str(tmp_path / "fk.db"))
    result = conn.execute("PRAGMA foreign_keys").fetchone()
    assert result is not None
    assert result[0] == 1
    conn.close()


def test_connection_wal_mode(tmp_path: Path) -> None:
    """PRAGMA journal_mode = WAL is active."""
    conn = get_connection(str(tmp_path / "wal.db"))
    result = conn.execute("PRAGMA journal_mode").fetchone()
    assert result is not None
    assert result[0] == "wal"
    conn.close()


def test_connection_busy_timeout(tmp_path: Path) -> None:
    """PRAGMA busy_timeout = 5000 is set."""
    conn = get_connection(str(tmp_path / "busy.db"))
    result = conn.execute("PRAGMA busy_timeout").fetchone()
    assert result is not None
    assert result[0] == 5000
    conn.close()


# ---------------------------------------------------------------------------
# Migration runner tests
# ---------------------------------------------------------------------------


def test_apply_migrations_creates_tracking_table(tmp_path: Path) -> None:
    """Running migrations creates the schema_migrations table."""
    conn = get_connection(str(tmp_path / "mig.db"))
    apply_migrations(conn)
    table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    ).fetchone()
    assert table is not None
    conn.close()


def test_apply_migrations_runs_001(tmp_path: Path) -> None:
    """Migration 001 is applied and recorded."""
    conn = get_connection(str(tmp_path / "mig.db"))
    apply_migrations(conn)
    row = conn.execute(
        "SELECT version, applied_at FROM schema_migrations WHERE version='001'"
    ).fetchone()
    assert row is not None
    assert row[0] == "001"
    assert row[1] is not None  # ISO timestamp
    conn.close()


def test_apply_migrations_idempotent(tmp_path: Path) -> None:
    """Running migrations twice does not duplicate records."""
    conn = get_connection(str(tmp_path / "mig.db"))
    apply_migrations(conn)
    apply_migrations(conn)
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    versions = [r[0] for r in rows]
    assert versions.count("001") == 1
    conn.close()


def test_apply_migrations_with_custom_migration(tmp_path: Path) -> None:
    """A dynamically added migration runs correctly on first pass and skips on second."""
    conn = get_connection(str(tmp_path / "mig.db"))
    apply_migrations(conn)

    # Add a fake migration 999 (high version number so it doesn't collide).
    migrations_dir = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "market_visualizer"
        / "storage"
        / "migrations"
    )
    fake_sql = migrations_dir / "999_custom_test.sql"
    fake_sql.write_text("CREATE TABLE IF NOT EXISTS test_marker (id INTEGER PRIMARY KEY);")

    try:
        # Re-import to pick up new file.
        import importlib

        import market_visualizer.storage.migrations as mig_mod

        importlib.reload(mig_mod)

        mig_mod.apply_migrations(conn)

        # 999 should be applied.
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='test_marker'"
        ).fetchone()
        assert table_exists is not None

        # Record the count before second run.
        count_before = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]

        # Run again — should not add duplicates.
        importlib.reload(mig_mod)
        mig_mod.apply_migrations(conn)

        count_after = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
        assert count_after == count_before
    finally:
        if fake_sql.exists():
            fake_sql.unlink()
            # Re-import to remove the deleted file from _MIGRATION_FILES.
            importlib.reload(mig_mod)


def test_get_migration_sql_001() -> None:
    """Retrieving migration SQL returns the content."""
    sql = get_migration_sql("001_initial.sql")
    assert "001_initial.sql" in sql.lower() or len(sql) > 0


def test_foreign_key_cascade(tmp_path: Path) -> None:
    """Foreign key constraints are enforced."""
    conn = get_connection(str(tmp_path / "fk.db"))
    conn.executescript("""
        CREATE TABLE parent (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE child (
            id TEXT PRIMARY KEY,
            parent_id TEXT NOT NULL,
            FOREIGN KEY (parent_id) REFERENCES parent(id) ON DELETE CASCADE
        );
    """)
    conn.execute("INSERT INTO parent VALUES ('p1', 'test')")
    conn.execute("INSERT INTO child VALUES ('c1', 'p1')")

    # Deleting parent should cascade to child.
    conn.execute("DELETE FROM parent WHERE id='p1'")
    child = conn.execute("SELECT * FROM child").fetchone()
    assert child is None
    conn.close()
