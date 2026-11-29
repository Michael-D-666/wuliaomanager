import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)


class Config:
    # 生产环境请通过环境变量 SECRET_KEY 覆盖（建议 ≥32 字节随机串）
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "material-ms-dev-secret-key-please-override-in-production"
    )
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(DATA_DIR, "material.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"check_same_thread": False, "timeout": 30}}
    JSON_AS_ASCII = False
    TOKEN_TTL_HOURS = int(os.environ.get("TOKEN_TTL_HOURS", "12"))
    AUTO_SEED = os.environ.get("AUTO_SEED", "1") == "1"
    # 前端构建产物目录，存在时由 Flask 直接托管
    FRONTEND_DIST = os.environ.get(
        "FRONTEND_DIST", os.path.join(os.path.dirname(BASE_DIR), "frontend", "dist")
    )