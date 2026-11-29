# -*- coding: utf-8 -*-
"""库存与单据接口：库存额度、SN 台账、入库、物料字典、项目清单（BOM）、调整单、库存流水。"""
from __future__ import annotations

import csv
import io

from flask import Blueprint, g, jsonify, request
from sqlalchemy import or_

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import (SN_IN_STOCK, TXN_ADJUST, TXN_INBOUND, TXN_REVERSE, Adjustment, BomChange,
                      InboundItem, InboundOrder, Material, ProjectStock, SerialNumber, StockTxn)
from ..services import idempotency, inventory, notify, oplog
from ..services.numbering import next_doc_no
from ..services.params import get_bool_param
from .utils import (arg, arg_int, between, body, csv_response, list_payload, page_args,
                    paginate)

bp = Blueprint("stock", __name__, url_prefix="/api")

BOM_HEADER = ["料号", "物料名称", "类别", "规格", "单位", "是否按序列号管理", "数量", "用途", "备注"]


# --------------------------------------------------------------------------- 库存 / SN
@bp.get("/stock")
@security.login_required
def stock_list():
    user = g.user
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(ProjectStock)
    if project_id:
        query = query.filter(ProjectStock.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(ProjectStock.project_id.in_(security.visible_project_ids(user) or [-1]))

    keyword = (arg("keyword") or "").strip()
    category = (arg("category") or "").strip()
    if keyword or category:
        query = query.join(Material, ProjectStock.material_id == Material.id)
        if keyword:
            like = "%%%s%%" % keyword
            query = query.filter(or_(Material.pn.like(like), Material.name.like(like),
                                     Material.spec.like(like)))
        if category:
            query = query.filter(Material.category == category)

    rows = query.order_by(ProjectStock.project_id, ProjectStock.material_id).all()
    items = []
    for row in rows:
        data = row.to_dict()
        data["in_stock_sn"] = (inventory.sn_available_count(row.project_id, row.material_id)
                               if row.material and row.material.sn_managed else 0)
        items.append(data)
    return jsonify(items)


@bp.get("/sn")
@security.login_required
def sn_list():
    user = g.user
    page, size = page_args()
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(SerialNumber)
    if project_id:
        query = query.filter(SerialNumber.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(SerialNumber.project_id.in_(security.visible_project_ids(user) or [-1]))
    material_id = arg_int("material_id")
    if material_id:
        query = query.filter(SerialNumber.material_id == material_id)
    status = arg("status")
    if status:
        query = query.filter(SerialNumber.status == status)
    keyword = (arg("keyword") or "").strip()
    if keyword:
        like = "%%%s%%" % keyword
        query = query.join(Material, SerialNumber.material_id == Material.id).filter(or_(
            SerialNumber.sn.like(like), Material.pn.like(like), Material.name.like(like)))
    query = query.order_by(SerialNumber.id.desc())
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))


@bp.get("/materials")
@security.login_required
def materials():
    rows = db.session.query(Material).order_by(Material.pn).all()
    return jsonify([
        {"id": row.id, "pn": row.pn, "name": row.name, "category": row.category,
         "spec": row.spec, "unit": row.unit, "sn_managed": row.sn_managed}
        for row in rows
    ])


