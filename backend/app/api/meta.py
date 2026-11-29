# -*- coding: utf-8 -*-
"""元数据接口：项目列表、部门、参数、字典枚举。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from .. import security
from ..extensions import db
from ..models import (ROLE_LABELS, SN_STATUS_LABELS, STATUS_LABELS, TXN_LABELS, Department,
                      Project, now)
from ..services.params import get_int_param
from .utils import list_payload

bp = Blueprint("meta", __name__, url_prefix="/api")


def project_list(user) -> list[dict]:
    """admin 全量；其他用户仅本人参与的项目。"""
    roles = security.project_roles(user)
    query = db.session.query(Project)
    if not security.is_admin(user):
        query = query.filter(Project.id.in_(list(roles.keys()) or [-1]))
    result = []
    for project in query.order_by(Project.id).all():
        is_pm = bool(roles.get(project.id, False))
        result.append({
            "id": project.id, "code": project.code, "name": project.name,
            "status": project.status,
            "dept_name": project.dept.name if project.dept else None,
            "is_pm": is_pm, "is_member": project.id in roles,
        })
    return result


def params_payload() -> dict:
    return {
        "return_timeout_days": get_int_param("return_timeout_days", 3),
        "remind_interval_days": get_int_param("remind_interval_days", 3),
        "dashboard_refresh_seconds": get_int_param("dashboard_refresh_seconds", 300),
        "server_time": now(),
    }


@bp.get("/meta")
@security.login_required
def meta():
    user = g.user
    departments = db.session.query(Department).order_by(Department.id).all()
    return jsonify({
        "projects": project_list(user),
        "departments": [row.to_dict() for row in departments],
        "params": params_payload(),
        "roles": [{"value": key, "label": label} for key, label in ROLE_LABELS.items()],
        "statuses": [{"value": key, "label": label} for key, label in STATUS_LABELS.items()],
        "sn_statuses": [{"value": key, "label": label} for key, label in SN_STATUS_LABELS.items()],
        "txn_types": [{"value": key, "label": label} for key, label in TXN_LABELS.items()],
    })


@bp.get("/projects")
@security.login_required
def projects():
    return jsonify(project_list(g.user))
