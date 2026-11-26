"""记忆 API（P1 记忆 v1）：审批队列 / 检索 / 档案块 / 抽取 / 巩固。

全部为作者接口：记忆属于个人模型，读者不应读取。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import require_author
from ..knowledge import memory_service as mem

router = APIRouter(prefix="/api/memory", tags=["memory"],
                   dependencies=[Depends(require_author)])


class MemoryAddReq(BaseModel):
    type: str = Field(..., pattern="^(fact|preference|decision|procedure|insight|question)$")
    statement: str = Field(..., min_length=1, max_length=240)
    detail: str = ""
    scope: str = "personal"
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_ref: str = "manual"
    tags: list[str] = []
    domain: str = ""


class ExtractReq(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)
    source_ref: str = "manual"
    scope: str = "personal"


@router.get("/status")
def memory_status():
    return mem.status()


@router.get("/items")
def list_items(status: str | None = None, type: str | None = None,
               scope: str | None = None, limit: int = 200):
    return mem.list_items(status=status, type_=type, scope=scope, limit=limit)


@router.get("/pending")
def list_pending(limit: int = 100):
    """审批队列：只有 fact 会进来（其余类型自动生效）。"""
    return mem.pending(limit=limit)


@router.post("/items")
def add_item(body: MemoryAddReq):
    try:
        return mem.add(body.type, body.statement, scope=body.scope, detail=body.detail,
                       confidence=body.confidence, source_ref=body.source_ref,
                       tags=body.tags, domain=body.domain, actor="author")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/items/{memory_id}/approve")
def approve_item(memory_id: str):
    r = mem.approve(memory_id)
    if r is None:
        raise HTTPException(404, "记忆不存在")
    return r


@router.post("/items/{memory_id}/reject")
def reject_item(memory_id: str):
    r = mem.reject(memory_id)
    if r is None:
        raise HTTPException(404, "记忆不存在")
    return r


@router.post("/items/{memory_id}/invalidate")
def invalidate_item(memory_id: str, reason: str = ""):
    r = mem.invalidate(memory_id, reason=reason)
    if r is None:
        raise HTTPException(404, "记忆不存在")
    return r


@router.get("/items/{memory_id}/history")
def item_history(memory_id: str, limit: int = 50):
    return mem.history(memory_id, limit=limit)


@router.get("/recall")
def recall(q: str, scope: str = "personal", top_k: int = 5):
    return mem.recall(q, scope=scope, top_k=top_k)


@router.post("/extract")
def extract(body: ExtractReq):
    return mem.extract_from_text(body.text, source_ref=body.source_ref, scope=body.scope)


@router.get("/profile")
def profile():
    return {"block": mem.build_profile_block(), "status": mem.status()}


@router.post("/consolidate")
def consolidate():
    return mem.consolidate()


@router.post("/rebuild")
def rebuild():
    """从 Markdown 事实源重建 SQLite 派生索引（手工改 md 后可用）。"""
    return mem.rebuild_from_markdown()
