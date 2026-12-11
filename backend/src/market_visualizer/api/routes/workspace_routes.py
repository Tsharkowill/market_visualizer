"""API routes for visualization configs and workspaces (MV-017).

Thin route layer — validates requests, calls application service, maps
responses/errors. Never puts analytical logic in the route.

Endpoints:
- GET    /api/v1/visualization-configs          — list all
- POST   /api/v1/visualization-configs          — create one
- GET    /api/v1/visualization-configs/{viz_id}  — get one
- PUT    /api/v1/visualization-configs/{viz_id}  — update one
- DELETE /api/v1/visualization-configs/{viz_id}  — delete one

- GET    /api/v1/workspaces                     — list all
- POST   /api/v1/workspaces                     — create one
- GET    /api/v1/workspaces/{ws_id}              — get one
- PUT    /api/v1/workspaces/{ws_id}              — update one
- DELETE /api/v1/workspaces/{ws_id}              — delete one
"""

import json

from fastapi import APIRouter, HTTPException, Query

from market_visualizer.exceptions import ErrorDetails, map_error
from market_visualizer.settings import settings
from market_visualizer.storage.connection import connection_scope
from market_visualizer.workspaces.models import (
    VisualizationConfigListResponse,
    VisualizationConfigResponse,
    WorkspaceCreate,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from market_visualizer.workspaces.service import (
    InvalidConfigError,
    ResourceInUseError,
    create_visualization_config,
    create_workspace,
    delete_visualization_config,
    delete_workspace,
    get_visualization_config,
    get_workspace,
    list_visualization_configs,
    list_workspaces,
    update_visualization_config,
    update_workspace,
)

router = APIRouter(prefix="/api/v1", tags=["visualization-configs", "workspaces"])


def _error_response(error: ErrorDetails) -> dict:
    """Build the standard error envelope."""
    return {"error": error.model_dump()}


# ---------------------------------------------------------------------------
# Visualization Configs
# ---------------------------------------------------------------------------


@router.get(
    "/visualization-configs",
    response_model=VisualizationConfigListResponse,
    summary="List all visualization configs",
)
async def list_visualization_configs_endpoint(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return a paginated list of visualization configs."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = list_visualization_configs(conn, limit=limit, offset=offset)
    except InvalidConfigError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="INVALID_CONFIG", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.post(
    "/visualization-configs",
    response_model=VisualizationConfigResponse,
    status_code=201,
    summary="Create a visualization config",
)
async def create_visualization_config_endpoint(
    title: str = Query(..., min_length=1, description="Human-readable title."),
    kind: str = Query(..., description="Discriminator: 'price_time_series' or 'asset_comparison'."),
    config: str = Query(..., description="JSON-serialized visualization config body."),
):
    """Create a new visualization config with validation."""
    try:
        config_dict = json.loads(config)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=f"Malformed JSON in config: {exc}",
                )
            ),
        )

    if not isinstance(config_dict, dict):
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message="config must be a JSON object.",
                )
            ),
        )

    if config_dict.get("kind") != kind:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=(
                        f"Query parameter kind='{kind}' does not match "
                        f"config.kind='{config_dict.get('kind')}'."
                    ),
                )
            ),
        )

    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = create_visualization_config(conn, title=title, config_dict=config_dict)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=str(exc),
                )
            ),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.get(
    "/visualization-configs/{viz_id}",
    response_model=VisualizationConfigResponse,
    summary="Get a visualization config by id",
)
async def get_visualization_config_endpoint(viz_id: str):
    """Look up a visualization config by its id."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = get_visualization_config(conn, viz_id=viz_id)
    except InvalidConfigError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="INVALID_CONFIG", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="VISUALIZATION_CONFIG_NOT_FOUND",
                    message=f"Visualization config '{viz_id}' not found.",
                )
            ),
        )
    return result


@router.put(
    "/visualization-configs/{viz_id}",
    response_model=VisualizationConfigResponse,
    summary="Update a visualization config",
)
async def update_visualization_config_endpoint(
    viz_id: str,
    title: str | None = Query(None, min_length=1, description="New title."),
    config: str | None = Query(None, description="New JSON-serialized config body."),
):
    """Update a visualization config."""
    config_dict = None
    if config is not None:
        try:
            config_dict = json.loads(config)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=422,
                detail=_error_response(
                    ErrorDetails(
                        code="VALIDATION_ERROR",
                        message=f"Malformed JSON in config: {exc}",
                    )
                ),
            )

    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = update_visualization_config(
                conn, viz_id=viz_id, title=title, config_dict=config_dict
            )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=str(exc),
                )
            ),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="VISUALIZATION_CONFIG_NOT_FOUND",
                    message=f"Visualization config '{viz_id}' not found.",
                )
            ),
        )
    return result


@router.delete(
    "/visualization-configs/{viz_id}",
    status_code=204,
    summary="Delete a visualization config",
)
async def delete_visualization_config_endpoint(viz_id: str):
    """Delete a visualization config."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            deleted = delete_visualization_config(conn, viz_id=viz_id)
    except ResourceInUseError as exc:
        raise HTTPException(
            status_code=409,
            detail=_error_response(
                ErrorDetails(code="VISUALIZATION_CONFIG_IN_USE", message=str(exc))
            ),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="VISUALIZATION_CONFIG_NOT_FOUND",
                    message=f"Visualization config '{viz_id}' not found.",
                )
            ),
        )


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------


