"""AI 连通探测（设置中心重设计 G4）：确认 DeepSeek 官网 / Harness 是否可达。

SSRF 防护：目标必须解析到 localhost/私有网段，公网 IP 拒绝。deepseek-web 为固定官方域名；
harness 为本地服务地址（用户输入），解析结果若为公网 IP 一律拒绝并提示。
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.parse
from typing import Any

# DeepSeek 固定官方域名：只允许该域及其子域，防止伪装
_DS_HOST = "deepseek.com"
_DS_ALLOWED = {"chat.deepseek.com", "www.deepseek.com", "deepseek.com"}


def _is_private(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_private or a.is_loopback or a.is_link_local


def _resolve(host: str) -> list[str]:
    try:
        return {r[4][0] for r in socket.getaddrinfo(host, None)}
    except socket.gaierror:
        return []


def probe_target(target: str) -> dict[str, Any]:
    """探测指定目标连通性。返回 status/reachable/reason（以运行环境无副作用为准）。"""
    if target == "deepseek-web":
        return _probe_http(f"https://{_DS_HOST}", allowed_hosts=_DS_ALLOWED)
    if target == "harness":
        return {"target": "harness", "reachable": False, "status": "unconfigured",
                "reason": "请在 Harness 设置中填写本地服务地址后再检测"}
    # 用户自定义地址（harness 形态）：解析校验 SSRF
    return _probe_custom(target)


def _probe_http(url: str, allowed_hosts: set[str]) -> dict[str, Any]:
    try:
        from urllib.request import Request, urlopen
        req = Request(url, headers={"User-Agent": "Boke/1.0"}, method="GET")
        with urlopen(req, timeout=4) as resp:
            host = urllib.parse.urlparse(resp.geturl()).hostname or ""
            ok = host in allowed_hosts
            return {"target": "deepseek-web", "reachable": ok and resp.getcode() < 500,
                    "status": "ok" if ok else "blocked",
                    "reason": None if ok else "目标域名不在白名单,已拒绝",
                    "code": resp.getcode()}
    except Exception as exc:  # noqa: BLE001
        return {"target": "deepseek-web", "reachable": False, "status": "unreachable",
                "reason": str(exc)[:200]}


def _probe_custom(raw: str) -> dict[str, Any]:
    if not raw:
        return {"target": "custom", "reachable": False, "status": "unconfigured",
                "reason": "未填写目标地址"}
    # 只接受 http(s)，host 解析后必须是私有/回环网段
    parsed = urllib.parse.urlparse(raw if "://" in raw else f"http://{raw}")
    if parsed.scheme not in ("http", "https"):
        return {"target": "custom", "reachable": False, "status": "blocked",
                "reason": "仅支持 http/https 协议"}
    host = parsed.hostname or ""
    ips = _resolve(host)
    if not ips:
        return {"target": "custom", "reachable": False, "status": "dns_error",
                "reason": f"无法解析主机 {host}"}
    public = [ip for ip in ips if not _is_private(ip)]
    if public:
        return {"target": "custom", "reachable": False, "status": "blocked",
                "reason": f"公网地址 {host}({public[0]}) 拒绝连接(SSRF 防护)"}
    try:
        from urllib.request import Request, urlopen
        req = Request(raw if "://" in raw else f"http://{raw}",
                      headers={"User-Agent": "Boke/1.0"}, method="GET")
        with urlopen(req, timeout=4) as resp:
            return {"target": "custom", "reachable": resp.getcode() < 500, "status": "ok",
                    "reason": None, "code": resp.getcode()}
    except Exception as exc:  # noqa: BLE001
        return {"target": "custom", "reachable": False, "status": "unreachable",
                "reason": str(exc)[:200]}