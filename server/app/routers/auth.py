"""鉴权接口：注册 / 登录 / 登出 / 当前用户资料与偏好 / 作者用户管理。"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import auth as auth_svc
from ..auth import require_auth, require_author
from ..models.schemas import AccountLink

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("boke.router.auth")


class CredBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class LoginIn(CredBase):
    pass


class RegisterIn(CredBase):
    pass


class ChangePasswordIn(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=1, max_length=128)  # ≥6 由业务层校验（统一返回 400 而非 422）


class ProfileIn(BaseModel):
    """自己资料的部分更新：None 字段保持不变。"""
    display_name: Optional[str] = Field(None, max_length=80)
    bio: Optional[str] = Field(None, max_length=500)
    avatar: Optional[str] = Field(None, max_length=500)
    avatar_style: Optional[str] = Field(None, pattern="^(none|ring|accent|gradient)$")
    links: Optional[list[AccountLink]] = None


class UserSettingsIn(BaseModel):
    """偏好设置合并写入：服务端与既有 settings 浅合并。"""
    settings: dict = Field(default_factory=dict)


class ResetPasswordIn(BaseModel):
    new_password: str = Field(..., min_length=1, max_length=128)  # ≥6 由业务层校验


@router.post("/register")
def register(body: RegisterIn, request: Request):
    """首个注册用户为 author（可写知识库），其余为 reader。注册即自动登录。"""
    auth_svc.check_login_throttle(request)
    u = auth_svc.register(body.username, body.password)
    token = auth_svc._create_session(u["id"])
    return {"token": token, **u}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, user: dict = Depends(require_auth)):
    """修改密码：校验旧密码后更新，其余会话失效、当前会话保留。防爆破走登录限流。"""
    auth_svc.check_login_throttle(request)
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else None
    auth_svc.change_password(user["id"], body.old_password, body.new_password, keep_token=token)
    return {"ok": True}


@router.post("/login")
def login(body: LoginIn, request: Request):
    auth_svc.check_login_throttle(request)
    return auth_svc.login(body.username, body.password)


@router.post("/logout")
def logout(request: Request, user: dict = Depends(require_auth)):
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else None
    auth_svc.logout(token)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(require_auth)):
    """当前用户完整视图：username/role/display_name/profile/settings（不含密码哈希）。"""
    return auth_svc.get_user_full(user["id"])


@router.put("/me/profile")
def update_my_profile(body: ProfileIn, user: dict = Depends(require_auth)):
    """任何登录用户更新自己的资料（display_name/bio/avatar/avatar_style/links）。"""
    links = [l.model_dump() for l in body.links] if body.links is not None else None
    return auth_svc.update_profile(
        user["id"], display_name=body.display_name, bio=body.bio,
        avatar=body.avatar, avatar_style=body.avatar_style, links=links)


@router.put("/me/settings")
def update_my_settings(body: UserSettingsIn, user: dict = Depends(require_auth)):
    """任何登录用户合并写入自己的偏好设置（音乐/个性化等）。"""
    return auth_svc.update_user_settings(user["id"], body.settings)


# ---------- 作者用户管理（author 专属） ----------

@router.get("/users")
def list_users(_author=Depends(require_author)):
    """作者：全部用户清单（用户名/角色/注册时间/昵称），不含密码哈希。"""
    return auth_svc.list_users()


@router.post("/users/{user_id}/reset-password")
def reset_user_password(user_id: str, body: ResetPasswordIn,
                        _author=Depends(require_author)):
    """作者：重置指定用户密码（复用现有 reset_password，清空其全部会话）。"""
    username = auth_svc.get_username(user_id)
    if not username:
        raise HTTPException(404, "用户不存在")
    auth_svc.reset_password(username, body.new_password)
    return {"ok": True}


@router.delete("/users/{user_id}")
def delete_user(user_id: str, author: dict = Depends(require_author)):
    """作者：删除读者用户（禁止删除 author 角色用户与自己）。"""
    auth_svc.delete_user(author, user_id)
    return {"ok": True}