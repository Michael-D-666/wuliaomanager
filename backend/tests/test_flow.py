# -*- coding: utf-8 -*-
"""端到端接口测试：登录与越权、额度校验、确认借出/部分借出、条件更新失败、拒绝、
撤回、还料告知、归还通过/不通过、清单减量拦截、幂等、超时退回、看板口径一致。

每个用例使用独立临时 sqlite 文件，保证种子数据干净。
"""
from __future__ import annotations

import io
import os
import sys
from datetime import timedelta

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import (SN_IN_STOCK, ST_PENDING, ST_TIMED_OUT, BorrowRequest, Material,  # noqa: E402
                        ProjectStock, SerialNumber, now)


# --------------------------------------------------------------------------- fixtures
@pytest.fixture()
def app(tmp_path):
    db_file = os.path.join(str(tmp_path), "test.db")
    application = create_app({
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + db_file.replace("\\", "/"),
        "AUTO_SEED": True,
        "TESTING": True,
        "SECRET_KEY": "pytest-secret-key-0123456789abcdef",
    })
    yield application
    with application.app_context():
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()


# --------------------------------------------------------------------------- helpers
def login(client, username, password=None):
    response = client.post("/api/auth/login",
                           json={"username": username, "password": password or username + "123"})
    assert response.status_code == 200, response.get_data(as_text=True)
    return {"Authorization": "Bearer " + response.get_json()["token"]}


def stock_of(app, project_id, pn):
    with app.app_context():
        row = (db.session.query(ProjectStock)
               .join(Material, ProjectStock.material_id == Material.id)
               .filter(ProjectStock.project_id == project_id, Material.pn == pn).first())
        assert row is not None
        return {"list_qty": row.list_qty, "total_qty": row.total_qty,
                "available_qty": row.available_qty, "borrowed_qty": row.borrowed_qty}


def material_id(app, pn):
    with app.app_context():
        return db.session.query(Material).filter(Material.pn == pn).first().id


def sn_status(app, project_id, pn, sn):
    with app.app_context():
        row = (db.session.query(SerialNumber)
               .join(Material, SerialNumber.material_id == Material.id)
               .filter(SerialNumber.project_id == project_id, Material.pn == pn,
                       SerialNumber.sn == sn).first())
        return row.status if row else None


def create_request(client, headers, project_id, items):
    return client.post("/api/requests", headers=headers,
                       json={"project_id": project_id, "purpose": "接口测试",
                             "items": items, "submit": True})


def borrow_one(client, headers, project_id, pn, qty, app):
    response = create_request(client, headers, project_id,
                              [{"material_id": material_id(app, pn), "apply_qty": qty}])
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


def lend(client, headers, request_id, items, key=None, expect=200):
    payload = {"items": items}
    if key:
        payload["idempotency_key"] = key
    response = client.post("/api/requests/%d/lend" % request_id, headers=headers, json=payload)
    assert response.status_code == expect, response.get_data(as_text=True)
    return response.get_json()


def pending_request_of(client, headers, expect_status=None):
    response = client.get("/api/requests?scope=mine", headers=headers)
    assert response.status_code == 200
    items = response.get_json()["items"]
    if expect_status:
        items = [row for row in items if row["status"] == expect_status]
    assert items, "没有找到期望的单据"
    return items[0]


