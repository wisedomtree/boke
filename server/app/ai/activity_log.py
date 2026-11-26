"""Agent 活动日志（人类可读）：一次运行 / 一次管理任务 / 一次写操作 = 一条。

与技术明细 `ai_call_logs` 分层：本表回答「按时间做了什么」，不记录工具级流水，
供设置中心「Agent 运维 → 活动日志」时间线与最近异常摘要使用。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from .. import runtime_settings
from ..db.database import db

KINDS = ("chat", "maintenance", "write", "error", "system")
STATUSES = ("ok", "degraded", "failed")

# 每写满 N 条做一次滚动清理（保留期 + 条数上限），避免表无限增长；
# 清理是低频副作用，失败不影响本次打点。
_PRUNE_EVERY = 200
_since_prune = 0


def _now() -> str:
    # 本地时间（无时区后缀）：给用户看的时间线，按本机时区更直观
    return datetime.now().isoformat(timespec="seconds")


def record(kind: str, title: str, *, detail: str = "", status: str = "ok",
           run_id: str = "", refs: list | dict | None = None,
           duration_ms: int | None = None) -> str:
    """落一条活动日志。尽力而为：打点失败绝不影响主流程。"""
    global _since_prune
    log_id = uuid.uuid4().hex
    try:
        with db() as con:
            con.execute(
                "INSERT INTO agent_activity_log"
                " (id, ts, kind, title, detail, status, run_id, refs, duration_ms)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (log_id, _now(), kind if kind in KINDS else "system",
                 (title or "")[:200], (detail or "")[:500] or None,
                 status if status in STATUSES else "ok", run_id or None,
                 json.dumps(refs, ensure_ascii=False) if refs else None,
                 duration_ms),
            )
        _since_prune += 1
        if _since_prune >= _PRUNE_EVERY:
            _since_prune = 0
            prune()
    except Exception:  # noqa: BLE001 打点失败不影响调用
        pass
    return log_id


def list_logs(kind: str | None = None, status: str | None = None,
              since: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    """分页查询；since 支持 YYYY-MM-DD 或完整时间串。"""
    where: list[str] = []
    args: list = []
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if status:
        where.append("status = ?")
        args.append(status)
    if since:
        ts = since if "T" in since else f"{since}T00:00:00"
        where.append("ts >= ?")
        args.append(ts)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    with db() as con:
        total = con.execute(f"SELECT count(*) n FROM agent_activity_log{clause}", args).fetchone()["n"]
        rows = con.execute(
            f"SELECT * FROM agent_activity_log{clause} ORDER BY ts DESC LIMIT ? OFFSET ?",
            [*args, limit, offset]).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        try:
            d["refs"] = json.loads(d["refs"]) if d.get("refs") else []
        except Exception:  # noqa: BLE001
            d["refs"] = []
        items.append(d)
    return {"items": items, "total": int(total), "limit": limit, "offset": offset}


def clear(before: str | None = None) -> int:
    """清空（可限定时间窗）。"""
    with db() as con:
        if before:
            ts = before if "T" in before else f"{before}T00:00:00"
            cur = con.execute("DELETE FROM agent_activity_log WHERE ts < ?", (ts,))
        else:
            cur = con.execute("DELETE FROM agent_activity_log")
    return cur.rowcount


def prune(retention_days: int | None = None, max_rows: int = 2000) -> int:
    """保留期 + 条数上限滚动清理（保留最近 max_rows 条）。"""
    days = int(retention_days
               if retention_days is not None
               else runtime_settings.get("agent_activity_retention_days") or 90)
    removed = 0
    cutoff = (datetime.now() - timedelta(days=max(1, days))).isoformat(timespec="seconds")
    with db() as con:
        removed += con.execute(
            "DELETE FROM agent_activity_log WHERE ts < ?", (cutoff,)).rowcount
        removed += con.execute(
            "DELETE FROM agent_activity_log WHERE id NOT IN"
            " (SELECT id FROM agent_activity_log ORDER BY ts DESC LIMIT ?)",
            (max_rows,)).rowcount
    return removed


def error_summary(limit: int = 5) -> list[dict]:
    """最近异常摘要：只取降级/失败，供设置中心「异常」区块只读展示。"""
    with db() as con:
        rows = con.execute(
            "SELECT * FROM agent_activity_log WHERE status IN ('degraded','failed')"
            " ORDER BY ts DESC LIMIT ?", (max(1, min(limit, 20)),)).fetchall()
    return [dict(r) for r in rows]


# ---------- 一句话合成（模板，默认不调用 LLM） ----------

def chat_title(query: str, source_count: int, tool_names: list[str] | None = None,
               degraded_reason: str = "") -> str:
    q = " ".join((query or "").split())[:32] or "空查询"
    if degraded_reason:
        return f"回答降级：{degraded_reason}"
    if source_count:
        return f"检索「{q}」，命中 {source_count} 条来源并回答"
    if tool_names:
        return f"处理「{q}」，未命中库内来源"
    return f"回答「{q}」"
