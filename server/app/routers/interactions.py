"""互动路由：评论 / 回复 / 点赞 / 互动概览（博客前台，读者与访客可用）。

路由薄：参数校验与 actor 解析在此，领域逻辑全部委托 interaction_service。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..auth import current_user, require_auth
from ..knowledge import interaction_service
from ..security import client_ip, visitor_id

router = APIRouter(prefix="/api", tags=["interactions"])


class CommentIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    parent_id: str | None = None


def _actor(request: Request, user: dict | None) -> tuple[str | None, str | None]:
    """(actor_key, user_id)：登录用 u:<uid>，访客用 v:<vid>；无标识则 None。"""
    if user:
        return f"u:{user['id']}", user["id"]
    vid = visitor_id(request)
    return (f"v:{vid}", None) if vid else (None, None)


# ---------- 评论 ----------

@router.get("/posts/{post_id}/comments")
def list_comments(post_id: str, page: int = 1, page_size: int = 20, sort: str = "new",
                  user: dict | None = Depends(current_user)) -> dict:
    return interaction_service.list_comments(post_id, user["id"] if user else None,
                                             page, page_size, sort)


@router.get("/comments/{root_id}/replies")
def list_replies(root_id: str, page: int = 1, page_size: int = 20,
                 user: dict | None = Depends(current_user)) -> dict:
    return interaction_service.list_replies(root_id, user["id"] if user else None, page, page_size)


@router.post("/posts/{post_id}/comments", status_code=201)
def create_comment(post_id: str, body: CommentIn, request: Request,
                   user: dict = Depends(require_auth)) -> dict:
    return interaction_service.create_comment(post_id, user, body.content, body.parent_id,
                                              ip=client_ip(request))


@router.put("/comments/{cid}")
def edit_comment(cid: str, body: CommentIn,
                 user: dict = Depends(require_auth)) -> dict:
    return interaction_service.edit_comment(cid, user, body.content)


@router.delete("/comments/{cid}", status_code=204)
def delete_comment(cid: str, user: dict = Depends(require_auth)) -> Response:
    interaction_service.delete_comment(cid, user)
    return Response(status_code=204)


@router.get("/comments/mine")
def my_comments(page: int = 1, page_size: int = 20,
                user: dict = Depends(require_auth)) -> dict:
    return interaction_service.list_my_comments(user["id"], page, page_size)


# ---------- 点赞（访客可参与） ----------

@router.post("/posts/{post_id}/like")
def like(post_id: str, request: Request, user: dict | None = Depends(current_user)) -> dict:
    actor, uid = _actor(request, user)
    if not actor:
        raise HTTPException(400, "缺少访客标识")
    return interaction_service.like(post_id, actor, uid, ip=client_ip(request))


@router.delete("/posts/{post_id}/like")
def unlike(post_id: str, request: Request, user: dict | None = Depends(current_user)) -> dict:
    actor, _ = _actor(request, user)
    if not actor:
        raise HTTPException(400, "缺少访客标识")
    return interaction_service.unlike(post_id, actor)


# ---------- 互动概览 ----------

@router.get("/posts/interactions")
def interactions_batch(request: Request, ids: str = "",
                       user: dict | None = Depends(current_user)) -> dict:
    actor, _ = _actor(request, user)
    id_list = [i.strip() for i in ids.split(",") if i.strip()]
    return interaction_service.interactions_batch(id_list, actor)


@router.get("/posts/{post_id}/interactions")
def interactions(post_id: str, request: Request,
                 user: dict | None = Depends(current_user)) -> dict:
    actor, _ = _actor(request, user)
    return interaction_service.interactions(post_id, actor)