@router.get(
    "/workspaces",
    response_model=WorkspaceListResponse,
    summary="List all workspaces",
)
async def list_workspaces_endpoint(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Return a paginated list of workspaces."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = list_workspaces(conn, limit=limit, offset=offset)
    except InvalidConfigError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="INVALID_CONFIG", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.post(
    "/workspaces",
    response_model=WorkspaceResponse,
    status_code=201,
    summary="Create a workspace",
)
async def create_workspace_endpoint(body: WorkspaceCreate):
    """Create a new workspace.

    Validates layout schema_version, column/span constraints, and that
    all panel visualization_ids reference existing visualization_configs.
    """
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = create_workspace(
                conn,
                name=body.name,
                description=body.description,
                layout_dict=body.layout.model_dump(),
            )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=str(exc),
                )
            ),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    return result


@router.get(
    "/workspaces/{ws_id}",
    response_model=WorkspaceResponse,
    summary="Get a workspace by id",
)
async def get_workspace_endpoint(ws_id: str):
    """Look up a workspace by its id."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = get_workspace(conn, ws_id=ws_id)
    except InvalidConfigError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(ErrorDetails(code="INVALID_CONFIG", message=str(exc))),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="WORKSPACE_NOT_FOUND",
                    message=f"Workspace '{ws_id}' not found.",
                )
            ),
        )
    return result


@router.put(
    "/workspaces/{ws_id}",
    response_model=WorkspaceResponse,
    summary="Update a workspace",
)
async def update_workspace_endpoint(
    ws_id: str,
    body: WorkspaceUpdate,
):
    """Update a workspace."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            result = update_workspace(
                conn,
                ws_id=ws_id,
                name=body.name,
                description=body.description,
                layout_dict=body.layout.model_dump() if body.layout else None,
            )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=_error_response(
                ErrorDetails(
                    code="VALIDATION_ERROR",
                    message=str(exc),
                )
            ),
        )
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="WORKSPACE_NOT_FOUND",
                    message=f"Workspace '{ws_id}' not found.",
                )
            ),
        )
    return result


@router.delete(
    "/workspaces/{ws_id}",
    status_code=204,
    summary="Delete a workspace",
)
async def delete_workspace_endpoint(ws_id: str):
    """Delete a workspace."""
    try:
        with connection_scope(settings.sqlite_db_path) as conn:
            deleted = delete_workspace(conn, ws_id=ws_id)
    except Exception as exc:
        error = map_error(exc)
        raise HTTPException(status_code=500, detail=_error_response(error))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=_error_response(
                ErrorDetails(
                    code="WORKSPACE_NOT_FOUND",
                    message=f"Workspace '{ws_id}' not found.",
                )
            ),
        )
