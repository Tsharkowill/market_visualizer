"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from market_visualizer import __version__
from market_visualizer.api.routes.assets_routes import router as assets_router
from market_visualizer.api.routes.datasets_routes import router as datasets_router
from market_visualizer.exceptions import ErrorDetails
from market_visualizer.settings import settings


class HealthResponse(BaseModel):
    """Typed health check response."""

    status: str
    version: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup/shutdown hooks."""
    # Startup: log configuration (no secrets)
    app.state.settings = settings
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
