# -*- coding: utf-8 -*-
"""开发环境启动入口：python run.py（或 flask --app run run）。

前端构建产物存在于 FRONTEND_DIST 时，同一端口同时托管前端页面。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, threaded=True)
