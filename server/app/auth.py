"""账号鉴权：用户注册/登录/会话 + FastAPI 依赖门禁。

设计：
- 首个注册用户自动成为 `author`（知识库唯一使用者），后续用户为 `reader`（仅博客浏览权）；
- 密码 PBKDF2-SHA256 加盐哈希（绝不存明文）；会话为随机不透明 token（secrets.token_urlsafe），
  存于 SQLite sessions 表并带过期时间；
- 知识库路由用 `require_author`（仅作者可进/可读写）；`require_auth` 仅用于账号自身操作
  （改密/登出/查询自己）；博客/展示/关于等公开路由不禁。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
import uuid
from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlite3 import Row

from .config import settings
from .db import database

logger = logging.getLogger("boke.auth")

_PBKDF2_ITER = 120_000
_SESSION_DAYS = 7

PUBLIC_SCOPES = {"blog", "public"}

# ---------- 登录限流（内存滑动窗口，按来源 IP 计数，防口令爆破） ----------
_RATE_WINDOW = 60          # 窗口（秒）
_RATE_MAX_LOGIN = 10       # 单 IP 窗口内登录+注册总尝试上限
_login_hits: dict[str, list[int]] = {}
_login_lock = threading.Lock()


def check_login_throttle(request: Request) -> None:
    """同源在窗口内的认证尝试次数封顶，超出抛 429（防爆破/枚举）。"""
    ip = request.client.host if request.client else "unknown"
    now = int(time.time())
    with _login_lock:
        hits = [t for t in _login_hits.get(ip, []) if now - t < _RATE_WINDOW]
        if len(hits) >= _RATE_MAX_LOGIN:
            raise HTTPException(429, "尝试过于频繁，请稍后再试")
        hits.append(now)
        _login_hits[ip] = hits


# ---------- 口令哈希 ----------
def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _PBKDF2_ITER)
    return f"{salt}${_PBKDF2_ITER}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, iters, _ = stored.split("$")
        expected = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(expected.hex(), stored.split("$")[2])
    except (ValueError, IndexError):
        return False


# ---------- 数据访问 ----------
def _row_to_user(r: Row) -> dict[str, str] | None:
    if not r:
        return None
    return {"id": r["id"], "username": r["username"], "role": r["role"],
            "created_at": r["created_at"]}


def _load_json(raw: str | None, fallback: Any) -> Any:
    """users 表 JSON 列安全解析：坏值/空值回退默认结构。"""
    try:
        return json.loads(raw) if raw else fallback
    except (ValueError, TypeError):
        return fallback


def _row_to_user_full(r: Row) -> dict[str, Any] | None:
    """扩展行 → 完整用户视图（含 profile/settings；绝不含密码哈希）。"""
    if not r:
        return None
    display_name = r["display_name"] or r["username"]
    return {"id": r["id"], "username": r["username"], "role": r["role"],
            "created_at": r["created_at"],
            "display_name": display_name,
            "profile": {
                "display_name": display_name,
                "bio": r["bio"] or "",
                "avatar": r["avatar"] or "",
                "avatar_style": r["avatar_style"] or "ring",
                "links": _load_json(r["links"], []),
            },
            "settings": _load_json(r["settings"], {})}


def _count_users() -> int:
    with database.db() as con:
        return con.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]


def register(username: str, password: str) -> dict[str, str]:
    username = (username or "").strip()
    if not username or len(username) > 32:
        raise HTTPException(400, "用户名不能为空且 ≤32 字符")
    if len(password or "") < 6:
        raise HTTPException(400, "密码至少 6 位")
    with database.db() as con:
        exists = con.execute("SELECT 1 FROM users WHERE username=? LIMIT 1", (username,)).fetchone()
        if exists:
            raise HTTPException(409, "用户名已存在")
        role = "author" if _count_users() == 0 else "reader"
        uid = uuid.uuid4().hex
        con.execute(
            "INSERT INTO users(id, username, password_hash, role, created_at, "
            "display_name, bio, avatar, avatar_style, links, settings) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (uid, username, _hash_password(password), role, _ts(),
             username, "", "", "ring", "[]", "{}"))
    logger.info("user_registered", extra={"extra": {"username": username, "role": role}})
    return {"id": uid, "username": username, "role": role}


def _create_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with database.db() as con:
        con.execute(
            "INSERT INTO sessions(token, user_id, created_at, expires_at) VALUES(?,?,?,?)",
            (token, user_id, str(now), str(now + _SESSION_DAYS * 86400)))
    return token


def login(username: str, password: str) -> dict[str, str]:
    username = (username or "").strip()
    with database.db() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row or not _verify_password(password, row["password_hash"]):
            raise HTTPException(401, "用户名或密码错误")
        token = _create_session(row["id"])
    u = _row_to_user(row) or {}
    return {"token": token, **u}


def change_password(user_id: str, old_password: str, new_password: str, keep_token: str | None = None) -> None:
    """修改密码：校验旧密码 → 重哈希更新 → 使其他会话失效（当前会话保留）。"""
    if len(new_password or "") < 6:
        raise HTTPException(400, "新密码至少 6 位")
    if old_password == new_password:
        raise HTTPException(400, "新密码不能与旧密码相同")
    with database.db() as con:
        row = con.execute("SELECT password_hash FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        if not _verify_password(old_password, row["password_hash"]):
            raise HTTPException(401, "旧密码错误")
        con.execute("UPDATE users SET password_hash=? WHERE id=?", (_hash_password(new_password), user_id))
        if keep_token:
            con.execute("DELETE FROM sessions WHERE user_id=? AND token<>?", (user_id, keep_token))
        else:
            con.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    logger.info("password_changed", extra={"extra": {"user_id": user_id}})


def reset_password(username: str, new_password: str) -> None:
    """管理员重置密码：直接重哈希并清空该用户全部会话（强制重新登录）。"""
    if len(new_password or "") < 6:
        raise HTTPException(400, "密码至少 6 位")
    with database.db() as con:
        row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        con.execute("UPDATE users SET password_hash=? WHERE id=?",
                    (_hash_password(new_password), row["id"]))
        con.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
    logger.info("password_reset", extra={"extra": {"username": username}})


# ---------- 多用户资料 / 设置 / 管理（redesign-multiuser-music-hero T2.2） ----------
_AVATAR_STYLES = {"none", "ring", "accent", "gradient"}


def get_user_full(user_id: str) -> dict[str, Any] | None:
    """按 id 取完整用户视图（含 profile/settings，不含密码哈希）。"""
    with database.db() as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return _row_to_user_full(row)


def get_username(user_id: str) -> str | None:
    """按 id 取用户名（供 author 重置密码等管理操作换算）。"""
    with database.db() as con:
        row = con.execute("SELECT username FROM users WHERE id=?", (user_id,)).fetchone()
    return row["username"] if row else None


def update_profile(user_id: str, display_name: str | None = None, bio: str | None = None,
                   avatar: str | None = None, avatar_style: str | None = None,
                   links: list | None = None) -> dict[str, Any]:
    """更新用户自己的资料：只写入显式提供的字段（None = 保持不变）。"""
    sets: list[str] = []
    vals: list[Any] = []
    if display_name is not None:
        sets.append("display_name=?")
        vals.append(display_name.strip()[:80])
    if bio is not None:
        sets.append("bio=?")
        vals.append(bio[:500])
    if avatar is not None:
        sets.append("avatar=?")
        vals.append(avatar.strip()[:500])
    if avatar_style is not None:
        sets.append("avatar_style=?")
        vals.append(avatar_style if avatar_style in _AVATAR_STYLES else "ring")
    if links is not None:
        sets.append("links=?")
        vals.append(json.dumps(links, ensure_ascii=False))
    if not sets:
        raise HTTPException(400, "未提供任何要更新的字段")
    with database.db() as con:
        row = con.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        con.execute(f"UPDATE users SET {', '.join(sets)} WHERE id=?", (*vals, user_id))
    full = get_user_full(user_id)
    logger.info("profile_updated", extra={"extra": {"user_id": user_id}})
    return full


def update_user_settings(user_id: str, new_settings: dict[str, Any]) -> dict[str, Any]:
    """合并写入用户偏好 JSON（浅合并：新键覆盖，旧键保留），返回更新后完整资料。"""
    if not isinstance(new_settings, dict):
        raise HTTPException(400, "settings 必须为 JSON 对象")
    with database.db() as con:
        row = con.execute("SELECT settings FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        merged = {**_load_json(row["settings"], {}), **new_settings}
        con.execute("UPDATE users SET settings=? WHERE id=?",
                    (json.dumps(merged, ensure_ascii=False), user_id))
    return get_user_full(user_id)


def list_users() -> list[dict[str, str]]:
    """全部用户清单（author 用户管理用），不含密码哈希。"""
    with database.db() as con:
        rows = con.execute(
            "SELECT id, username, role, created_at, display_name FROM users "
            "ORDER BY created_at, username").fetchall()
    return [{"id": r["id"], "username": r["username"], "role": r["role"],
             "created_at": r["created_at"],
             "display_name": r["display_name"] or r["username"]} for r in rows]


def delete_user(operator: dict[str, str], target_id: str) -> None:
    """删除用户：仅 author 可操作；author 角色（含 operator 自己）不可删。"""
    if operator.get("role") != "author":
        raise HTTPException(403, "仅作者可管理用户")
    with database.db() as con:
        row = con.execute("SELECT id, role FROM users WHERE id=?", (target_id,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        if row["role"] == "author":
            raise HTTPException(403, "不能删除作者账号")
        if operator.get("id") == target_id:
            raise HTTPException(403, "不能删除自己")
        con.execute("DELETE FROM sessions WHERE user_id=?", (target_id,))
        con.execute("DELETE FROM users WHERE id=?", (target_id,))
    logger.info("user_deleted", extra={"extra": {"target": target_id, "by": operator.get("id")}})


def _get_user_by_token(token: str | None) -> dict[str, str] | None:
    if not token:
        return None
    try:
        with database.db() as con:
            row = con.execute(
                "SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token=? AND s.expires_at>?", (token, str(int(time.time())))).fetchone()
        return _row_to_user(row)
    except Exception:  # noqa: BLE001 令牌无效则视为未登录
        return None


def logout(token: str | None) -> None:
    if not token:
        return
    with database.db() as con:
        con.execute("DELETE FROM sessions WHERE token=?", (token,))


# ---------- FastAPI 依赖 ----------
def current_user(request: Request) -> dict[str, str] | None:
    """解析请求中的 Bearer 令牌并返回当前用户（未登录返回 None）。"""
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else None
    return _get_user_by_token(token)


def require_auth(user: dict[str, str] | None = Depends(current_user)) -> dict[str, str]:
    """私有路由依赖：未登录抛 401。"""
    if not user:
        raise HTTPException(401, "请先登录以访问知识库")
    return user


def require_author(user: dict[str, str] = Depends(require_auth)) -> dict[str, str]:
    """写权限依赖：仅 author 可写。"""
    if user["role"] != "author":
        raise HTTPException(403, "仅作者可执行此操作")
    return user


# 查询令牌变体：<audio>/<img> 这类由浏览器原生发起的请求无法携带 Authorization 头，
# 故允许把令牌放查询参数 t；仅用于流式/媒体类只读接口，语义与 require_author 完全一致。
def current_user_qs(request: Request) -> dict[str, str] | None:
    """从查询参数 t 解析当前用户（未登录返回 None）。"""
    return _get_user_by_token(request.query_params.get("t"))


def require_author_qs(user: dict[str, str] | None = Depends(current_user_qs)) -> dict[str, str]:
    """写权限依赖（查询令牌版）：仅 author 通过。"""
    if not user:
        raise HTTPException(401, "请先登录以访问知识库")
    if user["role"] != "author":
        raise HTTPException(403, "仅作者可执行此操作")
    return user


def scope_guard(user: dict[str, str] | None, scope: str) -> str:
    """检索接口门禁：公开范围（博客）放行；知识库私域仅作者（reader/访客均拒）。"""
    if scope in PUBLIC_SCOPES:
        return scope
    if not user:
        raise HTTPException(401, "请先登录以检索知识库")
    if user["role"] != "author":
        raise HTTPException(403, "知识库仅作者可访问")
    return scope


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")