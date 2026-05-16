"""Authentication and role dependencies for API routes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import AUTH_REQUIRED, DEFAULT_PROJECT_ID
from app.services.auth_service import bearer_scheme, decode_access_token, get_user_by_id


ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any] | None:
    """Return the current user, or None when auth is disabled and no token is sent."""

    if credentials is None:
        if AUTH_REQUIRED:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="未认证，请先登录。",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None

    payload = decode_access_token(credentials.credentials)
    user = get_user_by_id(str(payload.get("sub") or ""))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已被移除，请重新登录。",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_authenticated_user(
    user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, Any] | None:
    """Require login only when AUTH_REQUIRED=true."""

    if AUTH_REQUIRED and user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未认证，请先登录。")
    return user


def require_admin(
    user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, Any] | None:
    """Require system admin when auth is enabled."""

    if not AUTH_REQUIRED:
        return user
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未认证，请先登录。")
    if not user.get("is_admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要系统管理员权限。")
    return user


def require_project_role(
    minimum_role: str,
    project_id: str = DEFAULT_PROJECT_ID,
) -> Callable[[dict[str, Any] | None], dict[str, Any] | None]:
    """Build a dependency requiring a minimum project role when auth is enabled."""

    def dependency(user: dict[str, Any] | None = Depends(get_optional_current_user)) -> dict[str, Any] | None:
        if not AUTH_REQUIRED:
            return user
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未认证，请先登录。")
        if user.get("is_admin"):
            return user
        actual_role = (user.get("project_roles") or {}).get(project_id)
        if ROLE_RANK.get(actual_role or "", 0) < ROLE_RANK[minimum_role]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="项目权限不足。")
        return user

    return dependency


def project_role(user: dict[str, Any] | None, project_id: str = DEFAULT_PROJECT_ID) -> str | None:
    """Return a user's role for one project."""

    if user is None:
        return None
    if user.get("is_admin"):
        return "admin"
    return (user.get("project_roles") or {}).get(project_id)


def can_delete_owned_resource(user: dict[str, Any] | None, creator_id: str | None, project_id: str) -> bool:
    """Return whether a user can delete a resource owned by creator_id."""

    if not AUTH_REQUIRED:
        return True
    if user is None:
        return False
    if user.get("is_admin"):
        return True
    role = project_role(user, project_id)
    if role == "owner":
        return True
    if role == "editor" and creator_id and creator_id == user.get("id"):
        return True
    return False
