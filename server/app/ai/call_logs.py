"""AI 调用记录（设置中心重设计 G4）：BokeAgent / DeepSeek Harness 每次调用落一条。

单一来源：本模块是 ai_call_logs 表唯一读写入口，routers/ai.py 与 agent_service 共用，
禁止各自复制 SQL。知情权看板据此展示「时间/动作/状态/耗时/Token/错误摘要」。
"""
from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from ..db.database import db

_QUERY_TRUNCATE = 200


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(service: str, action: str, status: str, *, latency_ms: int | None = None,
           tokens_in: int | None = None, tokens_out: int | None = None,
           query: str = "", error: str | None = None, meta: dict | None = None) -> None:
    """落一条调用记录。尽力而为：打点失败绝不影响主流程。"""
    try:
        with db() as con:
            con.execute(
                "INSERT INTO ai_call_logs (id, service, ts, action, status, latency_ms,"
                " tokens_in, tokens_out, query, error, meta) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, service, _iso(), action, status, latency_ms, tokens_in,
                 tokens_out, (query or "")[:_QUERY_TRUNCATE], error,
                 __import__("json").dumps(meta) if meta else None),
            )
    except Exception:  # noqa: BLE001 打点失败不影响调用
        pass


@contextmanager
def timed(service: str, action: str, *, query: str = "", meta: dict | None = None) -> Iterator[None]:
    """计时上下文：with 块结束后按抛出与否落 ok/error 记录。"""
    start = time.time()
    try:
        yield
        record(service, action, "ok", latency_ms=int((time.time() - start) * 1000),
               query=query, meta=meta)
    except Exception as exc:  # noqa: BLE001
        record(service, action, "error", latency_ms=int((time.time() - start) * 1000),
               query=query, error=str(exc)[:300], meta=meta)
        raise


def list_logs(service: str | None = None, limit: int = 50) -> list[dict]:
    with db() as con:
        sql = "SELECT * FROM ai_call_logs"
        args: list = []
        if service:
            sql += " WHERE service = ?"
            args.append(service)
        sql += " ORDER BY ts DESC LIMIT ?"
        args.append(max(1, min(int(limit), 200)))
        rows = con.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def clear_logs(service: str | None = None) -> int:
    with db() as con:
        if service:
            cur = con.execute("DELETE FROM ai_call_logs WHERE service = ?", (service,))
        else:
            cur = con.execute("DELETE FROM ai_call_logs")
    return cur.rowcount