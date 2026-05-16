"""Minimal project member management service."""

from __future__ import annotations

from typing import Any

from app.core.config import DEFAULT_PROJECT_ID
from app.core.database import get_connection, row_to_dict, rows_to_dicts
from app.services.auth_service import create_user_record, hash_password, upsert_project_member, user_to_public


def list_members() -> list[dict[str, Any]]:
    """List default-project members with their roles."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT users.id, users.username, users.email, users.is_admin, users.created_at, project_members.role
            FROM users
            LEFT JOIN project_members
                ON project_members.user_id = users.id AND project_members.project_id = ?
            ORDER BY users.created_at ASC, users.username ASC
            """,
            (DEFAULT_PROJECT_ID,),
        ).fetchall()
    records = rows_to_dicts(rows)
    for record in records:
        record["is_admin"] = bool(record["is_admin"])
    return records


def upsert_member(payload: dict[str, Any], current_user: dict[str, Any]) -> dict[str, Any]:
    """Create a user when needed and set default-project role."""

    requested_admin = bool(payload.get("is_admin"))
    if requested_admin and not current_user.get("is_admin"):
        raise ValueError("只有系统管理员可以授予系统 admin 身份。")

    username = str(payload["username"]).strip()
    email = str(payload["email"]).strip()
    role = str(payload["role"])
    if not username:
        raise ValueError("用户名不能为空。")
    if not email:
        raise ValueError("邮箱不能为空。")

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()
        record = row_to_dict(row)
        created = False
        if record is None:
            password = payload.get("password")
            if not password:
                raise ValueError("创建新用户时必须提供初始密码。")
            public_user = create_user_record(
                connection,
                username=username,
                email=email,
                password=str(password),
                is_admin=requested_admin,
            )
            user_id = public_user["id"]
            created = True
        else:
            user_id = str(record["id"])
            if payload.get("password"):
                connection.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (hash_password(str(payload["password"])), user_id),
                )
            if requested_admin and not bool(record["is_admin"]):
                connection.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user_id,))

        upsert_project_member(connection, DEFAULT_PROJECT_ID, user_id, role)
        connection.commit()

    user = get_member(user_id)
    return {"message": "成员已创建。" if created else "成员角色已更新。", "user": user}


def get_member(user_id: str) -> dict[str, Any]:
    """Return one member with default-project role."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        role_row = connection.execute(
            "SELECT role FROM project_members WHERE project_id = ? AND user_id = ?",
            (DEFAULT_PROJECT_ID, user_id),
        ).fetchone()
    record = row_to_dict(row)
    if record is None:
        raise ValueError(f"没有找到用户：{user_id}")
    public_user = user_to_public(record, {DEFAULT_PROJECT_ID: role_row["role"]} if role_row else {})
    public_user["role"] = role_row["role"] if role_row else None
    return public_user
