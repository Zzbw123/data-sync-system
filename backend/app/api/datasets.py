"""Dataset API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse

from app.schemas.dataset import DatasetRegisterRequest, DatasetRegisterResponse, DatasetResponse
from app.services.data_registry import (
    get_dataset,
    get_dataset_file_path,
    list_datasets,
    register_dataset,
    register_uploaded_dataset,
)
from app.services.permission_service import require_project_role

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


@router.post("/register", response_model=DatasetRegisterResponse)
def register_dataset_route(
    payload: DatasetRegisterRequest,
    _: dict | None = Depends(require_project_role("owner")),
) -> dict:
    dataset = register_dataset(payload.file_path, name=payload.name, note=payload.note)
    return {"message": dataset.get("message", "数据版本登记完成。"), "dataset": dataset}


@router.post("/upload", response_model=DatasetRegisterResponse)
async def upload_dataset_route(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    note: str | None = Form(None),
    _: dict | None = Depends(require_project_role("editor")),
) -> dict:
    dataset = register_uploaded_dataset(file.file, file.filename or "", name=name, note=note)
    return {"message": dataset.get("message", "数据文件上传并登记完成。"), "dataset": dataset}


@router.get("", response_model=list[DatasetResponse])
def list_datasets_route(_: dict | None = Depends(require_project_role("viewer"))) -> list[dict]:
    return list_datasets()


@router.get("/{dataset_id}/download")
def download_dataset_route(
    dataset_id: str,
    _: dict | None = Depends(require_project_role("viewer")),
) -> FileResponse:
    file_path = get_dataset_file_path(dataset_id)
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream",
    )


@router.get("/{dataset_id}", response_model=DatasetResponse)
def get_dataset_route(dataset_id: str, _: dict | None = Depends(require_project_role("viewer"))) -> dict:
    return get_dataset(dataset_id)
