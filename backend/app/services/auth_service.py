"""Lightweight bcrypt + JWT authentication service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import ExpiredSignatureError, InvalidTokenError

from app.core.config import (
    DEFAULT_PROJECT_ID,
    DEFAULT_PROJECT_NAME,
    INITIAL_ADMIN_EMAIL,
    INITIAL_ADMIN_PASSWORD,
    INITIAL_ADMIN_USERNAME,
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
)
from app.core.database import current_timestamp, get_connection, row_to_dict


ROLE_OWNER = "owner"
ROLE_EDITOR = "editor"
ROLE_VIEWER = "viewer"
VALID_ROLES = {ROLE_OWNER, ROLE_EDITOR, ROLE_VIEWER}

bearer_scheme = HTTPBearer(auto_error=False)


def initialize_admin_from_env() -> dict[str, Any]:
    """Create the first system admin from env vars when the user table is empty."""

    with get_connection() as connection:
        ensure_default_project(connection)
        user_count = connection.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
        if user_count > 0:
            return {"created": False, "message": "users table is not empty; skipped admin initialization."}

        if not (INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD):
            return {
                "created": False,
                "message": (
                    "users table is empty; set MCM_INITIAL_ADMIN_USERNAME, "
                    "MCM_INITIAL_ADMIN_EMAIL and MCM_INITIAL_ADMIN_PASSWORD to initialize the first admin."
                ),
            }

        user = create_user_record(
            connection,
            username=INITIAL_ADMIN_USERNAME,
            email=INITIAL_ADMIN_EMAIL,
            password=INITIAL_ADMIN_PASSWORD,
            is_admin=True,
        )
        upsert_project_member(connection, DEFAULT_PROJECT_ID, user["id"], ROLE_OWNER)
        connection.commit()
        return {"created": True, "message": f"initialized admin user: {user['username']}", "user": user}


def ensure_default_project(connection) -> None:
    """Ensure there is a default project for first-version project membership."""

    connection.execute(
        """
        INSERT OR IGNORE INTO projects (id, name, created_at)
        VALUES (?, ?, ?)
        """,
        (DEFAULT_PROJECT_ID, DEFAULT_PROJECT_NAME, current_timestamp()),
    )


def create_user_record(connection, *, username: str, email: str, password: str, is_admin: bool) -> dict[str, Any]:
    """Persist one user with a bcrypt password hash."""

    user_id = f"USER_{uuid4().hex[:12]}"
    record = {
        "id": user_id,
        "username": username.strip(),
        "email": email.strip(),
        "password_hash": hash_password(password),
        "is_admin": 1 if is_admin else 0,
        "created_at": current_timestamp(),
    }
    connection.execute(
        """
        INSERT INTO users (id, username, email, password_hash, is_admin, created_at)
        VALUES (:id, :username, :email, :password_hash, :is_admin, :created_at)
        """,
        record,
    )
    return user_to_public(record, {})


def upsert_project_member(connection, project_id: str, user_id: str, role: str) -> None:
    """Attach a user to a project with a first-version role."""

    if role not in VALID_ROLES:
        raise ValueError(f"invalid project role: {role}")
    connection.execute(
        """
        INSERT INTO project_members (project_id, user_id, role)
        VALUES (?, ?, ?)
        ON CONFLICT(project_id, user_id) DO UPDATE SET role = excluded.role
        """,
        (project_id, user_id, role),
    )


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """Return a public user record when credentials are valid."""

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT * FROM users
            WHERE username = ? OR email = ?
            """,
            (username.strip(), username.strip()),
        ).fetchone()
    record = row_to_dict(row)
    if record is None or not verify_password(password, str(record["password_hash"])):
        return None
    return user_to_public(record, get_project_roles(str(record["id"])))


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    """Return one public user by id."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    record = row_to_dict(row)
    if record is None:
        return None
    return user_to_public(record, get_project_roles(str(record["id"])))


def get_project_roles(user_id: str) -> dict[str, str]:
    """Return project role mapping for one user."""

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT project_id, role FROM project_members WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    return {str(row["project_id"]): str(row["role"]) for row in rows}


def hash_password(password: str) -> str:
    """Hash a plain password with bcrypt."""

    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against a bcrypt hash."""

    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: dict[str, Any]) -> str:
    """Create a signed JWT access token."""

    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["id"],
        "username": user["username"],
        "is_admin": bool(user["is_admin"]),
        "iat": now,
        "exp": now + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""

    try:
        return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期，请重新登录。",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效登录凭证，请重新登录。",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """FastAPI dependency requiring a valid Bearer JWT."""

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未认证，请先登录。",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    user_id = str(payload.get("sub") or "")
    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已被移除，请重新登录。",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def user_to_public(record: dict[str, Any], project_roles: dict[str, str]) -> dict[str, Any]:
    """Remove sensitive fields before returning user data."""

    return {
        "id": str(record["id"]),
        "username": str(record["username"]),
        "email": str(record["email"]),
        "is_admin": bool(record["is_admin"]),
        "created_at": str(record["created_at"]),
        "project_roles": project_roles,
    }
