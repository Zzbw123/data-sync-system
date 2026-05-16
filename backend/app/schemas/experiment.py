"""Experiment API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ExperimentImportRequest(BaseModel):
    experiment_path: str = Field(..., description="实验目录路径")
    dataset_id: str = Field(..., description="绑定的数据版本 ID")
    name: str | None = None
    note: str | None = None


class ExperimentResponse(BaseModel):
    id: str
    name: str
    experiment_path: str
    dataset_id: str
    config_path: str
    result_table_path: str | None = None
    figures_dir: str | None = None
    summary_path: str | None = None
    imported_at: str
    note: str | None = None
    metrics: dict[str, Any] = {}

    class Config:
        extra = "allow"


class ExperimentImportResponse(BaseModel):
    message: str
    experiment: dict[str, Any]

