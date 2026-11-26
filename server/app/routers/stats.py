"""访问统计路由：埋点上报（公开、静默）与看板聚合（作者专属）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ..auth import current_user, require_author
from ..knowledge import stats_service
from ..security import client_ip, session_id, visitor_id

router = APIRouter(prefix="/api", tags=["stats"])


class TrackIn(BaseModel):
    page: str = Field(default="", max_length=40)
    post_id: str | None = None
    referrer: str = Field(default="", max_length=500)


@router.post("/track/view")
def track_view(body: TrackIn, request: Request,
               user: dict | None = Depends(current_user)) -> dict:
    """访问上报：匿名可调、永不抛错（失败静默，不阻塞浏览）。"""
    stats_service.track(
        page=body.page, post_id=body.post_id,
        user_id=user["id"] if user else None,
        visitor_id=visitor_id(request), session_id=session_id(request),
        ip=client_ip(request), ua=request.headers.get("user-agent", ""),
        referrer=body.referrer or request.headers.get("referer", ""))
    return {"ok": True}


@router.get("/stats/public")
def public_overview() -> dict:
    """访客可读的最小概览（仅总量数字，不含来源/明细）。"""
    return stats_service.public_overview()


@router.get("/stats/overview")
def overview(_author: dict = Depends(require_author)) -> dict:
    return stats_service.overview()


@router.get("/stats/trend")
def trend(days: int = 30, _author: dict = Depends(require_author)) -> dict:
    return stats_service.trend(days)


@router.get("/stats/top-posts")
def top_posts(limit: int = 10, _author: dict = Depends(require_author)) -> dict:
    return stats_service.top_posts(limit)


@router.get("/stats/post-views")
def post_views(ids: str = "", _author: dict = Depends(require_author)) -> dict:
    """按文章 ID 精确取阅读数（作者专属）：Recent 预览用，未上榜文章也返回真实 0。"""
    return stats_service.post_views(ids.split(",") if ids else [])


@router.get("/stats/sources")
def sources(limit: int = 10, _author: dict = Depends(require_author)) -> dict:
    return stats_service.sources(limit)


@router.get("/stats/devices")
def devices(_author: dict = Depends(require_author)) -> dict:
    return stats_service.devices()


@router.get("/stats/activity/range")
def activity_range(months: int = 12, author: dict = Depends(require_author)) -> dict:
    """近 N 个月逐日活跃（ADR-65）：详情态热力图 + 连续天数，一次请求返回。

    与 /stats/activity 同源；months 夹取在 1~24，避免误传导致全表扫描。
    """
    return stats_service.author_activity_range(author["id"], months)


@router.get("/stats/activity")
def activity(month: str | None = None, author: dict = Depends(require_author)) -> dict:
    """作者个人活跃度（第48轮）：按天返回「发文数 + 本人登录数」，供侧栏活跃度组件。

    month 形如 2026-11；缺省/非法时回落到当月。只看本人：登录数来自 sessions.user_id。
    """
    return stats_service.author_activity(author["id"], month)