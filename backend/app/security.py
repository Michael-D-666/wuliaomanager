# -*- coding: utf-8 -*-
"""鉴权与项目访问控制：PyJWT HS256（payload {uid, exp}）+ 装饰器 + 项目隔离校验。"""
from __future__ import annotations

import functools
from datetime import datetime, timedelta, timezone

import jwt
from flask import current_app, g, request

from .errors import fail
from .extensions import db
from .models import ROLE_ADMIN, ROLE_PM, Project, ProjectMember, User

AUTH_HEADER = "Authorization"
ALGORITHM = "HS256"


def create_token(user: User, ttl_hours: int | None = None) -> str:
    """签发 token，payload 仅含 uid 与 exp。"""
    ttl = ttl_hours or int(current_app.config.get("TOKEN_TTL_HOURS", 12))
    payload = {
        "uid": user.id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=ttl),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        fail("登录已过期，请重新登录", 401, code="token_expired")
    except jwt.PyJWTError:
        fail("登录凭证无效", 401, code="token_invalid")


def _extract_token() -> str | None:
    header = request.headers.get(AUTH_HEADER, "")
    if header.startswith("Bearer "):
        token = header[len("Bearer "):].strip()
        return token or None
    if header and "." in header:  # 兼容直接传 token 的调用方
        return header.strip()
    return request.args.get("token")


def current_user(required: bool = True) -> User | None:
    """取当前登录用户，结果缓存在 g.user。"""
    cached = g.get("user") if hasattr(g, "get") else getattr(g, "user", None)
    if cached is not None:
        return cached
    token = _extract_token()
    if not token:
        if required:
            fail("请先登录", 401, code="unauthorized")
        return None
    payload = decode_token(token)
    uid = payload.get("uid")
    user = db.session.get(User, uid) if uid else None
    if user is None or not user.active:
        fail("账号不存在或已停用", 401, code="unauthorized")
    g.user = user
    return user


def login_required(view):
    """要求登录，登录成功后可通过 current_user()/g.user 取用户。"""

    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        g.user = current_user()
        return view(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    """限定角色（admin 天然通过所有校验）。"""
    allowed = set(roles)

    def decorator(view):
        @functools.wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            g.user = user
            if user.role != ROLE_ADMIN and user.role not in allowed:
                fail("当前角色无权执行该操作", 403, code="forbidden")
            return view(*args, **kwargs)

        return wrapper

    return decorator


def is_admin(user: User) -> bool:
    return user is not None and user.role == ROLE_ADMIN


def project_roles(user: User) -> dict[int, bool]:
    """返回 {project_id: is_pm}，用于项目隔离判断。"""
    rows = db.session.query(ProjectMember).filter(ProjectMember.user_id == user.id).all()
    return {row.project_id: bool(row.is_pm) for row in rows}


def visible_project_ids(user: User) -> list[int]:
    return list(project_roles(user).keys())


def managed_project_ids(user: User) -> list[int]:
    return [pid for pid, is_pm in project_roles(user).items() if is_pm]


def can_view_project(user: User, project_id: int) -> bool:
    if user is None:
        return False
    return is_admin(user) or project_id in project_roles(user)


def can_manage_project(user: User, project_id: int) -> bool:
    """PM（本项目）或系统管理员。"""
    if user is None:
        return False
    return is_admin(user) or bool(project_roles(user).get(project_id))


def get_project(project_id) -> Project:
    try:
        pid = int(project_id)
    except (TypeError, ValueError):
        fail("项目参数不正确", 400, code="bad_request")
    project = db.session.get(Project, pid)
    if project is None:
        fail("项目不存在", 404, code="not_found")
    return project


def require_view_project(user: User, project_id) -> Project:
    """读取权限校验：admin 全量；PM/员工仅参与项目。越权 403。"""
    project = get_project(project_id)
    if not can_view_project(user, project.id):
        fail("无权访问该项目（仅项目成员可访问）", 403, code="forbidden")
    return project


def require_manage_project(user: User, project_id) -> Project:
    """写入权限校验：admin 或本项目 PM。"""
    project = get_project(project_id)
    if not can_manage_project(user, project.id):
        fail("无权操作该项目（仅本项目 PM 或管理员可操作）", 403, code="forbidden")
    return project


def require_applicant_or_pm(user: User, req) -> None:
    """单据读取权限：申请人本人、本项目 PM、管理员。"""
    if is_admin(user):
        return
    if req.applicant_id == user.id:
        return
    if can_manage_project(user, req.project_id):
        return
    fail("无权查看该单据", 403, code="forbidden")


__all__ = [
    "create_token", "decode_token", "current_user", "login_required", "roles_required",
    "is_admin", "project_roles", "visible_project_ids", "managed_project_ids",
    "can_view_project", "can_manage_project", "get_project",
    "require_view_project", "require_manage_project", "require_applicant_or_pm",
    "ROLE_ADMIN", "ROLE_PM",
]
