# -*- coding: utf-8 -*-
"""管理端接口（仅 admin）：用户、部门、项目与成员、参数、操作日志、定时任务。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify
from sqlalchemy import func, or_

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import (ROLE_LABELS, Department, JobRun, OperationLog, Project, ProjectMember, User,
                      now)
from ..services import jobs, oplog
from ..services.params import all_params, set_param
from .utils import arg, arg_int, between, body, list_payload, page_args, paginate

bp = Blueprint("admin", __name__, url_prefix="/api/admin")

admin_required = security.roles_required("admin")


def _dept_id(raw):
    if raw in (None, "", 0, "0"):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        fail("部门参数不正确", 400, code="bad_request")


# --------------------------------------------------------------------------- 用户
@bp.get("/users")
@security.login_required
@admin_required
def list_users():
    page, size = page_args()
    query = db.session.query(User)
    keyword = (arg("keyword") or "").strip()
    if keyword:
        like = "%%%s%%" % keyword
        query = query.filter(or_(User.username.like(like), User.name.like(like),
                                 User.email.like(like)))
    query = query.order_by(User.id)
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))


@bp.post("/users")
@security.login_required
@admin_required
def create_user():
    data = body()
    username = str(data.get("username") or "").strip()
    if not username:
        fail("请填写登录账号", 400, code="bad_request")
    if db.session.query(User).filter(User.username == username).first():
        fail("登录账号已存在", 400, code="duplicate")
    role = str(data.get("role") or "employee")
    if role not in ROLE_LABELS:
        fail("角色不正确", 400, code="bad_role")
    password = str(data.get("password") or (username + "123"))
    user = User(username=username, name=str(data.get("name") or username), email=data.get("email"),
                dept_id=_dept_id(data.get("dept_id")), role=role,
                active=bool(data.get("active", True)))
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    oplog.log("新增用户", "账号 %s（%s，%s）" % (username, user.name, ROLE_LABELS.get(role)),
              target_type="user", target_id=user.id)
    db.session.commit()
    return jsonify(user.to_dict())


@bp.put("/users/<int:user_id>")
@security.login_required
@admin_required
def update_user(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        fail("用户不存在", 404, code="not_found")
    data = body()
    before = {"name": user.name, "role": user.role, "dept_id": user.dept_id,
              "email": user.email, "active": user.active}
    if data.get("name"):
        user.name = str(data.get("name"))[:64]
    if data.get("role"):
        if str(data.get("role")) not in ROLE_LABELS:
            fail("角色不正确", 400, code="bad_role")
        user.role = str(data.get("role"))
    if "dept_id" in data:
        user.dept_id = _dept_id(data.get("dept_id"))
    if "email" in data:
        user.email = data.get("email")
    if "active" in data:
        user.active = bool(data.get("active"))
    if data.get("password"):
        if len(str(data.get("password"))) < 6:
            fail("密码长度至少 6 位", 400, code="bad_password")
        user.set_password(str(data.get("password")))
    after = {"name": user.name, "role": user.role, "dept_id": user.dept_id,
             "email": user.email, "active": user.active}
    oplog.log("修改用户", oplog.diff_detail(before, after, note="账号 %s" % user.username),
              target_type="user", target_id=user.id)
    db.session.commit()
    return jsonify(user.to_dict())


# --------------------------------------------------------------------------- 部门
@bp.get("/departments")
@security.login_required
@admin_required
def list_departments():
    rows = db.session.query(Department).order_by(Department.id).all()
    return jsonify([row.to_dict() for row in rows])


@bp.post("/departments")
@security.login_required
@admin_required
def create_department():
    data = body()
    name = str(data.get("name") or "").strip()
    code = str(data.get("code") or "").strip()
    if not name or not code:
        fail("请填写部门名称与编码", 400, code="bad_request")
    if db.session.query(Department).filter(Department.code == code).first():
        fail("部门编码已存在", 400, code="duplicate")
    row = Department(name=name[:64], code=code[:32], leader=data.get("leader"),
                     active=bool(data.get("active", True)))
    db.session.add(row)
    db.session.flush()
    oplog.log("新增部门", "部门 %s（%s）" % (row.name, row.code),
              target_type="department", target_id=row.id)
    db.session.commit()
    return jsonify(row.to_dict())


@bp.put("/departments/<int:dept_id>")
@security.login_required
@admin_required
def update_department(dept_id: int):
    row = db.session.get(Department, dept_id)
    if row is None:
        fail("部门不存在", 404, code="not_found")
    data = body()
    before = row.to_dict()
    if data.get("name"):
        row.name = str(data.get("name"))[:64]
    if data.get("code"):
        row.code = str(data.get("code"))[:32]
    if "leader" in data:
        row.leader = data.get("leader")
    if "active" in data:
        row.active = bool(data.get("active"))
    oplog.log("修改部门", oplog.diff_detail(before, row.to_dict(), note="部门 %s" % row.code),
              target_type="department", target_id=row.id)
    db.session.commit()
    return jsonify(row.to_dict())


# --------------------------------------------------------------------------- 项目
def _project_payload(project: Project) -> dict:
    members = db.session.query(ProjectMember).filter(ProjectMember.project_id == project.id).all()
    pm_names = [m.user.name for m in members if m.is_pm and m.user]
    return {"id": project.id, "code": project.code, "name": project.name,
            "status": project.status,
            "dept_id": project.dept_id,
            "dept_name": project.dept.name if project.dept else None,
            "start_date": project.start_date, "end_date": project.end_date,
            "pm_names": pm_names, "member_count": len(members)}


@bp.get("/projects")
@security.login_required
@admin_required
def list_projects():
    rows = db.session.query(Project).order_by(Project.id).all()
    return jsonify([_project_payload(row) for row in rows])


@bp.post("/projects")
@security.login_required
@admin_required
def create_project():
    data = body()
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    if not code or not name:
        fail("请填写项目编号与名称", 400, code="bad_request")
    if db.session.query(Project).filter(Project.code == code).first():
        fail("项目编号已存在", 400, code="duplicate")
    project = Project(code=code[:32], name=name[:128], dept_id=_dept_id(data.get("dept_id")),
                      status=str(data.get("status") or "active"),
                      start_date=data.get("start_date"), end_date=data.get("end_date"))
    db.session.add(project)
    db.session.flush()
    for user_id in (data.get("pm_ids") or []):
        db.session.add(ProjectMember(project_id=project.id, user_id=int(user_id), is_pm=True))
    oplog.log("新增项目", "项目 %s（%s）" % (project.name, project.code),
              target_type="project", target_id=project.id)
    db.session.commit()
    return jsonify(_project_payload(project))


@bp.put("/projects/<int:project_id>")
@security.login_required
@admin_required
def update_project(project_id: int):
    project = db.session.get(Project, project_id)
    if project is None:
        fail("项目不存在", 404, code="not_found")
    data = body()
    before = {"name": project.name, "status": project.status, "dept_id": project.dept_id,
              "start_date": project.start_date, "end_date": project.end_date}
    if data.get("name"):
        project.name = str(data.get("name"))[:128]
    if data.get("status"):
        project.status = str(data.get("status"))
    if "dept_id" in data:
        project.dept_id = _dept_id(data.get("dept_id"))
    if "start_date" in data:
        project.start_date = data.get("start_date")
    if "end_date" in data:
        project.end_date = data.get("end_date")
    after = {"name": project.name, "status": project.status, "dept_id": project.dept_id,
             "start_date": project.start_date, "end_date": project.end_date}
    oplog.log("修改项目", oplog.diff_detail(before, after, note="项目 %s" % project.code),
              target_type="project", target_id=project.id)
    db.session.commit()
    return jsonify(_project_payload(project))


@bp.get("/projects/<int:project_id>/members")
@security.login_required
@admin_required
def list_members(project_id: int):
    security.get_project(project_id)
    rows = db.session.query(ProjectMember).filter(ProjectMember.project_id == project_id).all()
    return jsonify([
        {"user_id": row.user_id,
         "name": row.user.name if row.user else None,
         "username": row.user.username if row.user else None,
         "dept_name": row.user.dept.name if row.user and row.user.dept else None,
         "is_pm": bool(row.is_pm)}
        for row in rows
    ])


@bp.post("/projects/<int:project_id>/members")
@security.login_required
@admin_required
def add_member(project_id: int):
    project = security.get_project(project_id)
    data = body()
    try:
        user_id = int(data.get("user_id") or 0)
    except (TypeError, ValueError):
        fail("请选择成员", 400, code="bad_request")
    user = db.session.get(User, user_id)
    if user is None:
        fail("用户不存在", 404, code="not_found")
    is_pm = bool(data.get("is_pm", False))
    row = (db.session.query(ProjectMember)
           .filter(ProjectMember.project_id == project.id, ProjectMember.user_id == user.id)
           .first())
    if row is None:
        row = ProjectMember(project_id=project.id, user_id=user.id, is_pm=is_pm)
        db.session.add(row)
    else:
        row.is_pm = is_pm
    oplog.log("项目成员变更", "项目 %s 加入成员 %s（PM=%s）" % (project.code, user.name, is_pm),
              target_type="project", target_id=project.id)
    db.session.commit()
    return jsonify({"user_id": user.id, "name": user.name, "username": user.username,
                    "dept_name": user.dept.name if user.dept else None, "is_pm": is_pm})


@bp.delete("/projects/<int:project_id>/members/<int:user_id>")
@security.login_required
@admin_required
def remove_member(project_id: int, user_id: int):
    project = security.get_project(project_id)
    row = (db.session.query(ProjectMember)
           .filter(ProjectMember.project_id == project.id, ProjectMember.user_id == user_id)
           .first())
    if row is None:
        fail("该用户不是项目成员", 404, code="not_found")
    db.session.delete(row)
    oplog.log("项目成员变更", "项目 %s 移除成员 %s" % (project.code, user_id),
              target_type="project", target_id=project.id)
    db.session.commit()
    return jsonify({"ok": True})


# --------------------------------------------------------------------------- 参数
@bp.get("/params")
@security.login_required
@admin_required
def list_params():
    rows = all_params()
    db.session.commit()
    return jsonify(rows)


@bp.put("/params")
@security.login_required
@admin_required
def update_params():
    data = body()
    if not data:
        fail("请提供要修改的参数", 400, code="bad_request")
    changed = {}
    for key, value in data.items():
        row = next((item for item in all_params() if item["key"] == key), None)
        before = row["value"] if row else None
        if before is None:
            fail("未知参数：%s" % key, 400, code="bad_param")
        set_param(key, value)
        changed[key] = (before, str(value))
    detail = "，".join("%s: %s→%s" % (key, before, after)
                       for key, (before, after) in changed.items())
    oplog.log("参数变更", detail, target_type="system_param")
    db.session.commit()
    return jsonify(all_params())


# --------------------------------------------------------------------------- 日志
@bp.get("/logs")
@security.login_required
@admin_required
def list_logs():
    page, size = page_args()
    query = db.session.query(OperationLog)
    user_id = arg_int("user_id")
    if user_id:
        query = query.filter(OperationLog.user_id == user_id)
    action = (arg("action") or "").strip()
    if action:
        query = query.filter(OperationLog.action.like("%%%s%%" % action))
    query = between(query, OperationLog.created_at, arg("date_from"), arg("date_to"))
    query = query.order_by(OperationLog.id.desc())
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))


# --------------------------------------------------------------------------- 定时任务
@bp.post("/jobs/run")
@security.login_required
@admin_required
def run_job():
    data = body()
    job = str(data.get("job") or "all")
    result = jobs.run_job(job)
    oplog.log("执行定时任务", "任务 %s，影响 %d 单" % (result["job"], result["affected"]),
              target_type="job")
    db.session.commit()
    return jsonify(result)


@bp.get("/jobs/logs")
@security.login_required
@admin_required
def job_logs():
    """定时任务执行记录：最近 50 条。"""
    rows = db.session.query(JobRun).order_by(JobRun.id.desc()).limit(50).all()
    total = db.session.query(func.count(JobRun.id)).scalar() or 0
    return jsonify({"items": [row.to_dict() for row in rows], "total": int(total)})
