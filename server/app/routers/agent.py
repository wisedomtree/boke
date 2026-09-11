"""AI Agent 接口：非流式断言 + SSE 流式（工具调用/来源/增量/done 事件）+ 写回审批占位。

SSE 事件序列（与前端 normalizeStream 契约一致）：plan_start → tool_call* → sources → delta* → done。
"""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..ai import agent_service
from ..models.schemas import AgentAnswer, AgentRequest
from ..auth import require_author

router = APIRouter(prefix="/api/agent", tags=["agent"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.agent")


@router.post("/ask", response_model=AgentAnswer)
def ask(req: AgentRequest):
    ans = agent_service.run(req.query, req.scope, req.mode or "balanced", req.skill)
    logger.info("agent_ask",
                extra={"extra": {"q": req.query[:80], "scope": req.scope, "mode": req.mode,
                                 "skill": req.skill, "sources": len(ans.sources),
                                 "tokens": ans.token_usage}})
    return ans


@router.post("/ask/stream")
def ask_stream(req: AgentRequest):
    async def gen():
        async for ev in agent_service.stream(req.query, req.scope, req.mode or "balanced",
                                             req.skill):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


class ApproveReq(BaseModel):
    thread_id: str = ""
    approve: bool = True


@router.post("/ask/approve")
def approve(_: ApproveReq):
    """写回审批（HITL）续跑占位：需在 BOKE_AGENT_HITL=true 且前端审批面板对接后启用。"""
    raise HTTPException(501, "写回审批(HITL)尚未启用：请开启 BOKE_AGENT_HITL 并接入前端审批面板")