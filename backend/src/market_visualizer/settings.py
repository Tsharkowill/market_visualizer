"""Application settings — read from environment variables, no hardcoded paths."""

import os


def _get_env(key: str, default: str) -> str:
    """Return environment variable value or default."""
    value = os.environ.get(key, "").strip()
    return value or default


class Settings:
    """Centralized configuration backed by environment variables."""

    market_data_lake_path: str = _get_env("MARKET_DATA_LAKE_PATH", "/data/market_data")
    app_data_dir: str = _get_env("APP_DATA_DIR", "/data/app")
    _app_dir = _get_env("APP_DATA_DIR", "/data/app")
    sqlite_db_path: str = _get_env("SQLITE_DB_PATH", os.path.join(_app_dir, "market_visualizer.db"))
    api_port: int = int(_get_env("API_PORT", "8000"))


settings = Settings()
