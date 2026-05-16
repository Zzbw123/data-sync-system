"""Authentication API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.auth import LoginRequest, LoginResponse, LogoutResponse, UserResponse
from app.services.auth_service import authenticate_user, create_access_token, require_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login_route(payload: LoginRequest) -> dict:
    user = authenticate_user(payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码不正确。")
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": user,
    }


@router.get("/me", response_model=UserResponse)
def me_route(current_user: dict = Depends(require_current_user)) -> dict:
    return current_user


@router.post("/logout", response_model=LogoutResponse)
def logout_route() -> dict[str, str]:
    return {"message": "已退出登录。请在前端清除本地 access_token。"}
