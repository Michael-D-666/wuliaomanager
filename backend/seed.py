# -*- coding: utf-8 -*-
"""种子数据脚本。

用法：
    python -m seed              # 建库并写入演示数据（已有用户则跳过）
    python -m seed --reset      # 清空后重建

演示账号：密码 = 用户名 + 123（如 admin123、pm1123）。
"""
from __future__ import annotations

import sys
from datetime import timedelta

from app.extensions import db
from app.models import (SN_BORROWED, SN_IN_STOCK, ST_LENT, ST_PENDING, TXN_INBOUND, TXN_LEND,
                        BorrowItem, BorrowRequest, Department, InboundItem, InboundOrder, Material,
                        Project, ProjectMember, ProjectStock, SerialNumber, StockTxn, SystemParam,
                        User, now)

# 参数默认值（与需求文档一致）
PARAMS = [
    ("return_timeout_days", "3", "申请超时退回天数", "待 PM 确认的申请超过该天数后自动退回"),
    ("remind_interval_days", "3", "提醒间隔天数", "在借提醒与归还确认超时的提醒间隔天数"),
    ("dashboard_refresh_seconds", "300", "看板刷新间隔（秒）", "看板自动刷新频率，默认 300 秒"),
    ("bom_limit_enforce", "1", "清单额度硬性限制", "1=账面总量不得超过清单数量；0=仅提示不拦截"),
    ("smtp_enabled", "0", "启用邮件通知", "1=启用邮件通知（需配置 SMTP）；0=仅站内消息"),
]

MATERIALS = [
    # pn, name, category, spec, unit, sn_managed
    ("PN-MB-001", "主板", "结构件", "ATX-170", "片", True),
    ("PN-CAM-001", "摄像头模组", "模组", "1080P", "个", True),
    ("PN-PWR-001", "电源线", "配件", "1.5m", "根", False),
    ("PN-KB-001", "键盘", "配件", "US 布局", "个", False),
]

P1_STOCK = [
    # pn, list_qty
    ("PN-MB-001", 8),
    ("PN-CAM-001", 10),
    ("PN-PWR-001", 20),
    ("PN-KB-001", 6),
]

P2_STOCK = [("PN-MB-001", 4)]


def _doc_no(model, prefix: str) -> str:
    from app.services.numbering import next_doc_no

    return next_doc_no(model, "doc_no", prefix)


