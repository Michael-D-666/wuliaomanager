# -*- coding: utf-8 -*-
"""库存服务：条件更新（避免负库存）+ 写库存流水 + SN 条件更新。

恒等关系（P-02）：total_qty = available_qty + borrowed_qty，所有变更都经由本模块的
条件 UPDATE 完成，rowcount==0 即视为失败，由调用方整单回滚。
"""
from __future__ import annotations

from sqlalchemy import func, update

from ..errors import fail
from ..extensions import db
from ..models import SN_BORROWED, SN_IN_STOCK, ProjectStock, SerialNumber, StockTxn, now


# --------------------------------------------------------------------------- 查询
def get_stock(project_id, material_id, required: bool = True):
    stock = (
        db.session.query(ProjectStock)
        .filter(ProjectStock.project_id == project_id, ProjectStock.material_id == material_id)
        .first()
    )
    if stock is None and required:
        fail("该项目物料清单中不存在该料号", 400, code="no_stock_row")
    return stock


def refresh(stock) -> None:
    """强制从数据库重读，保证条件更新前的快照是最新值。"""
    db.session.refresh(stock)


def snapshot(stock) -> dict:
    return {
        "total": stock.total_qty,
        "available": stock.available_qty,
        "borrowed": stock.borrowed_qty,
    }


def after_snapshot(before: dict, *, total_delta: int = 0, available_delta: int = 0,
                   borrowed_delta: int = 0) -> dict:
    return {
        "total": before["total"] + total_delta,
        "available": before["available"] + available_delta,
        "borrowed": before["borrowed"] + borrowed_delta,
    }


def stock_sum(project_ids=None) -> dict:
    query = db.session.query(
        func.count(ProjectStock.id),
        func.coalesce(func.sum(ProjectStock.total_qty), 0),
        func.coalesce(func.sum(ProjectStock.available_qty), 0),
        func.coalesce(func.sum(ProjectStock.borrowed_qty), 0),
    )
    if project_ids is not None:
        query = query.filter(ProjectStock.project_id.in_(list(project_ids) or [-1]))
    kinds, total, available, borrowed = query.one()
    return {"material_kinds": int(kinds or 0), "total_qty": int(total or 0),
            "available_qty": int(available or 0), "borrowed_qty": int(borrowed or 0)}


# --------------------------------------------------------------------------- SN
def sn_available_count(project_id, material_id) -> int:
    return int(
        db.session.query(func.count(SerialNumber.id))
        .filter(SerialNumber.project_id == project_id,
                SerialNumber.material_id == material_id,
                SerialNumber.status == SN_IN_STOCK)
        .scalar() or 0
    )


def stock_in_sns(project_id, material_id) -> list[SerialNumber]:
    return (
        db.session.query(SerialNumber)
        .filter(SerialNumber.project_id == project_id,
                SerialNumber.material_id == material_id,
                SerialNumber.status == SN_IN_STOCK)
        .order_by(SerialNumber.sn)
        .all()
    )


def borrowed_sns(project_id, material_id, sn_list=None) -> list[SerialNumber]:
    query = db.session.query(SerialNumber).filter(
        SerialNumber.project_id == project_id,
        SerialNumber.material_id == material_id,
        SerialNumber.status == SN_BORROWED,
    )
    if sn_list:
        query = query.filter(SerialNumber.sn.in_(list(sn_list)))
    return query.order_by(SerialNumber.sn).all()


def sn_lend(project_id, material_id, sn, holder_id, doc_no) -> bool:
    """SN 条件更新：仅“在库”可转“借出”，rowcount==0 表示已被占用。"""
    stmt = (
        update(SerialNumber)
        .where(SerialNumber.project_id == project_id,
               SerialNumber.material_id == material_id,
               SerialNumber.sn == sn,
               SerialNumber.status == SN_IN_STOCK)
        .values(status=SN_BORROWED, holder_id=holder_id, doc_no=doc_no)
        .execution_options(synchronize_session=False)
    )
    return db.session.execute(stmt).rowcount == 1