# --------------------------------------------------------------------------- 入库
@bp.post("/inbound")
@security.login_required
def create_inbound():
    data = body()
    project = security.require_manage_project(g.user, data.get("project_id"))
    raw_items = data.get("items") or []
    if not raw_items:
        fail("请至少填写一行入库明细", 400, code="empty_items")

    key = idempotency.normalize_key("inbound", "new", g.user.id,
                                    data.get("idempotency_key"), data)
    cached = idempotency.find_result(key)
    if cached and cached.get("order_id"):
        order = db.session.get(InboundOrder, cached["order_id"])
        if order is not None:
            return jsonify({"order": order.to_dict()})

    enforce = get_bool_param("bom_limit_enforce", True)
    order = InboundOrder(doc_no=next_doc_no(InboundOrder, "doc_no", "IN"),
                         project_id=project.id, source=(data.get("source") or None),
                         operator_id=g.user.id, remark=(data.get("remark") or None))
    db.session.add(order)
    db.session.flush()

    for raw in raw_items:
        try:
            material_id = int(raw.get("material_id") or 0)
            qty = int(raw.get("qty") or 0)
        except (TypeError, ValueError):
            fail("入库明细格式不正确", 400)
        if qty <= 0:
            fail("入库数量必须大于 0", 400, code="bad_qty")
        material = db.session.get(Material, material_id)
        if material is None:
            fail("物料不存在", 400, code="no_material")
        stock = inventory.get_stock(project.id, material_id, required=False)
        if stock is None:
            fail("料号 %s 不在本项目清单中，请先在清单中新增" % material.pn, 400, code="no_stock_row")

        sns = [str(s).strip() for s in (raw.get("sns") or []) if str(s).strip()]
        if material.sn_managed:
            if len(set(sns)) != len(sns):
                fail("料号 %s 的 SN 存在重复" % material.pn, 400, code="sn_duplicate")
            if len(sns) != qty:
                fail("料号 %s 需录入 %d 个 SN（当前 %d 个）" % (material.pn, qty, len(sns)),
                     400, code="sn_mismatch")
            exists = db.session.query(SerialNumber.sn).filter(
                SerialNumber.material_id == material_id, SerialNumber.sn.in_(sns)).all()
            if exists:
                fail("以下 SN 已存在：%s" % "、".join(sorted(row[0] for row in exists)),
                     400, code="sn_exists", extra={"sns": sorted(row[0] for row in exists)})
        elif sns:
            fail("料号 %s 不按序列号管理，无需录入 SN" % material.pn, 400, code="sn_mismatch")

        inventory.refresh(stock)
        before = inventory.snapshot(stock)
        if not inventory.add_qty(stock, qty, limit_to_list=enforce):
            db.session.rollback()
            fail("料号 %s 入库后总量将超过清单数量 %d，请先调整清单" % (material.pn, stock.list_qty),
                 400, code="over_limit",
                 extra={"rows": [{"material_id": material_id, "pn": material.pn,
                                  "list_qty": stock.list_qty, "total_qty": before["total"],
                                  "qty": qty}]})
        after = inventory.after_snapshot(before, total_delta=qty, available_delta=qty)
        for sn in sns:
            db.session.add(SerialNumber(project_id=project.id, material_id=material_id, sn=sn,
                                        status=SN_IN_STOCK, note="入库 %s" % order.doc_no))
        inventory.record_txn(doc_no=order.doc_no, project_id=project.id, material_id=material_id,
                             txn_type=TXN_INBOUND, qty=qty, before=before, after=after,
                             operator_id=g.user.id, sn=inventory.join_sns(sns),
                             remark="入库：%s" % (order.source or "手工录入"))
        db.session.refresh(stock)
        db.session.add(InboundItem(order_id=order.id, material_id=material_id, qty=qty,
                                   sns=",".join(sns) or None))

    idempotency.save_result(key, "inbound", {"order_id": order.id})
    oplog.log("入库", "入库单 %s，共 %d 行" % (order.doc_no, len(raw_items)),
              target_type="inbound_order", target_id=order.id)
    db.session.commit()
    return jsonify({"order": order.to_dict()})


@bp.get("/inbound")
@security.login_required
def list_inbound():
    user = g.user
    page, size = page_args()
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(InboundOrder)
    if project_id:
        query = query.filter(InboundOrder.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(InboundOrder.project_id.in_(security.visible_project_ids(user) or [-1]))
    query = query.order_by(InboundOrder.id.desc())
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))