def seed_all(reset: bool = False) -> bool:
    """在已激活的应用上下文中写入演示数据；返回是否实际写入。"""
    if reset:
        db.drop_all()
        db.create_all()
    if db.session.query(User.id).first() is not None and not reset:
        return False

    # ------------------------------------------------------------------ 部门
    rd = Department(name="研发部", code="RD", leader="王经理", active=True)
    qa = Department(name="测试部", code="QA", leader="刘敏", active=True)
    db.session.add_all([rd, qa])
    db.session.flush()

    # ------------------------------------------------------------------ 用户
    def add_user(username, name, role, dept, email):
        user = User(username=username, name=name, role=role, dept_id=dept.id, email=email,
                    active=True)
        user.set_password(username + "123")
        db.session.add(user)
        db.session.flush()
        return user

    admin = add_user("admin", "管理员", "admin", rd, "admin@example.com")
    pm1 = add_user("pm1", "张伟", "pm", rd, "pm1@example.com")
    pm2 = add_user("pm2", "刘敏", "pm", qa, "pm2@example.com")
    emp1 = add_user("emp1", "李强", "employee", rd, "emp1@example.com")
    emp2 = add_user("emp2", "陈静", "employee", qa, "emp2@example.com")
    emp3 = add_user("emp3", "赵磊", "employee", rd, "emp3@example.com")

    # ------------------------------------------------------------------ 项目
    p1 = Project(code="NB557-P1", name="NB557 笔记本一期", dept_id=rd.id, status="active",
                 start_date="2025-01-06", end_date="2025-12-31")
    p2 = Project(code="NB557-P2", name="NB557 二期内测", dept_id=qa.id, status="active",
                 start_date="2025-03-03", end_date="2025-12-31")
    db.session.add_all([p1, p2])
    db.session.flush()

    db.session.add_all([
        ProjectMember(project_id=p1.id, user_id=pm1.id, is_pm=True),
        ProjectMember(project_id=p1.id, user_id=emp1.id, is_pm=False),
        ProjectMember(project_id=p1.id, user_id=emp3.id, is_pm=False),
        ProjectMember(project_id=p2.id, user_id=pm2.id, is_pm=True),
        ProjectMember(project_id=p2.id, user_id=emp2.id, is_pm=False),
    ])
    db.session.flush()

    # ------------------------------------------------------------------ 物料字典
    materials = {}
    for pn, name, category, spec, unit, sn_managed in MATERIALS:
        material = Material(pn=pn, name=name, category=category, spec=spec, unit=unit,
                            sn_managed=sn_managed)
        db.session.add(material)
        db.session.flush()
        materials[pn] = material

    # ------------------------------------------------------------------ 参数
    for key, value, label, description in PARAMS:
        db.session.add(SystemParam(key=key, value=value, label=label, description=description))
    db.session.flush()

    # ------------------------------------------------------------------ 项目清单与库存
    def init_stock(project, rows, inbound_doc):
        created = {}
        for pn, list_qty in rows:
            material = materials[pn]
            stock = ProjectStock(project_id=project.id, material_id=material.id,
                                 list_qty=list_qty, total_qty=list_qty, available_qty=list_qty,
                                 borrowed_qty=0, usage="整机装配", note=None)
            db.session.add(stock)
            db.session.flush()
            db.session.add(StockTxn(doc_no=inbound_doc, project_id=project.id,
                                    material_id=material.id, txn_type=TXN_INBOUND,
                                    qty=list_qty, before_total=0, after_total=list_qty,
                                    before_available=0, after_available=list_qty,
                                    before_borrowed=0, after_borrowed=0,
                                    operator_id=project.id == p1.id and pm1.id or pm2.id,
                                    remark="期初建账入库"))
            created[pn] = stock
        return created

    order1 = InboundOrder(doc_no=_doc_no(InboundOrder, "IN"), project_id=p1.id, source="期初建账",
                          operator_id=pm1.id, remark="项目物料清单期初入库")
    db.session.add(order1)
    db.session.flush()
    order2 = InboundOrder(doc_no=_doc_no(InboundOrder, "IN"), project_id=p2.id, source="期初建账",
                          operator_id=pm2.id, remark="项目物料清单期初入库")
    db.session.add(order2)
    db.session.flush()

    p1_stock = init_stock(p1, P1_STOCK, order1.doc_no)
    p2_stock = init_stock(p2, P2_STOCK, order2.doc_no)

    for pn, list_qty in P1_STOCK:
        db.session.add(InboundItem(order_id=order1.id, material_id=materials[pn].id, qty=list_qty,
                                   sns=None))
    db.session.add(InboundItem(order_id=order2.id, material_id=materials["PN-MB-001"].id, qty=4,
                              sns=None))

    # ------------------------------------------------------------------ 序列号台账
    def init_sns(project, pn, prefix, count, sn_list=None):
        rows = []
        for index in range(1, count + 1):
            sn = (sn_list[index - 1] if sn_list else "%s-%04d" % (prefix, index))
            row = SerialNumber(project_id=project.id, material_id=materials[pn].id, sn=sn,
                               status=SN_IN_STOCK)
            db.session.add(row)
            rows.append(row)
        db.session.flush()
        return rows

    init_sns(p1, "PN-MB-001", "MB", 8)
    init_sns(p1, "PN-CAM-001", "CAM", 10)
    p2_sns = init_sns(p2, "PN-MB-001", "MB-P2", 4)

    # ------------------------------------------------------------------ 示例单据：emp1 借主板 2 片（已确认借出）
    lend_doc = _doc_no(BorrowRequest, "BR")
    lend_req = BorrowRequest(
        doc_no=lend_doc, project_id=p1.id, applicant_id=emp1.id, status=ST_LENT,
        purpose="一期样机装配", remark="演示数据：已确认借出",
        submitted_at=now() - timedelta(days=2), timeout_at=now() + timedelta(days=1),
        processed_by=pm1.id, processed_at=now() - timedelta(days=2), remind_count=0)
    db.session.add(lend_req)
    db.session.flush()
    lend_item = BorrowItem(request_id=lend_req.id, material_id=materials["PN-MB-001"].id,
                           apply_qty=2, lent_qty=2, sns=None)
    db.session.add(lend_item)
    db.session.flush()

    stock = p1_stock["PN-MB-001"]
    before = {"total": stock.total_qty, "available": stock.available_qty,
              "borrowed": stock.borrowed_qty}
    stock.available_qty -= 2
    stock.borrowed_qty += 2
    stock.version += 1
    lent_sns = []
    for row in db.session.query(SerialNumber).filter(
            SerialNumber.project_id == p1.id,
            SerialNumber.material_id == materials["PN-MB-001"].id,
            SerialNumber.sn.in_(("MB-0001", "MB-0002"))).all():
        row.status = SN_BORROWED
        row.holder_id = emp1.id
        row.doc_no = lend_doc
        lent_sns.append(row.sn)
    lend_item.sns = ",".join(sorted(lent_sns))
    db.session.add(StockTxn(doc_no=lend_doc, project_id=p1.id,
                            material_id=materials["PN-MB-001"].id, txn_type=TXN_LEND, qty=2,
                            before_total=before["total"], after_total=stock.total_qty,
                            before_available=before["available"],
                            after_available=stock.available_qty,
                            before_borrowed=before["borrowed"],
                            after_borrowed=stock.borrowed_qty,
                            operator_id=pm1.id, sn=lend_item.sns,
                            remark="借给 李强（NB557 笔记本一期）"))

    # ------------------------------------------------------------------ 示例单据：emp3 借电源线 5（待确认）
    pending_doc = _doc_no(BorrowRequest, "BR")
    pending_req = BorrowRequest(
        doc_no=pending_doc, project_id=p1.id, applicant_id=emp3.id, status=ST_PENDING,
        purpose="整机线材备料", remark="演示数据：等待 PM 确认",
        submitted_at=now(), timeout_at=now() + timedelta(days=3), remind_count=0)
    db.session.add(pending_req)
    db.session.flush()
    db.session.add(BorrowItem(request_id=pending_req.id,
                              material_id=materials["PN-PWR-001"].id, apply_qty=5))
    db.session.commit()
    return True


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    reset = "--reset" in argv
    from app import create_app

    app = create_app({"AUTO_SEED": False})
    with app.app_context():
        db.create_all()
        wrote = seed_all(reset=reset)
    print("[seed] " + ("done" if wrote else "skipped (data exists, use --reset)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
