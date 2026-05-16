"""Comparison API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.compare import CompareRequest, CompareResponse
from app.services.compare_service import compare_experiments
from app.services.permission_service import require_project_role

router = APIRouter(prefix="/api", tags=["compare"])


@router.post("/compare", response_model=CompareResponse)
def compare_route(payload: CompareRequest, _: dict | None = Depends(require_project_role("viewer"))) -> dict:
    return compare_experiments(payload.experiment_ids)