# --------------------------------------------------------------------------- 项目清单（BOM）
def _bom_limit_rows(stock, new_list_qty: int) -> list[dict]:
    """清单减量校验：不得低于在借数量；启用硬性限制时不得低于账面总量。"""
    rows = []
    material = stock.material
    if new_list_qty < stock.borrowed_qty:
        rows.append({"material_id": stock.material_id, "pn": material.pn if material else None,
                     "list_qty": new_list_qty, "borrowed_qty": stock.borrowed_qty,
                     "reason": "清单数量不能低于在借数量"})
    elif get_bool_param("bom_limit_enforce", True) and new_list_qty < stock.total_qty:
        rows.append({"material_id": stock.material_id, "pn": material.pn if material else None,
                     "list_qty": new_list_qty, "total_qty": stock.total_qty,
                     "reason": "清单数量不能低于账面总量，请先做冲正与调整"})
    return rows


@bp.post("/bom")
@security.login_required
def create_bom():
    data = body()
    project = security.require_manage_project(g.user, data.get("project_id"))
    material_id = data.get("material_id")
    material = db.session.get(Material, int(material_id)) if material_id else None
    if material is None:
        fail("物料不存在", 400, code="no_material")
    try:
        list_qty = int(data.get("list_qty") or 0)
    except (TypeError, ValueError):
        fail("清单数量必须为整数", 400)
    if list_qty < 0:
        fail("清单数量不能为负数", 400)
    exists = inventory.get_stock(project.id, material.id, required=False)
    if exists is not None:
        fail("该料号已在项目清单中，请直接修改", 400, code="exists")
    stock = ProjectStock(project_id=project.id, material_id=material.id, list_qty=list_qty,
                         total_qty=0, available_qty=0, borrowed_qty=0,
                         usage=(data.get("usage") or None), note=(data.get("note") or None))
    db.session.add(stock)
    db.session.flush()
    db.session.add(BomChange(project_id=project.id, material_id=material.id, action="create",
                             before_qty=0, after_qty=list_qty, operator_id=g.user.id,
                             remark="新增清单行"))
    oplog.log("清单变更", "项目 %s 新增清单行 %s，数量 0→%d" % (project.name, material.pn, list_qty),
              target_type="project_stock", target_id=stock.id)
    db.session.commit()
    return jsonify(stock.to_dict())


@bp.put("/bom/<int:stock_id>")
@security.login_required
def update_bom(stock_id: int):
    stock = db.session.get(ProjectStock, stock_id)
    if stock is None:
        fail("清单行不存在", 404, code="not_found")
    security.require_manage_project(g.user, stock.project_id)
    data = body()
    before = {"list_qty": stock.list_qty, "usage": stock.usage, "note": stock.note}
    if data.get("list_qty") is not None:
        try:
            new_qty = int(data.get("list_qty"))
        except (TypeError, ValueError):
            fail("清单数量必须为整数", 400)
        if new_qty < 0:
            fail("清单数量不能为负数", 400)
        rows = _bom_limit_rows(stock, new_qty)
        if rows:
            fail("清单减量被拦截：%s" % rows[0]["reason"], 400, code="over_limit",
                 extra={"rows": rows})
        stock.list_qty = new_qty
    if data.get("usage") is not None:
        stock.usage = str(data.get("usage"))[:128] or None
    if data.get("note") is not None:
        stock.note = str(data.get("note"))[:256] or None
    after = {"list_qty": stock.list_qty, "usage": stock.usage, "note": stock.note}
    db.session.add(BomChange(project_id=stock.project_id, material_id=stock.material_id,
                             action="update", before_qty=before["list_qty"],
                             after_qty=after["list_qty"], operator_id=g.user.id,
                             remark=oplog.diff_detail(before, after, note="修改清单行")))
    oplog.log("清单变更", "修改清单行 %s：%s" % (
        stock.material.pn if stock.material else stock.material_id,
        oplog.diff_detail(before, after)), target_type="project_stock", target_id=stock.id)
    db.session.commit()
    return jsonify(stock.to_dict())


