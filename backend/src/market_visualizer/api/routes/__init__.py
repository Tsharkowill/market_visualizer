"""FastAPI routes — thin handlers only.

Each handler validates the request, calls an application service,
and maps domain/validation errors to the structured error envelope.

Never execute DuckDB queries or analytical calculations here.
"""
