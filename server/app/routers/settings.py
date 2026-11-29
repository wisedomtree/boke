"""设置中心：AI 设置 / 检索与生成 / 知识编译 的运行时配置（读写 settings.json，覆盖环境变量）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .. import runtime_settings
from ..auth import require_author
from ..config import settings as app_settings

router = APIRouter(prefix="/api/settings", tags=["settings"],
                   dependencies=[Depends(require_author)])

RETRIEVAL_MODES = ("fast", "balanced", "quality")


class AgentSettings(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    retrieval_mode: str = Field(default="balanced", description="fast|balanced|quality")
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0, ge=0.0, le=0.95, description="相似度阈值：低于该相关度不返回，0=不过滤")
    agent_allow_write: bool = Field(default=False, description="是否允许 Agent 写回 LLMwiki")
    # —— AI 设置（BokeAgent）——
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="LLM 采样温度")
    # —— 检索与生成（全流程）——
    chunk_size: int = Field(default=600, ge=100, le=2000, description="切片大小（字符）")
    chunk_overlap: int = Field(default=80, ge=0, le=400, description="切片重叠长度（字符）")
    embedding_model: str = Field(default="text-embedding-v1", description="向量化模型名")
    # —— 知识编译（Schema）——
    compile_schema: dict = Field(
        default_factory=lambda: {"summary_len": 160, "tags": "auto", "links": "auto"},
        alias="schema", description="编译 Schema：summary_len 摘要长度 / tags 标签方式 / links 关联规则")


@router.get("/agent")
def get_agent_settings() -> dict:
    return AgentSettings(**runtime_settings.all()).model_dump(by_alias=True)


@router.put("/agent")
def put_agent_settings(body: AgentSettings, _author=Depends(require_author)) -> dict:
    if body.retrieval_mode not in RETRIEVAL_MODES:
        raise HTTPException(status_code=400, detail="retrieval_mode 必须是 fast/balanced/quality")
    runtime_settings.set_many({
        "retrieval_mode": body.retrieval_mode,
        "top_k": body.top_k,
        "min_score": body.min_score,
        "agent_allow_write": body.agent_allow_write,
        "temperature": body.temperature,
        "chunk_size": body.chunk_size,
        "chunk_overlap": body.chunk_overlap,
        "embedding_model": body.embedding_model,
        "schema": body.compile_schema,
    })
    return runtime_settings.all()


# —— M5：索引与版本管理 + Git + 评估 分区（只读给前端，写需作者）——

VECTOR_BACKENDS = ("bruteforce", "sqlite_vec")


class InfraSettings(BaseModel):
    # 索引与版本管理
    vector_backend: str = Field(default="bruteforce", description="bruteforce|sqlite_vec（M4 预留）")
    rebuild_on_startup: bool = Field(default=True, description="启动时后台增量重建")
    rebuild_batch: int = Field(default=200, ge=50, le=500, description="重建分页批次")
    embed_batch_size: int = Field(default=64, ge=1, le=4096, description="Embedding 批量节流")
    # 版本管理（Git）
    git_enabled: bool = Field(default=False, description="数据根 Git 版本化开关")
    git_auto_commit: bool = Field(default=False, description="导入/编译/删除后自动提交")
    git_ignore: str = Field(default="", description="追加到 .gitignore 的用户忽略规则")
    # 评估
    eval_set_path: str = Field(default="eval/set.json", description="固定评估集路径（相对数据根）")
    eval_dashboard: bool = Field(default=True, description="健康度/检索看板开关")
    # 开放 API（只读，ADR-98）：默认关闭，Key 在设置中心手动创建
    open_api_enabled: bool = Field(default=False, description="开放 API 总开关（关闭时 v1 接口一律 401）")
    # IM 出站推送（ADR-99）：单向消息，默认关闭
    notify_enabled: bool = Field(default=False, description="IM 通知总开关（简报等出站推送）")
    notify_webhook: str = Field(default="", description="飞书/企业微信/通用 Webhook 地址")
    notify_channel: str = Field(default="auto", description="auto|feishu|wecom|generic")


@router.get("/kb")
def get_infra_settings() -> dict:
    data = InfraSettings(**runtime_settings.all()).model_dump()
    data["data_root"] = str(app_settings.data_root)  # 只读展示：数据位置透明化（N19）
    return data


# —— 设置中心重设计：LLM Key 后端接入（runtime_settings.llm_keys；读需登录，写需作者）——

_LLM_PROVIDERS = ("demo", "doubao", "openai")
_LLM_KEY_FIELDS = ("id", "name", "provider", "base_url", "key", "model", "enabled")


class LlmKeysSettings(BaseModel):
    llm_keys: list[dict] = Field(default_factory=list, description="可配置的 LLM 账号列表（启用者优先）")


def _sanitize_llm_keys(items: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    for k in items:
        if not isinstance(k, dict):
            continue
        provider = str(k.get("provider") or "openai")
        if provider not in _LLM_PROVIDERS:
            provider = "openai"
        cleaned.append({
            "id": str(k.get("id") or "")[:80],
            "name": str(k.get("name") or "")[:80],
            "provider": provider,
            "base_url": str(k.get("base_url") or "").strip()[:500],
            "key": str(k.get("key") or "").strip()[:500],
            "model": str(k.get("model") or "").strip()[:200],
            "enabled": bool(k.get("enabled", True)),
        })
    return cleaned


def _mask_llm_key(k: dict) -> dict:
    """C-4：出站一律掩码。key 置空（前端按空值保留本地明文），另给 has_key 与尾号。"""
    key = str(k.get("key") or "")
    return {
        "id": k.get("id", ""), "name": k.get("name", ""), "provider": k.get("provider", "openai"),
        "base_url": k.get("base_url", ""), "model": k.get("model", ""),
        "enabled": bool(k.get("enabled", True)), "key": "",
        "has_key": bool(key), "key_hint": f"****{key[-4:]}" if len(key) >= 8 else "",
    }


def _merge_llm_keys(incoming: list[dict], existing: list[dict]) -> list[dict]:
    """写入语义：空 key = 保持原值（避免前端拿到掩码后把真 Key 覆盖成空）。"""
    old_by_id = {str(k.get("id")): k for k in existing if isinstance(k, dict)}
    merged: list[dict] = []
    for k in incoming:
        old = old_by_id.get(str(k.get("id")))
        if old and not k.get("key"):
            k = {**k, "key": str(old.get("key") or "")}
        merged.append(k)
    return merged


@router.get("/ai")
def get_llm_settings() -> dict:
    raw = runtime_settings.get("llm_keys")
    keys = raw if isinstance(raw, list) else []
    active = runtime_settings.llm_config()
    return {
        "llm_keys": [_mask_llm_key(k) for k in keys if isinstance(k, dict)],
        "active": {"model": active["model"], "base_url": active["base_url"],
                   "has_key": bool(active["api_key"]), "source": active["source"]},
    }


@router.put("/ai")
def put_llm_settings(body: LlmKeysSettings, _author=Depends(require_author)) -> dict:
    cleaned = _sanitize_llm_keys(body.llm_keys)
    existing = runtime_settings.get("llm_keys")
    existing = existing if isinstance(existing, list) else []
    cleaned = _merge_llm_keys(cleaned, existing)
    runtime_settings.set_many({"llm_keys": cleaned})
    active = runtime_settings.llm_config()
    # 变更后让 Agent 熔断器复位/重算（下次调用即用新 Key）
    try:
        from ..ai import agent_service
        agent_service.capabilities()
    except Exception:  # noqa: BLE001 探测失败不影响保存
        pass
    return {"llm_keys": [_mask_llm_key(k) for k in cleaned], "saved": True,
            "active": {"model": active["model"], "base_url": active["base_url"],
                       "has_key": bool(active["api_key"]), "source": active["source"]}}


@router.put("/kb")
def put_infra_settings(body: InfraSettings, _author=Depends(require_author)) -> dict:
    if body.vector_backend not in VECTOR_BACKENDS:
        raise HTTPException(status_code=400, detail="vector_backend 必须是 bruteforce/sqlite_vec")
    from ..notify import CHANNELS
    if body.notify_channel not in CHANNELS:
        raise HTTPException(status_code=400, detail="notify_channel 必须是 auto/feishu/wecom/generic")
    was_enabled = bool(runtime_settings.get("git_enabled"))
    runtime_settings.set_many({
        name: getattr(body, name)
        for name in ("vector_backend", "rebuild_on_startup", "rebuild_batch", "embed_batch_size",
                     "git_enabled", "git_auto_commit", "git_ignore",
                     "eval_set_path", "eval_dashboard", "open_api_enabled",
                     "notify_enabled", "notify_webhook", "notify_channel")
    })
    # 启用 git 时立即物化仓库并写入 .gitignore（含用户 git_ignore 规则）
    if body.git_enabled and not was_enabled:
        from ..knowledge import git_service
        git_service.ensure_repo()
    return runtime_settings.all()


class NotifyTestBody(BaseModel):
    text: str = Field(default="", max_length=500, description="自定义测试文案（可空）")


@router.post("/notify/test")
def test_notify(body: NotifyTestBody | None = None, _author=Depends(require_author)) -> dict:
    """发送测试消息：忽略总开关，但要求已配置合法 Webhook。

    错误分级（前端据此提示）：未配置/URL 非法 → 400；网络或平台拒绝 → 502。
    """
    from .. import notify
    text = (body.text if body else "").strip() or "Boke 通知连通性测试：收到这条消息即配置成功。"
    res = notify.send(text, force=True)
    if res.get("status") == "skipped":
        raise HTTPException(status_code=400, detail=res.get("reason") or "通知未配置")
    if res.get("status") == "failed":
        reason = str(res.get("reason") or "")
        if "http/https" in reason:
            raise HTTPException(status_code=400, detail=reason)
        raise HTTPException(status_code=502, detail=reason)
    return res


# ===== 设置中心重设计 G5：检索与生成（retrieve 分组） =====

CHUNKER_IDS = ("markdown_structural", "fixed_window", "recursive", "semantic")


class RetrieveSettings(BaseModel):
    # 检索
    retrieval_mode: str = Field(default="balanced", description="fast|balanced|quality")
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0, ge=0.0, le=0.95, description="相似度阈值：0=不过滤")
    rrf_k: int = Field(default=60, ge=1, le=500, description="RRF 融合常数")
    query_rewrite: bool = Field(default=False, description="真 LLM 下是否先改写查询再检索")
    rerank_enabled: bool = Field(default=True, description="启发式 rerank（词覆盖/标题/整串命中）")
    # 切分
    chunker_strategy: str = Field(default="markdown_structural")
    chunker_params: dict = Field(default_factory=dict)
    chunk_size: int = Field(default=600, ge=100, le=2000)
    chunk_overlap: int = Field(default=80, ge=0, le=400)
    # 向量化
    embedding_model: str = Field(default="text-embedding-v1")
    embed_batch_size: int = Field(default=64, ge=1, le=4096)


@router.get("/retrieve")
def get_retrieve_settings() -> dict:
    return RetrieveSettings(**{
        "retrieval_mode": runtime_settings.get("retrieval_mode"),
        "top_k": runtime_settings.get("top_k"),
        "min_score": runtime_settings.get("min_score"),
        "rrf_k": runtime_settings.get("rrf_k"),
        "query_rewrite": runtime_settings.get("query_rewrite"),
        "rerank_enabled": runtime_settings.get("rerank_enabled"),
        "chunker_strategy": runtime_settings.get("chunker_strategy"),
        "chunker_params": runtime_settings.get("chunker_params"),
        "chunk_size": runtime_settings.get("chunk_size"),
        "chunk_overlap": runtime_settings.get("chunk_overlap"),
        "embedding_model": runtime_settings.get("embedding_model"),
        "embed_batch_size": runtime_settings.get("embed_batch_size"),
    }).model_dump()


@router.put("/retrieve")
def put_retrieve_settings(body: RetrieveSettings, _author=Depends(require_author)) -> dict:
    if body.retrieval_mode not in RETRIEVAL_MODES:
        raise HTTPException(status_code=400, detail="retrieval_mode 必须是 fast/balanced/quality")
    if body.chunker_strategy not in CHUNKER_IDS:
        raise HTTPException(status_code=400, detail="未知切分策略：" + body.chunker_strategy)
    runtime_settings.set_many({
        name: getattr(body, name)
        for name in ("retrieval_mode", "top_k", "min_score", "rrf_k", "query_rewrite",
                     "rerank_enabled",
                     "chunker_strategy", "chunker_params", "chunk_size", "chunk_overlap",
                     "embedding_model", "embed_batch_size")
    })
    return get_retrieve_settings()


@router.get("/strategies")
def list_strategies() -> dict:
    """切分策略清单 + 参数 schema（前端 ChunkerSettings 据此动态渲染）。"""
    from ..knowledge.chunkers import strategy_manifest
    return {"strategies": strategy_manifest(),
            "current": runtime_settings.get("chunker_strategy")}


# ===== 设置中心重设计：知识编译约束（compile 分组） =====

_COMPILE_DEFAULTS = {"summary_len": 160, "tags_min": 1, "tags_max": 5,
                     "key_points_min": 3, "key_points_max": 8,
                     "aliases_max": 5, "sections_max": 8}


class CompileSettings(BaseModel):
    compile_advanced: dict = Field(default_factory=lambda: dict(_COMPILE_DEFAULTS),
                                   description="编译约束：摘要长度/标签/要点/别名/小节区间")


def _sanitize_compile(d: dict) -> dict:
    out = dict(_COMPILE_DEFAULTS)
    for k, v in (d or {}).items():
        if k in out and isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = int(v)
    return out


@router.get("/compile")
def get_compile_settings() -> dict:
    ca = runtime_settings.get("compile_advanced")
    return {"compile_advanced": _sanitize_compile(ca if isinstance(ca, dict) else {})}


@router.put("/compile")
def put_compile_settings(body: CompileSettings, _author=Depends(require_author)) -> dict:
    cleaned = _sanitize_compile(body.compile_advanced)
    runtime_settings.set_many({"compile_advanced": cleaned})
    return {"compile_advanced": cleaned}