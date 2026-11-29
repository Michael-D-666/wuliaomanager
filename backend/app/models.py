"""数据模型。

库存恒等关系（P-02 / R-01）：
    total_qty = available_qty + borrowed_qty
所有数量变化都通过业务单据产生并写入 StockTxn（P-04），流水只增不改不删（P-05）。
"""
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def now():
    return datetime.now().replace(microsecond=0)


ROLE_EMPLOYEE = "employee"
ROLE_PM = "pm"
ROLE_ADMIN = "admin"
ROLE_LABELS = {ROLE_EMPLOYEE: "普通员工", ROLE_PM: "项目 PM", ROLE_ADMIN: "系统管理员"}

# 单据状态
ST_DRAFT = "draft"
ST_PENDING = "pending"
ST_PARTIAL_LENT = "partial_lent"
ST_LENT = "lent"
ST_PENDING_RETURN = "pending_return"
ST_PARTIAL_RETURNED = "partial_returned"
ST_RETURNED = "returned"
ST_REJECTED = "rejected"
ST_TIMED_OUT = "timed_out"
ST_CANCELLED = "cancelled"

STATUS_LABELS = {
    ST_DRAFT: "草稿",
    ST_PENDING: "待 PM 确认",
    ST_PARTIAL_LENT: "部分借出",
    ST_LENT: "已借出",
    ST_PENDING_RETURN: "待 PM 确认归还",
    ST_PARTIAL_RETURNED: "部分归还",
    ST_RETURNED: "已归还",
    ST_REJECTED: "已拒绝",
    ST_TIMED_OUT: "已退回",
    ST_CANCELLED: "已取消",
}
# 仍占用库存（在借）的状态
STATUS_OWING = (ST_LENT, ST_PARTIAL_LENT, ST_PENDING_RETURN, ST_PARTIAL_RETURNED)
# 仍可被 PM / 申请人操作的状态
STATUS_OPEN = (ST_PENDING, ST_PARTIAL_LENT)

SN_IN_STOCK = "in_stock"
SN_BORROWED = "borrowed"
SN_STATUS_LABELS = {SN_IN_STOCK: "在库", SN_BORROWED: "借出"}

TXN_INBOUND = "inbound"
TXN_LEND = "lend"
TXN_RETURN = "return"
TXN_REVERSE = "reverse"
TXN_ADJUST = "adjust"
TXN_LABELS = {
    TXN_INBOUND: "入库",
    TXN_LEND: "借出",
    TXN_RETURN: "归还",
    TXN_REVERSE: "冲正",
    TXN_ADJUST: "调整",
}


class Department(db.Model):
    __tablename__ = "department"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    code = db.Column(db.String(32), unique=True, nullable=False)
    leader = db.Column(db.String(32))
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "code": self.code,
                "leader": self.leader, "active": self.active}


class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(64), nullable=False)
    email = db.Column(db.String(128))
    dept_id = db.Column(db.Integer, db.ForeignKey("department.id"))
    role = db.Column(db.String(16), default=ROLE_EMPLOYEE, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    dept = db.relationship("Department", lazy="joined")

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    def to_dict(self):
        return {"id": self.id, "username": self.username, "name": self.name,
                "email": self.email, "dept_id": self.dept_id,
                "dept_name": self.dept.name if self.dept else None,
                "role": self.role, "role_label": ROLE_LABELS.get(self.role),
                "active": self.active}


class Project(db.Model):
    __tablename__ = "project"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False)
    name = db.Column(db.String(128), nullable=False)
    dept_id = db.Column(db.Integer, db.ForeignKey("department.id"))
    status = db.Column(db.String(16), default="active", nullable=False)  # active/closed/archived
    start_date = db.Column(db.String(16))
    end_date = db.Column(db.String(16))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    dept = db.relationship("Department", lazy="joined")

    def to_dict(self, extra=None):
        data = {"id": self.id, "code": self.code, "name": self.name,
                "dept_id": self.dept_id, "dept_name": self.dept.name if self.dept else None,
                "status": self.status, "start_date": self.start_date, "end_date": self.end_date}
        if extra:
            data.update(extra)
        return data


