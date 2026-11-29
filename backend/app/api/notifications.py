# -*- coding: utf-8 -*-
"""站内通知接口：分页查询、单条已读、全部已读。"""
from __future__ import annotations

from flask import Blueprint, g, jsonify
from sqlalchemy import func

from .. import security
from ..errors import fail
from ..extensions import db
from ..models import Notification
from .utils import arg, list_payload, page_args, paginate

bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@bp.get("/")
@security.login_required
def list_notifications():
    page, size = page_args()
    query = db.session.query(Notification).filter(Notification.user_id == g.user.id)
    unread_only = arg("unread_only") in ("1", "true", "yes")
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    query = query.order_by(Notification.id.desc())
    rows, total = paginate(query, page, size)
    unread = (db.session.query(func.count(Notification.id))
              .filter(Notification.user_id == g.user.id,
                      Notification.is_read.is_(False)).scalar() or 0)
    payload = list_payload([row.to_dict() for row in rows], total, page, size)
    payload["unread"] = int(unread)
    return jsonify(payload)


@bp.post("/<int:notification_id>/read")
@security.login_required
def mark_read(notification_id: int):
    row = db.session.get(Notification, notification_id)
    if row is None or row.user_id != g.user.id:
        fail("通知不存在", 404, code="not_found")
    row.is_read = True
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/read-all")
@security.login_required
def mark_all_read():
    rows = (db.session.query(Notification)
            .filter(Notification.user_id == g.user.id, Notification.is_read.is_(False))
            .all())
    for row in rows:
        row.is_read = True
    db.session.commit()
    return jsonify({"ok": True, "updated": len(rows)})
