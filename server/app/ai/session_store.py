"""Agent 会话与运行记录（v2.0 P0）：agent_sessions / agent_messages / agent_runs。

职责边界：
- 只做「存与取」，不做业务判断；消息内容由 agent_service 组装后传入。
- 写操作可失败：调用方负责 try/except，绝不能让落库影响回答本身。
- 不是事实源：会话表可按保留期清理，Markdown 与用户输入才是事实来源。

三个 ID 的关系（单进程形态）：
- session_id：一次多轮会话，前端持久化后回传即可接着聊；
- run_id：一次请求 = 一次运行，对应一行 agent_runs；
- trace_id：单进程内与 run_id 同源；将来接多实例/OTel 时可替换为全局追踪 id。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from ..db.database import db

_ROLES = ("user", "assistant", "system")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


def _title_of(text: str, fallback: str = "新对话") -> str:
    t = " ".join((text or "").split())
    return t[:60] or fallback


def ensure_session(session_id: str | None, *, scope: str = "", skill: str = "",
                   title_hint: str = "") -> str:
    """取已有会话或新建；首条用户问题时补标题（空标题/默认标题才覆盖）。"""
    sid = (session_id or "").strip() or new_id()
    now = _now()
    title = _title_of(title_hint)
    with db() as con:
        row = con.execute("SELECT id, title FROM agent_sessions WHERE id = ?",
                          (sid,)).fetchone()
        if row is None:
            con.execute(
                "INSERT INTO agent_sessions"
                " (id, title, scope, skill, message_count, created_at, updated_at)"
                " VALUES (?,?,?,?,0,?,?)",
                (sid, title, scope, skill, now, now),
            )
        else:
            # 已有会话：只补空标题，并刷新范围/技能与更新时间
            new_title = title if row["title"] in ("", "新对话") and title_hint else row["title"]
            con.execute(
                "UPDATE agent_sessions SET title = ?, scope = COALESCE(NULLIF(?, ''), scope),"
                " skill = COALESCE(NULLIF(?, ''), skill), updated_at = ? WHERE id = ?",
                (new_title, scope, skill, now, sid),
            )
    return sid


def append_message(session_id: str, role: str, content: str, *, run_id: str = "",
                   trust: str = "", sources: list[dict[str, Any]] | None = None) -> str:
    mid = new_id()
    now = _now()
    with db() as con:
        con.execute(
            "INSERT INTO agent_messages"
            " (id, session_id, role, content, run_id, trust, sources, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (mid, session_id, role if role in _ROLES else "user", content or "",
             run_id or None, trust or None,
             json.dumps(sources, ensure_ascii=False) if sources else None, now),
        )
        con.execute(
            "UPDATE agent_sessions SET message_count = message_count + 1,"
            " updated_at = ?, last_run_id = COALESCE(NULLIF(?, ''), last_run_id)"
            " WHERE id = ?",
            (now, run_id, session_id),
        )
    return mid


def start_run(run_id: str, trace_id: str, session_id: str, *, query: str,
              scope: str = "", skill: str = "", mode: str = "") -> None:
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO agent_runs"
            " (id, trace_id, session_id, query, scope, skill, mode, status,"
            "  source_count, created_at)"
            " VALUES (?,?,?,?,?,?,?,'running',0,?)",
            (run_id, trace_id, session_id, (query or "")[:500], scope, skill, mode,
             _now()),
        )


def finish_run(run_id: str, *, status: str, trust: str = "", degraded_reason: str = "",
               token_usage: dict | None = None,
               tool_calls: list[str] | None = None, source_count: int = 0,
               duration_ms: int | None = None) -> None:
    with db() as con:
        con.execute(
            "UPDATE agent_runs SET status = ?, trust = ?, degraded_reason = ?,"
            " token_usage = ?, tool_calls = ?, source_count = ?, duration_ms = ?"
            " WHERE id = ?",
            (status if status in ("ok", "degraded", "failed") else "ok", trust or None,
             (degraded_reason or "")[:500] or None,
             json.dumps(token_usage, ensure_ascii=False) if token_usage else None,
             json.dumps(tool_calls or [], ensure_ascii=False),
             int(source_count or 0), duration_ms, run_id),
        )


def add_run_steps(run_id: str, steps: list[dict]) -> None:
    """运行步骤落库（P2）：编排层只产出内存列表，这里一次性写入，避免逐步 IO。"""
    if not steps:
        return
    now = _now()
    with db() as con:
        for i, s in enumerate(steps):
            con.execute(
                "INSERT INTO agent_run_steps (id, run_id, seq, kind, name, status,"
                " duration_ms, detail, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, run_id, i, str(s.get("kind") or "tool"),
                 (s.get("name") or "")[:120] or None, str(s.get("status") or "ok"),
                 int(s.get("duration_ms") or 0) or None,
                 (str(s.get("detail") or ""))[:300] or None, now),
            )


def get_run_steps(run_id: str, limit: int = 100) -> list[dict]:
    with db() as con:
        rows = con.execute(
            "SELECT seq, kind, name, status, duration_ms, detail FROM agent_run_steps"
            " WHERE run_id = ? ORDER BY seq ASC LIMIT ?", (run_id, max(1, min(limit, 300))),
        ).fetchall()
    return [dict(r) for r in rows]


def list_sessions(limit: int = 20, offset: int = 0) -> dict:
    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))
    with db() as con:
        total = con.execute("SELECT count(*) n FROM agent_sessions").fetchone()["n"]
        rows = con.execute(
            "SELECT id, title, scope, skill, message_count, last_run_id,"
            " created_at, updated_at FROM agent_sessions"
            " ORDER BY updated_at DESC, rowid DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return {"items": [dict(r) for r in rows], "total": int(total),
            "limit": limit, "offset": offset}


def recent_messages(session_id: str, limit: int = 8) -> list[dict]:
    """读取最近的消息（时间正序），供下一次运行装配会话历史。

    必须在写入本轮用户消息**之前**调用，否则当前问题会被重复注入。
    """
    if not session_id or limit <= 0:
        return []
    limit = min(int(limit), 100)
    with db() as con:
        rows = con.execute(
            "SELECT role, content FROM agent_messages WHERE session_id = ?"
            " AND role IN ('user','assistant')"
            " ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def get_session(session_id: str, *, message_limit: int = 200) -> dict | None:
    """会话详情：会话元信息 + 消息（时间正序）+ 运行记录（时间倒序）。"""
    with db() as con:
        s = con.execute("SELECT * FROM agent_sessions WHERE id = ?",
                        (session_id,)).fetchone()
        if s is None:
            return None
        msgs = con.execute(
            "SELECT * FROM agent_messages WHERE session_id = ?"
            " ORDER BY created_at ASC, rowid ASC LIMIT ?",
            (session_id, max(1, min(int(message_limit), 500))),
        ).fetchall()
        runs = con.execute(
            "SELECT * FROM agent_runs WHERE session_id = ?"
            " ORDER BY created_at DESC, rowid DESC LIMIT 50",
            (session_id,),
        ).fetchall()
    items = []
    for m in msgs:
        d = dict(m)
        try:
            d["sources"] = json.loads(d["sources"]) if d.get("sources") else []
        except Exception:  # noqa: BLE001 历史脏数据不应让详情接口 500
            d["sources"] = []
        items.append(d)
    run_items = []
    for r in runs:
        d = dict(r)
        for key in ("token_usage", "tool_calls"):
            try:
                d[key] = json.loads(d[key]) if d.get(key) else ({} if key == "token_usage" else [])
            except Exception:  # noqa: BLE001
                d[key] = {} if key == "token_usage" else []
        run_items.append(d)
    return {"session": dict(s), "messages": items, "runs": run_items}


def delete_session(session_id: str) -> bool:
    with db() as con:
        con.execute("DELETE FROM agent_messages WHERE session_id = ?", (session_id,))
        con.execute("DELETE FROM agent_runs WHERE session_id = ?", (session_id,))
        cur = con.execute("DELETE FROM agent_sessions WHERE id = ?", (session_id,))
    return cur.rowcount > 0


def prune(max_sessions: int = 200, max_messages_per_session: int = 400) -> int:
    """滚动清理：只保留最近 max_sessions 个会话，并裁掉单会话超限的旧消息。"""
    removed = 0
    with db() as con:
        stale = con.execute(
            "SELECT id FROM agent_sessions ORDER BY updated_at DESC, rowid DESC LIMIT -1 OFFSET ?",
            (max(1, max_sessions),),
        ).fetchall()
        for row in stale:
            sid = row["id"]
            con.execute("DELETE FROM agent_messages WHERE session_id = ?", (sid,))
            con.execute("DELETE FROM agent_runs WHERE session_id = ?", (sid,))
            con.execute("DELETE FROM agent_sessions WHERE id = ?", (sid,))
            removed += 1
        if max_messages_per_session > 0:
            overflow = con.execute(
                "SELECT DISTINCT session_id FROM agent_messages"
                " GROUP BY session_id HAVING count(*) > ?",
                (max_messages_per_session,),
            ).fetchall()
            for row in overflow:
                sid = row["session_id"]
                con.execute(
                    "DELETE FROM agent_messages WHERE id IN ("
                    " SELECT id FROM agent_messages WHERE session_id = ?"
                    " ORDER BY created_at ASC, rowid ASC LIMIT ?)",
                    (sid, con.execute("SELECT count(*) n FROM agent_messages"
                                      " WHERE session_id = ?", (sid,)).fetchone()["n"]
                     - max_messages_per_session),
                )
    return removed
