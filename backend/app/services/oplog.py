# -*- coding: utf-8 -*-
"""操作日志：记录操作人、动作、对象、变更前后值与 IP。"""
from __future__ import annotations

from flask import g, has_request_context, request

from ..extensions import db
from ..models import OperationLog


def client_ip() -> str | None:
    if not has_request_context():
        return None
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or None) and request.remote_addr[:64]


def log(action: str, detail: str | None = None, target_type: str | None = None,
        target_id=None, user=None) -> OperationLog:
    uid = None
    if user is not None:
        uid = user if isinstance(user, int) else getattr(user, "id", None)
    if uid is None and has_request_context():
        current = g.get("user")
        uid = getattr(current, "id", None)
    row = OperationLog(
        user_id=uid,
        action=action,
        target_type=target_type,
        target_id=None if target_id is None else str(target_id),
        detail=detail,
        ip=client_ip(),
    )
    db.session.add(row)
    return row


def diff_detail(before: dict, after: dict, note: str | None = None) -> str:
    """构造“变更前→变更后”描述，便于日志留痕。"""
    parts = []
    for key, value in after.items():
        old = before.get(key)
        if old != value:
            parts.append("%s: %s→%s" % (key, old, value))
    head = note + "；" if note else ""
    return head + ("，".join(parts) if parts else "无字段变化")
