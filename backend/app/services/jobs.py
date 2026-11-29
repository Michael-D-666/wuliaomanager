# -*- coding: utf-8 -*-
"""定时任务：申请超时退回、在借提醒、归还确认超时提醒（均不改动库存）。"""
from __future__ import annotations

from datetime import timedelta

from ..errors import fail
from ..extensions import db
from ..models import (ST_LENT, ST_PARTIAL_LENT, ST_PENDING, ST_PENDING_RETURN, ST_TIMED_OUT,
                      STATUS_OWING, BorrowRequest, JobRun, now)
from . import notify, oplog
from .params import get_int_param

JOB_TIMEOUT = "timeout"
JOB_IN_BORROW = "in_borrow_remind"
JOB_RETURN = "return_remind"
JOB_ALL = "all"


def _log_run(job: str, affected: int, detail: str | None = None) -> None:
    db.session.add(JobRun(job=job, affected=affected, detail=(detail or "")[:256] or None))


def run_timeout() -> int:
    """A8 超时退回：提交超时且仍待处理，未借出 → 已退回；已部分借出 → 已借出（剩余自动退回）。"""
    current = now()
    rows = (
        db.session.query(BorrowRequest)
        .filter(BorrowRequest.status.in_((ST_PENDING, ST_PARTIAL_LENT)),
                BorrowRequest.timeout_at.isnot(None),
                BorrowRequest.timeout_at < current)
        .order_by(BorrowRequest.id)
        .all()
    )
    affected = 0
    for req in rows:
        open_qty = req.open_qty
        if open_qty <= 0:
            continue
        total_lent = sum(item.lent_qty for item in req.items)
        if total_lent == 0:
            req.status = ST_TIMED_OUT
            oplog.log("超时退回", "单据 %s 超过期限未处理，系统自动退回" % req.doc_no,
                      target_type="borrow_request", target_id=req.id)
            notify.notify(req.applicant_id, "borrow_timeout", "借料申请已超时退回",
                          "单据 %s 超过期限未确认，已自动退回，请重新发起申请" % req.doc_no,
                          "/requests/%s" % req.id)
        else:
            req.status = ST_LENT
            oplog.log("超时退回剩余额度",
                      "单据 %s 已部分借出，剩余 %d 未处理的申请量自动退回" % (req.doc_no, open_qty),
                      target_type="borrow_request", target_id=req.id)
            notify.notify(req.applicant_id, "borrow_timeout", "借料申请剩余部分已退回",
                          "单据 %s 剩余 %d 未确认，已自动退回" % (req.doc_no, open_qty),
                          "/requests/%s" % req.id)
        notify.notify_project_pms(req.project_id, "borrow_timeout", "申请单已超时退回",
                                  "单据 %s（申请人 %s）超时未处理，已自动退回" % (
                                      req.doc_no, req.applicant.name if req.applicant else ""),
                                  "/requests/%s" % req.id)
        affected += 1
    _log_run(JOB_TIMEOUT, affected, "超时退回 %d 单" % affected)
    db.session.commit()
    return affected


def run_in_borrow_remind() -> int:
    """A10 在借提醒：每满间隔天数提醒借料人与 PM，记录提醒次数与时间。"""
    interval_days = max(get_int_param("remind_interval_days", 3), 1)
    interval = timedelta(days=interval_days)
    current = now()
    rows = (
        db.session.query(BorrowRequest)
        .filter(BorrowRequest.status.in_(STATUS_OWING))
        .order_by(BorrowRequest.id)
        .all()
    )
    affected = 0
    for req in rows:
        if not any(item.owed_qty > 0 for item in req.items):
            continue
        base = req.last_remind_at or req.processed_at or req.submitted_at
        if base is None or (current - base) < interval:
            continue
        req.remind_count = (req.remind_count or 0) + 1
        req.last_remind_at = current
        oplog.log("在借提醒", "单据 %s 第 %d 次在借提醒" % (req.doc_no, req.remind_count),
                  target_type="borrow_request", target_id=req.id)
        notify.notify(req.applicant_id, "borrow_remind", "物料在借提醒",
                      "单据 %s 已借出 %d 天，请及时归还并办理还料告知" % (
                          req.doc_no, (current - (req.processed_at or current)).days),
                      "/requests/%s" % req.id)
        notify.notify_project_pms(req.project_id, "borrow_remind", "项目内有物料长期在借",
                                  "单据 %s（%s）已借出 %d 天" % (
                                      req.doc_no, req.applicant.name if req.applicant else "",
                                      (current - (req.processed_at or current)).days),
                                  "/requests/%s" % req.id)
        affected += 1
    _log_run(JOB_IN_BORROW, affected, "在借提醒 %d 单" % affected)
    db.session.commit()
    return affected


def run_return_remind() -> int:
    """A11 归还确认超时提醒：仅提醒 PM，不改变单据状态与库存。"""
    interval_days = max(get_int_param("remind_interval_days", 3), 1)
    interval = timedelta(days=interval_days)
    current = now()
    rows = (
        db.session.query(BorrowRequest)
        .filter(BorrowRequest.status == ST_PENDING_RETURN,
                BorrowRequest.return_notice_at.isnot(None))
        .order_by(BorrowRequest.id)
        .all()
    )
    affected = 0
    for req in rows:
        base = req.last_remind_at if (req.last_remind_at and req.last_remind_at > req.return_notice_at) \
            else req.return_notice_at
        if base is None or (current - base) < interval:
            continue
        req.last_remind_at = current
        oplog.log("归还确认超时提醒", "单据 %s 待确认归还超过 %d 天" % (req.doc_no, interval_days),
                  target_type="borrow_request", target_id=req.id)
        notify.notify_project_pms(req.project_id, "return_remind", "有归还申请待确认",
                                  "单据 %s（%s）待确认归还已超过 %d 天，请及时确认入库" % (
                                      req.doc_no, req.applicant.name if req.applicant else "",
                                      interval_days),
                                  "/requests/%s" % req.id)
        affected += 1
    _log_run(JOB_RETURN, affected, "归还超时提醒 %d 单" % affected)
    db.session.commit()
    return affected


def run_job(job: str) -> dict:
    job = (job or "").strip()
    if job == JOB_TIMEOUT:
        return {"job": job, "affected": run_timeout()}
    if job == JOB_IN_BORROW:
        return {"job": job, "affected": run_in_borrow_remind()}
    if job == JOB_RETURN:
        return {"job": job, "affected": run_return_remind()}
    if job == JOB_ALL:
        detail = {
            JOB_TIMEOUT: run_timeout(),
            JOB_IN_BORROW: run_in_borrow_remind(),
            JOB_RETURN: run_return_remind(),
        }
        _log_run(JOB_ALL, sum(detail.values()), "全部任务")
        db.session.commit()
        return {"job": job, "affected": sum(detail.values()), "detail": detail}
    fail("未知的定时任务：%s" % job, 400, code="bad_job")
