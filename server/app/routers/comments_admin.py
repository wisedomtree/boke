"""评论管理路由（作者专属）：审核队列 / 批量操作 / 屏蔽词 / 待审计数。

统一评论管理后台的唯一后端入口（设计 §4.8）；路由整体挂 require_author。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from ..auth import require_author
from ..knowledge import interaction_service

router = APIRouter(prefix="/api/admin", tags=["comments-admin"],
                   dependencies=[Depends(require_author)])


class ModerateIn(BaseModel):
    action: str = Field(description="approve|reject|hide|restore|delete")
    note: str = Field(default="", max_length=200)


class BulkIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    action: str
    note: str = Field(default="", max_length=200)


class WordIn(BaseModel):
    word: str = Field(min_length=1, max_length=60)
    action: str = "flag"
    note: str = Field(default="", max_length=200)


# ---------- 审核队列 ----------

@router.get("/comments")
def list_comments(status: str | None = None, flagged: bool | None = None,
                  post_id: str | None = None, q: str | None = None,
                  page: int = 1, page_size: int = 20) -> dict:
    return interaction_service.admin_list_comments(status, flagged, post_id, q, page, page_size)


@router.get("/comments/stats")
def stats() -> dict:
    return interaction_service.comment_stats()


@router.post("/comments/bulk-moderate")
def bulk_moderate(body: BulkIn, author: dict = Depends(require_author)) -> dict:
    return interaction_service.bulk_moderate(body.ids, author, body.action, body.note)


@router.post("/comments/{cid}/moderate")
def moderate(cid: str, body: ModerateIn, author: dict = Depends(require_author)) -> dict:
    return interaction_service.moderate(cid, author, body.action, body.note)


# ---------- 屏蔽词 ----------

@router.get("/banned-words")
def list_words() -> list[dict]:
    return interaction_service.list_banned_words()


@router.post("/banned-words", status_code=201)
def add_word(body: WordIn) -> dict:
    return interaction_service.add_banned_word(body.word, body.action, body.note)


@router.put("/banned-words/{wid}")
def update_word(wid: str, body: WordIn) -> dict:
    return interaction_service.update_banned_word(wid, body.word, body.action, body.note)


@router.delete("/banned-words/{wid}", status_code=204)
def delete_word(wid: str) -> Response:
    interaction_service.delete_banned_word(wid)
    return Response(status_code=204)