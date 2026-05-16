"""Chart API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.schemas.chart import ChartColumnsResponse, ChartCreateRequest, ChartCreateResponse, ChartDeleteResponse, ChartResponse
from app.services.chart_service import create_chart, delete_chart, get_chart_file_path, get_source_columns, list_charts
from app.services.permission_service import get_optional_current_user, require_project_role

router = APIRouter(prefix="/api/charts", tags=["charts"])


@router.get("", response_model=list[ChartResponse])
def list_charts_route(_: dict | None = Depends(require_project_role("viewer"))) -> list[dict]:
    return list_charts()


@router.get("/source-columns", response_model=ChartColumnsResponse)
def source_columns_route(
    source_type: str,
    source_id: str,
    _: dict | None = Depends(require_project_role("viewer")),
) -> dict:
    return get_source_columns(source_type, source_id)


@router.post("", response_model=ChartCreateResponse)
def create_chart_route(
    payload: ChartCreateRequest,
    current_user: dict | None = Depends(require_project_role("editor")),
) -> dict:
    chart = create_chart(payload.model_dump(), current_user)
    return {"message": "图表已生成。", "chart": chart}


@router.get("/{chart_id}/download")
def download_chart_route(
    chart_id: str,
    _: dict | None = Depends(require_project_role("viewer")),
) -> FileResponse:
    file_path = get_chart_file_path(chart_id)
    return FileResponse(path=file_path, filename=file_path.name, media_type="image/png")


@router.delete("/{chart_id}", response_model=ChartDeleteResponse)
def delete_chart_route(
    chart_id: str,
    current_user: dict | None = Depends(get_optional_current_user),
) -> dict[str, str]:
    return {"message": delete_chart(chart_id, current_user)}
