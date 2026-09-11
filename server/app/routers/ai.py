"""AI 统一管理：服务注册表 + 知识库进入管线（记录/收集→LLMwiki 状态与增删控制）。

本仓库 agent 维护 LLMwiki；deepseek-harness 需本地插件连接；deepseek 网页端起“免费澄清/聊天”入口。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..ai import ledger as ledger_service
from ..ai import wiki_ops, agent_service, call_logs
from ..auth import require_author

router = APIRouter(prefix="/api", tags=["ai"], dependencies=[Depends(require_author)])


@router.get("/ai/status")
def ai_status() -> dict:
    """Agent 运行时状态（N24/新手知情权）：真实 LLM vs demo、embedder 模式。"""
    return agent_service.capabilities()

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