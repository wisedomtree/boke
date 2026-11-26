"""安全边界：对「读/写本地文件系统」的高危端点做受控防护。

背景（审计 D-6）：本地单机默认 bind 127.0.0.1 无鉴权尚可，但一旦 BOKE_HOST=0.0.0.0
暴露到局域网，`ingest-folder`（可读任意目录）与 `open-folder`（触发系统资源管理器）
就可能被远端触发。这里提供两道闸：
- 受控路径：文件系统入口必须落在允许根目录内（默认数据根 BokeData）。
- 环回守卫：敏感绑定操作默认仅允许回环客户端；可经 BOKE_FS_EXTERNAL=1 放开。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import cast

from fastapi import HTTPException, Request

from .config import settings


def _loopback(client_host: str | None) -> bool:
    if not client_host:
        return False
    host = client_host.lower()
    return host in ("127.0.0.1", "::1", "localhost")


def fs_loopback_only() -> bool:
    """是否仅允许回环客户端触发敏感文件系统操作（默认开启）。"""
    return settings.fs_external_allowed is False


def require_local_fs(request: Request) -> None:
    """FastAPI 依赖：回环开关开启时，拒绝远端对敏感文件系统端点的调用。"""
    if fs_loopback_only() and not _loopback(request.client.host if request.client else None):
        raise HTTPException(403, "出于安全限制，该文件系统操作仅允许本机(回环)访问")


def path_within(path: Path, root: Path) -> bool:
    """校验 path 是 root 本身或其子路径（用于阻止目录穿越/任意路径读取）。"""
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        return False
    base = root.expanduser().resolve()
    return resolved == base or base in resolved.parents


def resolve_allowed(path: Path) -> Path:
    """解析路径并确保落在允许的文件系统根（ingest 等入口）。超界抛 400。"""
    p = path.expanduser()
    if not path_within(p, settings.data_root):
        raise HTTPException(400, "路径超出允许范围（必须在数据根内）")
    return p


def client_ip(request: Request) -> str:
    """取客户端真实 IP：仅当直连方是可信代理时才采信 X-Forwarded-For 最右侧非可信段。

    trusted_proxies 默认为空（直连部署），此时一律用 socket 地址——否则任何人都能
    伪造 XFF 头绕过限流、污染 ip_hash。反向代理部署时经 BOKE_TRUSTED_PROXIES 显式声明。
    """
    direct = request.client.host if request.client else ""
    if not direct or direct not in settings.trusted_proxies:
        return direct
    xff = request.headers.get("x-forwarded-for", "")
    for part in reversed([p.strip() for p in xff.split(",") if p.strip()]):
        if part not in settings.trusted_proxies:
            return part
    return direct


_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def _header_token(request: Request, name: str) -> str | None:
    v = request.headers.get(name, "")
    return v if _TOKEN_RE.match(v) else None


def visitor_id(request: Request) -> str | None:
    """访客匿名标识（前端 localStorage 生成，随 X-Visitor-Id 头传来）；非法则视为无。"""
    return _header_token(request, "x-visitor-id")


def session_id(request: Request) -> str | None:
    """前端会话标识（sessionStorage），用于 PV 去重。"""
    return _header_token(request, "x-session-id")