import hashlib
import json

from ..extensions import db
from ..models import IdempotentOp


def build_key(action: str, doc_no: str, user_id, payload=None) -> str:
    """动作 + 单据 + 操作人（+ 明细指纹），避免同一单据的两次部分借出被误判重复。"""
    key = "%s:%s:%s" % (action, doc_no, user_id)
    if payload is not None:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        key += ":" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return key[:128]


def normalize_key(action: str, doc_no: str, user_id, raw_key=None, payload=None) -> str:
    raw = (raw_key or "").strip()
    if raw:
        return raw[:128]
    if payload is None:
        return build_key(action, doc_no, user_id)
    body = {k: v for k, v in payload.items() if k != "idempotency_key"}
    return build_key(action, doc_no, user_id, body)


def find_result(key: str):
    row = db.session.get(IdempotentOp, key)
    if row is None:
        return None
    try:
        return json.loads(row.result or "{}")
    except ValueError:
        return {}


def save_result(key: str, action: str, payload: dict) -> IdempotentOp:
    row = IdempotentOp(key=key, action=action,
                       result=json.dumps(payload, ensure_ascii=False, default=str))
    db.session.add(row)
    return row
