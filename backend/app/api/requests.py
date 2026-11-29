# -*- coding: utf-8 -*-
"""借还单据接口：列表/详情/提交/撤回/确认借出/拒绝/还料告知/确认归还/我的借用。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func, or_

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import (ST_PARTIAL_LENT, ST_PARTIAL_RETURNED, ST_PENDING, ST_PENDING_RETURN,
                      STATUS_LABELS, STATUS_OWING, User, borrow_days, BorrowItem,
                      BorrowRequest, now)
from ..services import borrow, inventory
from .utils import arg, arg_int, body, list_payload, page_args, paginate

bp = Blueprint("requests", __name__, url_prefix="/api")

TODO_LEND_STATUS = (ST_PENDING, ST_PARTIAL_LENT)
TODO_RETURN_STATUS = (ST_PENDING_RETURN, ST_PARTIAL_RETURNED)


def _open_ids():
    """仍存在未借出数量的单据 id 子查询。"""
    return (
        db.session.query(BorrowItem.request_id)
        .group_by(BorrowItem.request_id)
        .having(func.sum(BorrowItem.apply_qty - BorrowItem.lent_qty) > 0)
    )


def _load_request(request_id: int) -> BorrowRequest:
    req = db.session.get(BorrowRequest, request_id)
    if req is None:
        fail("单据不存在", 404, code="not_found")
    return req


@bp.get("/requests")
@security.login_required
def list_requests():
    user = g.user
    scope = (arg("scope", "mine") or "mine").strip()
    page, size = page_args()
    managed = security.managed_project_ids(user)
    visible = security.visible_project_ids(user)
    admin = security.is_admin(user)

    query = db.session.query(BorrowRequest)
    if scope == "project":
        project_id = arg_int("project_id")
        if project_id:
            security.require_view_project(user, project_id)
            query = query.filter(BorrowRequest.project_id == project_id)
        elif not admin:
            query = query.filter(BorrowRequest.project_id.in_(visible or [-1]))
    elif scope == "todo_lend":
        query = query.filter(BorrowRequest.status.in_(TODO_LEND_STATUS),
                             BorrowRequest.id.in_(_open_ids()))
        if not admin:
            query = query.filter(BorrowRequest.project_id.in_(managed or [-1]))
    elif scope == "todo_return":
        query = query.filter(BorrowRequest.status.in_(TODO_RETURN_STATUS))
        if not admin:
            query = query.filter(BorrowRequest.project_id.in_(managed or [-1]))
    elif scope == "processed":
        query = query.filter(BorrowRequest.processed_by == user.id)
    else:  # mine：我发起的
        query = query.filter(BorrowRequest.applicant_id == user.id)

    status = arg("status")
    if status:
        statuses = [s.strip() for s in status.split(",") if s.strip()]
        query = query.filter(BorrowRequest.status.in_(statuses))

    project_id = arg_int("project_id")
    if project_id and scope != "project":
        security.require_view_project(user, project_id)
        query = query.filter(BorrowRequest.project_id == project_id)

    # 按申请人筛选：项目成员看板点开某个成员时，拉这个人在项目里的全部单据
    applicant_id = arg_int("applicant_id")
    if applicant_id:
        query = query.filter(BorrowRequest.applicant_id == applicant_id)

    keyword = (arg("keyword") or "").strip()
    if keyword:
        like = "%%%s%%" % keyword
        query = query.outerjoin(User, BorrowRequest.applicant_id == User.id).filter(or_(
            BorrowRequest.doc_no.like(like),
            User.name.like(like),
            BorrowRequest.purpose.like(like),
        ))

    query = query.order_by(BorrowRequest.id.desc())
    rows, total = paginate(query, page, size)
    items = [row.to_dict(with_items=False) for row in rows]
    return jsonify(list_payload(items, total, page, size))


@bp.get("/requests/<int:request_id>")
@security.login_required
def request_detail(request_id: int):
    req = _load_request(request_id)
    security.require_applicant_or_pm(g.user, req)
    return jsonify(borrow.detail(req))


@bp.post("/requests")
@security.login_required
def create_request():
    data = body()
    project_id = data.get("project_id")
    if not project_id:
        fail("请选择项目", 400, code="bad_request")
    project = security.get_project(project_id)
    req = borrow.create_request(g.user, project, data)
    return jsonify(borrow.detail(req))


@bp.post("/requests/<int:request_id>/submit")
@security.login_required
def submit_request(request_id: int):
    req = borrow.submit_draft(g.user, _load_request(request_id))
    return jsonify(borrow.detail(req))


@bp.post("/requests/<int:request_id>/withdraw")
@security.login_required
def withdraw_request(request_id: int):
    borrow.withdraw(g.user, _load_request(request_id))
    return jsonify({"ok": True})


@bp.post("/requests/<int:request_id>/lend")
@security.login_required
def lend_request(request_id: int):
    req = _load_request(request_id)
    req, _cached = borrow.lend(g.user, req, body())
    return jsonify({"request": borrow.detail(req)})


@bp.post("/requests/<int:request_id>/reject")
@security.login_required
def reject_request(request_id: int):
    borrow.reject(g.user, _load_request(request_id), body())
    return jsonify({"ok": True})


@bp.post("/requests/<int:request_id>/notice-return")
@security.login_required
def notice_return(request_id: int):
    borrow.notice_return(g.user, _load_request(request_id), body())
    return jsonify({"ok": True})


@bp.post("/requests/<int:request_id>/return")
@security.login_required
def confirm_return(request_id: int):
    req = _load_request(request_id)
    req, _cached = borrow.confirm_return(g.user, req, body())
    return jsonify({"request": borrow.detail(req)})


@bp.get("/requests/<int:request_id>/sns")
@security.login_required
def request_sns(request_id: int):
    req = _load_request(request_id)
    security.require_applicant_or_pm(g.user, req)
    result = []
    for item in req.items:
        sns = []
        if item.material is not None and item.material.sn_managed:
            sns = [{"id": row.id, "sn": row.sn} for row in
                   inventory.stock_in_sns(req.project_id, item.material_id)]
        result.append({"item_id": item.id, "material_id": item.material_id,
                       "pn": item.material.pn if item.material else None, "sns": sns})
    return jsonify(result)


@bp.get("/my/borrowings")
@security.login_required
def my_borrowings():
    user = g.user
    rows = (
        db.session.query(BorrowItem, BorrowRequest)
        .join(BorrowRequest, BorrowItem.request_id == BorrowRequest.id)
        .filter(BorrowRequest.applicant_id == user.id,
                BorrowRequest.status.in_(STATUS_OWING))
        .order_by(BorrowRequest.id.desc(), BorrowItem.id)
        .all()
    )
    result = []
    for item, req in rows:
        owed = item.owed_qty
        if owed <= 0:
            continue
        result.append({
            "id": req.id, "item_id": item.id, "doc_no": req.doc_no,
            "project_name": req.project.name if req.project else None,
            "pn": item.material.pn if item.material else None,
            "name": item.material.name if item.material else None,
            "owed_qty": owed,
            "sns": [s for s in (item.sns or "").split(",") if s],
            "borrowed_at": req.processed_at,
            "borrow_days": borrow_days(req),
            "status": req.status,
            "status_label": STATUS_LABELS.get(req.status, req.status),
            "remind_count": req.remind_count,
            "can_notice": True,
        })
    return jsonify(result)
