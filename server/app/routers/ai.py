"""AI 统一管理：服务注册表 + 知识库进入管线（记录/收集→LLMwiki 状态与增删控制）。

本仓库 agent 维护 LLMwiki；deepseek-harness 需本地插件连接；deepseek 网页端起“免费澄清/聊天”入口。
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import runtime_settings
from ..ai import ledger as ledger_service
from ..ai import activity_log, skills, wiki_ops, agent_service, call_logs
from ..auth import require_author

router = APIRouter(prefix="/api", tags=["ai"], dependencies=[Depends(require_author)])


@router.get("/ai/status")
def ai_status() -> dict:
    """Agent 运行时状态（N24/新手知情权）：真实 LLM vs demo、embedder 模式。"""
    return agent_service.capabilities()


# ---- Agent 运维层（v2.0 M2）：权限矩阵 / 可信度 / 预算 / 记忆 / 上下文 / 管理任务 ----

@router.get("/ai/capabilities")
def ai_capabilities() -> dict:
    """能力清单：技能、工具、工作流、可信度规则、写策略与默认开关。"""
    return agent_service.capabilities()


def _ops_payload() -> dict:
    return {
        "writePolicy": skills.write_policy(),
        "writePolicies": list(skills.WRITE_POLICIES),
        "allowWrite": bool(runtime_settings.get("agent_allow_write")),
        "toolsDisabled": sorted(skills.disabled_tools()),
        "effectiveTools": {sid: skills.effective_tool_names(sid) for sid in skills.SKILLS},
        "memory": {
            "enabled": bool(runtime_settings.get("agent_memory_enabled")),
            "profileLimit": int(runtime_settings.get("agent_memory_profile_limit") or 0),
        },
        "context": {
            "enabled": bool(runtime_settings.get("agent_context_enabled")),
            "maxTurns": int(runtime_settings.get("agent_context_max_turns") or 0),
            "keepTurns": int(runtime_settings.get("agent_context_keep_turns") or 0),
            "maxTokens": int(runtime_settings.get("agent_context_max_tokens") or 0),
        },
        "budget": {
            "maxSteps": int(runtime_settings.get("agent_max_steps") or 0),
            "maxTokens": int(runtime_settings.get("agent_max_tokens") or 0),
            "retryAttempts": int(runtime_settings.get("agent_retry_attempts") or 0),
        },
        "activity": {
            "retentionDays": int(runtime_settings.get("agent_activity_retention_days") or 0),
        },
        "management": runtime_settings.get("agent_management_jobs") or {},
        "mcp": {
            "enabled": bool(runtime_settings.get("agent_mcp_enabled")),
            "servers": runtime_settings.get("agent_mcp_servers") or [],
        },
    }


@router.get("/ai/ops")
def get_agent_ops() -> dict:
    return _ops_payload()


class AgentOpsPatch(BaseModel):
    writePolicy: str | None = Field(None, pattern="^(blocked|confirm|auto)$")
    allowWrite: bool | None = None
    toolsDisabled: list[str] | None = None
    memory: dict | None = None
    context: dict | None = None
    budget: dict | None = None
    activity: dict | None = None
    management: dict | None = None
    mcp: dict | None = None


_MCP_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")


def _validate_mcp_servers(value) -> list[dict]:
    """校验并规范化 MCP 服务器配置（只读 Client，stdio 本地子进程）。"""
    if not isinstance(value, list):
        raise HTTPException(400, "mcp.servers 必须是数组")
    if len(value) > 8:
        raise HTTPException(400, "MCP 服务器最多 8 个")
    out: list[dict] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise HTTPException(400, "每个 MCP 服务器必须是对象")
        name = str(item.get("name") or "").strip()
        if not _MCP_NAME_RE.match(name):
            raise HTTPException(400, "MCP 服务器 name 仅允许字母/数字/下划线/短横线，1–24 位")
        if name in seen:
            raise HTTPException(400, f"MCP 服务器 name 重复：{name}")
        command = str(item.get("command") or "").strip()
        if not command:
            raise HTTPException(400, f"MCP 服务器 {name} 缺少 command")
        args = item.get("args") or []
        if not isinstance(args, list) or len(args) > 32 or not all(
                isinstance(a, (str, int, float)) for a in args):
            raise HTTPException(400, f"MCP 服务器 {name} 的 args 必须是 ≤32 个字符串数组")
        env = item.get("env") or {}
        if not isinstance(env, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
            raise HTTPException(400, f"MCP 服务器 {name} 的 env 必须是字符串键值对")
        allow = item.get("allow") or []
        if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
            raise HTTPException(400, f"MCP 服务器 {name} 的 allow 必须是字符串数组")
        try:
            timeout = float(item.get("timeout", 15))
        except (TypeError, ValueError):
            raise HTTPException(400, f"MCP 服务器 {name} 的 timeout 必须是数字") from None
        if not 1 <= timeout <= 60:
            raise HTTPException(400, f"MCP 服务器 {name} 的 timeout 需在 1–60 秒")
        out.append({"name": name, "command": command,
                    "args": [str(a) for a in args], "env": {str(k): str(v) for k, v in env.items()},
                    "allow": [str(a) for a in allow], "timeout": timeout,
                    "enabled": bool(item.get("enabled", True))})
        seen.add(name)
    return out


def _int_in(value, lo: int, hi: int, name: str) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{name} 必须是整数") from None
    if not lo <= n <= hi:
        raise HTTPException(400, f"{name} 需在 {lo}–{hi} 之间")
    return n


@router.put("/ai/ops")
def put_agent_ops(body: AgentOpsPatch, _author=Depends(require_author)) -> dict:
    """局部更新运维设置；只接受白名单字段并做范围校验。"""
    patch: dict = {}
    if body.writePolicy is not None:
        patch["agent_write_policy"] = body.writePolicy
    if body.allowWrite is not None:
        patch["agent_allow_write"] = bool(body.allowWrite)
    if body.toolsDisabled is not None:
        unknown = [n for n in body.toolsDisabled if n not in skills.TOOL_META]
        if unknown:
            raise HTTPException(400, f"未知工具：{', '.join(unknown)}")
        patch["agent_tools_disabled"] = list(dict.fromkeys(body.toolsDisabled))
    if body.memory is not None:
        if "enabled" in body.memory:
            patch["agent_memory_enabled"] = bool(body.memory["enabled"])
        if "profileLimit" in body.memory:
            patch["agent_memory_profile_limit"] = _int_in(
                body.memory["profileLimit"], 0, 8000, "记忆上限")
    if body.context is not None:
        c = body.context
        if "enabled" in c:
            patch["agent_context_enabled"] = bool(c["enabled"])
        if "maxTurns" in c:
            patch["agent_context_max_turns"] = _int_in(c["maxTurns"], 2, 40, "上下文轮数")
        if "keepTurns" in c:
            patch["agent_context_keep_turns"] = _int_in(c["keepTurns"], 0, 40, "保留轮数")
        if "maxTokens" in c:
            patch["agent_context_max_tokens"] = _int_in(c["maxTokens"], 1000, 32000,
                                                        "上下文 token 上限")
    if body.budget is not None:
        b = body.budget
        if "maxSteps" in b:
            patch["agent_max_steps"] = _int_in(b["maxSteps"], 1, 20, "步数上限")
        if "maxTokens" in b:
            patch["agent_max_tokens"] = _int_in(b["maxTokens"], 1000, 32000,
                                                "token 预算")
        if "retryAttempts" in b:
            patch["agent_retry_attempts"] = _int_in(b["retryAttempts"], 0, 3, "重试次数")
    if body.activity is not None and "retentionDays" in body.activity:
        patch["agent_activity_retention_days"] = _int_in(
            body.activity["retentionDays"], 7, 365, "日志保留天数")
    if body.management is not None:
        cur = dict(runtime_settings.get("agent_management_jobs") or {})
        for k, v in body.management.items():
            if k in ("collect_digest", "kb_inventory", "wiki_curate"):
                cur[k] = bool(v)
        patch["agent_management_jobs"] = cur
    if body.mcp is not None:
        if "enabled" in body.mcp:
            patch["agent_mcp_enabled"] = bool(body.mcp["enabled"])
        if "servers" in body.mcp:
            patch["agent_mcp_servers"] = _validate_mcp_servers(body.mcp["servers"])

    if patch:
        # 上下文保留轮数不得超过总轮数，防止设置组合自相矛盾
        max_turns = int(patch.get("agent_context_max_turns",
                                  runtime_settings.get("agent_context_max_turns")) or 0)
        keep = int(patch.get("agent_context_keep_turns",
                             runtime_settings.get("agent_context_keep_turns")) or 0)
        if keep > max_turns:
            patch["agent_context_keep_turns"] = max_turns
        runtime_settings.set_many(patch)
    return _ops_payload()


@router.get("/ai/activity")
def get_agent_activity(kind: str | None = None, status: str | None = None,
                       since: str | None = None, limit: int = 50,
                       offset: int = 0) -> dict:
    if kind is not None and kind not in activity_log.KINDS:
        raise HTTPException(400, f"kind 必须是 {'/'.join(activity_log.KINDS)}")
    if status is not None and status not in activity_log.STATUSES:
        raise HTTPException(400, f"status 必须是 {'/'.join(activity_log.STATUSES)}")
    return activity_log.list_logs(kind=kind, status=status, since=since,
                                  limit=limit, offset=offset)


@router.delete("/ai/activity")
def clear_agent_activity(before: str | None = None, _author=Depends(require_author)) -> dict:
    return {"removed": activity_log.clear(before)}


@router.post("/ai/jobs/{job_id}/run")
def run_agent_job(job_id: str, _author=Depends(require_author)) -> dict:
    """手动执行管理任务；产物写私有记录草稿，并记一条人类可读活动日志。"""
    from ..ai import maintenance
    fn = maintenance.JOBS.get(job_id)
    if fn is None:
        raise HTTPException(400, f"未知管理任务：{job_id}")
    try:
        r = fn()
        ok = bool(r.get("ok", True))
        activity_log.record("maintenance", r["title"], detail=r.get("detail", ""),
                            status="ok" if ok else "degraded",
                            refs={"job": job_id,
                                  "document_id": r.get("document_id", "")})
        return r
    except Exception as e:  # noqa: BLE001 任务失败也要留痕
        activity_log.record("maintenance", f"管理任务失败：{job_id}",
                            detail=str(e)[:200], status="failed", refs={"job": job_id})
        raise HTTPException(500, f"管理任务执行失败：{e}") from e

# ---- AI 服务注册表（结构化框架；powered 状态在后端真实能力接入后驱动）----
_REGISTRY = [
    {"id": "boke", "name": "Boke Agent", "kind": "agent",
     "desc": "维护 LLMwiki 的本项目智能体 · RAG 检索与整理日志", "has_logs": True, "online": True},
    {"id": "dsh", "name": "DeepSeek Harness", "kind": "connector",
     "desc": "本地 WebUI 服务 · 需启动 harness 并靠插件连接 Boke", "has_logs": False, "online": False},
    {"id": "deepseek-web", "name": "DeepSeek 网页端", "kind": "web",
     "desc": "右侧打开网页 · 免费澄清概念与聊天", "has_logs": False, "online": True,
     "url": "https://chat.deepseek.com"},
]


@router.get("/ai/services")
def list_services() -> list[dict]:
    return _REGISTRY


# ---- 设置中心重设计 G4：AI 调用记录（知情权看板） ----

_SERVICES = ("boke", "harness")


@router.get("/ai/logs")
def get_call_logs(service: str | None = None, limit: int = 50) -> dict:
    if service is not None and service not in _SERVICES:
        raise HTTPException(status_code=400, detail=f"service 必须是 {'/'.join(_SERVICES)}")
    return {"service": service, "logs": call_logs.list_logs(service, limit)}


@router.delete("/ai/logs")
def clear_call_logs(service: str | None = None, _author=Depends(require_author)) -> dict:
    if service is not None and service not in _SERVICES:
        raise HTTPException(status_code=400, detail=f"service 必须是 {'/'.join(_SERVICES)}")
    removed = call_logs.clear_logs(service)
    return {"removed": removed}


# ---- 设置中心重设计：连通探测（SSRF 防护：目标必须解析到 localhost/私有网段） ----
@router.get("/ai/connectivity")
def connectivity(target: str = "deepseek-web") -> dict:
    from .._ssrf import probe_target
    return probe_target(target)


class EmbedTestReq(BaseModel):
    text: str = Field(..., max_length=2000, description="向量化自检文本（≤2000 字符）")


@router.post("/ai/embed-test")
def embed_test(body: EmbedTestReq) -> dict:
    """向量化自检（设计 §5.3.2）：返回模式/模型/维度/耗时与样本向量，验证全链路可用。"""
    import time
    from ..knowledge import embedder
    from .. import runtime_settings
    start = time.time()
    vec = embedder.embed(body.text or "test")
    mode = "remote" if isinstance(embedder.get_embedder(), embedder.RemoteEmbedder) else "hash"
    return {"ok": True, "mode": mode,
            "model": str(runtime_settings.get("embedding_model")),
            "dim": len(vec), "latency_ms": int((time.time() - start) * 1000),
            "sample": vec[:5]}


class IngestSource(BaseModel):
    source_type: str = Field(..., pattern="^(record|collect)$")
    id: str = ""
    path: str = ""


@router.get("/llmwiki/ledger")
def ledger() -> dict:
    """进入知识库管线：记录/收集 → 是否已进入 LLMwiki。"""
    return ledger_service.build_ledger()


@router.post("/llmwiki/ingest-source")
def ingest_source(body: IngestSource, _author=Depends(require_author)) -> dict:
    """把记录/收集的一篇文档按增量挑选进入 LLMwiki。"""
    r = wiki_ops.ingest_into_wiki(body.source_type, body.id, body.path)
    if not r["ok"]:
        status = 404 if r["message"] == "记录不存在" else 400
        raise HTTPException(status, r["message"])
    return r


class EvictSource(BaseModel):
    source_type: str = Field(..., pattern="^(record|collect)$")
    id: str = ""
    path: str = ""


@router.post("/llmwiki/evict-source")
def evict_source(body: EvictSource, _author=Depends(require_author)) -> dict:
    """从知识库移除某篇（记录/收集引入的词条），可再按需重新进入。"""
    r = wiki_ops.evict_from_wiki(body.source_type, body.id, body.path)
    if not r["ok"]:
        status = 404 if r["message"] == "该文档尚未进入知识库" else 400
        raise HTTPException(status, r["message"])
    return r