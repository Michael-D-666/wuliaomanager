# -*- coding: utf-8 -*-
"""单据编号：前缀 + YYYYMMDD + 4 位流水，冲突自动重试。"""
from __future__ import annotations

from datetime import datetime

from ..extensions import db

MAX_RETRY = 50


def next_doc_no(model, field: str, prefix: str, day=None) -> str:
    """生成形如 BR20251127-0007 的单据号；同前缀同日流水递增，冲突则顺延重试。"""
    day_str = (day or datetime.now()).strftime("%Y%m%d")
    base = "%s%s-" % (prefix, day_str)
    column = getattr(model, field)
    last = (
        db.session.query(column)
        .filter(column.like(base + "%"))
        .order_by(column.desc())
        .limit(1)
        .scalar()
    )
    seq = 1
    if last:
        try:
            seq = int(str(last).split("-")[-1]) + 1
        except (ValueError, IndexError):
            seq = 1
    for _ in range(MAX_RETRY):
        candidate = "%s%04d" % (base, seq)
        exists = db.session.query(column).filter(column == candidate).first()
        if not exists:
            return candidate
        seq += 1
    raise RuntimeError("单据号生成失败，请稍后重试")
