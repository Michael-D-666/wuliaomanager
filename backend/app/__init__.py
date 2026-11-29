"""应用工厂：注册扩展、蓝图、统一错误处理、静态资源托管与空库自动播种。"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime

from flask import Flask, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from .config import Config
from .errors import ApiError
from .extensions import db

# 后端根目录加入 sys.path，保证 `python -m seed`、`pytest backend` 等入口都能导入 app 包与 seed 模块
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

# 全系统统一的时间字符串格式
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"


class ApiJSONProvider(DefaultJSONProvider):
    """时间统一输出 "YYYY-MM-DD HH:MM:SS"，中文不转义。"""

    ensure_ascii = False

    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.strftime(TIME_FORMAT)
        if isinstance(obj, date):
            return obj.strftime(DATE_FORMAT)
        return super().default(obj)


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def _handle_api_error(err: ApiError):
        # 业务异常统一回滚，避免半成品数据落库
        db.session.rollback()
        payload = {"code": err.code, "message": err.message, "extra": err.extra}
        return jsonify(payload), err.status

    @app.errorhandler(HTTPException)
    def _handle_http_error(err: HTTPException):
        messages = {
            400: "请求参数有误",
            401: "未登录或登录已过期",
            403: "无权访问",
            404: "接口或资源不存在",
            405: "请求方法不被允许",
        }
        message = messages.get(err.code, err.description or "请求失败")
        return jsonify({"code": err.code, "message": message, "extra": None}), err.code

    @app.errorhandler(Exception)
    def _handle_unexpected(err: Exception):
        db.session.rollback()
        if app.config.get("PROPAGATE_EXCEPTIONS"):
            raise err
        app.logger.exception("未处理异常：%s", err)
        return jsonify({"code": 500, "message": "服务器内部错误", "extra": None}), 500


def register_static(app: Flask) -> None:
    """FRONTEND_DIST 存在时托管前端构建产物，非 /api 路径回退 index.html。"""
    dist = app.config.get("FRONTEND_DIST")
    if not dist or not os.path.isdir(dist):
        return

    index_file = os.path.join(dist, "index.html")

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path: str):
        if path.startswith("api/"):
            return jsonify({"code": 404, "message": "接口不存在", "extra": None}), 404
        target = os.path.join(dist, path)
        if path and os.path.isfile(target):
            return send_from_directory(dist, path)
        if os.path.isfile(index_file):
            return send_from_directory(dist, "index.html")
        return jsonify({"code": 404, "message": "前端资源未构建", "extra": None}), 404


def ensure_seed() -> None:
    """空库时自动写入种子数据。"""
    from .models import User

    try:
        if db.session.query(User.id).first() is not None:
            return
        from seed import seed_all  # 后端根目录下的种子脚本
    except Exception:  # pragma: no cover - 缺少 seed 模块时不影响启动
        return
    seed_all()


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)

    # JSON：中文不转义 + 统一时间格式
    app.json = ApiJSONProvider(app)
    app.json.ensure_ascii = False
    app.url_map.strict_slashes = False

    db.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

    from .api import register_blueprints

    register_blueprints(app)
    register_error_handlers(app)

    with app.app_context():
        from . import models  # noqa: F401  确保模型已注册

        db.create_all()
        if app.config.get("AUTO_SEED"):
            ensure_seed()

    register_static(app)
    return app


__all__ = ["create_app", "TIME_FORMAT", "DATE_FORMAT"]