# --------------------------------------------------------------------------- 登录 / 越权
def test_login_and_me(client):
    admin = login(client, "admin")
    me = client.get("/api/auth/me", headers=admin)
    assert me.status_code == 200
    user = me.get_json()["user"]
    assert user["username"] == "admin" and user["role"] == "admin"
    assert user["role_label"] == "系统管理员"
    assert client.post("/api/auth/login",
                       json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.get("/api/meta").status_code == 401
    assert client.post("/api/auth/logout", headers=admin).get_json() == {"ok": True}


def test_project_isolation(client):
    """A2/A18：非成员访问其他项目一律 403。"""
    emp1 = login(client, "emp1")
    emp2 = login(client, "emp2")
    assert client.get("/api/requests?scope=project&project_id=2", headers=emp1).status_code == 403
    assert client.get("/api/stock?project_id=2", headers=emp1).status_code == 403
    assert client.get("/api/requests/1", headers=emp1).get_json()["id"] == 1
    assert client.get("/api/requests/1", headers=emp2).status_code == 403
    assert client.get("/api/requests?scope=mine&project_id=2", headers=emp1).status_code == 403


def test_non_member_cannot_lend(client, app):
    """A2/A18：非本项目 PM 不能确认借出。"""
    emp2 = login(client, "emp2")
    pm2 = login(client, "pm2")
    emps = login(client, "emp3")
    req = pending_request_of(client, emps)  # 种子里 emp3 的电源线申请
    assert client.post("/api/requests/%d/lend" % req["id"], headers=emp2,
                       json={"items": []}).status_code == 403
    assert client.post("/api/requests/%d/lend" % req["id"], headers=pm2,
                       json={"items": []}).status_code == 403


def test_smoke_admin_endpoints(client):
    admin = login(client, "admin")
    assert client.get("/api/meta", headers=admin).status_code == 200
    assert client.get("/api/dashboard/personal", headers=admin).status_code == 200
    assert client.get("/api/dashboard/project?project_id=1", headers=admin).status_code == 200
    assert client.get("/api/dashboard/global", headers=admin).status_code == 200
    stock = client.get("/api/stock?project_id=1", headers=admin)
    assert stock.status_code == 200 and len(stock.get_json()) == 4


# --------------------------------------------------------------------------- 提交校验
def test_quota_gap_rejected(client, app):
    """A3：清单额度不足整体拒绝，返回 gaps。"""
    emp1 = login(client, "emp1")
    response = create_request(client, emp1, 1,
                              [{"material_id": material_id(app, "PN-MB-001"), "apply_qty": 99}])
    assert response.status_code == 400
    body = response.get_json()
    gap = body["extra"]["gaps"][0]
    assert gap["reason"] == "额度不足"
    assert gap["need"] == 99
    # 未建单
    assert client.get("/api/requests?scope=mine&status=pending", headers=emp1).get_json()["total"] == 0


def test_stock_gap_when_not_enough_available(client, app):
    """额度够但可用不足 → reason=库存不足。"""
    emp1 = login(client, "emp1")
    # 键盘清单 6、在借 0（额度充足），把可借数量改成 1 后申请 2 片应报库存不足
    with app.app_context():
        row = (db.session.query(ProjectStock)
               .join(Material, ProjectStock.material_id == Material.id)
               .filter(ProjectStock.project_id == 1, Material.pn == "PN-KB-001").first())
        row.available_qty = 1
        db.session.commit()
    response = create_request(client, emp1, 1,
                              [{"material_id": material_id(app, "PN-KB-001"), "apply_qty": 2}])
    assert response.status_code == 400
    gap = response.get_json()["extra"]["gaps"][0]
    assert gap["reason"] == "库存不足" and gap["available"] == 1 and gap["list_remain"] == 6


def test_apply_non_member_forbidden(client, app):
    emp2 = login(client, "emp2")
    response = create_request(client, emp2, 1,
                              [{"material_id": material_id(app, "PN-MB-001"), "apply_qty": 1}])
    assert response.status_code == 403


# --------------------------------------------------------------------------- 确认借出
def test_lend_success_updates_stock_and_sn(client, app):
    """A4：确认借出后库存与 SN 同步变化。"""
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    before = stock_of(app, 1, "PN-MB-001")
    assert before["available_qty"] == 6 and before["borrowed_qty"] == 2

    req = borrow_one(client, emp1, 1, "PN-MB-001", 2, app)
    item = req["items"][0]
    result = lend(client, pm1, req["id"],
                  [{"item_id": item["id"], "qty": 2, "sns": ["MB-0003", "MB-0004"]}])
    detail = result["request"]
    assert detail["status"] == "lent"
    assert detail["items"][0]["lent_qty"] == 2
    assert detail["open_qty"] == 0
    assert detail["processed_at"] is not None
    assert sorted(detail["items"][0]["sns"]) == ["MB-0003", "MB-0004"]

    after = stock_of(app, 1, "PN-MB-001")
    assert after["available_qty"] == 4 and after["borrowed_qty"] == 4
    assert after["total_qty"] == before["total_qty"]
    assert sn_status(app, 1, "PN-MB-001", "MB-0003") == "borrowed"
    assert sn_status(app, 1, "PN-MB-001", "MB-0004") == "borrowed"

    txns = client.get("/api/txns?project_id=1&txn_type=lend&doc_no=%s" % detail["doc_no"],
                      headers=pm1).get_json()
    assert txns["total"] == 1
    assert txns["items"][0]["qty"] == 2


def test_partial_lend(client, app):
    """A6：部分借出后状态为 partial_lent，剩余仍待确认。"""
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-MB-001", 3, app)
    item = req["items"][0]
    detail = lend(client, pm1, req["id"],
                  [{"item_id": item["id"], "qty": 1, "sns": ["MB-0005"]}])["request"]
    assert detail["status"] == "partial_lent"
    assert detail["items"][0]["lent_qty"] == 1
    assert detail["open_qty"] == 2
    assert stock_of(app, 1, "PN-MB-001")["available_qty"] == 5
    # 待办中心能查到
    todo = client.get("/api/requests?scope=todo_lend", headers=pm1).get_json()
    assert any(row["id"] == req["id"] for row in todo["items"])


def test_lend_conditional_update_never_negative(client, app):
    """A5：条件更新失败整单回滚，不出现负库存。"""
    emp1 = login(client, "emp1")
    emp3 = login(client, "emp3")
    pm1 = login(client, "pm1")
    pid = material_id(app, "PN-PWR-001")
    first = create_request(client, emp1, 1, [{"material_id": pid, "apply_qty": 15}]).get_json()
    second = create_request(client, emp3, 1, [{"material_id": pid, "apply_qty": 15}]).get_json()

    lend(client, pm1, first["id"], [{"item_id": first["items"][0]["id"], "qty": 15}])
    assert stock_of(app, 1, "PN-PWR-001")["available_qty"] == 5

    body = lend(client, pm1, second["id"], [{"item_id": second["items"][0]["id"], "qty": 15}],
                expect=400)
    assert body["extra"]["gaps"][0]["available"] == 5
    stock = stock_of(app, 1, "PN-PWR-001")
    assert stock["available_qty"] == 5 and stock["borrowed_qty"] == 15
    assert stock["available_qty"] >= 0 and stock["borrowed_qty"] + stock["available_qty"] == stock["total_qty"]
    detail = client.get("/api/requests/%d" % second["id"], headers=pm1).get_json()
    assert detail["status"] == "pending" and detail["items"][0]["lent_qty"] == 0


def test_lend_requires_matching_sns(client, app):
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-MB-001", 2, app)
    item = req["items"][0]
    body = lend(client, pm1, req["id"], [{"item_id": item["id"], "qty": 2, "sns": ["MB-0006"]}],
                expect=400)
    assert "SN" in body["message"]
    # 已被占用的 SN 也不能借
    body = lend(client, pm1, req["id"],
                [{"item_id": item["id"], "qty": 2, "sns": ["MB-0001", "MB-0006"]}], expect=400)
    assert body["extra"]["sns"] == ["MB-0001"]


# --------------------------------------------------------------------------- 拒绝 / 撤回
def test_reject_requires_reason(client, app):
    """A7：拒绝必须填写理由，库存不变。"""
    emp3 = login(client, "emp3")
    pm1 = login(client, "pm1")
    req = pending_request_of(client, emp3, expect_status="pending")
    before = stock_of(app, 1, "PN-PWR-001")
    assert client.post("/api/requests/%d/reject" % req["id"], headers=pm1,
                       json={}).status_code == 400
    assert client.post("/api/requests/%d/reject" % req["id"], headers=pm1,
                       json={"reason": "库存留给样机"}).status_code == 200
    detail = client.get("/api/requests/%d" % req["id"], headers=pm1).get_json()
    assert detail["status"] == "rejected"
    assert detail["reject_reason"] == "库存留给样机"
    assert stock_of(app, 1, "PN-PWR-001") == before


def test_withdraw(client, app):
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-KB-001", 2, app)
    assert client.post("/api/requests/%d/withdraw" % req["id"], headers=emp1).status_code == 200
    assert client.get("/api/requests/%d" % req["id"], headers=emp1).get_json()["status"] == "cancelled"
    # 重复撤回失败
    assert client.post("/api/requests/%d/withdraw" % req["id"], headers=emp1).status_code == 400
    # 已借出的单据不能撤回
    assert client.post("/api/requests/1/withdraw", headers=emp1).status_code == 400


# --------------------------------------------------------------------------- 归还
def test_notice_return_then_pass(client, app):
    """A9 + A10：还料告知不改库存，验收通过恢复可借。"""
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    detail = client.get("/api/requests/1", headers=emp1).get_json()
    item = detail["items"][0]
    before = stock_of(app, 1, "PN-MB-001")

    notice = client.post("/api/requests/1/notice-return", headers=emp1,
                         json={"items": [{"item_id": item["id"], "qty": 2,
                                          "sns": ["MB-0001", "MB-0002"]}]})
    assert notice.status_code == 200
    detail = client.get("/api/requests/1", headers=pm1).get_json()
    assert detail["status"] == "pending_return"
    assert detail["return_notice_at"] is not None
    assert stock_of(app, 1, "PN-MB-001") == before  # 告知不改库存

    response = client.post("/api/requests/1/return", headers=pm1,
                           json={"idempotency_key": "ret-1",
                                 "items": [{"item_id": item["id"], "qty": 2,
                                            "sns": ["MB-0001", "MB-0002"]}]})
    assert response.status_code == 200, response.get_data(as_text=True)
    detail = response.get_json()["request"]
    assert detail["status"] == "returned"
    assert detail["items"][0]["returned_qty"] == 2
    record = detail["return_records"][0]
    assert record["items"][0]["qty"] == 2 and "result" not in record
    after = stock_of(app, 1, "PN-MB-001")
    assert after["available_qty"] == 8 and after["borrowed_qty"] == 0
    assert sn_status(app, 1, "PN-MB-001", "MB-0001") == SN_IN_STOCK
    txn = client.get("/api/txns?project_id=1&txn_type=return", headers=pm1).get_json()
    assert txn["total"] == 1


def test_return_without_inspection_restores_stock(client, app):
    """A11：归还不再做验收，一律全额入账并恢复可借；系统没有「待检修」概念。"""
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-CAM-001", 2, app)
    item = req["items"][0]
    lend(client, pm1, req["id"],
         [{"item_id": item["id"], "qty": 2, "sns": ["CAM-0001", "CAM-0002"]}])
    before = stock_of(app, 1, "PN-CAM-001")
    assert before["available_qty"] == 8 and before["borrowed_qty"] == 2

    response = client.post("/api/requests/%d/return" % req["id"], headers=pm1,
                           json={"items": [{"item_id": item["id"], "qty": 2,
                                            "sns": ["CAM-0001", "CAM-0002"]}]})
    assert response.status_code == 200, response.get_data(as_text=True)
    detail = response.get_json()["request"]
    assert detail["status"] == "returned"
    assert detail["items"][0]["owed_qty"] == 0
    assert "repair_qty" not in detail["items"][0]
    assert "total_repair_qty" not in detail
    after = stock_of(app, 1, "PN-CAM-001")
    assert after["available_qty"] == 10 and after["borrowed_qty"] == 0
    for sn in ("CAM-0001", "CAM-0002"):
        assert sn_status(app, 1, "PN-CAM-001", sn) == SN_IN_STOCK
    txn = client.get("/api/txns?project_id=1&txn_type=return", headers=pm1).get_json()
    assert txn["total"] == 1
    dash = client.get("/api/dashboard/project?project_id=1", headers=pm1).get_json()
    assert set(dash["sn_dist"]) == {"in_stock", "borrowed"}


def test_partial_return(client, app):
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    detail = client.get("/api/requests/1", headers=emp1).get_json()
    item = detail["items"][0]
    response = client.post("/api/requests/1/return", headers=pm1,
                           json={"result": "pass",
                                 "items": [{"item_id": item["id"], "qty": 1,
                                            "sns": ["MB-0001"]}]})
    assert response.status_code == 200, response.get_data(as_text=True)
    detail = response.get_json()["request"]
    assert detail["status"] == "partial_returned"
    assert detail["items"][0]["returned_qty"] == 1
    stock = stock_of(app, 1, "PN-MB-001")
    assert stock["available_qty"] == 7 and stock["borrowed_qty"] == 1


# --------------------------------------------------------------------------- 清单 / 入库 / 调整
def test_bom_reduce_blocked_by_borrowed(client, app):
    """A16：清单减量低于在借数量时拦截；bom_limit_enforce=1 时低于总量也拦截。"""
    pm1 = login(client, "pm1")
    admin = login(client, "admin")
    row = client.get("/api/stock?project_id=1&keyword=PN-MB-001", headers=pm1).get_json()[0]
    response = client.put("/api/bom/%d" % row["id"], headers=pm1, json={"list_qty": 1})
    assert response.status_code == 400
    assert response.get_json()["extra"]["rows"][0]["borrowed_qty"] == 2

    # 硬性限制：主板总量 8，减到 6 仍被拦截
    over = client.put("/api/bom/%d" % row["id"], headers=pm1, json={"list_qty": 6})
    assert over.status_code == 400
    assert over.get_json()["extra"]["rows"][0]["total_qty"] == 8

    # 关闭硬性限制后，键盘总量 6 可以减到 5（在借为 0）
    kb = client.get("/api/stock?project_id=1&keyword=PN-KB-001", headers=pm1).get_json()[0]
    assert client.put("/api/bom/%d" % kb["id"], headers=pm1,
                      json={"list_qty": 5}).status_code == 400
    client.put("/api/admin/params", headers=admin, json={"bom_limit_enforce": "0"})
    ok = client.put("/api/bom/%d" % kb["id"], headers=pm1,
                    json={"list_qty": 5, "usage": "整机装配"})
    assert ok.status_code == 200 and ok.get_json()["list_qty"] == 5
    changes = client.get("/api/bom/changes?project_id=1", headers=pm1).get_json()
    assert changes[0]["after_qty"] == 5 and changes[0]["operator_name"] == "张伟"

    # 恢复硬性限制，删除有库存的清单行被拦截
    client.put("/api/admin/params", headers=admin, json={"bom_limit_enforce": "1"})
    assert client.delete("/api/bom/%d" % kb["id"], headers=pm1).status_code == 400


def test_bom_import_and_template(client, app):
    pm1 = login(client, "pm1")
    template = client.get("/api/bom/template", headers=pm1)
    assert template.status_code == 200
    assert template.data.startswith(b"\xef\xbb\xbf")

    content = ("料号,物料名称,类别,规格,单位,是否按序列号管理,数量,用途,备注\n"
               "PN-NEW-001,散热风扇,结构件,12V,个,否,5,整机装配,\n"
               "PN-PWR-001,电源线,配件,1.5m,根,否,25,整机装配,\n")
    response = client.post("/api/bom/import", headers=pm1,
                           data={"project_id": "1",
                                 "file": (io.BytesIO(content.encode("utf-8-sig")), "bom.csv")},
                           content_type="multipart/form-data")
    assert response.status_code == 200, response.get_data(as_text=True)
    body = response.get_json()
    assert body["created"] == 1 and body["updated"] == 1 and not body["errors"]
    stock = client.get("/api/stock?project_id=1&keyword=PN-NEW-001", headers=pm1).get_json()
    assert stock[0]["list_qty"] == 5


def test_inbound_and_adjustment(client, app):
    pm1 = login(client, "pm1")
    pid = material_id(app, "PN-KB-001")
    # 先把清单额度从 6 放宽到 10，再入库 2
    row = client.get("/api/stock?project_id=1&keyword=PN-KB-001", headers=pm1).get_json()[0]
    assert client.put("/api/bom/%d" % row["id"], headers=pm1,
                      json={"list_qty": 10}).status_code == 200

    bad = client.post("/api/inbound", headers=pm1,
                      json={"project_id": 1, "source": "采购入库",
                            "items": [{"material_id": pid, "qty": 0}]})
    assert bad.status_code == 400
    ok = client.post("/api/inbound", headers=pm1,
                     json={"project_id": 1, "source": "采购入库",
                           "items": [{"material_id": pid, "qty": 2}]})
    assert ok.status_code == 200, ok.get_data(as_text=True)
    assert ok.get_json()["order"]["doc_no"].startswith("IN")
    assert stock_of(app, 1, "PN-KB-001")["total_qty"] == 8
    assert client.get("/api/inbound?project_id=1", headers=pm1).get_json()["total"] >= 2

    # 超过清单额度（10）应拦截
    over = client.post("/api/inbound", headers=pm1,
                       json={"project_id": 1, "items": [{"material_id": pid, "qty": 5}]})
    assert over.status_code == 400
    assert over.get_json()["extra"]["rows"][0]["list_qty"] == 10

    adj = client.post("/api/adjustments", headers=pm1,
                      json={"project_id": 1, "material_id": pid, "qty": 2,
                            "direction": "out", "reason": "盘点差异"})
    assert adj.status_code == 200, adj.get_data(as_text=True)
    assert adj.get_json()["doc_no"].startswith("ADJ")
    assert stock_of(app, 1, "PN-KB-001")["total_qty"] == 6
    assert client.post("/api/adjustments", headers=pm1,
                       json={"project_id": 1, "material_id": pid, "qty": 1,
                             "direction": "out"}).status_code == 400
    txns = client.get("/api/txns?project_id=1&txn_type=adjust", headers=pm1).get_json()
    assert txns["total"] == 1 and txns["items"][0]["qty"] == -2


def test_inbound_sn_duplicate(client, app):
    pm1 = login(client, "pm1")
    pid = material_id(app, "PN-CAM-001")
    dup = client.post("/api/inbound", headers=pm1,
                      json={"project_id": 1,
                            "items": [{"material_id": pid, "qty": 1, "sns": ["CAM-0001"]}]})
    assert dup.status_code == 400
    assert dup.get_json()["code"] == "sn_exists"
    lst = client.get("/api/sn?project_id=1&material_id=%d&keyword=CAM-0001" % pid,
                     headers=pm1).get_json()
    assert lst["total"] == 1


# --------------------------------------------------------------------------- 幂等
def test_lend_is_idempotent(client, app):
    """A21：同一幂等键重复确认只扣减一次。"""
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-KB-001", 2, app)
    item = req["items"][0]
    payload = [{"item_id": item["id"], "qty": 2}]
    first = lend(client, pm1, req["id"], payload, key="idem-key-1")
    second = lend(client, pm1, req["id"], payload, key="idem-key-1")
    assert first["request"]["doc_no"] == second["request"]["doc_no"]
    assert stock_of(app, 1, "PN-KB-001")["available_qty"] == 4
    # 无幂等键的重复点击同样被识别（动作+单据+操作人+明细指纹）
    req2 = borrow_one(client, emp1, 1, "PN-KB-001", 2, app)
    item2 = req2["items"][0]
    a = lend(client, pm1, req2["id"], [{"item_id": item2["id"], "qty": 2}])
    b = lend(client, pm1, req2["id"], [{"item_id": item2["id"], "qty": 2}])
    assert a["request"]["doc_no"] == b["request"]["doc_no"]
    assert stock_of(app, 1, "PN-KB-001")["borrowed_qty"] == 4


# --------------------------------------------------------------------------- 定时任务
def test_timeout_job(client, app):
    """A8：超时退回；已部分借出的剩余自动退回。"""
    admin = login(client, "admin")
    emp3 = login(client, "emp3")
    pending = pending_request_of(client, emp3, expect_status="pending")
    with app.app_context():
        req = db.session.get(BorrowRequest, pending["id"])
        req.timeout_at = now() - timedelta(days=1)
        db.session.commit()
    result = client.post("/api/admin/jobs/run", headers=admin,
                         json={"job": "timeout"}).get_json()
    assert result["affected"] >= 1
    detail = client.get("/api/requests/%d" % pending["id"], headers=admin).get_json()
    assert detail["status"] == "timed_out"
    assert detail["logs"], "应记录操作日志"

    # 部分借出的单据 → 状态置为已借出
    emp1 = login(client, "emp1")
    pm1 = login(client, "pm1")
    req = borrow_one(client, emp1, 1, "PN-MB-001", 2, app)
    lend(client, pm1, req["id"], [{"item_id": req["items"][0]["id"], "qty": 1,
                                 "sns": ["MB-0007"]}])
    with app.app_context():
        row = db.session.get(BorrowRequest, req["id"])
        row.timeout_at = now() - timedelta(days=1)
        db.session.commit()
    client.post("/api/admin/jobs/run", headers=admin, json={"job": "all"})
    detail = client.get("/api/requests/%d" % req["id"], headers=pm1).get_json()
    assert detail["status"] == "lent"


def test_remind_jobs(client, app):
    admin = login(client, "admin")
    pm1 = login(client, "pm1")
    with app.app_context():
        req = db.session.get(BorrowRequest, 1)
        req.processed_at = now() - timedelta(days=5)
        req.last_remind_at = None
        db.session.commit()
    client.post("/api/admin/jobs/run", headers=admin, json={"job": "in_borrow_remind"})
    detail = client.get("/api/requests/1", headers=pm1).get_json()
    assert detail["remind_count"] == 1 and detail["last_remind_at"] is not None
    emp1 = login(client, "emp1")
    notes = client.get("/api/notifications?unread_only=1", headers=emp1).get_json()
    assert notes["unread"] >= 1


# --------------------------------------------------------------------------- 看板口径
def test_dashboard_personal_matches_list(client, app):
    """A23：个人看板 pending_count 与明细列表口径一致。"""
    emp1 = login(client, "emp1")
    assert client.get("/api/dashboard/personal", headers=emp1).get_json()["cards"]["pending_count"] == 0
    req = borrow_one(client, emp1, 1, "PN-PWR-001", 3, app)
    cards = client.get("/api/dashboard/personal", headers=emp1).get_json()["cards"]
    total = client.get("/api/requests?scope=mine&status=pending",
                       headers=emp1).get_json()["total"]
    assert cards["pending_count"] == total == 1
    listed = client.get("/api/requests?scope=mine&status=pending", headers=emp1).get_json()["items"]
    assert listed[0]["id"] == req["id"]

    # 项目看板待确认借出数量与待办列表一致
    pm1 = login(client, "pm1")
    dash = client.get("/api/dashboard/project?project_id=1", headers=pm1).get_json()
    todo = client.get("/api/requests?scope=todo_lend", headers=pm1).get_json()["total"]
    assert dash["todo"]["pending_lend"] == todo
    # 在借明细与报表口径一致
    borrowings = client.get("/api/my/borrowings", headers=emp1).get_json()
    owed = sum(row["owed_qty"] for row in borrowings)
    assert client.get("/api/dashboard/personal", headers=emp1).get_json()["cards"]["borrowed_qty"] == owed


def test_notifications_flow(client, app):
    pm1 = login(client, "pm1")
    emp1 = login(client, "emp1")
    req = borrow_one(client, emp1, 1, "PN-PWR-001", 2, app)
    notes = client.get("/api/notifications", headers=pm1).get_json()
    assert notes["total"] >= 1 and notes["unread"] >= 1
    first = notes["items"][0]["id"]
    assert client.post("/api/notifications/%d/read" % first, headers=pm1).status_code == 200
    client.post("/api/notifications/read-all", headers=pm1)
    assert client.get("/api/notifications?unread_only=1", headers=pm1).get_json()["unread"] == 0
    # 不能读别人的通知
    assert client.post("/api/notifications/%d/read" % first, headers=emp1).status_code == 404


def test_admin_job_logs(client):
    """定时任务执行后可查询执行记录；仅管理员可访问。"""
    admin = login(client, "admin")
    assert client.get("/api/admin/jobs/logs", headers=admin).status_code == 200
    run = client.post("/api/admin/jobs/run", headers=admin, json={"job": "timeout"})
    assert run.status_code == 200
    data = client.get("/api/admin/jobs/logs", headers=admin).get_json()
    assert data["total"] >= 1
    assert data["items"][0]["job"] == "timeout"
    assert data["items"][0]["created_at"] and "affected" in data["items"][0]
    emp1 = login(client, "emp1")
    assert client.get("/api/admin/jobs/logs", headers=emp1).status_code == 403
    pm1 = login(client, "pm1")
    assert client.get("/api/admin/jobs/logs", headers=pm1).status_code == 403
