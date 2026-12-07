#!/usr/bin/env python3
"""Check that generated TypeScript API types are in sync with the OpenAPI schema.

Usage:
    python scripts/check_openapi_types.py [--output PATH]

1. Exports the current FastAPI OpenAPI schema to a temp file.
2. Regenerates TypeScript types from that temp file into another temp file.
3. Compares the regenerated file against the committed generated.ts.
4. Exits 0 if they match, 1 if they differ (types are stale).
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
_FRONTEND_ROOT = Path(__file__).resolve().parent.parent / "frontend"
GENERATED_TS = _FRONTEND_ROOT / "src" / "api" / "generated.ts"
_OPENAPI_EXPORT = "backend/openapi.json"  # matches export_openapi.py default


def run_command(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a subprocess and raise on failure."""
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0:
        print(f"Command failed: {' '.join(cmd)}\n{result.stderr}", file=sys.stderr)
        sys.exit(result.returncode)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Check generated API types are up to date")
    parser.add_argument(
        "--output",
        default=_OPENAPI_EXPORT,
        help="Path to the committed OpenAPI JSON (default: backend/openapi.json)",
    )
    args = parser.parse_args()

    # Step 1: Export fresh OpenAPI schema.
    export_script = Path(__file__).resolve().parent / "export_openapi.py"
    tmp_openapi = Path(tempfile.mktemp(suffix=".json"))
    run_command(
        [sys.executable, str(export_script), "--output", str(tmp_openapi)],
        cwd=Path(__file__).resolve().parent.parent,
    )

    # Step 2: Regenerate TypeScript types from the fresh export.
    tmp_ts = Path(tempfile.mktemp(suffix=".ts"))
    run_command(
        ["npx", "openapi-typescript", str(tmp_openapi), "--output", str(tmp_ts)],
        cwd=_FRONTEND_ROOT,
    )

    # Step 3: Compare against the committed generated.ts.
    if tmp_ts.read_text() == GENERATED_TS.read_text():
        print("Generated types are up to date.")
    else:
        print("Generated types are STALE. Run `npm run generate:types` to regenerate.")
        print(f"Expected:  {GENERATED_TS}")
        print(f"Regenerated: {tmp_ts}")
        sys.exit(1)
    # Cleanup temp files.
    tmp_openapi.unlink(missing_ok=True)
    tmp_ts.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
