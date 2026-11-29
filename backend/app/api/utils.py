# -*- coding: utf-8 -*-
"""接口公共工具：分页、请求体、日期解析、CSV 导出。"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime

from flask import Response, request

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 500


def page_args() -> tuple[int, int]:
    try:
        page = int(request.args.get("page", 1) or 1)
    except (TypeError, ValueError):
        page = 1
    try:
        size = int(request.args.get("page_size", DEFAULT_PAGE_SIZE) or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    return max(page, 1), min(max(size, 1), MAX_PAGE_SIZE)


def paginate(query, page: int, page_size: int, transform=None, distinct: bool = False):
    """返回 (items, total)；transform 用于把行转成 dict。"""
    total = query.distinct().count() if distinct else query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    if transform is not None:
        rows = [transform(row) for row in rows]
    return rows, total


def list_payload(items, total: int, page: int, page_size: int) -> dict:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def arg(name: str, default=None):
    value = request.args.get(name)
    return default if value is None or value == "" else value


def arg_int(name: str, default=None):
    value = arg(name)
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_date(value) -> date | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def csv_response(filename: str, header: list, rows: list) -> Response:
    """UTF-8 BOM + 逗号分隔，浏览器直接下载。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    payload = "\ufeff" + buffer.getvalue()
    return Response(
        payload.encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % filename},
    )


def dt_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def date_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return str(value)


def between(query, column, date_from=None, date_to=None):
    start = parse_date(date_from)
    end = parse_date(date_to)
    if start is not None:
        query = query.filter(column >= datetime.combine(start, datetime.min.time()))
    if end is not None:
        query = query.filter(column <= datetime.combine(end, datetime.max.time().replace(microsecond=0)))
    return query
