"""Dataset API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DatasetRegisterRequest(BaseModel):
    file_path: str = Field(..., description="CSV 或 Excel 文件路径")
    name: str | None = None
    note: str | None = None


class DatasetResponse(BaseModel):
    id: str
    name: str
    file_path: str
    file_type: str
    file_hash: str
    rows_count: int
    columns_count: int
    columns_json: str
    registered_at: str
    note: str | None = None
    columns: list[str] = []

    class Config:
        extra = "allow"


class DatasetRegisterResponse(BaseModel):
    message: str
    dataset: dict[str, Any]

