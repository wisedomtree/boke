"""运行时设置：环境变量配置之上的一层可持久化覆盖（settings.json）。

优先级：运行时覆盖 > 环境变量/默认值。
- retrieval_mode / top_k / agent_allow_write / temperature / chunk_size / chunk_overlap /
  embedding_model / schema 可经「设置中心 → AI 设置 / 检索与生成 / 知识编译」修改；
- 其余配置仍只读环境变量（config.Settings），不在此层。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .config import settings

_LOCK = threading.Lock()
_PATH: Path = settings.data_root / "settings.json"
_KEYS = ("retrieval_mode", "top_k", "min_score", "agent_allow_write",
         "temperature", "chunk_size", "chunk_overlap",
         "embedding_model", "schema",
         "vector_backend", "rebuild_on_startup", "rebuild_batch", "embed_batch_size",
         "git_enabled", "git_auto_commit", "git_ignore",
         "eval_set_path", "eval_dashboard",
         "llm_keys",
         "chunker_strategy", "chunker_params",
         "rrf_k", "query_rewrite", "rerank_enabled",
         "ai_web_url", "ai_harness_url", "default_ai_service",
         "compile_advanced",
         # Agent 运维层（v2.0 M2）：治理开关一律落后端 settings.json
         "agent_write_policy", "agent_tools_disabled",
         "agent_memory_enabled", "agent_memory_profile_limit",
         "agent_context_enabled", "agent_context_max_turns",
         "agent_context_keep_turns", "agent_context_max_tokens",
         "agent_max_steps", "agent_max_tokens", "agent_retry_attempts",
         "agent_activity_retention_days", "agent_management_jobs",
         # 只读 MCP 外部工具（P2）：服务器配置与总开关
         "agent_mcp_enabled", "agent_mcp_servers",
         # 开放 API（只读）：作者可在设置中心启停（默认关闭，开关值落 settings.json）
         "open_api_enabled",
         # IM 出站推送（ADR-99）：单向消息，默认关闭
         "notify_enabled", "notify_webhook", "notify_channel",
         # 工作台个人化（ADR-102）：左栏固定顺序 / 桌面图标与壁纸 / 网页收藏，随账号同步
         "workbench_ui")
_overrides: dict[str, object] = {}


def _load() -> None:
    global _overrides
    try:
        if _PATH.is_file():
            data = json.loads(_PATH.read_text(encoding="utf-8"))
            _overrides = {k: v for k, v in data.items() if k in _KEYS}
        else:
            _overrides = {}
    except Exception:
        _overrides = {}


_load()


def get(name: str):
    """读取运行时设置；未覆盖时回落到环境变量/默认值。"""
    with _LOCK:
        if name in _overrides:
            return _overrides[name]
    # 别名映射：前端统一用 embedding_model / schema / temperature；配置层用 embed_model / compile_schema / llm_temperature
    if name == "llm_keys":
        return []  # 未配置任何 LLM 账号；真正取值走 llm_config()（fallback 到环境变量）
    if name == "embedding_model":
        return settings.embed_model
    if name == "schema":
        return dict(settings.compile_schema)
    if name == "temperature":
        return settings.llm_temperature
    # 设置中心重设计新增键：有显式默认，避免缺失时 AttributeError
    if name == "chunker_strategy":
        return "markdown_structural"
    if name == "chunker_params":
        return {"recursive_min_chunk_size": 100, "semantic_threshold": 0.62}
    if name == "rrf_k":
        return 60
    if name == "query_rewrite":
        return False
    if name == "rerank_enabled":
        return True
    if name == "ai_web_url":
        return "https://chat.deepseek.com"
    if name == "ai_harness_url":
        return ""
    if name == "default_ai_service":
        return "boke"
    if name == "compile_advanced":
        return {"summary_len": 160, "tags_min": 1, "tags_max": 5,
                "key_points_min": 3, "key_points_max": 8,
                "aliases_max": 5, "sections_max": 8}
    # Agent 运维层默认值：默认 confirm（写操作待用户确认），保证安全边界先于功能
    if name == "agent_write_policy":
        return "confirm"
    if name == "agent_tools_disabled":
        return []
    if name == "agent_memory_enabled":
        return True
    if name == "agent_memory_profile_limit":
        return 1800
    if name == "agent_context_enabled":
        return True
    if name == "agent_context_max_turns":
        return 12
    if name == "agent_context_keep_turns":
        return 4
    if name == "agent_context_max_tokens":
        return 6000
    if name == "agent_max_steps":
        return 6
    if name == "agent_max_tokens":
        return 8000
    if name == "agent_retry_attempts":
        return 2
    if name == "agent_activity_retention_days":
        return 90
    if name == "agent_management_jobs":
        return {"collect_digest": True, "kb_inventory": True, "wiki_curate": True}
    # 只读 MCP：默认关闭；服务器由作者在设置中心显式配置（stdio 本地子进程）
    if name == "agent_mcp_enabled":
        return False
    if name == "agent_mcp_servers":
        return []
    # IM 出站推送：默认关闭、无地址、渠道自动识别
    if name == "notify_enabled":
        return False
    if name == "notify_webhook":
        return ""
    if name == "notify_channel":
        return "auto"
    # 工作台个人化：未保存过时返回空对象，由前端填默认值（避免把默认布局硬编码进后端）
    if name == "workbench_ui":
        return {}
    return getattr(settings, name)


def all() -> dict[str, object]:
    # llm_keys 由 /api/settings/ai 专用，避免泄漏到 agent/kb 等离散 DTO
    return {k: get(k) for k in _KEYS if k != "llm_keys"}


def llm_config() -> dict[str, str]:
    """解析当前生效的 LLM 连接：运行时启用的 Key 优先，其次回落到环境变量。

    返回 {api_key, base_url, model, source}；source ∈ {"runtime", "env"}。
    供 llm_adapter / langgraph_agent / embedder 统一取连接串，保证 UI 配置即改即生效。
    """
    keys = get("llm_keys")
    if isinstance(keys, list):
        for k in keys:
            if not isinstance(k, dict):
                continue
            key = str(k.get("key") or "").strip()
            if k.get("enabled") and key:
                return {
                    "api_key": key,
                    "base_url": str(k.get("base_url") or "").strip() or settings.llm_base_url,
                    "model": str(k.get("model") or "").strip() or settings.llm_model,
                    "source": "runtime",
                }
    return {"api_key": settings.llm_api_key, "base_url": settings.llm_base_url,
            "model": settings.llm_model, "source": "env"}


def set(name: str, value) -> None:
    with _LOCK:
        _load()
        _overrides[name] = value
        _PATH.parent.mkdir(parents=True, exist_ok=True)
        _PATH.write_text(json.dumps(_overrides, ensure_ascii=False, indent=2), encoding="utf-8")


def set_many(items: dict[str, object]) -> None:
    """批量写入：一次读 + 一次全量写盘。

    逐键调用 set() 会让保存一次设置触发 9~11 次「读文件 + 全量写回」，批量接口用于消除放大。
    """
    if not items:
        return
    with _LOCK:
        _load()
        _overrides.update(items)
        _PATH.parent.mkdir(parents=True, exist_ok=True)
        _PATH.write_text(json.dumps(_overrides, ensure_ascii=False, indent=2), encoding="utf-8")
