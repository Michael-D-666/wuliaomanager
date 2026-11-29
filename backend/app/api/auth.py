# -*- coding: utf-8 -*-
"""鉴权接口：登录、当前用户、退出、修改密码。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import Project, User
from ..services import oplog
from .utils import body

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def user_payload(user: User) -> dict:
    """当前用户信息（含参与项目与 PM 标记），供前端菜单与权限判断。"""
    roles = security.project_roles(user)
    projects = []
    for project_id, is_pm in roles.items():
        project = db.session.get(Project, project_id)
        if project is None:
            continue
        projects.append({"id": project.id, "code": project.code,
                         "name": project.name, "is_pm": bool(is_pm)})
    projects.sort(key=lambda item: item["id"])
    data = user.to_dict()
    data["projects"] = projects
    return data


@bp.post("/login")
def login():
    data = body()
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if not username or not password:
        fail("请输入用户名与密码", 400, code="bad_request")
    user = db.session.query(User).filter(User.username == username).first()
    if user is None or not user.check_password(password):
        fail("用户名或密码错误", 401, code="bad_credentials")
    if not user.active:
        fail("账号已停用，请联系管理员", 403, code="forbidden")
    token = security.create_token(user)
    oplog.log("登录", "用户 %s 登录成功" % user.username,
              target_type="user", target_id=user.id, user=user)
    db.session.commit()
    return jsonify({"token": token, "user": user_payload(user)})


@bp.get("/me")
@security.login_required
def me():
    return jsonify({"user": user_payload(g.user)})


@bp.post("/logout")
@security.login_required
def logout():
    oplog.log("退出登录", "用户 %s 退出登录" % g.user.username,
              target_type="user", target_id=g.user.id, user=g.user)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/password")
@security.login_required
def change_password():
    data = body()
    old = str(data.get("old_password") or "")
    new = str(data.get("new_password") or "")
    if not old or not new:
        fail("请填写原密码与新密码", 400, code="bad_request")
    if not g.user.check_password(old):
        fail("原密码不正确", 400, code="bad_password")
    if len(new) < 6:
        fail("新密码长度至少 6 位", 400, code="bad_password")
    g.user.set_password(new)
    oplog.log("修改密码", "用户 %s 修改了登录密码", target_type="user", target_id=g.user.id)
    db.session.commit()
    return jsonify({"ok": True})
