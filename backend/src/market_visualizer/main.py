"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from market_visualizer import __version__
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


@app.get("/api/v1/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint — confirms the API is running."""
    return HealthResponse(status="ok", version=__version__)


@app.exception_handler(Exception)
async def global_exception_handler(request, exc: Exception) -> JSONResponse:
    """Catch-all: returns a safe error envelope, never stack traces."""
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
            }
        },
    )