def sn_return(project_id, material_id, sn) -> bool:
    stmt = (
        update(SerialNumber)
        .where(SerialNumber.project_id == project_id,
               SerialNumber.material_id == material_id,
               SerialNumber.sn == sn,
               SerialNumber.status == SN_BORROWED)
        .values(status=SN_IN_STOCK, holder_id=None, doc_no=None)
        .execution_options(synchronize_session=False)
    )
    return db.session.execute(stmt).rowcount == 1


def sn_counts(project_ids=None) -> dict:
    query = db.session.query(SerialNumber.status, func.count(SerialNumber.id))
    if project_ids is not None:
        query = query.filter(SerialNumber.project_id.in_(list(project_ids) or [-1]))
    result = {SN_IN_STOCK: 0, SN_BORROWED: 0}
    for status, count in query.group_by(SerialNumber.status).all():
        result[status or SN_IN_STOCK] = int(count or 0)
    return result


# --------------------------------------------------------------------------- 条件更新
def _run(stmt) -> bool:
    return db.session.execute(stmt).rowcount == 1


def lend_qty(stock, qty: int) -> bool:
    """确认借出：available -= qty，borrowed += qty（available>=qty 才生效）。"""
    stmt = (
        update(ProjectStock)
        .where(ProjectStock.id == stock.id, ProjectStock.available_qty >= qty)
        .values(available_qty=ProjectStock.available_qty - qty,
                borrowed_qty=ProjectStock.borrowed_qty + qty,
                version=ProjectStock.version + 1)
        .execution_options(synchronize_session=False)
    )
    return _run(stmt)


def return_qty(stock, qty: int) -> bool:
    """确认归还：borrowed -= qty，available += qty（borrowed>=qty 才生效）。"""
    stmt = (
        update(ProjectStock)
        .where(ProjectStock.id == stock.id, ProjectStock.borrowed_qty >= qty)
        .values(borrowed_qty=ProjectStock.borrowed_qty - qty,
                available_qty=ProjectStock.available_qty + qty,
                version=ProjectStock.version + 1)
        .execution_options(synchronize_session=False)
    )
    return _run(stmt)


def add_qty(stock, qty: int, limit_to_list: bool = False) -> bool:
    """入库 / 冲正入账：total += qty，available += qty；可限制不超过清单数量。"""
    stmt = update(ProjectStock).where(ProjectStock.id == stock.id)
    if limit_to_list:
        stmt = stmt.where(ProjectStock.total_qty + qty <= ProjectStock.list_qty)
    stmt = stmt.values(total_qty=ProjectStock.total_qty + qty,
                       available_qty=ProjectStock.available_qty + qty,
                       version=ProjectStock.version + 1).execution_options(synchronize_session=False)
    return _run(stmt)


def out_qty(stock, qty: int) -> bool:
    """冲正 / 调整出库：total -= qty，available -= qty（available>=qty 才生效）。"""
    stmt = (
        update(ProjectStock)
        .where(ProjectStock.id == stock.id, ProjectStock.available_qty >= qty)
        .values(total_qty=ProjectStock.total_qty - qty,
                available_qty=ProjectStock.available_qty - qty,
                version=ProjectStock.version + 1)
        .execution_options(synchronize_session=False)
    )
    return _run(stmt)


# --------------------------------------------------------------------------- 流水
def record_txn(*, doc_no: str, project_id: int, material_id: int, txn_type: str, qty: int,
               before: dict, after: dict, operator_id=None, sn=None, remark=None,
               ref_txn_id=None) -> StockTxn:
    txn = StockTxn(
        doc_no=doc_no, project_id=project_id, material_id=material_id,
        sn=(sn or None) and sn[:64], txn_type=txn_type, qty=qty,
        before_total=before["total"], after_total=after["total"],
        before_available=before["available"], after_available=after["available"],
        before_borrowed=before["borrowed"], after_borrowed=after["borrowed"],
        operator_id=operator_id, remark=remark, ref_txn_id=ref_txn_id,
        created_at=now(),
    )
    db.session.add(txn)
    return txn


def join_sns(sns) -> str | None:
    """多 SN 合并为流水备注用的字符串（超长截断）。"""
    items = [str(s).strip() for s in (sns or []) if str(s).strip()]
    if not items:
        return None
    text = ",".join(items)
    return text[:64]
