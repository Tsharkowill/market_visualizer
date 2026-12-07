"""Tests for the health endpoint — no market data required."""

import pytest
from httpx import ASGITransport, AsyncClient

from market_visualizer.main import app


@pytest.mark.anyio
async def test_health_returns_200() -> None:
    """Health endpoint returns 200 with typed JSON."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"
    # Only status and version fields expected
    assert set(body.keys()) == {"status", "version"}
