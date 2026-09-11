"""AI Agent 门面：根据依赖与配置决定走「真 LangGraph 智能体」还是「离线 demo」。

统一入口 run / stream，对外契约不变：
- 有 langgraph + 已配置 LLM key → 真 agent（工具调用/溯源/token 统计）；
- 否则 → 既有模板 demo（离线可演示，slot 不瘫痪）。
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, AsyncGenerator

from .. import runtime_settings
from . import langgraph_agent, llm_adapter, skills
from ..models.schemas import AgentAnswer, AgentToolCall
from ..knowledge import search_service

logger = logging.getLogger("boke.agent")


def _real_ok() -> bool:
    return langgraph_agent.AVAILABLE and llm_adapter.has_llm()


def capabilities() -> dict:
    """运行时状态（新手知情权）：真实 LLM vs 离线 demo、embedder 实际模式。"""
    from ..config import settings
    return {
        "mode": "real" if _real_ok() else "demo",
        "llm": {"configured": llm_adapter.has_llm(),
                "model": settings.llm_model,
                "base_url": settings.llm_base_url},
        "embedder": {"mode": "remote" if settings.llm_api_key else "hash",
                     "model": runtime_settings.get("embedding_model"),
                     "dim": settings.vector_dim},
    }


def _resolve(query: str, scope: str, mode: str, skill: str | None) -> tuple[str, str, str]:
    mode = mode or runtime_settings.get("retrieval_mode")
    skill = skills.resolve_skill(skill, scope)
    return query, scope, mode, skill


def run(query: str, scope: str, mode: str | None, skill: str | None = None) -> AgentAnswer:
    query, scope, mode, skill = _resolve(query, scope, mode, skill)
    from . import call_logs
    if _real_ok():
        try:
            with call_logs.timed("boke", "ask", query=query):
                ans = asyncio.run(langgraph_agent.run(query, scope, mode, skill))
            return ans
        except Exception as e:  # noqa: BLE001
            logger.warning("langgraph agent 运行失败，回退 demo：%s", e)
    ans = AgentAnswer(**plan(query, scope, mode))
    call_logs.record("boke", "ask", "demo", query=query)
    return ans


async def stream(query: str, scope: str, mode: str | None, skill: str | None = None
                 ) -> AsyncGenerator[dict[str, Any], None]:
    from . import call_logs
    query, scope, mode, skill = _resolve(query, scope, mode, skill)
    if _real_ok():
        try:
            async for ev in langgraph_agent.stream(query, scope, mode, skill):
                yield ev
            call_logs.record("boke", "stream", "ok", query=query)
            return
        except Exception as e:  # noqa: BLE001
            logger.warning("langgraph agent 流式失败，回退 demo：%s", e)
            yield {"event": "plan_start",
                   "data": {"query": query, "scope": scope, "mode": mode,
                            "note": "real agent 不可用，回退离线 demo"}}
    async for ev in _demo_stream(query, scope, mode):
        yield ev
    call_logs.record("boke", "stream", "demo", query=query)


# ---------- 离线 demo（原实现，保留为回退） ----------

def plan(query: str, scope: str, mode: str) -> dict[str, Any]:
    """离线/广播式规划：直接以检索结果构建回答（无需真实 LLM 也能演示完整管线）。"""
    res = search_service.unified_search(query, scope=scope, mode=mode)
    hits = [search_service.SearchHit(**h) for h in res["hits"]]
    calls = [
        AgentToolCall(name="kb_search" if scope != "llmwiki" else "llmwiki_search",
                      params={"query": query, "scope": scope, "top_k": runtime_settings.get("top_k")},
                      result_summary=f"{len(hits)} 条来源"),
    ]
    sources: list = []
    ctx_lines = []
    for h in hits:
        src = h.source
        if src:
            sources.append(src)
            loc = src.source_type + ("/" + src.source_path if src.source_path else "")
            ctx_lines.append(f"[{loc}] {src.source_content}")
    context = "\n".join(ctx_lines) or "（无相关来源）"
    answer = _demo_answer(query, scope, hits, context)
    return {"answer": answer, "tool_calls": calls, "sources": sources,
            "token_usage": _usage(query, context, answer), "mode": mode}


def _demo_answer(query: str, scope: str, hits, context: str) -> str:
    if not hits:
        return (f"在{_scope_name(scope)}中未找到与「{query}」直接相关的条目。"
                "建议补充知识到知识库，或换一个关键词。")
    lines = [f"## 关于「{query}」的检索结果",
             f"根据 {_scope_name(scope)} 中 {len(hits)} 条来源，摘录与结论如下：", ""]
    for i, h in enumerate(hits[:3], 1):
        src = h.source
        loc = (src.source_type + ("/" + src.source_path if src.source_path else ""))
        lines.append(f"{i}. **{h.title}**（{loc}）：{src.source_content[:160]}")
        lines.append("")
    lines.append("> 以上为基于来源的检索摘要（demo 模式）。配置 DeepSeek key 后，"
                 "此处将由 LangGraph 智能体基于来源生成更完整的回答。")
    return "\n".join(lines)


def _scope_name(scope: str) -> str:
    return {"unified": "全库", "personal": "个人层", "llmwiki": "LLMwiki"}.get(scope, scope)


def _usage(q: str, ctx: str, ans: str) -> dict[str, int]:
    return {"prompt_tokens": llm_adapter.estimate_tokens(q + ctx),
            "completion_tokens": llm_adapter.estimate_tokens(ans),
            "total_tokens": llm_adapter.estimate_tokens(q + ctx + ans)}


async def _demo_stream(query: str, scope: str, mode: str) -> AsyncGenerator[dict[str, Any], None]:
    """demo 的 SSE 流式（离线模板）。"""
    p = plan(query, scope, mode)
    yield {"event": "plan_start", "data": {"query": query, "scope": scope, "mode": mode}}
    for c in p["tool_calls"]:
        yield {"event": "tool_call", "data": c.model_dump()}
    if p["sources"]:
        yield {"event": "sources", "data": [s.model_dump() for s in p["sources"]]}
    yield {"event": "answer_start", "data": {"mode": mode, "demo": True}}
    for i in range(0, len(p["answer"]), 24):
        yield {"event": "delta", "data": p["answer"][i:i + 24]}
    yield {"event": "done", "data": {"answer": p["answer"],
                                     "sources": [s.model_dump() for s in p["sources"]],
                                     "token_usage": p["token_usage"]}}