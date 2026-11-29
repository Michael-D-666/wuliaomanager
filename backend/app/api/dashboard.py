# -*- coding: utf-8 -*-
"""看板接口：个人 / 项目 / 总看板，全部只读，返回 as_of 与 refresh_seconds。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify
from sqlalchemy import func

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import (ST_PARTIAL_LENT, ST_PENDING, ST_PENDING_RETURN, STATUS_LABELS, STATUS_OWING,
                      BorrowItem, BorrowRequest, Material, Project, ProjectMember, ProjectStock,
                      SerialNumber, borrow_days, now)
from ..services import inventory
from ..services.params import get_int_param
from .reports import trend_series
from .utils import arg_int

bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")

# 「长押」阈值：在借天数达到这个值就算需要注意（前端 KPI 的 ≥30 天同口径）
LONG_HOLD_DAYS = 30

# 在借时长分桶：和成员看板的 30 天阈值同口径，最后一桶就是"长押"
# (下界天数, 上界天数, 标签, 语气)，上界 None 表示无上限
HOLD_BUCKETS = (
    (0, 7, "0-7 天", "ok"),
    (8, 30, "8-30 天", "calm"),
    (31, 60, "31-60 天", "warn"),
    (61, None, "60 天以上", "danger"),
)


def _refresh_seconds() -> int:
    return get_int_param("dashboard_refresh_seconds", 300)


def _open_ids():
    return (
        db.session.query(BorrowItem.request_id)
        .group_by(BorrowItem.request_id)
        .having(func.sum(BorrowItem.apply_qty - BorrowItem.lent_qty) > 0)
    )


@bp.get("/personal")
@security.login_required
def personal():
    user = g.user
    pending_count = (db.session.query(func.count(BorrowRequest.id))
                     .filter(BorrowRequest.applicant_id == user.id,
                             BorrowRequest.status == ST_PENDING).scalar() or 0)
    notice_pending_count = (db.session.query(func.count(BorrowRequest.id))
                            .filter(BorrowRequest.applicant_id == user.id,
                                    BorrowRequest.status == ST_PENDING_RETURN).scalar() or 0)

    rows = (
        db.session.query(BorrowItem, BorrowRequest)
        .join(BorrowRequest, BorrowItem.request_id == BorrowRequest.id)
        .filter(BorrowRequest.applicant_id == user.id,
                BorrowRequest.status.in_(STATUS_OWING))
        .all()
    )
    borrowed_qty = 0
    kinds = set()
    max_days = 0
    borrowings = []
    doc_nos = set()
    for item, req in rows:
        if item.owed_qty <= 0:
            continue
        borrowed_qty += item.owed_qty
        kinds.add(item.material_id)
        days = borrow_days(req)
        max_days = max(max_days, days)
        doc_nos.add(req.doc_no)
        borrowings.append({
            "id": req.id, "doc_no": req.doc_no,
            "pn": item.material.pn if item.material else None,
            "owed_qty": item.owed_qty, "borrowed_at": req.processed_at,
            "borrow_days": days, "status_label": STATUS_LABELS.get(req.status, req.status),
        })

    pendings = []
    pending_rows = (
        db.session.query(BorrowItem, BorrowRequest)
        .join(BorrowRequest, BorrowItem.request_id == BorrowRequest.id)
        .filter(BorrowRequest.applicant_id == user.id,
                BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)))
        .order_by(BorrowRequest.id.desc())
        .all()
    )
    for item, req in pending_rows:
        open_qty = max(item.apply_qty - item.lent_qty, 0)
        if open_qty <= 0:
            continue
        pendings.append({
            "id": req.id, "doc_no": req.doc_no,
            "pn": item.material.pn if item.material else None,
            "apply_qty": open_qty, "submitted_at": req.submitted_at,
            "status_label": STATUS_LABELS.get(req.status, req.status),
        })

    return jsonify({
        "as_of": now(),
        "refresh_seconds": _refresh_seconds(),
        "cards": {"pending_count": int(pending_count),
                  "notice_pending_count": int(notice_pending_count),
                  "borrowed_qty": borrowed_qty,
                  "material_kinds": len(kinds),
                  "max_borrow_days": max_days},
        "borrowings": borrowings,
        "trend": trend_series(doc_nos=list(doc_nos)),
        "pending": pendings,
    })


@bp.get("/project")
@security.login_required
def project_dashboard():
    project_id = arg_int("project_id")
    if not project_id:
        fail("请指定项目（project_id）", 400, code="bad_request")
    project = security.require_manage_project(g.user, project_id)

    summary = inventory.stock_sum([project.id])
    pending_lend = (db.session.query(func.count(BorrowRequest.id))
                    .filter(BorrowRequest.project_id == project.id,
                            BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)),
                            BorrowRequest.id.in_(_open_ids())).scalar() or 0)
    pending_return = (db.session.query(func.count(BorrowRequest.id))
                      .filter(BorrowRequest.project_id == project.id,
                              BorrowRequest.status == ST_PENDING_RETURN).scalar() or 0)
    overdue = (db.session.query(func.count(BorrowRequest.id))
               .filter(BorrowRequest.project_id == project.id,
                       BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)),
                       BorrowRequest.timeout_at.isnot(None),
                       BorrowRequest.timeout_at < now(),
                       BorrowRequest.id.in_(_open_ids())).scalar() or 0)

    rows = (
        db.session.query(BorrowItem, BorrowRequest)
        .join(BorrowRequest, BorrowItem.request_id == BorrowRequest.id)
        .filter(BorrowRequest.project_id == project.id,
                BorrowRequest.status.in_(STATUS_OWING))
        .all()
    )
    longest = []
    for item, req in rows:
        if item.owed_qty <= 0:
            continue
        longest.append({
            "doc_no": req.doc_no,
            "applicant_name": req.applicant.name if req.applicant else None,
            "pn": item.material.pn if item.material else None,
            "borrowed_at": req.processed_at,
            "days": borrow_days(req),
        })
    longest.sort(key=lambda row: row["days"], reverse=True)

    # ---- 在借时长分布：PM 要看的是「料被押了多久」，不是借还笔数 ----
    hold_rows = [
        {"label": label, "min_days": lo, "max_days": hi, "tone": tone, "qty": 0, "docs": set()}
        for lo, hi, label, tone in HOLD_BUCKETS
    ]
    hold_acc = {"qty": 0, "long": 0}

    # ---- 成员借料概况：PM 真正要看的是「每个人押了多少件、押了多久」 ----
    # 在借明细分一次查完，再按申请人聚合，避免按成员逐个查（N+1）
    member_agg = {}
    for item, req in rows:
        if item.owed_qty <= 0:
            continue
        days = borrow_days(req)
        for idx, (lo, hi, _label, _tone) in enumerate(HOLD_BUCKETS):
            if days >= lo and (hi is None or days <= hi):
                hold_rows[idx]["qty"] += item.owed_qty
                hold_rows[idx]["docs"].add(req.id)
                break
        hold_acc["qty"] += item.owed_qty
        if days >= LONG_HOLD_DAYS:
            hold_acc["long"] += item.owed_qty
        bucket = member_agg.setdefault(
            req.applicant_id,
            {"qty": 0, "kinds": set(), "max_days": 0, "long_hold": 0, "last": None, "items": []},
        )
        bucket["qty"] += item.owed_qty
        bucket["kinds"].add(item.material_id)
        bucket["max_days"] = max(bucket["max_days"], days)
        if days >= LONG_HOLD_DAYS:
            bucket["long_hold"] += 1
        if req.processed_at and (bucket["last"] is None or req.processed_at > bucket["last"]):
            bucket["last"] = req.processed_at
        bucket["items"].append({
            "doc_no": req.doc_no,
            "id": req.id,
            "pn": item.material.pn if item.material else None,
            "owed_qty": item.owed_qty,
            "borrowed_at": req.processed_at,
            "days": days,
            "status_label": STATUS_LABELS.get(req.status, req.status),
        })

    pending_by_user = {}
    pending_rows = (
        db.session.query(BorrowRequest)
        .filter(BorrowRequest.project_id == project.id,
                BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)),
                BorrowRequest.id.in_(_open_ids()))
        .all()
    )
    for req in pending_rows:
        pending_by_user[req.applicant_id] = pending_by_user.get(req.applicant_id, 0) + 1

    members = []
    member_rows = (db.session.query(ProjectMember)
                   .filter(ProjectMember.project_id == project.id)
                   .all())
    for member in member_rows:
        user = member.user
        if user is None:
            continue
        stats = member_agg.get(user.id, {"qty": 0, "kinds": set(), "max_days": 0,
                                         "long_hold": 0, "last": None, "items": []})
        items = sorted(stats["items"], key=lambda row: row["days"], reverse=True)
        members.append({
            "user_id": user.id,
            "name": user.name,
            "username": user.username,
            "dept_name": user.dept.name if user.dept else None,
            "is_pm": bool(member.is_pm),
            "borrowed_qty": stats["qty"],
            "material_kinds": len(stats["kinds"]),
            "max_borrow_days": stats["max_days"],
            "long_hold_count": stats["long_hold"],
            "pending_count": pending_by_user.get(user.id, 0),
            "last_borrowed_at": stats["last"],
            "items": items[:20],
        })
    members.sort(key=lambda row: (row["borrowed_qty"], row["max_borrow_days"]), reverse=True)

    member_totals = {
        "members": len(members),
        "borrowing_members": sum(1 for row in members if row["borrowed_qty"] > 0),
        "borrowed_qty": sum(row["borrowed_qty"] for row in members),
        "material_kinds": len({k for k in (item.material_id for item, _ in rows)}),
        "long_hold_members": sum(1 for row in members if row["long_hold_count"] > 0),
        "pending_count": sum(row["pending_count"] for row in members),
        "long_hold_days": LONG_HOLD_DAYS,
    }

    hold = {
        "buckets": [
            {"label": row["label"], "min_days": row["min_days"], "max_days": row["max_days"],
             "tone": row["tone"], "qty": row["qty"], "requests": len(row["docs"])}
            for row in hold_rows
        ],
        "total_qty": hold_acc["qty"],
        "long_hold_qty": hold_acc["long"],
        "long_hold_days": LONG_HOLD_DAYS,
        "long_hold_ratio": (round(hold_acc["long"] * 100.0 / hold_acc["qty"], 1)
                            if hold_acc["qty"] else 0.0),
    }

    # ---- 料号额度占用：决定「这个料还能不能再借、要不要跟催归还」 ----
    quota_items = []
    quota_rows = (db.session.query(ProjectStock, Material)
                  .join(Material, ProjectStock.material_id == Material.id)
                  .filter(ProjectStock.project_id == project.id)
                  .all())
    for stock, material in quota_rows:
        list_qty = int(stock.list_qty or 0)
        borrowed_qty = int(stock.borrowed_qty or 0)
        quota_items.append({
            "pn": material.pn,
            "name": material.name,
            "unit": material.unit,
            "list_qty": list_qty,
            "borrowed_qty": borrowed_qty,
            "available_qty": int(stock.available_qty or 0),
            "usage_rate": (round(borrowed_qty * 100.0 / list_qty, 1) if list_qty > 0 else None),
        })
    quota_items.sort(key=lambda row: (-(row["usage_rate"] or 0), -row["borrowed_qty"]))
    quota_list_total = sum(row["list_qty"] for row in quota_items)
    quota_borrowed_total = sum(row["borrowed_qty"] for row in quota_items)
    quota = {
        "rows": quota_items[:8],
        "totals": {
            "materials": len(quota_items),
            "full_count": sum(1 for row in quota_items if (row["usage_rate"] or 0) >= 100),
            "zero_available": sum(1 for row in quota_items if row["available_qty"] <= 0),
            "list_qty": quota_list_total,
            "borrowed_qty": quota_borrowed_total,
            "usage_rate": (round(quota_borrowed_total * 100.0 / quota_list_total, 1)
                           if quota_list_total else 0.0),
        },
    }

    return jsonify({
        "hold": hold,
        "quota": quota,
        "as_of": now(),
        "refresh_seconds": _refresh_seconds(),
        "project": {"id": project.id, "name": project.name},
        "inventory": {"material_kinds": summary["material_kinds"],
                      "total_qty": summary["total_qty"],
                      "available_qty": summary["available_qty"],
                      "borrowed_qty": summary["borrowed_qty"]},
        "todo": {"pending_lend": int(pending_lend), "pending_return": int(pending_return),
                 "overdue": int(overdue)},
        "longest": longest[:5],
        "members": members,
        "member_totals": member_totals,
        "trend": trend_series([project.id]),
        "sn_dist": inventory.sn_counts([project.id]),
    })


@bp.get("/global")
@security.login_required
@security.roles_required("admin")
def global_dashboard():
    projects = db.session.query(Project).order_by(Project.id).all()
    total_materials = int(db.session.query(func.count(Material.id)).scalar() or 0)
    total_sns = int(db.session.query(func.count(SerialNumber.id)).scalar() or 0)
    total_borrowed = int(db.session.query(func.coalesce(func.sum(ProjectStock.borrowed_qty), 0))
                         .scalar() or 0)

    ranking = []
    for project in projects:
        stock = inventory.stock_sum([project.id])
        list_total = int(db.session.query(func.coalesce(func.sum(ProjectStock.list_qty), 0))
                         .filter(ProjectStock.project_id == project.id).scalar() or 0)
        rate = round(stock["borrowed_qty"] * 100.0 / list_total, 1) if list_total else 0.0
        pending = (db.session.query(func.count(BorrowRequest.id))
                   .filter(BorrowRequest.project_id == project.id,
                           BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)),
                           BorrowRequest.id.in_(_open_ids())).scalar() or 0)
        timeout_count = (db.session.query(func.count(BorrowRequest.id))
                         .filter(BorrowRequest.project_id == project.id,
                                 BorrowRequest.status == "timed_out").scalar() or 0)
        ranking.append({
            "project_id": project.id, "project_name": project.name,
            "borrowed_qty": stock["borrowed_qty"], "list_usage_rate": rate,
            "pending_count": int(pending), "timeout_count": int(timeout_count),
        })
    ranking.sort(key=lambda row: row["borrowed_qty"], reverse=True)

    return jsonify({
        "as_of": now(),
        "refresh_seconds": _refresh_seconds(),
        "totals": {"projects": len(projects), "materials": total_materials,
                   "sns": total_sns, "borrowed_qty": total_borrowed},
        "ranking": ranking,
    })
