"""AI Agent 接口：非流式断言 + SSE 流式（工具调用/来源/增量/done 事件）+ 写回审批占位。

SSE 事件序列（与前端 normalizeStream 契约一致）：plan_start → tool_call* → sources → delta* → done。
"""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..ai import agent_service, session_store
from ..models.schemas import AgentAnswer, AgentRequest
from ..auth import require_author
from .. import runtime_settings

router = APIRouter(prefix="/api/agent", tags=["agent"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.agent")


def _extract_memory(text: str, source_ref: str) -> None:
    """对话输入落记忆候选：只抽第一人称明确语句；fact 进审批队列，偏好自动生效。"""
    try:
        from ..knowledge import memory_service
        memory_service.extract_from_text(text, source_ref=source_ref)
    except Exception as e:  # noqa: BLE001 记忆失败不影响对话
        logger.warning("对话记忆抽取失败：%s", e)


@router.post("/ask", response_model=AgentAnswer)
def ask(req: AgentRequest):
    ans = agent_service.run(req.query, req.scope, req.mode or "balanced", req.skill,
                            req.capabilities, req.session_id)
    _extract_memory(req.query, "agent:ask")
    logger.info("agent_ask",
                extra={"extra": {"q": req.query[:80], "scope": req.scope, "mode": req.mode,
                                 "skill": req.skill, "sources": len(ans.sources),
                                 "tokens": ans.token_usage}})
    return ans


@router.post("/ask/stream")
def ask_stream(req: AgentRequest):
    async def gen():
        _extract_memory(req.query, "agent:stream")
        async for ev in agent_service.stream(req.query, req.scope, req.mode or "balanced",
                                             req.skill, req.capabilities, req.session_id):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


# ---- 服务端会话（v2.0 P0）：列表 / 详情 / 删除；前端历史面板与回放使用 ----

@router.get("/sessions")
def list_sessions(limit: int = 20, offset: int = 0) -> dict:
    return session_store.list_sessions(limit=limit, offset=offset)


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    detail = session_store.get_session(session_id)
    if detail is None:
        raise HTTPException(404, "会话不存在")
    return detail


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    return {"removed": session_store.delete_session(session_id)}


# ---- Agent 观测（第96轮）：状态 / 运行记录 / 活动日志 / 反馈，供工作台面板与后续调优 ----

def _json_load(raw, fallback):
    try:
        return json.loads(raw) if raw else fallback
    except Exception:  # noqa: BLE001 历史脏数据不阻塞面板
        return fallback


def _pct(values: list[int], q: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


@router.get("/architecture")
def get_architecture() -> dict:
    """架构现状（技术文档式）：七层职责 + 落地状态 + 处理流程 + 安全设计 + 兜底策略。

    数量与开关由后端实时探测，前端只渲染；未实现项显式标 planned。
    """
    from ..ai import architecture
    return architecture.snapshot()


@router.get("/overview")
def overview(days: int = 7) -> dict:
    """Agent 现状与运行质量汇总：能力清单 + 近 N 天运行指标 + 反馈统计。

    一次请求返回面板首屏所需全部数据，避免前端串行拼装多个接口。
    """
    from datetime import datetime, timedelta

    from ..db.database import db
    from ..ai import skills
    days = max(1, min(int(days), 90))
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    caps = agent_service.capabilities()
    with db() as con:
        total_sessions = con.execute("SELECT count(*) n FROM agent_sessions").fetchone()["n"]
        rows = con.execute(
            "SELECT status, skill, trust, degraded_reason, token_usage, tool_calls,"
            " source_count, duration_ms, created_at, query FROM agent_runs WHERE created_at >= ?"
            " ORDER BY created_at DESC", (since,)).fetchall()
        fb = con.execute(
            "SELECT useful, count(*) n FROM agent_feedback WHERE created_at >= ?"
            " GROUP BY useful", (since,)).fetchall()
        act = con.execute(
            "SELECT kind, count(*) n FROM agent_activity_log WHERE ts >= ? GROUP BY kind",
            (since,)).fetchall()
        try:
            mem = con.execute(
                "SELECT status, count(*) n FROM memory_item GROUP BY status").fetchall()
        except Exception:  # noqa: BLE001 旧库未迁移
            mem = []
        try:
            meta = con.execute(
                "SELECT version, status, finished_at FROM index_meta"
                " ORDER BY version DESC LIMIT 1").fetchone()
            chunk_kinds = {r["kind"]: int(r["n"]) for r in con.execute(
                "SELECT kind, count(*) n FROM chunks GROUP BY kind")}
            rebuild_failed = int(con.execute(
                "SELECT count(*) n FROM rebuild_logs WHERE status='error'").fetchone()["n"])
        except Exception:  # noqa: BLE001
            meta, chunk_kinds, rebuild_failed = None, {}, 0
        try:
            guard = con.execute(
                "SELECT source, rule, sum(count) n FROM guardrail_hits WHERE day >= ?"
                " GROUP BY source, rule ORDER BY n DESC", (since[:10],)).fetchall()
        except Exception:  # noqa: BLE001
            guard = []
        try:
            access = con.execute(
                "SELECT path, status, sum(count) n FROM access_counters WHERE day >= ?"
                " GROUP BY path, status", (since[:10],)).fetchall()
        except Exception:  # noqa: BLE001
            access = []

    durations = [int(r["duration_ms"]) for r in rows if r["duration_ms"] is not None]
    tokens_in = tokens_out = source_total = 0
    tools: dict[str, int] = {}
    skill_use: dict[str, int] = {}
    degraded_reasons: dict[str, int] = {}
    status_count = {"ok": 0, "degraded": 0, "failed": 0, "running": 0}
    for r in rows:
        status_count[r["status"]] = status_count.get(r["status"], 0) + 1
        usage = _json_load(r["token_usage"], {})
        tokens_in += int(usage.get("prompt_tokens") or usage.get("in") or usage.get("input") or 0)
        tokens_out += int(usage.get("completion_tokens") or usage.get("out")
                          or usage.get("output") or 0)
        source_total += int(r["source_count"] or 0)
        for name in (_json_load(r["tool_calls"], []) or []):
            tools[str(name)] = tools.get(str(name), 0) + 1
        sk = r["skill"] or "auto"
        skill_use[sk] = skill_use.get(sk, 0) + 1
        if r["degraded_reason"]:
            degraded_reasons[r["degraded_reason"]] = \
                degraded_reasons.get(r["degraded_reason"], 0) + 1
    feedback = {"useful": 0, "useless": 0}
    for row in fb:
        feedback["useful" if row["useful"] else "useless"] = int(row["n"])

    # 7/14 日趋势：按天聚合，末位为今天；无数据的日期不补零（避免误导）
    trend_map: dict[str, dict] = {}
    for r in rows:
        day = (r["created_at"] or "")[:10]
        if not day:
            continue
        b = trend_map.setdefault(day, {"day": day, "runs": 0, "degraded": 0,
                                       "failed": 0, "tokens": 0, "_d": []})
        b["runs"] += 1
        if r["status"] == "degraded":
            b["degraded"] += 1
        elif r["status"] == "failed":
            b["failed"] += 1
        u = _json_load(r["token_usage"], {})
        b["tokens"] += int(u.get("total_tokens") or 0)
        if r["duration_ms"] is not None:
            b["_d"].append(int(r["duration_ms"]))
    trend = []
    for day in sorted(trend_map)[-14:]:
        b = trend_map[day]
        b["p95"] = _pct(b.pop("_d"), 0.95)
        trend.append(b)

    memory = {"pending": 0, "active": 0, "invalidated": 0, "archived": 0, "rejected": 0}
    for row in mem:
        memory[row["status"]] = int(row["n"])
    index = {
        "version": int(meta["version"]) if meta else 0,
        "status": (meta["status"] if meta else "idle"),
        "updated_at": (meta["finished_at"] if meta else None),
        "chunks": chunk_kinds,
        "chunk_total": int(sum(chunk_kinds.values())),
        "rebuild_failed": rebuild_failed,
    }

    eval_state = None
    try:
        from ..knowledge.evaluator import gate
        base = gate.load_baseline()
        if base:
            eval_state = {"has_baseline": True, **base}
        else:
            eval_state = {"has_baseline": False, "metric": gate.DEFAULT_METRIC,
                          "tolerance": gate.DEFAULT_TOLERANCE}
    except Exception:  # noqa: BLE001 评估模块不可用不应阻塞面板
        eval_state = {"has_baseline": False, "error": "评估模块不可用"}

    from ..ai import architecture, prompts
    from ..config import settings
    table_counts = architecture.counts()
    try:
        db_bytes = settings.sqlite_path.stat().st_size
    except OSError:
        db_bytes = 0
    storage = {
        "db_bytes": int(db_bytes),
        "tables": {k: table_counts.get(k, 0) for k in (
            "agent_sessions", "agent_messages", "agent_runs", "agent_feedback",
            "agent_activity_log", "memory_item", "chunks", "documents")},
        "trash": table_counts.get("doc_trash", 0),
    }

    access_total = {"2xx": 0, "4xx": 0, "5xx": 0}
    access_paths: dict[str, int] = {}
    for row in access:
        n = int(row["n"])
        cls = f"{int(row['status']) // 100}xx"
        access_total[cls] = access_total.get(cls, 0) + n
        access_paths[row["path"]] = access_paths.get(row["path"], 0) + n
    access_state = {
        "total": sum(access_total.values()),
        "by_status": access_total,
        "top_paths": sorted(({"path": k, "count": v} for k, v in access_paths.items()),
                            key=lambda x: -x["count"])[:6],
    }

    return {
        "window_days": days,
        "since": since,
        "capabilities": caps,
        # 与设置页同源：面板只做展示，不重复定义技能/工具
        "skills": caps.get("skills", []),
        "tools": caps.get("tools", []),
        "skill_tools": [
            {"skill": sid, "writable": bool(skills.WRITABLE.get(sid)),
             "tools": list(skills.SKILL_TOOLS.get(sid, []))}
            for sid in skills.SKILLS
        ],
        "prompts": prompts.registry.list(),
        "trend": trend,
        "memory": memory,
        "index": index,
        "eval": eval_state,
        "storage": storage,
        "guardrails": sorted(
            ({"source": r["source"], "rule": r["rule"], "count": int(r["n"])}
             for r in guard), key=lambda x: -x["count"])[:10],
        "access": access_state,
        "budgets": {
            "max_steps": int(runtime_settings.get("agent_max_steps") or 0),
            "max_tokens": int(runtime_settings.get("agent_max_tokens") or 0),
            "write_policy": skills.write_policy(),
            "allow_write": bool(runtime_settings.get("agent_allow_write")),
            "memory_enabled": bool(runtime_settings.get("agent_memory_enabled")),
            "context_enabled": bool(runtime_settings.get("agent_context_enabled")),
        },
        "stats": {
            "sessions": int(total_sessions),
            "runs": len(rows),
            "status": status_count,
            "degraded_rate": round(status_count.get("degraded", 0) / len(rows), 3) if rows else 0,
            "latency_ms_avg": round(sum(durations) / len(durations)) if durations else None,
            "latency_ms_p95": _pct(durations, 0.95),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "sources": source_total,
            "feedback": feedback,
        },
        "top_tools": sorted(({"name": k, "count": v} for k, v in tools.items()),
                            key=lambda x: -x["count"])[:8],
        "skill_use": sorted(({"skill": k, "count": v} for k, v in skill_use.items()),
                            key=lambda x: -x["count"]),
        "degraded_reasons": sorted(
            ({"reason": k, "count": v} for k, v in degraded_reasons.items()),
            key=lambda x: -x["count"])[:5],
        "activity": {r["kind"]: int(r["n"]) for r in act},
        "last_run": ({"query": (rows[0]["query"] or "")[:120], "status": rows[0]["status"],
                      "skill": rows[0]["skill"] or "", "at": rows[0]["created_at"]}
                     if rows else None),
    }


@router.get("/runs")
def list_runs(limit: int = 20, offset: int = 0, status: str = "", skill: str = "",
              days: int = 30) -> dict:
    """运行记录分页（倒序）；点击行查看详情，用于定位失败/降级原因。"""
    from datetime import datetime, timedelta

    from ..db.database import db
    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))
    since = (datetime.now() - timedelta(days=max(1, min(int(days), 365)))).isoformat(timespec="seconds")
    where = ["created_at >= ?"]
    args: list = [since]
    if status:
        where.append("status = ?")
        args.append(status)
    if skill:
        where.append("skill = ?")
        args.append(skill)
    clause = " WHERE " + " AND ".join(where)
    with db() as con:
        total = con.execute(f"SELECT count(*) n FROM agent_runs{clause}", args).fetchone()["n"]
        rows = con.execute(
            f"SELECT * FROM agent_runs{clause} ORDER BY created_at DESC, rowid DESC"
            " LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["token_usage"] = _json_load(d.get("token_usage"), {})
        d["tool_calls"] = _json_load(d.get("tool_calls"), [])
        items.append(d)
    return {"items": items, "total": int(total), "limit": limit, "offset": offset}


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    """单次运行详情：运行行 + 所属会话的消息回放（最多 50 条）。"""
    from ..db.database import db
    with db() as con:
        row = con.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "运行记录不存在")
        run = dict(row)
        run["token_usage"] = _json_load(run.get("token_usage"), {})
        run["tool_calls"] = _json_load(run.get("tool_calls"), [])
        messages = []
        if run.get("session_id"):
            msgs = con.execute(
                "SELECT role, content, run_id, trust, sources, created_at FROM agent_messages"
                " WHERE session_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 50",
                (run["session_id"],)).fetchall()
            for m in msgs:
                d = dict(m)
                d["sources"] = _json_load(d.get("sources"), [])
                messages.append(d)
        steps = session_store.get_run_steps(run_id)
    return {"run": run, "messages": messages, "steps": steps}


@router.get("/activity")
def list_activity(kind: str = "", status: str = "", days: int = 7,
                  limit: int = 50, offset: int = 0) -> dict:
    """人类可读活动日志（与技术明细分层）：按时间倒序分页。"""
    from datetime import datetime, timedelta

    from ..ai import activity_log
    since = (datetime.now() - timedelta(days=max(1, min(int(days), 365)))).isoformat(timespec="seconds")
    return activity_log.list_logs(kind=kind or None, status=status or None,
                                  since=since, limit=limit, offset=offset)


class FeedbackReq(BaseModel):
    useful: bool
    note: str = ""


@router.post("/runs/{run_id}/feedback")
def submit_feedback(run_id: str, req: FeedbackReq) -> dict:
    """人工反馈（有用/无用 + 备注）：作为后续 Prompt / 检索 / 技能调优的数据支撑。"""
    import uuid
    from datetime import datetime

    from ..db.database import db
    with db() as con:
        if con.execute("SELECT 1 FROM agent_runs WHERE id = ?", (run_id,)).fetchone() is None:
            raise HTTPException(404, "运行记录不存在")
        con.execute(
            "INSERT INTO agent_feedback (id, run_id, useful, note, created_at)"
            " VALUES (?,?,?,?,?)",
            (uuid.uuid4().hex, run_id, 1 if req.useful else 0,
             (req.note or "")[:300] or None, datetime.now().isoformat(timespec="seconds")))
    return {"ok": True, "run_id": run_id, "useful": bool(req.useful)}


class ApproveReq(BaseModel):
    name: str = ""
    params: dict = {}
    approve: bool = True
    thread_id: str = ""  # 兼容旧调用方，本实现按「工具 + 参数」显式执行


@router.post("/ask/approve")
def approve(req: ApproveReq):
    """确认/拒绝 confirm 策略下的写操作：拒绝即无副作用；确认才真正执行。"""
    from .. import runtime_settings
    from ..ai import activity_log, skills, wiki_ops

    if not req.name:
        raise HTTPException(400, "缺少待确认的写操作")
    if req.name not in skills.WRITE_TOOLS:
        raise HTTPException(400, "该工具不是写操作，无需确认")
    if not req.approve:
        return {"ok": True, "applied": False, "message": "已拒绝，未做任何修改"}
    if not runtime_settings.get("agent_allow_write"):
        raise HTTPException(403, "Agent 写回总闸未开启")
    if skills.write_policy() == "blocked":
        raise HTTPException(403, "写策略为 blocked，禁止写回")

    source_type = str(req.params.get("source_type") or "")
    if source_type not in ("record", "collect"):
        raise HTTPException(400, "source_type 必须是 record 或 collect")
    fn = (wiki_ops.ingest_into_wiki if req.name == "kb_ingest_into_wiki"
          else wiki_ops.evict_from_wiki)
    r = fn(source_type, id=str(req.params.get("id") or ""),
           path=str(req.params.get("path") or ""))
    if not r.get("ok"):
        raise HTTPException(400, r.get("message") or "写操作失败")
    activity_log.record(
        "write", f"已确认执行 {'入库' if 'ingest' in req.name else '移出'}（{source_type}）",
        detail=str(r.get("message") or ""), status="ok",
        refs={"tool": req.name, "params": {k: req.params.get(k) for k in
                                           ("source_type", "id", "path")}})
    return {**r, "applied": True}