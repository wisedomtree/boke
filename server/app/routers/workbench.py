"""工作台接口（作者专属）：GitHub 趋势/仓库、网页正文、外部内容问答、记录草稿。

所有端点都要求作者身份；外部内容只读使用，写回仅限“保存为记录草稿”。
"""
from __future__ import annotations

import logging
import re
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import runtime_settings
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


# ---- 工作台个人化（ADR-102）：左栏固定顺序 / 桌面图标与壁纸 / 网页收藏 ----
# 只保存「用户偏好」，不保存会话布局（面板开合与宽度仍留在浏览器本地）；
# 因此同一账号在不同设备上共享收藏与桌面摆放，但不会互相顶掉正在用的面板。

# 与前端 PANEL_IDS 对齐：pin 只允许应用面板（预置面板始终是「运行中」才出现在左栏）
APP_PANEL_IDS = ("trending", "web", "briefing", "agent")
ALL_PANEL_IDS = (*APP_PANEL_IDS, "chat", "draft")
_ICON_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
_DESKTOP_KEY_RE = re.compile(r"^(panel:(?:%s)|fav:[A-Za-z0-9_-]{1,40})$" % "|".join(ALL_PANEL_IDS))
_MAX_DESKTOP = 64
_MAX_FAVORITES = 40


class FavoriteIn(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=2000)
    icon: str = Field(default="link", max_length=32)


class DesktopIconIn(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    x: int = Field(ge=0, le=24)
    y: int = Field(ge=0, le=60)


class AppStyleIn(BaseModel):
    title: str = Field(default="", max_length=40)
    icon: str = Field(default="", max_length=32)


class WallpaperIn(BaseModel):
    kind: Literal["paper", "upload"] = "paper"
    pattern: Literal["plain", "grain", "grid", "ruled"] = "plain"
    src: str = Field(default="", max_length=2000)
    dim: float = Field(default=0.12, ge=0, le=0.7)


class WorkbenchPrefsIn(BaseModel):
    pinned: list[str] = Field(default_factory=list, max_length=16)
    desktop: list[DesktopIconIn] = Field(default_factory=list, max_length=_MAX_DESKTOP)
    favorites: list[FavoriteIn] = Field(default_factory=list, max_length=_MAX_FAVORITES)
    apps: dict[str, AppStyleIn] = Field(default_factory=dict)
    wallpaper: WallpaperIn = Field(default_factory=WallpaperIn)


def _valid_icon(name: str) -> bool:
    return name == "" or bool(_ICON_RE.match(name))


def _valid_http_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


def _normalize_prefs(body: WorkbenchPrefsIn) -> dict:
    """严格校验后落库：任何一项不合法都整体 400，避免半脏数据被反复读取。"""
    seen_pin: set[str] = set()
    pinned: list[str] = []
    for pid in body.pinned:
        if pid not in APP_PANEL_IDS:
            raise HTTPException(400, f"不可固定的面板：{pid}")
        if pid in seen_pin:
            raise HTTPException(400, f"重复的固定项：{pid}")
        seen_pin.add(pid)
        pinned.append(pid)

    if len(body.desktop) > _MAX_DESKTOP:
        raise HTTPException(400, "桌面图标过多")
    seen_key: set[str] = set()
    for icon in body.desktop:
        if not _DESKTOP_KEY_RE.match(icon.key):
            raise HTTPException(400, f"非法桌面图标：{icon.key}")
        if icon.key in seen_key:
            raise HTTPException(400, f"重复的桌面图标：{icon.key}")
        seen_key.add(icon.key)

    seen_id: set[str] = set()
    seen_url: set[str] = set()
    for fav in body.favorites:
        if fav.id in seen_id:
            raise HTTPException(400, f"重复的收藏 id：{fav.id}")
        if not _valid_http_url(fav.url):
            raise HTTPException(400, "收藏地址必须是 http(s) 链接")
        if fav.url in seen_url:
            raise HTTPException(400, "同一地址只能收藏一次")
        if not _valid_icon(fav.icon):
            raise HTTPException(400, f"非法图标：{fav.icon}")
        seen_id.add(fav.id)
        seen_url.add(fav.url)

    apps: dict[str, dict] = {}
    for pid, style in body.apps.items():
        if pid not in ALL_PANEL_IDS:
            raise HTTPException(400, f"未知面板：{pid}")
        if not _valid_icon(style.icon):
            raise HTTPException(400, f"非法图标：{style.icon}")
        apps[pid] = {"title": style.title.strip(), "icon": style.icon}

    wp = body.wallpaper
    if wp.kind == "upload" and wp.src and not (
            wp.src.startswith("/api/") or _valid_http_url(wp.src)):
        raise HTTPException(400, "壁纸地址必须来自上传或 http(s) 链接")

    return {
        "pinned": pinned,
        "desktop": [i.model_dump() for i in body.desktop],
        "favorites": [f.model_dump() for f in body.favorites],
        "apps": apps,
        "wallpaper": wp.model_dump(),
    }


@router.get("/prefs")
def get_prefs() -> dict:
    raw = runtime_settings.get("workbench_ui")
    return {"prefs": raw if isinstance(raw, dict) and raw else None}


@router.put("/prefs")
def put_prefs(body: WorkbenchPrefsIn) -> dict:
    prefs = _normalize_prefs(body)
    runtime_settings.set("workbench_ui", prefs)
    return {"prefs": prefs}
