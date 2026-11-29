# -*- coding: utf-8 -*-
"""借还业务服务：提交校验、确认借出、拒绝、撤回、还料告知、确认归还。

关键规则：提交与确认两级校验（P-10）；确认借出/归还使用条件更新，失败整单回滚；
还料告知只改单据不改库存；确认归还一律全额入账并恢复可借（不做验收）。
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_

from ..errors import fail
from ..extensions import db
from ..models import (ST_CANCELLED, ST_LENT, ST_PARTIAL_LENT, ST_PARTIAL_RETURNED,
                      ST_PENDING, ST_PENDING_RETURN, ST_REJECTED, ST_RETURNED,
                      STATUS_OWING, TXN_LEND, TXN_RETURN, BorrowItem,
                      BorrowRequest, Material, OperationLog, ProjectStock, ReturnItem,
                      ReturnRecord, STATUS_LABELS, now)
from . import idempotency, inventory, notify, oplog
from .numbering import next_doc_no
from .params import get_bool_param, get_int_param

STATUS_OPEN = (ST_PENDING, ST_PARTIAL_LENT)


# --------------------------------------------------------------------------- 通用
def detail(req: BorrowRequest) -> dict:
    """单据详情：主表 + 明细 + 归还记录 + 操作日志。"""
    data = req.to_dict()
    records = (
        db.session.query(ReturnRecord)
        .filter(ReturnRecord.request_id == req.id)
        .order_by(ReturnRecord.id)
        .all()
    )
    logs = (
        db.session.query(OperationLog)
        .filter(OperationLog.target_type == "borrow_request",
                OperationLog.target_id == str(req.id))
        .order_by(OperationLog.id)
        .all()
    )
    data["return_records"] = [r.to_dict() for r in records]
    data["logs"] = [
        {"action": row.action,
         "user_name": row.user.name if row.user else None,
         "detail": row.detail, "created_at": row.created_at}
        for row in logs
    ]
    return data


def _items_of(req: BorrowRequest) -> dict:
    return {item.id: item for item in req.items}


def _normalize_lines(req: BorrowRequest, raw_items, *, mode: str) -> list[tuple]:
    """解析明细，返回 [(item, qty, sns)]。mode: lend / notice / return。"""
    items_by_id = _items_of(req)
    if not raw_items:
        raw_items = []
    plans = []
    if not raw_items:
        # 未指定明细时默认处理全部剩余数量
        for item in req.items:
            if mode == "lend":
                remain = item.apply_qty - item.lent_qty
                if remain > 0:
                    plans.append([item, remain, []])
            elif item.owed_qty > 0:
                plans.append([item, item.owed_qty, []])
    else:
        for raw in raw_items:
            if not isinstance(raw, dict):
                fail("明细格式不正确", 400)
            try:
                item_id = int(raw.get("item_id") or 0)
            except (TypeError, ValueError):
                fail("明细 item_id 不正确", 400)
            item = items_by_id.get(item_id)
            if item is None:
                fail("明细不属于该单据", 400, code="bad_item")
            try:
                qty = int(raw.get("qty") or 0)
            except (TypeError, ValueError):
                fail("数量必须为整数", 400)
            if mode == "lend":
                remain = item.apply_qty - item.lent_qty
                if qty <= 0:
                    fail("借出数量必须大于 0", 400)
                if qty > remain:
                    fail("借出数量不能超过未借出数量（剩余 %d）" % remain, 400)
            else:
                owed = item.owed_qty
                if qty <= 0:
                    fail("数量必须大于 0", 400)
                if qty > owed:
                    fail("数量不能超过未归还数量（剩余 %d）" % owed, 400)
            sns = [str(s).strip() for s in (raw.get("sns") or []) if str(s).strip()]
            plans.append([item, qty, sns])
    if not plans:
        fail("没有可处理的明细", 400, code="empty_items")
    return [tuple(plan) for plan in plans]


def _check_sns_for_lend(req: BorrowRequest, item: BorrowItem, qty: int, sns: list[str]) -> None:
    if not item.material.sn_managed:
        if sns:
            fail("料号 %s 不按序列号管理，无需指定 SN" % item.material.pn, 400)
        return
    if len(set(sns)) != len(sns):
        fail("SN 不能重复", 400)
    if len(sns) != qty:
        fail("料号 %s 需指定 %d 个 SN（当前 %d 个）" % (item.material.pn, qty, len(sns)), 400)
    rows = (
        db.session.query(inventory.SerialNumber)
        .filter(inventory.SerialNumber.project_id == req.project_id,
                inventory.SerialNumber.material_id == item.material_id,
                inventory.SerialNumber.sn.in_(sns),
                inventory.SerialNumber.status == inventory.SN_IN_STOCK)
        .all()
    )
    available = {row.sn for row in rows}
    missing = [sn for sn in sns if sn not in available]
    if missing:
        fail("以下 SN 不是本项目该料号在库序列号：%s" % "、".join(missing),
             400, code="sn_unavailable", extra={"sns": missing})


def _check_sns_for_return(req: BorrowRequest, item: BorrowItem, qty: int, sns: list[str],
                          auto_fill: bool = False) -> list[str]:
    if not item.material.sn_managed:
        return []
    lent_sns = [s for s in (item.sns or "").split(",") if s]
    rows = (
        db.session.query(inventory.SerialNumber)
        .filter(inventory.SerialNumber.project_id == req.project_id,
                inventory.SerialNumber.material_id == item.material_id,
                inventory.SerialNumber.status == inventory.SN_BORROWED)
        .all()
    )
    allowed = [row.sn for row in rows if row.sn in lent_sns]
    if not sns and auto_fill:
        sns = allowed[:qty]
    if len(set(sns)) != len(sns):
        fail("SN 不能重复", 400)
    if len(sns) != qty:
        fail("料号 %s 需指定 %d 个已借出的 SN（当前 %d 个）" % (item.material.pn, qty, len(sns)), 400)
    bad = [sn for sn in sns if sn not in allowed]
    if bad:
        fail("以下 SN 不是该明细已借出且未归还的序列号：%s" % "、".join(bad),
             400, code="sn_unmatched", extra={"sns": bad})
    return sns


# --------------------------------------------------------------------------- 提交 / 撤回
def _validate_items(user, project, raw_items) -> tuple[dict, dict]:
    if not raw_items or not isinstance(raw_items, list):
        fail("请至少选择一项物料", 400, code="empty_items")
    qty_map: dict[int, int] = {}
    for raw in raw_items:
        if not isinstance(raw, dict):
            fail("明细格式不正确", 400)
        try:
            material_id = int(raw.get("material_id") or 0)
        except (TypeError, ValueError):
            fail("料号参数不正确", 400)
        try:
            qty = int(raw.get("apply_qty") if raw.get("apply_qty") is not None else raw.get("qty") or 0)
        except (TypeError, ValueError):
            fail("申请数量必须为整数", 400)
        if qty <= 0:
            fail("申请数量必须大于 0", 400, code="bad_qty")
        qty_map[material_id] = qty_map.get(material_id, 0) + qty

    gaps = []
    materials = {}
    for material_id, qty in qty_map.items():
        material = db.session.get(Material, material_id)
        if material is None:
            gaps.append({"material_id": material_id, "pn": None, "need": qty,
                         "available": 0, "list_remain": 0, "reason": "额度不足"})
            continue
        materials[material_id] = material
        stock = inventory.get_stock(project.id, material_id, required=False)
        if stock is None or stock.list_qty <= 0:
            gaps.append({"material_id": material_id, "pn": material.pn, "need": qty,
                         "available": 0, "list_remain": 0, "reason": "额度不足"})
            continue
        list_remain = max(stock.list_qty - stock.borrowed_qty, 0)
        if stock.borrowed_qty + qty > stock.list_qty:
            gaps.append({"material_id": material_id, "pn": material.pn, "need": qty,
                         "available": stock.available_qty, "list_remain": list_remain,
                         "reason": "额度不足"})
            continue
        available = (inventory.sn_available_count(project.id, material_id)
                     if material.sn_managed else stock.available_qty)
        if available < qty:
            gaps.append({"material_id": material_id, "pn": material.pn, "need": qty,
                         "available": available, "list_remain": list_remain,
                         "reason": "库存不足"})
    if gaps:
        fail("申请数量校验未通过，请调整数量后重新提交", 400, code="gaps", extra={"gaps": gaps})
    return qty_map, materials


def create_request(user, project, payload: dict) -> BorrowRequest:
    """提交借料申请：成员资格 + 项目状态 + 额度/库存两级校验，任一不满足整体拒绝。"""
    from .. import security

    if not security.can_view_project(user, project.id):
        fail("只能申请本人参与项目的物料", 403, code="forbidden")
    if project.status != "active":
        fail("项目已结项或归档，无法发起新申请", 400, code="project_closed")

    qty_map, materials = _validate_items(user, project, payload.get("items"))
    submit = payload.get("submit")
    submit = True if submit is None else bool(submit)

    timeout_days = get_int_param("return_timeout_days", 3)
    doc_no = next_doc_no(BorrowRequest, "doc_no", "BR")
    req = BorrowRequest(
        doc_no=doc_no,
        project_id=project.id,
        applicant_id=user.id,
        status=ST_PENDING if submit else "draft",
        purpose=(payload.get("purpose") or None) and str(payload.get("purpose"))[:256],
        remark=(payload.get("remark") or None) and str(payload.get("remark"))[:256],
        submitted_at=now() if submit else None,
        timeout_at=(now() + timedelta(days=timeout_days)) if submit else None,
        remind_count=0,
    )
    db.session.add(req)
    db.session.flush()
    for material_id, qty in qty_map.items():
        db.session.add(BorrowItem(request_id=req.id, material_id=material_id, apply_qty=qty))
    db.session.flush()
    if submit:
        oplog.log("提交借料申请", "单据 %s，共 %d 个料号" % (doc_no, len(qty_map)),
                  target_type="borrow_request", target_id=req.id, user=user)
        notify.notify_project_pms(
            project.id, "borrow_apply", "新的借料申请待确认",
            "%s（%s）提交了借料申请 %s" % (user.name, project.name, doc_no),
            "/requests/%s" % req.id)
    else:
        oplog.log("保存借料申请草稿", "单据 %s" % doc_no,
                  target_type="borrow_request", target_id=req.id, user=user)
    db.session.commit()
    return req


def submit_draft(user, req: BorrowRequest) -> BorrowRequest:
    from .. import security

    if req.applicant_id != user.id:
        fail("只能提交本人的申请单", 403, code="forbidden")
    if req.status != "draft":
        fail("仅草稿状态可提交", 400, code="bad_status")
    security.require_view_project(user, req.project_id)
    timeout_days = get_int_param("return_timeout_days", 3)
    req.status = ST_PENDING
    req.submitted_at = now()
    req.timeout_at = now() + timedelta(days=timeout_days)
    oplog.log("提交借料申请", "单据 %s 已提交" % req.doc_no,
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify_project_pms(req.project_id, "borrow_apply", "新的借料申请待确认",
                              "%s 提交了借料申请 %s" % (user.name, req.doc_no),
                              "/requests/%s" % req.id)
    db.session.commit()
    return req


def withdraw(user, req: BorrowRequest) -> None:
    if req.applicant_id != user.id:
        fail("只能撤回本人提交的申请", 403, code="forbidden")
    total_lent = sum(item.lent_qty for item in req.items)
    if total_lent > 0:
        fail("已借出部分需走归还流程，无法撤回", 400, code="bad_status")
    if req.status not in STATUS_OPEN:
        fail("当前状态（%s）不可撤回" % STATUS_LABELS.get(req.status, req.status),
             400, code="bad_status")
    req.status = ST_CANCELLED
    oplog.log("撤回申请", "单据 %s 由申请人撤回" % req.doc_no,
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify_project_pms(req.project_id, "borrow_cancel", "借料申请已撤回",
                              "%s 撤回了申请 %s" % (user.name, req.doc_no),
                              "/requests/%s" % req.id)
    db.session.commit()


# --------------------------------------------------------------------------- 确认借出
def lend(user, req: BorrowRequest, payload: dict) -> tuple[BorrowRequest, dict | None]:
    from .. import security

    if not security.can_manage_project(user, req.project_id):
        fail("仅本项目 PM 或管理员可确认借出", 403, code="forbidden")

    key = idempotency.normalize_key("lend", req.doc_no, user.id,
                                    payload.get("idempotency_key"), payload)
    cached = idempotency.find_result(key)
    if cached is not None:
        return req, cached

    if req.status not in STATUS_OPEN or req.open_qty <= 0:
        fail("当前状态（%s）不可确认借出" % STATUS_LABELS.get(req.status, req.status),
             400, code="bad_status")

    plans = _normalize_lines(req, payload.get("items"), mode="lend")
    for item, qty, sns in plans:
        _check_sns_for_lend(req, item, qty, sns)

    # 第一阶段：条件更新扣减库存
    gaps = []
    applied = []
    for item, qty, sns in plans:
        stock = inventory.get_stock(req.project_id, item.material_id)
        inventory.refresh(stock)
        before = inventory.snapshot(stock)
        if not inventory.lend_qty(stock, qty):
            gaps.append({"material_id": item.material_id, "pn": item.material.pn,
                         "need": qty, "available": before["available"],
                         "list_remain": max(stock.list_qty - stock.borrowed_qty, 0),
                         "reason": "库存不足"})
            continue
        after = inventory.after_snapshot(before, available_delta=-qty, borrowed_delta=qty)
        applied.append((item, qty, sns, before, after, stock))
    if gaps:
        db.session.rollback()
        fail("可用数量不足，确认借出失败，请调整数量或拒绝该申请", 400,
             code="not_enough", extra={"gaps": gaps})

    # 第二阶段：SN 条件更新（在库→借出）
    sn_failed = []
    for item, qty, sns, before, after, stock in applied:
        for sn in sns:
            if not inventory.sn_lend(req.project_id, item.material_id, sn, req.applicant_id, req.doc_no):
                sn_failed.append({"material_id": item.material_id, "pn": item.material.pn,
                                  "sn": sn, "need": qty, "available": before["available"],
                                  "list_remain": max(stock.list_qty - stock.borrowed_qty, 0),
                                  "reason": "库存不足"})
    if sn_failed:
        db.session.rollback()
        fail("以下序列号已被占用，确认借出失败", 400, code="sn_unavailable",
             extra={"gaps": sn_failed})

    # 第三阶段：写流水 + 更新明细
    for item, qty, sns, before, after, stock in applied:
        inventory.record_txn(
            doc_no=req.doc_no, project_id=req.project_id, material_id=item.material_id,
            txn_type=TXN_LEND, qty=qty, before=before, after=after,
            operator_id=user.id, sn=inventory.join_sns(sns),
            remark="借给 %s（%s）" % (req.applicant.name if req.applicant else "", req.project.name))
        db.session.refresh(stock)
        item.lent_qty = item.lent_qty + qty
        if sns:
            merged = [s for s in (item.sns or "").split(",") if s]
            merged.extend(sns)
            item.sns = ",".join(merged)

    if req.processed_by is None:
        req.processed_by = user.id
        req.processed_at = now()
    all_lent = all(item.lent_qty >= item.apply_qty for item in req.items)
    req.status = ST_LENT if all_lent else ST_PARTIAL_LENT

    detail_summary = "、".join("%s×%d" % (item.material.pn, qty) for item, qty, _s in plans)
    oplog.log("确认借出", "单据 %s：%s" % (req.doc_no, detail_summary),
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify(req.applicant_id, "borrow_lent", "借料申请已确认借出",
                  "单据 %s 已由 %s 确认借出：%s（%s）" % (
                      req.doc_no, user.name, detail_summary,
                      STATUS_LABELS.get(req.status, req.status)),
                  "/requests/%s" % req.id)
    idempotency.save_result(key, "lend", {"request_id": req.id, "doc_no": req.doc_no})
    db.session.commit()
    return req, None


# --------------------------------------------------------------------------- 拒绝
def reject(user, req: BorrowRequest, payload: dict) -> None:
    from .. import security

    if not security.can_manage_project(user, req.project_id):
        fail("仅本项目 PM 或管理员可拒绝申请", 403, code="forbidden")
    reason = (payload.get("reason") or "").strip()
    if not reason:
        fail("请填写拒绝理由", 400, code="reason_required")
    if req.status not in STATUS_OPEN:
        fail("当前状态（%s）不可拒绝" % STATUS_LABELS.get(req.status, req.status),
             400, code="bad_status")
    if req.open_qty <= 0:
        fail("该申请已全部借出，不可拒绝", 400, code="bad_status")
    req.status = ST_REJECTED
    req.reject_reason = reason[:256]
    if req.processed_by is None:
        req.processed_by = user.id
        req.processed_at = now()
    oplog.log("拒绝申请", "单据 %s，理由：%s" % (req.doc_no, reason),
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify(req.applicant_id, "borrow_rejected", "借料申请被拒绝",
                  "单据 %s 被拒绝，理由：%s" % (req.doc_no, reason),
                  "/requests/%s" % req.id)
    db.session.commit()


# --------------------------------------------------------------------------- 还料告知
def notice_return(user, req: BorrowRequest, payload: dict) -> None:
    if req.applicant_id != user.id:
        fail("仅申请人本人可提交还料告知", 403, code="forbidden")
    if req.status not in STATUS_OWING:
        fail("当前状态（%s）不可提交还料告知" % STATUS_LABELS.get(req.status, req.status),
             400, code="bad_status")
    plans = _normalize_lines(req, payload.get("items"), mode="notice")
    resolved = []
    for item, qty, sns in plans:
        sns = _check_sns_for_return(req, item, qty, sns)
        resolved.append((item, qty, sns))
    for item, qty, _sns in resolved:
        item.notice_qty = item.notice_qty + qty
    req.status = ST_PENDING_RETURN
    req.return_notice_at = now()
    summary = "、".join("%s×%d" % (item.material.pn, qty) for item, qty, _s in resolved)
    oplog.log("还料告知", "单据 %s：%s" % (req.doc_no, summary),
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify_project_pms(req.project_id, "return_notice", "有物料已归还待确认",
                              "%s 提交了还料告知（%s）：%s" % (user.name, req.doc_no, summary),
                              "/requests/%s" % req.id)
    db.session.commit()


# --------------------------------------------------------------------------- 确认归还
def confirm_return(user, req: BorrowRequest, payload: dict) -> tuple[BorrowRequest, dict | None]:
    from .. import security

    if not security.can_manage_project(user, req.project_id):
        fail("仅本项目 PM 或管理员可确认归还", 403, code="forbidden")

    key = idempotency.normalize_key("return", req.doc_no, user.id,
                                    payload.get("idempotency_key"), payload)
    cached = idempotency.find_result(key)
    if cached is not None:
        return req, cached

    if req.status not in STATUS_OWING:
        fail("当前状态（%s）不可确认归还" % STATUS_LABELS.get(req.status, req.status),
             400, code="bad_status")
    if not any(item.owed_qty > 0 for item in req.items):
        fail("该单据没有待归还的物料", 400, code="nothing_to_return")

    plans = _normalize_lines(req, payload.get("items"), mode="return")
    resolved = []
    for item, qty, sns in plans:
        sns = _check_sns_for_return(req, item, qty, sns, auto_fill=True)
        resolved.append((item, qty, sns))

    record = ReturnRecord(
        doc_no=next_doc_no(ReturnRecord, "doc_no", "RT"),
        request_id=req.id, operator_id=user.id,
    )
    db.session.add(record)
    db.session.flush()

    for item, qty, sns in resolved:
        stock = inventory.get_stock(req.project_id, item.material_id)
        inventory.refresh(stock)
        before = inventory.snapshot(stock)
        if not inventory.return_qty(stock, qty):
            db.session.rollback()
            fail("在借数量不足，确认归还失败", 400, code="not_enough",
                 extra={"gaps": [{"material_id": item.material_id,
                                  "pn": item.material.pn, "need": qty,
                                  "available": before["borrowed"],
                                  "list_remain": max(stock.list_qty - stock.borrowed_qty, 0),
                                  "reason": "库存不足"}]})
        after = inventory.after_snapshot(before, available_delta=qty, borrowed_delta=-qty)
        for sn in sns:
            inventory.sn_return(req.project_id, item.material_id, sn)
        inventory.record_txn(
            doc_no=req.doc_no, project_id=req.project_id, material_id=item.material_id,
            txn_type=TXN_RETURN, qty=qty, before=before, after=after,
            operator_id=user.id, sn=inventory.join_sns(sns),
            remark="归还 %s" % record.doc_no)
        db.session.refresh(stock)
        item.returned_qty = item.returned_qty + qty
        db.session.add(ReturnItem(record_id=record.id, borrow_item_id=item.id,
                                  material_id=item.material_id, qty=qty,
                                  sns=",".join(sns) or None))

    owed_total = sum(item.owed_qty for item in req.items)
    if owed_total == 0 and req.open_qty == 0:
        req.status = ST_RETURNED
    elif owed_total == 0:
        req.status = ST_PARTIAL_LENT
    else:
        req.status = ST_PARTIAL_RETURNED

    summary = "、".join("%s×%d" % (item.material.pn, qty) for item, qty, _s in resolved)
    oplog.log("确认归还", "单据 %s：%s" % (req.doc_no, summary),
              target_type="borrow_request", target_id=req.id, user=user)
    notify.notify(req.applicant_id, "return_confirmed", "归还已确认",
                  "单据 %s：%s" % (req.doc_no, summary),
                  "/requests/%s" % req.id)
    idempotency.save_result(key, "return", {"request_id": req.id, "doc_no": record.doc_no})
    db.session.commit()
    return req, None
