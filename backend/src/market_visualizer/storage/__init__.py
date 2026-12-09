"""SQLite application metadata storage — connection lifecycle and migrations."""

from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import apply_migrations

__all__ = ["get_connection", "apply_migrations"]
