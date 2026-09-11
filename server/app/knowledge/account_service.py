"""账号：账号名/简介/头像/样式/链接，持久化为 account.md（frontmatter，单一事实来源）。

博客首页只做呈现，配置入口在知识库头像处；两者读取同一份数据保证一致。
v1.1：链接由固定 dict 升级为可配置列表（增删改 + show 开关），新增 avatar_style；
旧 account.md（dict 形式 links）读取时自动迁移，兼容无需用户干预。
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

import frontmatter as fm

from ..config import settings
from ..models.schemas import AccountIn, AccountLink, ts

logger = logging.getLogger("boke.account")

_AVATAR_STYLES = {"none", "ring", "accent", "gradient"}

_DEFAULTS = {
    "name": "星萤",
    "bio": "在代码与星光之间漫游的旅人 · 全栈 / 创作者 / 星穹玩家",
    "avatar": "",
    "avatar_style": "ring",
    "links": [
        {"id": "github", "label": "GitHub", "url": "", "show": True},
        {"id": "rss", "label": "RSS", "url": "", "show": True},
        {"id": "mail", "label": "Email", "url": "", "show": True},
    ],
}

_LINK_ORDER = ("github", "rss", "mail")  # 旧 dict 迁移时的固定顺序


def _migrate_links(raw: Any) -> list[dict[str, Any]]:
    """dict[str,str]（旧格式）→ list[AccountLink]（新格式）；已是 list 则原样过滤。"""
    if isinstance(raw, dict):
        out: list[dict[str, Any]] = []
        for k in _LINK_ORDER + tuple(k for k in raw if k not in _LINK_ORDER):
            v = (raw.get(k) or "").strip()
            if not v:
                continue
            # 旧格式邮箱常写裸地址（无 mailto:），迁移时补前缀，否则被 scheme 白名单拒绝
            if "@" in v and ":" not in v:
                v = f"mailto:{v}"
            out.append({"id": k, "label": k.upper(), "url": v, "show": True})
        return out
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict) and x.get("id")]
    return []


def _norm_links(raw: Any) -> list[AccountLink]:
    """把任意来源（dict/list/AccountLink）规整为 AccountLink 列表（含过滤非法 URL）。"""
    if isinstance(raw, list):
        items = [x.model_dump() if isinstance(x, AccountLink) else x
                 for x in raw if isinstance(x, (dict, AccountLink))]
    else:
        items = _migrate_links(raw)
    links: list[AccountLink] = []
    for it in items[:8]:
        try:
            links.append(AccountLink(
                id=str(it.get("id", ""))[:32] or f"link-{len(links) + 1}",
                label=str(it.get("label", ""))[:30],
                url=str(it.get("url", ""))[:500],
                show=bool(it.get("show", True)),
            ))
        except Exception:  # noqa: BLE001 单条链接非法则跳过，不拖垮整份账号
            continue
    return links


def _remove_old_avatar(prev: str, next_: str) -> None:
    """头像变更/移除时清理旧文件（仅限本应用管理的 avatar-* 文件）。"""
    if prev == next_ or not prev:
        return
    if not prev.startswith("/api/static/"):
        return
    name = Path(prev).name
    if not name.startswith("avatar-"):
        return
    target = settings.avatars_dir / name
    if target.exists():
        try:
            target.unlink()
            logger.info("avatar_file_removed", extra={"extra": {"name": name}})
        except OSError:
            logger.warning("avatar_remove_failed", extra={"extra": {"name": name}})


def _sweep_orphan_avatars() -> None:
    """avatar 清空时清扫全部 avatar-* 文件：account.md 是唯一引用源，清空即视为弃用。"""
    if not settings.avatars_dir.is_dir():
        return
    for p in settings.avatars_dir.glob("avatar-*"):
        try:
            p.unlink()
        except OSError:
            logger.warning("avatar_sweep_failed", extra={"extra": {"name": p.name}})


def _load_raw() -> dict[str, Any]:
    if not settings.account_path.exists():
        return {"meta": dict(_DEFAULTS), "content": ""}
    post = fm.load(settings.account_path)
    return {"meta": dict(post.metadata or {}), "content": post.content or ""}


def get_account() -> dict[str, Any]:
    data = _load_raw()
    meta = data["meta"]
    style = str(meta.get("avatar_style") or "ring")
    out = {
        "name": meta.get("name", _DEFAULTS["name"]),
        "bio": meta.get("bio", _DEFAULTS["bio"]),
        "avatar": meta.get("avatar", ""),
        "avatar_style": style if style in _AVATAR_STYLES else "ring",
        "links": _norm_links(meta.get("links")),
        "updated_at": str(meta.get("updated_at") or ""),
    }
    return out


def save_account(payload: AccountIn) -> dict[str, Any]:
    settings.ensure_dirs()
    style = payload.avatar_style if payload.avatar_style in _AVATAR_STYLES else "ring"
    prev_avatar = str(_load_raw()["meta"].get("avatar") or "")
    next_avatar = (payload.avatar or "").strip()
    _remove_old_avatar(prev_avatar, next_avatar)
    if not next_avatar:
        _sweep_orphan_avatars()
    meta = {
        "name": (payload.name or _DEFAULTS["name"]).strip(),
        "bio": (payload.bio or "").strip(),
        "avatar": next_avatar,
        "avatar_style": style,
        "links": [l.model_dump() for l in _norm_links(payload.links)],
        "updated_at": ts(),
    }
    block = fm.dumps(fm.Post("# 账号信息\n\n知识库「我的头像」处可编辑此文件。", **meta), sort_keys=False)
    settings.account_path.write_text(block, encoding="utf-8")
    return {"name": meta["name"], "bio": meta["bio"], "avatar": meta["avatar"],
            "avatar_style": meta["avatar_style"], "links": meta["links"],
            "updated_at": meta["updated_at"]}


def save_avatar(raw: bytes, filename: str) -> str:
    """保存头像图片，返回相对静态服务 URL（/api/static/avatars/...）。"""
    settings.ensure_dirs()
    suffix = Path(filename or "").suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
        suffix = ".png"
    safe = f"avatar-{uuid.uuid4().hex[:8]}{suffix}"
    (settings.avatars_dir / safe).write_bytes(raw)
    return f"/api/static/{safe}"