@bp.delete("/bom/<int:stock_id>")
@security.login_required
def delete_bom(stock_id: int):
    stock = db.session.get(ProjectStock, stock_id)
    if stock is None:
        fail("清单行不存在", 404, code="not_found")
    security.require_manage_project(g.user, stock.project_id)
    rows = []
    if stock.borrowed_qty > 0:
        rows.append({"material_id": stock.material_id,
                     "pn": stock.material.pn if stock.material else None,
                     "borrowed_qty": stock.borrowed_qty, "reason": "存在在借数量，不能删除"})
    elif stock.total_qty > 0:
        rows.append({"material_id": stock.material_id,
                     "pn": stock.material.pn if stock.material else None,
                     "total_qty": stock.total_qty, "reason": "账面总量不为 0，请先做冲正与调整"})
    if rows:
        fail("清单行删除被拦截：%s" % rows[0]["reason"], 400, code="over_limit", extra={"rows": rows})
    db.session.add(BomChange(project_id=stock.project_id, material_id=stock.material_id,
                             action="delete", before_qty=stock.list_qty, after_qty=0,
                             operator_id=g.user.id, remark="删除清单行"))
    oplog.log("清单变更", "删除清单行 %s（原数量 %d）" % (
        stock.material.pn if stock.material else stock.material_id, stock.list_qty),
        target_type="project_stock", target_id=stock.id)
    db.session.delete(stock)
    db.session.commit()
    return jsonify({"ok": True})


