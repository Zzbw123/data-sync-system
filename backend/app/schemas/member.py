"""Project member management schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MemberUpsertRequest(BaseModel):
    username: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    password: str | None = Field(default=None, min_length=8)
    role: str = Field(..., pattern="^(owner|editor|viewer)$")
    is_admin: bool = False


class MemberResponse(BaseModel):
    id: str
    username: str
    email: str
    is_admin: bool
    created_at: str
    role: str | None = None


class MemberUpsertResponse(BaseModel):
    message: str
    user: MemberResponse
