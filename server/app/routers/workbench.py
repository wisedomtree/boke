"""工作台接口（作者专属）：GitHub 趋势/仓库、网页正文、外部内容问答、记录草稿。

所有端点都要求作者身份；外部内容只读使用，写回仅限“保存为记录草稿”。
"""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import require_author
from ..config import settings
from ..knowledge import workbench_service as svc

router = APIRouter(prefix="/api/workbench", tags=["workbench"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.workbench")


@router.get("/trending")
def trending(language: str = "",
             since: Literal["daily", "weekly", "monthly"] = "daily",
             limit: int = 20):
    try:
        return svc.github_trending(language=language, since=since, limit=limit)
    except svc.WorkbenchError as e:
        raise HTTPException(502, str(e)) from e


@router.get("/repo")
def repo(full_name: str):
    try:
        return svc.github_repo(full_name)
    except svc.WorkbenchError as e:
        raise HTTPException(502, str(e)) from e


class PageIn(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


@router.post("/page")
def page(body: PageIn):
    try:
        return svc.fetch_page(body.url)
    except svc.WorkbenchError as e:
        raise HTTPException(400, str(e)) from e


class ContextIn(BaseModel):
    url: str = ""
    title: str = ""
    text: str = ""
    fetched_at: str = ""


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    context: ContextIn | None = None


@router.post("/ask")
def ask(body: AskIn):
    try:
        return svc.ask(body.question, body.context.model_dump() if body.context else None)
    except svc.WorkbenchError as e:
        raise HTTPException(400, str(e)) from e


class DraftIn(BaseModel):
    title: str = ""
    content: str = Field(min_length=1)
    source_url: str = ""
    fetched_at: str = ""


# ---- 例行简报（P2-6）：只读缓存产物；生成默认关闭，手动触发仅供作者调试 ----

@router.get("/briefings")
def briefings(limit: int = 14) -> dict:
    return {"items": svc.list_briefings(limit=limit),
            "enabled": bool(settings.workbench_briefing_enabled),
            "time": settings.workbench_briefing_time}


@router.get("/briefings/{day}")
def briefing(day: str) -> dict:
    data = svc.read_briefing(day)
    if data is None:
        raise HTTPException(404, "该日期暂无简报")
    return data


@router.post("/briefings/{day}/run")
def run_briefing(day: str) -> dict:
    try:
        return svc.generate_briefing(day, language=settings.workbench_briefing_language)
    except svc.WorkbenchError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/draft")
def draft(body: DraftIn):
    try:
        item = svc.save_draft(body.title, body.content, body.source_url, body.fetched_at)
    except svc.WorkbenchError as e:
        raise HTTPException(400, str(e)) from e
    logger.info("workbench_draft_saved", extra={"extra": {"id": item["id"], "path": item["path"]}})
    return item
