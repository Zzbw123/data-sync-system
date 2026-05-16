"""Project member management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.member import MemberResponse, MemberUpsertRequest, MemberUpsertResponse
from app.services.member_service import list_members, upsert_member
from app.services.permission_service import require_project_role

router = APIRouter(prefix="/api/members", tags=["members"])


@router.get("", response_model=list[MemberResponse])
def list_members_route(_: dict | None = Depends(require_project_role("owner"))) -> list[dict]:
    return list_members()


@router.post("", response_model=MemberUpsertResponse)
def upsert_member_route(
    payload: MemberUpsertRequest,
    current_user: dict | None = Depends(require_project_role("owner")),
) -> dict:
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="免登录模式下不能维护成员，请开启 AUTH_REQUIRED 后再操作。",
        )

    try:
        return upsert_member(payload.model_dump(), current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