class ProjectMember(db.Model):
    __tablename__ = "project_member"
    __table_args__ = (db.UniqueConstraint("project_id", "user_id", name="uq_project_member"),)
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_pm = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    user = db.relationship("User", lazy="joined")


class Material(db.Model):
    __tablename__ = "material"
    id = db.Column(db.Integer, primary_key=True)
    pn = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(128), nullable=False)
    category = db.Column(db.String(64))
    spec = db.Column(db.String(128))
    unit = db.Column(db.String(16), default="片")
    sn_managed = db.Column(db.Boolean, default=False, nullable=False)
    note = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    def to_dict(self):
        return {"id": self.id, "pn": self.pn, "name": self.name, "category": self.category,
                "spec": self.spec, "unit": self.unit, "sn_managed": self.sn_managed,
                "note": self.note}


class ProjectStock(db.Model):
    """项目 × 料号 库存行。"""
    __tablename__ = "project_stock"
    __table_args__ = (
        db.UniqueConstraint("project_id", "material_id", name="uq_project_material"),
        db.Index("ix_stock_project_material", "project_id", "material_id"),
        db.Index("ix_stock_material", "material_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    list_qty = db.Column(db.Integer, default=0, nullable=False)       # 清单额度（上限）
    total_qty = db.Column(db.Integer, default=0, nullable=False)      # 账面总量
    available_qty = db.Column(db.Integer, default=0, nullable=False)  # 可借
    borrowed_qty = db.Column(db.Integer, default=0, nullable=False)   # 在借
    usage = db.Column(db.String(128))
    note = db.Column(db.String(256))
    version = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    material = db.relationship("Material", lazy="joined")
    project = db.relationship("Project", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id, "project_id": self.project_id,
            "project_name": self.project.name if self.project else None,
            "material_id": self.material_id,
            "pn": self.material.pn, "name": self.material.name,
            "category": self.material.category, "spec": self.material.spec,
            "unit": self.material.unit, "sn_managed": self.material.sn_managed,
            "list_qty": self.list_qty, "total_qty": self.total_qty,
            "available_qty": self.available_qty, "borrowed_qty": self.borrowed_qty,
            "remain_list_qty": max(self.list_qty - self.borrowed_qty, 0),
            "usage": self.usage, "note": self.note,
        }


class SerialNumber(db.Model):
    __tablename__ = "serial_number"
    __table_args__ = (
        db.UniqueConstraint("material_id", "sn", name="uq_material_sn"),
        db.Index("ix_sn_project_material_status", "project_id", "material_id", "status"),
        db.Index("ix_sn_holder", "holder_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    sn = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(16), default=SN_IN_STOCK, nullable=False)
    holder_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    doc_no = db.Column(db.String(32))
    note = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    material = db.relationship("Material", lazy="joined")
    holder = db.relationship("User", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "project_id": self.project_id, "material_id": self.material_id,
                "pn": self.material.pn if self.material else None,
                "name": self.material.name if self.material else None,
                "sn": self.sn, "status": self.status,
                "status_label": SN_STATUS_LABELS.get(self.status),
                "holder_id": self.holder_id,
                "holder_name": self.holder.name if self.holder else None,
                "doc_no": self.doc_no, "note": self.note}


class BorrowRequest(db.Model):
    __tablename__ = "borrow_request"
    __table_args__ = (
        db.Index("ix_req_project_status_submitted", "project_id", "status", "submitted_at"),
        db.Index("ix_req_applicant_status", "applicant_id", "status"),
        db.Index("ix_req_status_timeout", "status", "timeout_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    doc_no = db.Column(db.String(32), unique=True, nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    applicant_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    status = db.Column(db.String(24), default=ST_PENDING, nullable=False)
    purpose = db.Column(db.String(256))
    remark = db.Column(db.String(256))
    submitted_at = db.Column(db.DateTime)
    timeout_at = db.Column(db.DateTime)
    processed_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    processed_at = db.Column(db.DateTime)
    reject_reason = db.Column(db.String(256))
    return_notice_at = db.Column(db.DateTime)
    last_remind_at = db.Column(db.DateTime)
    remind_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False)

    project = db.relationship("Project", lazy="joined")
    applicant = db.relationship("User", foreign_keys=[applicant_id], lazy="joined")
    processor = db.relationship("User", foreign_keys=[processed_by], lazy="joined")
    items = db.relationship("BorrowItem", backref="request", cascade="all, delete-orphan",
                            order_by="BorrowItem.id")

    @property
    def open_qty(self):
        return sum(max(i.apply_qty - i.lent_qty, 0) for i in self.items)

    def to_dict(self, with_items=True):
        data = {
            "id": self.id, "doc_no": self.doc_no, "project_id": self.project_id,
            "project_name": self.project.name if self.project else None,
            "applicant_id": self.applicant_id,
            "applicant_name": self.applicant.name if self.applicant else None,
            "applicant_dept": self.applicant.dept.name if self.applicant and self.applicant.dept else None,
            "status": self.status, "status_label": STATUS_LABELS.get(self.status, self.status),
            "purpose": self.purpose, "remark": self.remark,
            "submitted_at": self.submitted_at, "timeout_at": self.timeout_at,
            "processed_by": self.processed_by,
            "processor_name": self.processor.name if self.processor else None,
            "processed_at": self.processed_at, "reject_reason": self.reject_reason,
            "return_notice_at": self.return_notice_at,
            "remind_count": self.remind_count, "last_remind_at": self.last_remind_at,
            "created_at": self.created_at,
            "total_apply_qty": sum(i.apply_qty for i in self.items),
            "total_lent_qty": sum(i.lent_qty for i in self.items),
            "total_returned_qty": sum(i.returned_qty for i in self.items),
            "open_qty": self.open_qty,
            "borrow_days": borrow_days(self),
        }
        if with_items:
            data["items"] = [i.to_dict() for i in self.items]
        return data


def borrow_days(req):
    """在借天数：自 PM 确认借出之日起累计。"""
    if not req.processed_at or req.status not in STATUS_OWING + (ST_RETURNED,):
        return 0
    end = now()
    return max((end - req.processed_at).days, 0)


class BorrowItem(db.Model):
    __tablename__ = "borrow_item"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("borrow_request.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    apply_qty = db.Column(db.Integer, nullable=False)
    lent_qty = db.Column(db.Integer, default=0, nullable=False)
    notice_qty = db.Column(db.Integer, default=0, nullable=False)   # 已告知归还数量
    returned_qty = db.Column(db.Integer, default=0, nullable=False)
    sns = db.Column(db.Text)          # 已借出的 SN，逗号分隔
    note = db.Column(db.String(128))

    material = db.relationship("Material", lazy="joined")

    @property
    def owed_qty(self):
        """尚未结清的在借数量。"""
        return max(self.lent_qty - self.returned_qty, 0)

    def to_dict(self):
        return {
            "id": self.id, "material_id": self.material_id,
            "pn": self.material.pn if self.material else None,
            "name": self.material.name if self.material else None,
            "spec": self.material.spec if self.material else None,
            "unit": self.material.unit if self.material else None,
            "sn_managed": self.material.sn_managed if self.material else False,
            "apply_qty": self.apply_qty, "lent_qty": self.lent_qty,
            "notice_qty": self.notice_qty, "returned_qty": self.returned_qty,
            "apply_qty": self.apply_qty, "lent_qty": self.lent_qty,
            "notice_qty": self.notice_qty, "returned_qty": self.returned_qty,
            "owed_qty": self.owed_qty,
            "sns": [s for s in (self.sns or "").split(",") if s],
            "note": self.note,
        }


class StockTxn(db.Model):
    """库存流水：只增不改不删。"""
    __tablename__ = "stock_txn"
    __table_args__ = (
        db.Index("ix_txn_project_created", "project_id", "created_at"),
        db.Index("ix_txn_doc", "doc_no"),
    )
    id = db.Column(db.Integer, primary_key=True)
    doc_no = db.Column(db.String(32), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    sn = db.Column(db.String(64))
    txn_type = db.Column(db.String(16), nullable=False)
    qty = db.Column(db.Integer, nullable=False)
    before_total = db.Column(db.Integer, default=0, nullable=False)
    after_total = db.Column(db.Integer, default=0, nullable=False)
    before_available = db.Column(db.Integer, default=0, nullable=False)
    after_available = db.Column(db.Integer, default=0, nullable=False)
    before_borrowed = db.Column(db.Integer, default=0, nullable=False)
    after_borrowed = db.Column(db.Integer, default=0, nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    remark = db.Column(db.String(256))
    ref_txn_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    project = db.relationship("Project", lazy="joined")
    material = db.relationship("Material", lazy="joined")
    operator = db.relationship("User", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id, "doc_no": self.doc_no, "project_id": self.project_id,
            "project_name": self.project.name if self.project else None,
            "material_id": self.material_id,
            "pn": self.material.pn if self.material else None,
            "name": self.material.name if self.material else None,
            "sn": self.sn, "txn_type": self.txn_type,
            "txn_type_label": TXN_LABELS.get(self.txn_type),
            "qty": self.qty,
            "before_total": self.before_total, "after_total": self.after_total,
            "before_available": self.before_available, "after_available": self.after_available,
            "before_borrowed": self.before_borrowed, "after_borrowed": self.after_borrowed,
            "operator_name": self.operator.name if self.operator else None,
            "remark": self.remark, "ref_txn_id": self.ref_txn_id,
            "created_at": self.created_at,
        }


class InboundOrder(db.Model):
    __tablename__ = "inbound_order"
    id = db.Column(db.Integer, primary_key=True)
    doc_no = db.Column(db.String(32), unique=True, nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    source = db.Column(db.String(128))
    operator_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    remark = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    project = db.relationship("Project", lazy="joined")
    operator = db.relationship("User", lazy="joined")
    items = db.relationship("InboundItem", backref="order", cascade="all, delete-orphan",
                            order_by="InboundItem.id")

    def to_dict(self):
        return {"id": self.id, "doc_no": self.doc_no, "project_id": self.project_id,
                "project_name": self.project.name if self.project else None,
                "source": self.source,
                "operator_name": self.operator.name if self.operator else None,
                "remark": self.remark, "created_at": self.created_at,
                "items": [i.to_dict() for i in self.items]}


class InboundItem(db.Model):
    __tablename__ = "inbound_item"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("inbound_order.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    qty = db.Column(db.Integer, nullable=False)
    sns = db.Column(db.Text)

    material = db.relationship("Material", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "material_id": self.material_id,
                "pn": self.material.pn if self.material else None,
                "name": self.material.name if self.material else None,
                "qty": self.qty,
                "sns": [s for s in (self.sns or "").split(",") if s]}


class BomChange(db.Model):
    __tablename__ = "bom_change"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    action = db.Column(db.String(16), nullable=False)  # create/update/delete/import
    before_qty = db.Column(db.Integer, default=0)
    after_qty = db.Column(db.Integer, default=0)
    operator_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    remark = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    material = db.relationship("Material", lazy="joined")
    operator = db.relationship("User", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "project_id": self.project_id,
                "pn": self.material.pn if self.material else None,
                "name": self.material.name if self.material else None,
                "action": self.action, "before_qty": self.before_qty,
                "after_qty": self.after_qty,
                "operator_name": self.operator.name if self.operator else None,
                "remark": self.remark, "created_at": self.created_at}


class Adjustment(db.Model):
    __tablename__ = "adjustment"
    id = db.Column(db.Integer, primary_key=True)
    doc_no = db.Column(db.String(32), unique=True, nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    sn = db.Column(db.String(64))
    direction = db.Column(db.String(8), nullable=False)  # in/out
    qty = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(256), nullable=False)
    ref_txn_id = db.Column(db.Integer)
    operator_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    project = db.relationship("Project", lazy="joined")
    material = db.relationship("Material", lazy="joined")
    operator = db.relationship("User", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "doc_no": self.doc_no, "project_id": self.project_id,
                "project_name": self.project.name if self.project else None,
                "material_id": self.material_id,
                "pn": self.material.pn if self.material else None,
                "name": self.material.name if self.material else None,
                "sn": self.sn, "direction": self.direction, "qty": self.qty,
                "reason": self.reason, "ref_txn_id": self.ref_txn_id,
                "operator_name": self.operator.name if self.operator else None,
                "created_at": self.created_at}


class ReturnRecord(db.Model):
    __tablename__ = "return_record"
    id = db.Column(db.Integer, primary_key=True)
    doc_no = db.Column(db.String(32), unique=True, nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey("borrow_request.id"), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    operator = db.relationship("User", lazy="joined")
    items = db.relationship("ReturnItem", backref="record", cascade="all, delete-orphan")

    def to_dict(self):
        return {"id": self.id, "doc_no": self.doc_no, "request_id": self.request_id,
                "operator_name": self.operator.name if self.operator else None,
                "created_at": self.created_at,
                "items": [i.to_dict() for i in self.items]}


class ReturnItem(db.Model):
    __tablename__ = "return_item"
    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("return_record.id"), nullable=False)
    borrow_item_id = db.Column(db.Integer, db.ForeignKey("borrow_item.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    qty = db.Column(db.Integer, nullable=False)
    sns = db.Column(db.Text)

    material = db.relationship("Material", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "borrow_item_id": self.borrow_item_id,
                "pn": self.material.pn if self.material else None,
                "qty": self.qty,
                "sns": [s for s in (self.sns or "").split(",") if s]}


class OperationLog(db.Model):
    __tablename__ = "operation_log"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    __table_args__ = (
        db.Index("ix_log_user_created", "user_id", "created_at"),
    )
    action = db.Column(db.String(64), nullable=False)
    target_type = db.Column(db.String(32))
    target_id = db.Column(db.String(64))
    detail = db.Column(db.Text)
    ip = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    user = db.relationship("User", lazy="joined")

    def to_dict(self):
        return {"id": self.id, "user_id": self.user_id,
                "user_name": self.user.name if self.user else None,
                "action": self.action, "target_type": self.target_type,
                "target_id": self.target_id, "detail": self.detail,
                "ip": self.ip, "created_at": self.created_at}


class Notification(db.Model):
    __tablename__ = "notification"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    __table_args__ = (
        db.Index("ix_notify_user_read", "user_id", "is_read"),
    )
    category = db.Column(db.String(32), nullable=False)
    title = db.Column(db.String(128), nullable=False)
    content = db.Column(db.String(512))
    link = db.Column(db.String(128))
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    def to_dict(self):
        return {"id": self.id, "category": self.category, "title": self.title,
                "content": self.content, "link": self.link,
                "is_read": self.is_read, "created_at": self.created_at}


class SystemParam(db.Model):
    __tablename__ = "system_param"
    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.String(256), nullable=False)
    label = db.Column(db.String(128))
    description = db.Column(db.String(256))

    def to_dict(self):
        return {"key": self.key, "value": self.value, "label": self.label,
                "description": self.description}


class IdempotentOp(db.Model):
    __tablename__ = "idempotent_op"
    key = db.Column(db.String(128), primary_key=True)
    action = db.Column(db.String(32), nullable=False)
    result = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now, nullable=False)


class JobRun(db.Model):
    __tablename__ = "job_run"
    id = db.Column(db.Integer, primary_key=True)
    job = db.Column(db.String(32), nullable=False)
    affected = db.Column(db.Integer, default=0, nullable=False)
    detail = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=now, nullable=False)

    def to_dict(self):
        return {"id": self.id, "job": self.job, "affected": self.affected,
                "detail": self.detail, "created_at": self.created_at}