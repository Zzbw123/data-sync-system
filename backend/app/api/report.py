"""Report export API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.schemas.report import ReportExportRequest, ReportExportResponse
from app.services.report_service import export_evidence_report, get_evidence_export_file_path
from app.services.permission_service import require_project_role

router = APIRouter(prefix="/api/report", tags=["report"])


@router.post("/export", response_model=ReportExportResponse)
def export_report_route(
    payload: ReportExportRequest,
    _: dict | None = Depends(require_project_role("editor")),
) -> dict:
    return export_evidence_report(
        payload.experiment_ids,
        export_path=payload.export_path,
        chart_ids=payload.chart_ids,
    )


@router.get("/exports/{export_id}/download")
def download_report_route(export_id: int, _: dict | None = Depends(require_project_role("viewer"))) -> FileResponse:
    file_path = get_evidence_export_file_path(export_id)
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="text/markdown; charset=utf-8",
    )
