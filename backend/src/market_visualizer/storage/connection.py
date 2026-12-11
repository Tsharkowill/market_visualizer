"""SQLite connection management with required pragmas."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def _ensure_parent_dir(db_path: str) -> None:
    """Create parent directories for the database file if they do not exist."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection with required pragmas.

    Creates parent directories for *db_path* if missing.
    Enables foreign keys, WAL journal mode, and a 5-second busy timeout.
    """
    _ensure_parent_dir(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def connection_scope(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection, commit/rollback on exit, and always close it."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