@bp.get("/bom/changes")
@security.login_required
def bom_changes():
    user = g.user
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(BomChange)
    if project_id:
        query = query.filter(BomChange.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(BomChange.project_id.in_(security.visible_project_ids(user) or [-1]))
    rows = query.order_by(BomChange.id.desc()).limit(200).all()
    return jsonify([row.to_dict() for row in rows])


@bp.get("/bom/template")
@security.login_required
def bom_template():
    sample = ["PN-MB-001", "主板", "结构件", "ATX", "片", "是", 8, "整机装配", "示例行，可删除"]
    return csv_response("bom_template.csv", BOM_HEADER, [sample])


@bp.post("/bom/import")
@security.login_required
def bom_import():
    project = security.require_manage_project(g.user, request.form.get("project_id"))
    upload = request.files.get("file")
    if upload is None:
        fail("请上传 CSV 文件（字段名 file）", 400, code="no_file")
    raw = upload.read()
    text = None
    for encoding in ("utf-8-sig", "gbk", "utf-8"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        fail("文件编码无法识别，请使用 UTF-8 或 GBK 编码的 CSV", 400, code="bad_file")

    reader = csv.reader(io.StringIO(text))
    rows = [row for row in reader if any((cell or "").strip() for cell in row)]
    if not rows:
        fail("文件内容为空", 400, code="empty_file")
    header = [(cell or "").strip().lstrip("\ufeff") for cell in rows[0]]
    if "料号" not in header:
        fail("文件表头不符合模板：缺少“料号”列", 400, code="bad_header",
             extra={"header": BOM_HEADER})

    def column(name, fallback):
        return header.index(name) if name in header else fallback

    idx_pn = column("料号", 0)
    idx_name = column("物料名称", 1)
    idx_category = column("类别", 2)
    idx_spec = column("规格", 3)
    idx_unit = column("单位", 4)
    idx_sn = column("是否按序列号管理", 5)
    idx_qty = column("数量", 6)
    idx_usage = column("用途", 7)
    idx_note = column("备注", 8)

    enforce = get_bool_param("bom_limit_enforce", True)
    created = updated = skipped = 0
    errors: list[dict] = []
    changes: list[dict] = []

    def cell(row, index):
        return (row[index].strip() if index < len(row) and row[index] else "")

    for line_no, row in enumerate(rows[1:], start=2):
        pn = cell(row, idx_pn)
        if not pn:
            skipped += 1
            errors.append({"line": line_no, "message": "料号为空"})
            continue
        try:
            qty = int(float(cell(row, idx_qty) or 0))
        except (TypeError, ValueError):
            skipped += 1
            errors.append({"line": line_no, "pn": pn, "message": "数量不是数字"})
            continue
        if qty < 0:
            skipped += 1
            errors.append({"line": line_no, "pn": pn, "message": "数量不能为负数"})
            continue

        sn_text = cell(row, idx_sn)
        sn_managed = sn_text in ("是", "Y", "y", "true", "True", "1", "yes")
        material = db.session.query(Material).filter(Material.pn == pn).first()
        if material is None:
            material = Material(pn=pn, name=cell(row, idx_name) or pn,
                                category=cell(row, idx_category) or None,
                                spec=cell(row, idx_spec) or None,
                                unit=cell(row, idx_unit) or "片",
                                sn_managed=sn_managed)
            db.session.add(material)
            db.session.flush()

        usage = cell(row, idx_usage) or None
        note = cell(row, idx_note) or None
        stock = inventory.get_stock(project.id, material.id, required=False)
        if stock is None:
            stock = ProjectStock(project_id=project.id, material_id=material.id, list_qty=qty,
                                 total_qty=0, available_qty=0, borrowed_qty=0,
                                 usage=usage, note=note)
            db.session.add(stock)
            db.session.flush()
            created += 1
            db.session.add(BomChange(project_id=project.id, material_id=material.id,
                                     action="import", before_qty=0, after_qty=qty,
                                     operator_id=g.user.id, remark="清单导入新增"))
            changes.append({"pn": pn, "action": "create", "before_qty": 0, "after_qty": qty})
            continue

        problems = _bom_limit_rows(stock, qty)
        if problems:
            skipped += 1
            errors.append({"line": line_no, "pn": pn, "message": problems[0]["reason"]})
            continue
        if stock.list_qty == qty and (usage is None or usage == stock.usage) \
                and (note is None or note == stock.note):
            skipped += 1
            continue
        before_qty = stock.list_qty
        stock.list_qty = qty
        if usage:
            stock.usage = usage[:128]
        if note:
            stock.note = note[:256]
        db.session.add(BomChange(project_id=project.id, material_id=material.id, action="import",
                                 before_qty=before_qty, after_qty=qty, operator_id=g.user.id,
                                 remark="清单导入更新"))
        changes.append({"pn": pn, "action": "update", "before_qty": before_qty, "after_qty": qty})
        updated += 1

    oplog.log("清单变更", "项目 %s 导入清单：新增 %d，更新 %d，跳过 %d" % (
        project.name, created, updated, skipped), target_type="project", target_id=project.id)
    db.session.commit()
    return jsonify({"created": created, "updated": updated, "skipped": skipped,
                    "errors": errors, "changes": changes})


# --------------------------------------------------------------------------- 调整单
@bp.post("/adjustments")
@security.login_required
def create_adjustment():
    data = body()
    project = security.require_manage_project(g.user, data.get("project_id"))
    reason = str(data.get("reason") or "").strip()
    if not reason:
        fail("请填写调整原因", 400, code="reason_required")
    direction = str(data.get("direction") or "").strip().lower()
    if direction not in ("in", "out"):
        fail("调整方向只能是 in（入账）或 out（出账）", 400, code="bad_direction")
    try:
        qty = int(data.get("qty") or 0)
    except (TypeError, ValueError):
        fail("调整数量必须为整数", 400)
    if qty <= 0:
        fail("调整数量必须大于 0", 400, code="bad_qty")
    material = db.session.get(Material, int(data.get("material_id") or 0))
    if material is None:
        fail("物料不存在", 400, code="no_material")
    stock = inventory.get_stock(project.id, material.id, required=False)
    if stock is None:
        fail("料号 %s 不在本项目清单中" % material.pn, 400, code="no_stock_row")

    key = idempotency.normalize_key("adjust", "new", g.user.id,
                                    data.get("idempotency_key"), data)
    cached = idempotency.find_result(key)
    if cached and cached.get("adjustment_id"):
        row = db.session.get(Adjustment, cached["adjustment_id"])
        if row is not None:
            return jsonify(row.to_dict())

    ref_txn_id = data.get("ref_txn_id")
    ref_txn_id = int(ref_txn_id) if ref_txn_id else None
    txn_type = TXN_REVERSE if ref_txn_id else TXN_ADJUST
    adjustment = Adjustment(doc_no=next_doc_no(Adjustment, "doc_no", "ADJ"),
                            project_id=project.id, material_id=material.id,
                            sn=(data.get("sn") or None), direction=direction, qty=qty,
                            reason=reason[:256], ref_txn_id=ref_txn_id, operator_id=g.user.id)
    db.session.add(adjustment)
    db.session.flush()

    inventory.refresh(stock)
    before = inventory.snapshot(stock)
    if direction == "in":
        if not inventory.add_qty(stock, qty, limit_to_list=get_bool_param("bom_limit_enforce", True)):
            db.session.rollback()
            fail("调整后总量将超过清单数量 %d，请先调整清单" % stock.list_qty, 400,
                 code="over_limit",
                 extra={"rows": [{"material_id": material.id, "pn": material.pn,
                                  "list_qty": stock.list_qty, "total_qty": before["total"],
                                  "qty": qty}]})
        after = inventory.after_snapshot(before, total_delta=qty, available_delta=qty)
    else:
        if not inventory.out_qty(stock, qty):
            db.session.rollback()
            fail("可用数量不足，无法出账 %d" % qty, 400, code="not_enough",
                 extra={"gaps": [{"material_id": material.id, "pn": material.pn, "need": qty,
                                  "available": before["available"],
                                  "list_remain": max(stock.list_qty - stock.borrowed_qty, 0),
                                  "reason": "库存不足"}]})
        after = inventory.after_snapshot(before, total_delta=-qty, available_delta=-qty)

    inventory.record_txn(doc_no=adjustment.doc_no, project_id=project.id,
                         material_id=material.id, txn_type=txn_type, qty=qty if direction == "in" else -qty,
                         before=before, after=after, operator_id=g.user.id,
                         sn=adjustment.sn, remark="%s：%s" % (
                             "冲正" if ref_txn_id else "调整", reason))
    idempotency.save_result(key, "adjust", {"adjustment_id": adjustment.id})
    oplog.log("调整单", "单据 %s（%s %s %d）：%s" % (
        adjustment.doc_no, material.pn, "入账" if direction == "in" else "出账", qty, reason),
        target_type="adjustment", target_id=adjustment.id)
    db.session.commit()
    return jsonify(adjustment.to_dict())


@bp.get("/adjustments")
@security.login_required
def list_adjustments():
    user = g.user
    page, size = page_args()
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(Adjustment)
    if project_id:
        query = query.filter(Adjustment.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(Adjustment.project_id.in_(security.visible_project_ids(user) or [-1]))
    query = query.order_by(Adjustment.id.desc())
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))


# --------------------------------------------------------------------------- 库存流水
@bp.get("/txns")
@security.login_required
def list_txns():
    user = g.user
    page, size = page_args()
    project_id = arg_int("project_id")
    if project_id:
        security.require_view_project(user, project_id)
    query = db.session.query(StockTxn)
    if project_id:
        query = query.filter(StockTxn.project_id == project_id)
    elif not security.is_admin(user):
        query = query.filter(StockTxn.project_id.in_(security.visible_project_ids(user) or [-1]))
    material_id = arg_int("material_id")
    if material_id:
        query = query.filter(StockTxn.material_id == material_id)
    txn_type = arg("txn_type")
    if txn_type:
        query = query.filter(StockTxn.txn_type == txn_type)
    doc_no = (arg("doc_no") or "").strip()
    if doc_no:
        query = query.filter(StockTxn.doc_no.like("%%%s%%" % doc_no))
    query = between(query, StockTxn.created_at, arg("date_from"), arg("date_to"))
    query = query.order_by(StockTxn.id.desc())
    rows, total = paginate(query, page, size)
    return jsonify(list_payload([row.to_dict() for row in rows], total, page, size))
