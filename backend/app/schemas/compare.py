"""Comparison API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CompareRequest(BaseModel):
    experiment_ids: list[str] = Field(..., min_length=2)


class CompareResponse(BaseModel):
    message: str
    experiment_ids: list[str]
    data_consistent: bool
    dataset_ids: list[str]
    metrics: list[dict[str, Any]]
    warnings: list[str] = []

