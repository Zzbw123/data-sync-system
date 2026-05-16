"""Chart API schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChartCreateRequest(BaseModel):
    source_type: str = Field(..., pattern="^(dataset|experiment_result)$")
    source_id: str = Field(..., min_length=1)
    chart_type: str = Field(..., pattern="^(line|bar|scatter|heatmap)$")
    x_column: str = Field(..., min_length=1)
    y_column: str = Field(..., min_length=1)
    value_column: str | None = None
    title: str = Field(..., min_length=1)
    x_label: str | None = None
    y_label: str | None = None
    width: int = Field(default=1200, ge=400, le=2400)
    height: int = Field(default=800, ge=300, le=1800)
    dpi: int = Field(default=150, ge=72, le=600)
    note: str | None = None


class ChartResponse(BaseModel):
    id: str
    project_id: str
    experiment_id: str | None = None
    source_type: str
    source_id: str
    creator_id: str | None = None
    chart_type: str
    title: str
    config_json: str
    image_path: str
    file_format: str
    width: int
    height: int
    dpi: int
    created_at: str

    class Config:
        extra = "allow"


class ChartCreateResponse(BaseModel):
    message: str
    chart: ChartResponse


class ChartColumnsResponse(BaseModel):
    source_type: str
    source_id: str
    columns: list[str]


class ChartDeleteResponse(BaseModel):
    message: str
