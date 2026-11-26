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