"""开放 API（只读）：访问凭据、鉴权依赖与限流（ADR-98）。

设计约束：
- 默认关闭；`open_api_enabled` 为假时 /api/open/v1/* 一律 401，不存在「不鉴权也能读博客」的旁路；
- 明文 Key 只在创建时回显一次，库中仅存 sha256 与展示前缀（bk_ 开头）；撤销置 revoked_at 保留审计；
- 只读、只访问公开内容（scope ∈ blog/public），不触碰知识库私域；
- 限流按 Key 计数（进程内滑动窗口），单 Key 超限 429，避免外部调用拖垮本地服务。
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid

from fastapi import HTTPException, Request
from sqlite3 import Row

from . import ratelimit, runtime_settings
from .config import settings
from .db import database

KEY_PREFIX = "bk_"
_PREFIX_LEN = 12           # 展示前缀长度（bk_ + 9 位随机）
_MAX_ACTIVE_KEYS = 20      # 有效 Key 上限：本地单用户场景够用，防误建大量凭据
ALLOWED_SCOPES = ("blog", "public")


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _row_to_item(r: Row) -> dict:
    """出站视图：绝不含 key_hash，明文只在创建时单独返回。"""
    return {
        "id": r["id"], "name": r["name"], "prefix": r["prefix"],
        "scopes": json.loads(r["scopes"] or "[]"),
        "created_at": r["created_at"],
        "last_used_at": r["last_used_at"] or "",
        "revoked_at": r["revoked_at"] or "",
    }


def enabled() -> bool:
    """开放 API 总开关：运行时设置优先，缺省回落到环境变量（默认关）。"""
    return bool(runtime_settings.get("open_api_enabled"))


def list_keys() -> dict:
    with database.db() as con:
        rows = con.execute("SELECT * FROM api_keys ORDER BY created_at DESC").fetchall()
    return {"enabled": enabled(), "keys": [_row_to_item(r) for r in rows]}


def create_key(name: str, scopes: list[str] | None = None) -> tuple[str, dict]:
    """新建 Key，返回（明文, 记录）。明文仅此一次，调用方须立即展示给作者。"""
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise HTTPException(400, "Key 名称不能为空且 ≤40 字符")
    picked = [s for s in (scopes or ["blog"]) if s in ALLOWED_SCOPES]
    if not picked:
        raise HTTPException(400, "scope 仅支持 blog/public（只读公开内容）")
    with database.db() as con:
        active = con.execute(
            "SELECT COUNT(*) AS c FROM api_keys WHERE revoked_at IS NULL").fetchone()["c"]
        if active >= _MAX_ACTIVE_KEYS:
            raise HTTPException(400, f"有效 Key 已达上限（{_MAX_ACTIVE_KEYS} 个），请先撤销不用的")
        raw = KEY_PREFIX + secrets.token_urlsafe(32)
        kid = uuid.uuid4().hex
        con.execute(
            "INSERT INTO api_keys(id, name, prefix, key_hash, scopes, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (kid, name, raw[:_PREFIX_LEN], _hash_key(raw), json.dumps(picked), _ts()))
        row = con.execute("SELECT * FROM api_keys WHERE id=?", (kid,)).fetchone()
    return raw, _row_to_item(row)


def revoke_key(key_id: str) -> dict:
    """撤销 Key：置 revoked_at（不物理删除），保留创建/使用轨迹供审计。"""
    with database.db() as con:
        row = con.execute("SELECT * FROM api_keys WHERE id=?", (key_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Key 不存在")
        if not row["revoked_at"]:
            con.execute("UPDATE api_keys SET revoked_at=? WHERE id=?", (_ts(), key_id))
        row = con.execute("SELECT * FROM api_keys WHERE id=?", (key_id,)).fetchone()
    return _row_to_item(row)


def _extract_key(request: Request) -> str:
    """兼容两种携带方式：Authorization: Bearer <key> 或 X-API-Key: <key>。"""
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.headers.get("X-API-Key") or "").strip()


def require_api_key(request: Request) -> dict:
    """开放接口鉴权依赖：未启用 / 缺失 / 无效 / 已撤销 → 401；超限 → 429。"""
    if not enabled():
        raise HTTPException(401, "开放 API 未启用")
    raw = _extract_key(request)
    if not raw.startswith(KEY_PREFIX) or len(raw) < _PREFIX_LEN:
        raise HTTPException(401, "缺少或无效的 API Key")
    with database.db() as con:
        row = con.execute(
            "SELECT * FROM api_keys WHERE key_hash=? AND revoked_at IS NULL",
            (_hash_key(raw),)).fetchone()
        if not row:
            raise HTTPException(401, "API Key 无效或已撤销")
        # 记录最近使用：只更新时间戳，不做读写放大
        con.execute("UPDATE api_keys SET last_used_at=? WHERE id=?", (_ts(), row["id"]))
    ratelimit.check(f"open:{row['id']}", settings.open_api_rate_per_min, 60,
                    "请求过于频繁（开放 API 按 Key 限流）")
    return _row_to_item(row)
