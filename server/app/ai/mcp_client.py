"""只读 MCP Client（Agent 架构 P2）：把外部 MCP 服务器的工具接入 Agent。

边界（只读、可控、可降级）：
- **只读**：默认只暴露声明了 `readOnlyHint=True` 的工具；服务器配置里显式 `allow`
  的名单优先（作者自行保证只列只读工具），写回类 MCP 工具不进入 Agent；
- **白名单**：只连接运行时设置 `agent_mcp_servers` 中启用的 stdio 服务器，
  `agent_tools_disabled` 里的工具名同样适用；
- **超时**：发现 8s、调用默认 15s（可按服务器覆盖，夹在 1–60s）；
- **降级**：发现失败只跳过该服务器；调用失败返回可读错误文本，绝不中断回答；
- **溯源**：调用成功登记 `source_type=mcp` 的外部来源，文本经 guardrails 包成数据块。

仅支持 stdio（本地子进程）形态：HTTP/SSE 远程服务器需要额外鉴权与网络边界，暂不开启。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Optional

from .. import guardrails, runtime_settings

logger = logging.getLogger("boke.agent.mcp")

_DISCOVERY_TTL = 60.0
_MAX_SERVERS = 8
_MAX_RESULT_CHARS = 6000
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# 发现结果缓存：key 为配置指纹，value 为 (时间, 规格列表)
_disc_cache: dict[str, tuple[float, list[dict]]] = {}
_last_specs: list[dict] = []

_JSON_TYPES = {"string": str, "integer": int, "number": float, "boolean": bool,
               "array": list, "object": dict}


def enabled() -> bool:
    return bool(runtime_settings.get("agent_mcp_enabled"))


def _normalize_servers(raw: Any) -> list[dict]:
    """把运行时配置净化为可执行服务器列表；非法项静默跳过。"""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw[:_MAX_SERVERS]:
        if not isinstance(item, dict) or item.get("enabled") is False:
            continue
        name = re.sub(r"[^A-Za-z0-9_-]", "_", str(item.get("name") or "").strip())[:24]
        command = str(item.get("command") or "").strip()
        if not name or not command or name in seen:
            continue
        args = [str(a) for a in (item.get("args") or [])[:32]
                if isinstance(a, (str, int, float))]
        env = {str(k): str(v) for k, v in (item.get("env") or {}).items()
               if isinstance(k, str)} if isinstance(item.get("env"), dict) else {}
        allow = [str(a) for a in (item.get("allow") or [])[:32] if isinstance(a, str)]
        try:
            timeout = float(item.get("timeout") or 15)
        except (TypeError, ValueError):
            timeout = 15.0
        timeout = min(60.0, max(1.0, timeout))
        out.append({"name": name, "command": command, "args": args, "env": env,
                    "allow": allow, "timeout": timeout})
        seen.add(name)
    return out


def servers() -> list[dict]:
    if not enabled():
        return []
    return _normalize_servers(runtime_settings.get("agent_mcp_servers"))


def _fingerprint(items: list[dict]) -> str:
    raw = json.dumps(items, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


@asynccontextmanager
async def _session(server: dict) -> AsyncGenerator[Any, None]:
    """打开一次 MCP stdio 会话（发现与调用都短连接，避免跨事件循环持有连接）。"""
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    params = StdioServerParameters(command=server["command"], args=server["args"],
                                   env=server["env"] or None)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def _readonly(tool: Any) -> bool:
    ann = getattr(tool, "annotations", None)
    return bool(getattr(ann, "read_only_hint", False)) if ann is not None else False


def _select_tools(server: dict, tools: list[Any]) -> list[Any]:
    """只读筛选：有 allow 名单则严格按名单；否则只要 readOnlyHint=True 的工具。"""
    allow = set(server.get("allow") or [])
    if allow:
        return [t for t in tools if getattr(t, "name", "") in allow]
    return [t for t in tools if _readonly(t)]


def _qualified(server: str, tool: str) -> str:
    raw = re.sub(r"[^A-Za-z0-9_-]", "_", f"mcp__{server}__{tool}")
    if len(raw) <= 64:
        return raw
    return raw[:55] + "_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]


async def _discover_server(server: dict) -> list[dict]:
    try:
        async with _session(server) as session:
            listed = await asyncio.wait_for(session.list_tools(), timeout=8.0)
    except Exception as e:  # noqa: BLE001 单个服务器失败不影响其它服务器
        logger.warning("MCP 服务器 %s 发现失败：%s", server["name"], e)
        return []
    specs: list[dict] = []
    for tool in _select_tools(server, list(getattr(listed, "tools", []) or [])):
        name = str(getattr(tool, "name", "") or "")
        if not name:
            continue
        specs.append({
            "server": server["name"],
            "tool": name,
            "qualified": _qualified(server["name"], name),
            "description": str(getattr(tool, "description", "") or "")[:800],
            "schema": getattr(tool, "input_schema", None) or {},
        })
    return specs


async def discover(force: bool = False) -> tuple[str, list[dict]]:
    """返回 (配置+工具指纹, 只读工具规格)；60s 内复用，失败项不缓存。"""
    global _last_specs
    items = servers()
    if not items:
        _last_specs = []
        return "off", []
    key = _fingerprint(items)
    now = time.time()
    hit = _disc_cache.get(key)
    if hit and not force and now - hit[0] < _DISCOVERY_TTL:
        _last_specs = hit[1]
        return key, hit[1]
    specs: list[dict] = []
    for server in items:
        specs.extend(await _discover_server(server))
    _disc_cache[key] = (now, specs)
    _last_specs = specs
    return key, specs


def _result_text(result: Any) -> str:
    parts: list[str] = []
    for item in (getattr(result, "content", None) or []):
        text = getattr(item, "text", None)
        if text:
            parts.append(str(text))
    if not parts:
        structured = getattr(result, "structured_content", None)
        if structured:
            parts.append(json.dumps(structured, ensure_ascii=False)[:4000])
    text = "\n".join(parts).strip() or "（MCP 工具返回空内容）"
    if getattr(result, "is_error", False):
        text = "错误：" + text
    return text[:_MAX_RESULT_CHARS]


async def call_tool(server_name: str, tool: str, args: dict) -> str:
    """调用一个 MCP 只读工具；成功登记外部来源，失败返回可读文本。"""
    server = next((s for s in servers() if s["name"] == server_name), None)
    if server is None:
        return guardrails.wrap_data(
            f"MCP 服务器 {server_name} 未启用或已移除。", source="external",
            url=f"mcp://{server_name}/{tool}", title=f"MCP {server_name}/{tool}")
    try:
        async with _session(server) as session:
            result = await asyncio.wait_for(
                session.call_tool(tool, args or {}), timeout=server["timeout"])
        text = _result_text(result)
    except Exception as e:  # noqa: BLE001 外部工具失败只降级，不阻断回答
        logger.warning("MCP 工具 %s/%s 调用失败：%s", server_name, tool, e)
        return guardrails.wrap_data(
            f"MCP 工具 {server_name}/{tool} 执行失败：{type(e).__name__}",
            source="external", url=f"mcp://{server_name}/{tool}",
            title=f"MCP {server_name}/{tool}")
    try:
        from . import tools as _tools
        _tools.emit_sources([{
            "source_type": "mcp", "source_id": f"{server_name}/{tool}",
            "source_path": f"mcp://{server_name}/{tool}",
            "source_content": text[:220], "kind": "mcp", "trust": "external",
        }])
    except Exception:  # noqa: BLE001 来源登记失败不影响工具结果
        pass
    return guardrails.wrap_data(text, source="external",
                                url=f"mcp://{server_name}/{tool}",
                                title=f"MCP {server_name}/{tool}")


def _args_model(model_name: str, schema: Any) -> Any:
    """JSON Schema → pydantic 模型；无法识别的字段直接跳过，避免生成非法工具。"""
    from pydantic import Field, create_model

    props = (schema or {}).get("properties") or {}
    required = set((schema or {}).get("required") or [])
    fields: dict[str, Any] = {}
    for key, spec in props.items():
        key = str(key)
        if not _NAME_RE.match(key):
            continue
        spec = spec if isinstance(spec, dict) else {}
        py = _JSON_TYPES.get(str(spec.get("type") or ""), Any)
        desc = str(spec.get("description") or "")[:200]
        if key in required:
            fields[key] = (py, Field(..., description=desc))
        else:
            fields[key] = (Optional[py], Field(default=None, description=desc))
    return create_model(f"MCPArgs_{abs(hash(model_name))}", **fields)


def build_tools(specs: list[dict]) -> list[Any]:
    """把工具规格转成 LangChain StructuredTool；名字带 mcp__server__tool 前缀。"""
    from langchain_core.tools import StructuredTool

    out: list[Any] = []
    for spec in specs:
        server_name, tool_name = spec["server"], spec["tool"]

        async def _run(_server=server_name, _tool=tool_name, **kwargs: Any) -> str:
            return await call_tool(_server, _tool, kwargs)

        out.append(StructuredTool.from_function(
            coroutine=_run, name=spec["qualified"],
            description=(spec.get("description") or f"MCP 工具 {tool_name}")[:1000],
            args_schema=_args_model(spec["qualified"], spec.get("schema")),
        ))
    return out


async def tools_for(skill: str, caps: dict | None) -> tuple[list[Any], str]:
    """按技能与能力开关给出本轮可用的 MCP 工具；非问答技能不授予外部工具。"""
    if skill != "general_qa" or (caps is not None and not caps.get("tools", True)):
        return [], "off"
    key, specs = await discover()
    if not specs:
        return [], key
    from . import skills as _skills
    disabled = _skills.disabled_tools()
    specs = [s for s in specs if s["qualified"] not in disabled]
    return build_tools(specs), key


def summary() -> dict:
    """轻量状态（不触发连接）：开启状态、配置服务器与最近一次发现的工具数。"""
    items = servers()
    return {"enabled": enabled(), "servers": [s["name"] for s in items],
            "tools": len(_last_specs)}
