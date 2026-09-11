"""统一检索接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..knowledge import search_service
from ..models.schemas import SearchResp
from ..auth import current_user, scope_guard

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchResp)
def search(q: str, scope: str = "unified",
           mode: str = Query(default=None, description="fast|balanced|quality"),
           top_k: int | None = None,
           user: dict | None = Depends(current_user)):
    scope = scope_guard(user, scope)  # 博客公开检索放行；知识库私域检索需登录
    res = search_service.unified_search(q, scope=scope, mode=mode, top_k=top_k)
    return res