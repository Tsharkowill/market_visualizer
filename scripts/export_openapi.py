#!/usr/bin/env python3
"""Export the FastAPI app's OpenAPI schema to JSON — offline, deterministic.

Usage:
    python scripts/export_openapi.py [--output PATH]

Writes the canonical OpenAPI JSON document without starting a live server.
Intended for OpenAPI spec validation and TypeScript type generation.
"""

import argparse
import json
import sys
from pathlib import Path

# Ensure the backend package is importable.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_ROOT = _REPO_ROOT / "backend"
_DEFAULT_OUTPUT = _BACKEND_ROOT / "openapi.json"
sys.path.insert(0, str(_BACKEND_ROOT / "src"))

from market_visualizer.main import app  # noqa: E402


def export_openapi(output_path: str | Path = _DEFAULT_OUTPUT) -> None:
    """Export the FastAPI OpenAPI schema to a JSON file."""
    openapi_schema = app.openapi()

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(openapi_schema, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI schema to {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export FastAPI OpenAPI schema to JSON")
    parser.add_argument(
        "--output",
        default=str(_DEFAULT_OUTPUT),
        help="Output path for the OpenAPI JSON file (default: <repo>/backend/openapi.json)",
    )
    args = parser.parse_args()
    export_openapi(args.output)


if __name__ == "__main__":
    main()
