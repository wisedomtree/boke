"""账号接口：读取/保存账号，头像上传。

多用户（redesign-multiuser-music-hero T2.4）：PUT /api/account 由「仅作者」放宽为
「登录用户」——作者仍写 account.md（单一事实源，现状不变），读者资料落到 users 行。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from .. import auth as auth_svc
from ..knowledge import account_service
from ..models.schemas import AccountIn, AccountOut, AvatarOut, ts
from ..auth import require_auth, require_author

router = APIRouter(prefix="/api/account", tags=["account"])
logger = logging.getLogger("boke.router.account")

_MAX_AVATAR = 5 * 1024 * 1024  # 5MB
_ALLOWED_IMG = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}


@router.get("", response_model=AccountOut)
def get_account():
    """公开：博客前台展示作者身份需要读取账号信息。"""
    return AccountOut(**account_service.get_account())


@router.put("", response_model=AccountOut)
def save_account(payload: AccountIn, user: dict = Depends(require_auth)):
    """登录用户保存账号资料：作者写 account.md（单一事实源），读者写自己的 users 行 profile。"""
    if user["role"] == "author":
        res = account_service.save_account(payload)
        logger.info("account_saved", extra={"extra": {"name": res["name"]}})
        return AccountOut(**res)
    # reader：display_name 承接 name 字段，资料写入 users 表（不影响博客前台展示的作者资料）
    auth_svc.update_profile(
        user["id"], display_name=payload.name, bio=payload.bio,
        avatar=payload.avatar, avatar_style=payload.avatar_style,
        links=[l.model_dump() for l in payload.links])
    return AccountOut(name=payload.name, bio=payload.bio, avatar=payload.avatar,
                      avatar_style=payload.avatar_style, links=payload.links,
                      updated_at=ts())


@router.post("/avatar", response_model=AvatarOut)
async def upload_avatar(file: UploadFile = File(...), _author=Depends(require_author)):
    raw = await file.read()
    if len(raw) > _MAX_AVATAR:
        raise HTTPException(413, "头像过大（≤5MB）")
    suffix = (file.filename or "").lower()
    if not any(suffix.endswith(e) for e in _ALLOWED_IMG):
        raise HTTPException(400, "仅支持图片格式")
    url = account_service.save_avatar(raw, file.filename or "avatar")
    return AvatarOut(url=url)