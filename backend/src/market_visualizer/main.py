"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from market_visualizer import __version__
from market_visualizer.api.routes.analytics_routes import (
    router as analytics_router,
)
from market_visualizer.api.routes.assets_routes import router as assets_router
from market_visualizer.api.routes.classification_tag_collection_routes import (
    router as classification_router,
)
from market_visualizer.api.routes.comparison_routes import (
    router as comparison_router,
)
from market_visualizer.api.routes.datasets_routes import router as datasets_router
from market_visualizer.api.routes.export_routes import router as export_router
from market_visualizer.api.routes.workspace_routes import router as workspace_router
from market_visualizer.assets.registry import sync_from_discovery
from market_visualizer.catalog.discovery import refresh_discovery
from market_visualizer.exceptions import ErrorDetails
from market_visualizer.settings import settings
from market_visualizer.storage.connection import get_connection
from market_visualizer.storage.migrations import apply_migrations

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    """Typed health check response."""

    status: str
    version: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup/shutdown hooks."""
    # Startup: configure settings, run database migrations, and sync asset registry
    app.state.settings = settings
    conn = get_connection(settings.sqlite_db_path)
    apply_migrations(conn)

    # Sync discovered assets into the canonical registry
    # Re-discover to ensure the cache is fresh, then upsert into SQLite
    refresh_discovery("yfinance-eq-ohlcv", lake_root=Path(settings.market_data_lake_path))
    from market_visualizer.catalog.discovery import get_discovery_result

    discovery = get_discovery_result("yfinance-eq-ohlcv")
    if discovery is not None:
        new_count = sync_from_discovery(conn, discovery)
        logger.info("Asset registry synced: %d new assets", new_count)

    conn.close()
    logger.info("SQLite migrations applied successfully")
    yield
    # Shutdown: nothing to clean up yet


app = FastAPI(
    title="Market Visualizer",
    version=__version__,
    lifespan=lifespan,
)


# Register domain routers (after health endpoint so it appears first in docs)
app.include_router(datasets_router)
app.include_router(assets_router)
app.include_router(classification_router)
app.include_router(comparison_router)
app.include_router(export_router)
app.include_router(analytics_router)
app.include_router(workspace_router)


@app.get("/api/v1/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint — confirms the API is running."""
    return HealthResponse(status="ok", version=__version__)


@app.exception_handler(Exception)
async def global_exception_handler(request, exc: Exception) -> JSONResponse:
    """Catch-all: returns a safe error envelope, never stack traces."""
    error = ErrorDetails(
        code="INTERNAL_ERROR",
        message="An unexpected error occurred.",
    )
    return JSONResponse(
        status_code=500,
        content={"error": error.model_dump()},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException) -> JSONResponse:
    """Map HTTPException (including raise_not_found) to the error envelope."""
    # exc.detail may already be ErrorDetails.model_dump() (a dict with error=...)
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        error_body = exc.detail
    elif isinstance(exc.detail, dict):
        error_body = {"error": exc.detail}
    else:
        error_body = {
            "error": ErrorDetails(
                code="HTTP_ERROR",
                message=str(exc.detail) if exc.detail else "Unknown error",
            ).model_dump()
        }
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body,
    )
