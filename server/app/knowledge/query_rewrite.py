"""查询改写：检索前把用户原问题改写成更易召回的查询。

为什么放在知识层：
- 语义是「检索前预处理」，只影响本次召回，不落库、不改写会话历史；
- Agent 工具、`/api/search`、检索实验台共用同一实现，避免各写一套。

边界（设置中心 `query_rewrite` 的唯一消费方）：
- 开关关闭 / 未配置 LLM / 空查询 → 原样返回，零额外开销；
- 任何异常静默回退原查询：改写是增强项，不能让检索因模型不可用而失败；
- 结果只做短 TTL 内存缓存（10 分钟），不持久化，也不递归改写。
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Callable

from .. import runtime_settings

logger = logging.getLogger("boke.retrieval.rewrite")

_CACHE_MAX = 256
_CACHE_TTL = 600.0
_cache: "OrderedDict[str, tuple[float, str]]" = OrderedDict()
_lock = threading.Lock()

# 轻量计数：给测试与后续观测面板一个可读口径，不落库
_stats = {"calls": 0, "rewritten": 0, "cache_hits": 0, "errors": 0, "skipped": 0}

_SYSTEM = (
    "你是检索查询改写器。把用户问题改写成一条更适合全文与向量检索的查询：\n"
    "1) 保留人名、术语、产品名、时间等关键实体，不要替换成同义词；\n"
    "2) 可补充少量同义关键词，让查询更具体；\n"
    "3) 只输出一行改写后的查询，不要解释、不要引号、不要任何前缀；\n"
    "4) 原问题已经足够清晰时，原样输出。"
)

_PREFIXES = ("改写：", "改写:", "查询：", "查询:", "Query:", "query:")


def _default_llm(messages: list[dict]) -> str:
    """真实改写调用：走轻任务档位（配置了小模型时自动用小模型）。"""
    from ..ai import llm_adapter
    return llm_adapter.chat(messages, task="extract", max_tokens=80)


def _clean(raw: str) -> str:
    """清洗模型输出：取首个非空行，去前缀/引号；超长或空则视为无效。"""
    line = ""
    for part in (raw or "").splitlines():
        s = part.strip()
        if s:
            line = s
            break
    if not line:
        return ""
    for prefix in _PREFIXES:
        if line.startswith(prefix):
            line = line[len(prefix):].strip()
            break
    line = line.strip("`'\"“”‘’ ")
    return line if 0 < len(line) <= 200 else ""


def _cache_get(query: str) -> str | None:
    now = time.time()
    with _lock:
        hit = _cache.get(query)
        if hit is None:
            return None
        if now - hit[0] >= _CACHE_TTL:
            _cache.pop(query, None)
            return None
        _cache.move_to_end(query)
        return hit[1]


def _cache_put(query: str, rewritten: str) -> None:
    with _lock:
        _cache[query] = (time.time(), rewritten)
        _cache.move_to_end(query)
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)


def rewrite(query: str, *, enabled: bool | None = None,
            llm_call: Callable[[list[dict]], str] | None = None) -> str:
    """返回检索用查询；不可用或失败时与原 query 完全一致。

    enabled=None 时读运行时设置（并检查是否真的有 LLM）；显式传参供调用方
    （如评测/基线）固定口径，llm_call 供单测注入，二者都不改变生产默认行为。
    """
    q = (query or "").strip()
    if not q:
        return ""

    injected = llm_call is not None
    if enabled is None:
        enabled = bool(runtime_settings.get("query_rewrite"))
        if enabled and not injected:
            from ..ai import llm_adapter
            enabled = llm_adapter.has_llm()
    if not enabled:
        return q

    if not injected:
        cached = _cache_get(q)
        if cached is not None:
            _stats["cache_hits"] += 1
            return cached

    try:
        raw = (llm_call or _default_llm)([
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": f"<query>{q}</query>"},
        ])
    except Exception as e:  # noqa: BLE001 改写失败必须回退，不能拖垮检索
        _stats["errors"] += 1
        logger.warning("查询改写失败，回退原查询：%s", e)
        return q

    _stats["calls"] += 1
    new = _clean(str(raw or ""))
    if not new:
        _stats["skipped"] += 1
        return q
    if not injected:
        _cache_put(q, new)
    _stats["rewritten"] += 1
    return new


def snapshot() -> dict:
    """改写器运行状态（缓存条数 + 计数），供排障与观测面板按需展示。"""
    with _lock:
        size = len(_cache)
    return {**_stats, "cache_size": size}
