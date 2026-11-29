# -*- coding: utf-8 -*-
"""报表接口：在借未还明细、在借时长排行、项目汇总（均支持 CSV 导出）。"""
from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, g, jsonify

from .. import security
from ..extensions import db
from ..models import (STATUS_OWING, TXN_LEND, TXN_RETURN, BorrowItem, BorrowRequest,
                      ProjectStock, StockTxn, borrow_days, now)
from .utils import arg, arg_int, csv_response

bp = Blueprint("reports", __name__, url_prefix="/api/reports")

TREND_DAYS = 30


def _scope_project_ids(user, project_id):
    """返回 (项目ID列表, 是否单项目)；project_id 为空时按可见范围统计。"""
    if project_id:
        security.require_view_project(user, project_id)
        return [project_id], True
    if security.is_admin(user):
        return None, False
    return security.visible_project_ids(user) or [-1], False


def trend_series(project_ids=None, doc_nos=None, days: int = TREND_DAYS) -> list[dict]:
    """近 N 天借出/归还笔数（按库存流水条数统计）。"""
    today = now().date()
    start = today - timedelta(days=days - 1)
    query = db.session.query(StockTxn.created_at, StockTxn.txn_type).filter(
        StockTxn.txn_type.in_((TXN_LEND, TXN_RETURN)),
        StockTxn.created_at >= start)
    if project_ids is not None:
        query = query.filter(StockTxn.project_id.in_(list(project_ids) or [-1]))
    if doc_nos is not None:
        query = query.filter(StockTxn.doc_no.in_(list(doc_nos) or ["-"]))
    buckets: dict[tuple, int] = {}
    for created_at, txn_type in query.all():
        key = (created_at.strftime("%Y-%m-%d"), txn_type)
        buckets[key] = buckets.get(key, 0) + 1
    series = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).strftime("%Y-%m-%d")
        series.append({"date": day,
                       "lend": buckets.get((day, TXN_LEND), 0),
                       "return": buckets.get((day, TXN_RETURN), 0)})
    return series


def _owing_rows(user, project_id):
    """在借未还明细行（口径：仍占用库存的单据 + 未结清明细）。"""
    project_ids, _single = _scope_project_ids(user, project_id)
    query = (
        db.session.query(BorrowItem, BorrowRequest)
        .join(BorrowRequest, BorrowItem.request_id == BorrowRequest.id)
        .filter(BorrowRequest.status.in_(STATUS_OWING))
    )
    if project_ids is not None:
        query = query.filter(BorrowRequest.project_id.in_(project_ids))
    # 员工只看到本人的单据
    if not security.is_admin(user) and not security.managed_project_ids(user):
        query = query.filter(BorrowRequest.applicant_id == user.id)
    rows = query.order_by(BorrowRequest.processed_at, BorrowRequest.id).all()
    result = []
    for item, req in rows:
        if item.owed_qty <= 0:
            continue
        result.append({
            "doc_no": req.doc_no,
            "applicant_name": req.applicant.name if req.applicant else None,
            "dept_name": (req.applicant.dept.name if req.applicant and req.applicant.dept else None),
            "project_name": req.project.name if req.project else None,
            "pn": item.material.pn if item.material else None,
            "name": item.material.name if item.material else None,
            "qty": item.owed_qty,
            "borrowed_at": req.processed_at,
            "days": borrow_days(req),
            "pm_name": req.processor.name if req.processor else None,
        })
    return result


@bp.get("/borrow-detail")
@security.login_required
def borrow_detail():
    rows = _owing_rows(g.user, arg_int("project_id"))
    if arg("export") in ("1", "true", "yes"):
        header = ["单据号", "借料人", "部门", "项目", "料号", "物料名称", "在借数量",
                  "借出时间", "在借天数", "经办 PM"]
        data = [[r["doc_no"], r["applicant_name"], r["dept_name"], r["project_name"], r["pn"],
                 r["name"], r["qty"],
                 r["borrowed_at"].strftime("%Y-%m-%d %H:%M:%S") if r["borrowed_at"] else "",
                 r["days"], r["pm_name"]] for r in rows]
        return csv_response("borrow_detail.csv", header, data)
    return jsonify(rows)


@bp.get("/aging")
@security.login_required
def aging():
    by = (arg("by", "person") or "person").strip()
    rows = _owing_rows(g.user, arg_int("project_id"))
    grouped: dict = {}
    for row in rows:
        if by == "material":
            key = (row["pn"], row["name"])
        else:
            key = (row["applicant_name"], row["dept_name"])
        bucket = grouped.setdefault(key, {"qty": 0, "max_days": 0, "docs": set()})
        bucket["qty"] += row["qty"]
        bucket["max_days"] = max(bucket["max_days"], row["days"])
        bucket["docs"].add(row["doc_no"])
    result = []
    for key, bucket in grouped.items():
        entry = {"qty": bucket["qty"], "max_days": bucket["max_days"],
                 "doc_count": len(bucket["docs"])}
        if by == "material":
            entry.update({"pn": key[0], "name": key[1]})
        else:
            entry.update({"name": key[0], "dept_name": key[1]})
        result.append(entry)
    result.sort(key=lambda item: (item["max_days"], item["qty"]), reverse=True)
    if arg("export") in ("1", "true", "yes"):
        if by == "material":
            header = ["料号", "物料名称", "在借数量", "最长在借天数", "单据数"]
            data = [[r["pn"], r["name"], r["qty"], r["max_days"], r["doc_count"]] for r in result]
        else:
            header = ["借料人", "部门", "在借数量", "最长在借天数", "单据数"]
            data = [[r["name"], r["dept_name"], r["qty"], r["max_days"], r["doc_count"]]
                    for r in result]
        return csv_response("aging_%s.csv" % by, header, data)
    return jsonify(result)


@bp.get("/summary")
@security.login_required
def summary():
    project_ids, single = _scope_project_ids(g.user, arg_int("project_id"))
    query = db.session.query(ProjectStock)
    if project_ids is not None:
        query = query.filter(ProjectStock.project_id.in_(project_ids))
    stock = [{"pn": row.material.pn if row.material else None,
              "name": row.material.name if row.material else None,
              "total_qty": row.total_qty, "available_qty": row.available_qty,
              "borrowed_qty": row.borrowed_qty, "list_qty": row.list_qty}
             for row in query.order_by(ProjectStock.material_id).all()]
    if arg("export") in ("1", "true", "yes"):
        header = ["料号", "物料名称", "账面总量", "可借数量", "在借数量", "清单数量"]
        data = [[r["pn"], r["name"], r["total_qty"], r["available_qty"], r["borrowed_qty"],
                 r["list_qty"]] for r in stock]
        return csv_response("stock_summary.csv", header, data)
    return jsonify({"stock": stock, "trend": trend_series(project_ids)})
