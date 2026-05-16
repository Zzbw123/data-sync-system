"""Workspace cleanup management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.admin import (
    CleanupRequest,
    CleanupPreviewResponse,
    CleanupResponse,
    ManagedDatasetResponse,
    ManagedRunResponse,
)
from app.services.workspace_admin_service import (
    cleanup_workspace,
    list_cleanup_datasets,
    list_cleanup_runs,
    preview_cleanup_workspace,
)
from app.services.permission_service import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/managed-runs", response_model=list[ManagedRunResponse])
def list_managed_runs_route() -> list[dict]:
    return list_cleanup_runs()


@router.get("/managed-datasets", response_model=list[ManagedDatasetResponse])
def list_managed_datasets_route() -> list[dict]:
    return list_cleanup_datasets()


@router.post("/reset-preview", response_model=CleanupPreviewResponse)
def preview_workspace_route(payload: CleanupRequest) -> dict:
    return preview_cleanup_workspace(
        scopes=payload.scopes,
        run_ids=payload.run_ids,
        data_ids=payload.data_ids,
    )


@router.post("/reset", response_model=CleanupResponse)
def reset_workspace_route(payload: CleanupRequest) -> dict[str, str]:
    message = cleanup_workspace(
        scopes=payload.scopes,
        run_ids=payload.run_ids,
        data_ids=payload.data_ids,
    )
    return {"message": message}
