"""Report export API schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ReportExportRequest(BaseModel):
    experiment_ids: list[str] = Field(..., min_length=1)
    export_path: str | None = None
    chart_ids: list[str] = []


class ReportExportResponse(BaseModel):
    id: int | None
    export_path: str
    content_summary: str
    message: str
