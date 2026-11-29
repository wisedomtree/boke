"""开放 API 路由：作者管理访问凭据 + 第三方只读访问（ADR-98）。

前缀分工：
- `/api/open/keys` —— 会话鉴权（仅作者），创建/列出/撤销 Key；
- `/api/open/v1/*` —— API Key 鉴权，只读、仅公开内容，默认关闭。
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import open_api
from ..auth import require_author
from ..knowledge import markdown_util, personal_service, search_service

# 作者管理：Key 的完整生命周期（明文只在创建响应中出现一次）
router = APIRouter(prefix="/api/open", tags=["open-api"])

# 第三方只读接口：每个端点单独注入鉴权依赖，便于按 Key 的 scopes 做细粒度校验
public_router = APIRouter(prefix="/api/open/v1", tags=["open-api"])


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40, description="给人看的备注名")
    scopes: list[str] = Field(default_factory=lambda: ["blog"],
                              description="blog|public；两者都只读公开内容")


@router.get("/keys")
def list_keys(_author=Depends(require_author)) -> dict:
    return open_api.list_keys()


@router.post("/keys")
def create_key(body: KeyCreate, _author=Depends(require_author)) -> dict:
    raw, item = open_api.create_key(body.name, body.scopes)
    # 明文仅回显这一次；前端必须提示作者立即保存
    return {"key": raw, "item": item}


@router.delete("/keys/{key_id}")
def revoke_key(key_id: str, _author=Depends(require_author)) -> dict:
    return {"item": open_api.revoke_key(key_id)}


def _assert_scope(key: dict, scope: str) -> None:
    """Key 的 scopes 必须覆盖请求范围；public 视为公开内容全集。"""
    scopes = set(key.get("scopes") or [])
    if scope not in scopes and "public" not in scopes:
        raise HTTPException(403, "该 Key 无权访问此范围")


@public_router.get("/health")
def health(key: dict = Depends(open_api.require_api_key)) -> dict:
    """存活探针：能到这里说明开关已启用且 Key 有效。"""
    return {"status": "ok", "service": "boke-open-api",
            "scope": key.get("scopes", []), "time": time.strftime("%Y-%m-%dT%H:%M:%S")}


@public_router.get("/search")
def search(q: str = Query(min_length=1, max_length=200, description="关键词"),
           scope: str = Query(default="blog", description="blog|public（只读公开内容）"),
           top_k: int | None = Query(default=None, ge=1, le=20),
           key: dict = Depends(open_api.require_api_key)) -> dict:
    if scope not in open_api.ALLOWED_SCOPES:
        raise HTTPException(403, "开放 API 仅支持 blog/public 只读范围")
    _assert_scope(key, scope)
    # rewrite=False：外部调用保持确定性、零额外 token 成本；
    # public_only=True：只检索个人层公开条目，私域文档与 LLMwiki 一律不参与。
    return search_service.unified_search(q, scope="personal", top_k=top_k,
                                         rewrite=False, public_only=True)


@public_router.get("/documents/{doc_id}")
def get_document(doc_id: str, key: dict = Depends(open_api.require_api_key)) -> dict:
    _assert_scope(key, "blog")
    d = personal_service.get_doc(doc_id)
    if not d or not d.public:
        raise HTTPException(404, "文章不存在或未公开")
    body = d.body
    return {
        "id": d.id, "title": d.title, "content": body,
        "content_type": d.content_type, "tags": d.tags, "category": d.category,
        "created_at": d.created_at, "updated_at": d.updated_at,
        "word_count": markdown_util.word_count(body),
        "read_minutes": markdown_util.read_minutes(body),
        "source": d.source_ref(),
    }
