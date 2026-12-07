"""Contract tests — verify API responses match the OpenAPI schema."""

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from market_visualizer.main import app


@pytest.fixture()
def openapi_schema() -> dict:
    """Load the canonical OpenAPI schema from the exported JSON file."""
    schema_path = _find_openapi_json()
    return json.loads(schema_path.read_text(encoding="utf-8"))


def _find_openapi_json() -> Path:
    """Locate the exported OpenAPI JSON file."""
    root = Path(__file__).resolve().parent.parent.parent
    candidate = root / "backend" / "openapi.json"
    if candidate.is_file():
        return candidate
    # Fallback: try generating on-the-fly (for CI without pre-export).
    export_script = root / "scripts" / "export_openapi.py"
    if export_script.is_file():
        import subprocess
        import sys

        subprocess.run([sys.executable, str(export_script)], cwd=root)
    return candidate


@pytest.mark.anyio
async def test_health_response_matches_openapi_schema(openapi_schema: dict) -> None:
    """Verify /api/v1/health response conforms to the OpenAPI schema."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()

    # 1. Extract the expected schema from the OpenAPI spec.
    health_op = openapi_schema["paths"]["/api/v1/health"]["get"]
    expected_schema = health_op["responses"]["200"]["content"]["application/json"]["schema"]

    # 2. If the schema has a $ref, resolve it to the actual component schema.
    if "$ref" in expected_schema:
        ref_name = expected_schema["$ref"].split("/")[-1]
        expected_type_def = openapi_schema["components"]["schemas"][ref_name]
    else:
        expected_type_def = expected_schema

    # 3. Validate required fields exist in response.
    required_fields = set(expected_type_def.get("required", []))
    assert required_fields.issubset(body.keys()), (
        f"Response missing required fields: {required_fields - body.keys()}"
    )

    # 4. Validate field types match.
    properties = expected_type_def.get("properties", {})
    for field_name, field_schema in properties.items():
        if field_name in body:
            expected_type = field_schema.get("type")
            actual_value = body[field_name]
            _assert_type_match(expected_type, actual_value, field_name)


def _assert_type_match(expected_type: str, actual_value: object, field_name: str) -> None:
    """Assert that actual_value matches the expected JSON schema type."""
    type_map = {
        "string": str,
        "number": (int, float),
        "integer": int,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    expected_py_type = type_map.get(expected_type)
    if expected_py_type and not isinstance(actual_value, expected_py_type):
        pytest.fail(
            f"Field '{field_name}': expected type {expected_type}, "
            f"got {type(actual_value).__name__} (value={actual_value!r})"
        )
