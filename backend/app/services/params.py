# -*- coding: utf-8 -*-
"""系统参数读取与维护（含默认值兜底）。"""
from __future__ import annotations

from ..extensions import db
from ..models import SystemParam

# key, 默认值, 名称, 说明
PARAM_DEFS = [
    ("return_timeout_days", "3", "申请超时退回天数", "待 PM 确认的申请超过该天数后由定时任务自动退回"),
    ("remind_interval_days", "3", "提醒间隔天数", "在借提醒与归还确认超时的提醒间隔天数"),
    ("dashboard_refresh_seconds", "300", "看板刷新间隔（秒）", "看板自动刷新频率，默认 300 秒"),
    ("bom_limit_enforce", "1", "清单额度硬性限制", "1=账面总量不得超过清单数量；0=仅提示不拦截"),
    ("smtp_enabled", "0", "启用邮件通知", "1=启用邮件通知（需配置 SMTP）；0=仅站内消息"),
]
PARAM_DEFAULTS = {key: value for key, value, _label, _desc in PARAM_DEFS}
PARAM_LABELS = {key: (label, desc) for key, _v, label, desc in PARAM_DEFS}


def get_param(key: str, default: str | None = None) -> str | None:
    row = db.session.get(SystemParam, key)
    if row is not None:
        return row.value
    if key in PARAM_DEFAULTS:
        return PARAM_DEFAULTS[key]
    return default


def get_int_param(key: str, default: int = 0) -> int:
    try:
        return int(str(get_param(key, default)).strip())
    except (TypeError, ValueError):
        return default


def get_bool_param(key: str, default: bool = False) -> bool:
    value = str(get_param(key, "1" if default else "0")).strip().lower()
    return value in ("1", "true", "yes", "on")


def set_param(key: str, value) -> SystemParam:
    row = db.session.get(SystemParam, key)
    label, desc = PARAM_LABELS.get(key, (key, None))
    if row is None:
        row = SystemParam(key=key, value=str(value), label=label, description=desc)
        db.session.add(row)
    else:
        row.value = str(value)
        if not row.label:
            row.label = label
        if not row.description:
            row.description = desc
    return row


def all_params(ensure_defaults: bool = True) -> list[dict]:
    """返回全部参数（含默认值兜底），供前端设置页展示。"""
    rows = {row.key: row for row in db.session.query(SystemParam).all()}
    result = []
    if ensure_defaults:
        for key, value, label, desc in PARAM_DEFS:
            row = rows.get(key)
            if row is None:
                row = set_param(key, value)
                rows[key] = row
            result.append(row.to_dict())
    for key, row in rows.items():
        if key not in PARAM_DEFAULTS:
            result.append(row.to_dict())
    return result


def params_map() -> dict:
    return {row["key"]: row["value"] for row in all_params()}
