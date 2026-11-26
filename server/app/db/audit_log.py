"""数据后台写审计：admin_audit_logs 表唯一读写入口。

单一来源：routers/admin.py 只经本模块落审计，禁止在路由内直接写 SQL。
审计为"尽力而为"——写失败绝不影响主流程（与 ai/call_logs.py 同策略）。
"""
from __future__ import annotations

import json
import time
from typing import Any

from .database import db

_MAX_CHANGES = 4000          # 单条变更快照上限（字符），超出截断，防大字段撑爆日志表


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def record(*, operator: str, username: str | None, table: str, pk: str | None,
           action: str, changes: dict[str, Any] | None = None,
           ip: str | None = None) -> None:
    """落一条后台写操作审计。changes 为 {字段: {old, new}}（insert/delete 可直接给整行）。"""
    try:
        raw = json.dumps(changes, ensure_ascii=False, default=str) if changes else None
        if raw and len(raw) > _MAX_CHANGES:
            raw = raw[:_MAX_CHANGES] + "…(截断)"
        with db() as con:
            con.execute(
                "INSERT INTO admin_audit_logs (ts, operator, username, table_name, pk,"
                " action, changes, ip) VALUES (?,?,?,?,?,?,?,?)",
                (_ts(), operator, username, table, pk, action, raw, ip),
            )
    except Exception:  # noqa: BLE001 审计失败不影响业务写入
        pass


def list_logs(limit: int = 50, table: str | None = None) -> list[dict]:
    """最近的后台写操作（默认 50 条，可按表过滤）。"""
    with db() as con:
        sql = "SELECT * FROM admin_audit_logs"
        args: list[Any] = []
        if table:
            sql += " WHERE table_name = ?"
            args.append(table)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(max(1, min(int(limit), 200)))
        rows = con.execute(sql, args).fetchall()
    out: list[dict] = []
    for r in rows:
        item = dict(r)
        try:
            item["changes"] = json.loads(item["changes"]) if item["changes"] else None
        except (ValueError, TypeError):
            item["changes"] = None
        out.append(item)
    return out
