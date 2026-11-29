# -*- coding: utf-8 -*-
"""站内通知服务（邮件渠道预留，smtp_enabled=0 时不发送）。"""
from __future__ import annotations

from ..extensions import db
from ..models import Notification, ProjectMember


def notify(user_id, category: str, title: str, content: str | None = None,
           link: str | None = None) -> Notification | None:
    if not user_id:
        return None
    row = Notification(user_id=user_id, category=category, title=title,
                       content=content, link=link, is_read=False)
    db.session.add(row)
    return row


def notify_many(user_ids, category: str, title: str, content: str | None = None,
                link: str | None = None) -> list:
    rows = []
    for uid in dict.fromkeys([uid for uid in (user_ids or []) if uid]):
        rows.append(notify(uid, category, title, content, link))
    return rows


def project_pm_ids(project_id: int) -> list[int]:
    rows = (
        db.session.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.is_pm.is_(True))
        .all()
    )
    return [row.user_id for row in rows]


def project_member_ids(project_id: int) -> list[int]:
    rows = db.session.query(ProjectMember).filter(ProjectMember.project_id == project_id).all()
    return [row.user_id for row in rows]


def notify_project_pms(project_id: int, category: str, title: str,
                       content: str | None = None, link: str | None = None) -> list:
    return notify_many(project_pm_ids(project_id), category, title, content, link)
