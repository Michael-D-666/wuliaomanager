# -*- coding: utf-8 -*-
"""API 蓝图注册（全部挂在 /api 前缀下）。"""
from __future__ import annotations

from flask import Flask

from . import admin, auth, dashboard, meta, notifications, reports, requests, stock

BLUEPRINTS = (
    auth.bp,
    meta.bp,
    requests.bp,
    stock.bp,
    reports.bp,
    dashboard.bp,
    admin.bp,
    notifications.bp,
)


def register_blueprints(app: Flask) -> None:
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
