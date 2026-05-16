"""Experiment API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse

from app.schemas.experiment import ExperimentImportRequest, ExperimentImportResponse, ExperimentResponse
from app.services.experiment_registry import (
    get_experiment,
    get_experiment_file_path,
    import_experiment,
    import_uploaded_experiment,
    list_experiments,
)
from app.services.permission_service import require_project_role

router = APIRouter(prefix="/api/experiments", tags=["experiments"])


@router.post("/import", response_model=ExperimentImportResponse)
def import_experiment_route(
    payload: ExperimentImportRequest,
    _: dict | None = Depends(require_project_role("editor")),
) -> dict:
    experiment = import_experiment(
        payload.experiment_path,
        dataset_id=payload.dataset_id,
        name=payload.name,
        note=payload.note,
    )
    return {"message": experiment.get("message", "实验导入完成。"), "experiment": experiment}


@router.post("/upload", response_model=ExperimentImportResponse)
async def upload_experiment_route(
    files: list[UploadFile] = File(...),
    dataset_id: str = Form(...),
    name: str | None = Form(None),
    note: str | None = Form(None),
    _: dict | None = Depends(require_project_role("editor")),
) -> dict:
    experiment = import_uploaded_experiment(
        [(file.filename or "", file.file) for file in files],
        dataset_id=dataset_id,
        name=name,
        note=note,
    )
    return {"message": experiment.get("message", "实验上传并导入完成。"), "experiment": experiment}


@router.get("", response_model=list[ExperimentResponse])
def list_experiments_route(_: dict | None = Depends(require_project_role("viewer"))) -> list[dict]:
    return list_experiments()


@router.get("/{experiment_id}/download/{file_kind}")
def download_experiment_file_route(
    experiment_id: str,
    file_kind: str,
    _: dict | None = Depends(require_project_role("viewer")),
) -> FileResponse:
    file_path = get_experiment_file_path(experiment_id, file_kind)
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream",
    )


@router.get("/{experiment_id}", response_model=ExperimentResponse)
def get_experiment_route(experiment_id: str, _: dict | None = Depends(require_project_role("viewer"))) -> dict:
    return get_experiment(experiment_id)
