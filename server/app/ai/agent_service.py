"""AI Agent 门面：根据依赖与配置决定走「真 LangGraph 智能体」还是「离线 demo」。

统一入口 run / stream，对外契约不变：
- 有 langgraph + 已配置 LLM key → 真 agent（工具调用/溯源/token 统计）；
- 否则 → 既有模板 demo（离线可演示，slot 不瘫痪）。
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any, AsyncGenerator

from .. import runtime_settings
from . import activity_log, langgraph_agent, llm_adapter, mcp_client, session_store, skills
from ..models.schemas import AgentAnswer, AgentToolCall
from ..knowledge import search_service

logger = logging.getLogger("boke.agent")


def _real_ok() -> bool:
    return langgraph_agent.AVAILABLE and llm_adapter.has_llm()


def capabilities() -> dict:
    """运行时状态（新手知情权）：真实 LLM vs 离线 demo、embedder 实际模式。

    P0 状态真实化：以 runtime_settings.llm_config() 为准（设置中心改 Key/模型即生效），
    不再直接读静态 settings，否则 UI 里换了模型、状态栏仍显示旧值。
    """
    from ..config import settings
    conf = runtime_settings.llm_config()
    real = _real_ok()
    return {
        "mode": "real" if real else "demo",
        "status": "online" if real else "degraded",
        "llm": {
            "configured": bool(conf.get("api_key")),
            "model": conf.get("model") or settings.llm_model,
            "base_url": conf.get("base_url") or settings.llm_base_url,
            "source": conf.get("source", "env"),   # runtime=设置中心配置 / env=环境变量
        },
        "embedder": {
            "mode": "remote" if conf.get("api_key") else "hash",
            "model": runtime_settings.get("embedding_model"),
            "dim": int(settings.vector_dim),
        },
        "retrieval": {
            "mode": runtime_settings.get("retrieval_mode"),
            "top_k": runtime_settings.get("top_k"),
            "rrf_k": runtime_settings.get("rrf_k"),
            "vector_backend": runtime_settings.get("vector_backend") or "bruteforce",
            "chunker": runtime_settings.get("chunker_strategy"),
        },
        "agent": {
            "langgraph": bool(langgraph_agent.AVAILABLE),
            "allow_write": bool(runtime_settings.get("agent_allow_write")),
            "write_policy": skills.write_policy(),
            "max_steps": int(runtime_settings.get("agent_max_steps") or 0),
            "max_tokens": int(runtime_settings.get("agent_max_tokens") or 0),
            "memory_enabled": bool(runtime_settings.get("agent_memory_enabled")),
            "context_enabled": bool(runtime_settings.get("agent_context_enabled")),
        },
        # 只读 MCP 外部工具：开启状态、已配置服务器与最近发现工具数（不触发连接）
        "mcp": mcp_client.summary(),
        # 能力清单与运行时状态同源下发，前端不硬编码技能 / 工具 / 可信度
        **{k: v for k, v in skills.capabilities().items() if k != "allowWrite"},
    }


def _resolve(query: str, scope: str, mode: str, skill: str | None) -> tuple[str, str, str]:
    mode = mode or runtime_settings.get("retrieval_mode")
    skill = skills.resolve_skill(skill, scope)
    return query, scope, mode, skill


def run(query: str, scope: str, mode: str | None, skill: str | None = None,
        caps: dict | None = None, session_id: str | None = None) -> AgentAnswer:
    query, scope, mode, skill = _resolve(query, scope, mode, skill)
    from . import call_logs
    started = time.monotonic()
    run_id, sid, trace_id, history = _begin_run(query, scope, mode, skill, session_id)
    degraded = ""
    if _real_ok():
        try:
            with call_logs.timed("boke", "ask", query=query):
                ans = asyncio.run(langgraph_agent.run(query, scope, mode, skill, caps,
                                                      history=history))
            ans.run_id, ans.session_id, ans.trace_id = run_id, sid, trace_id
            _record_chat(run_id, query, ans, started, "")
            # 非流式链路无事件流：按「模型一轮 + 工具调用」补最小步骤，耗时只对模型轮可信
            steps = [{"kind": "model", "name": "non-stream", "status": "ok",
                      "duration_ms": int((time.monotonic() - started) * 1000),
                      "detail": ""}]
            steps += [{"kind": "tool", "name": c.name, "status": "ok",
                       "duration_ms": None, "detail": ""} for c in ans.tool_calls]
            _finish_run(sid, run_id, query=query, answer=ans.answer,
                        tool_names=[c.name for c in ans.tool_calls], sources=ans.sources,
                        usage=ans.token_usage, trust=ans.trust,
                        degraded=ans.degraded_reason, started=started, steps=steps)
            return ans
        except Exception as e:  # noqa: BLE001
            degraded = _degraded_reason(e)
            logger.warning("langgraph agent 运行失败，回退 demo：%s", e)
    ans = AgentAnswer(**plan(query, scope, mode, caps), degraded_reason=degraded,
                      run_id=run_id, session_id=sid, trace_id=trace_id)
    call_logs.record("boke", "ask", "demo", query=query)
    _record_chat(run_id, query, ans, started, degraded or "")
    _finish_run(sid, run_id, query=query, answer=ans.answer,
                tool_names=[c.name for c in ans.tool_calls], sources=ans.sources,
                usage=ans.token_usage, trust=ans.trust, degraded=degraded,
                started=started,
                steps=[{"kind": "model", "name": "offline-demo", "status": "ok",
                        "duration_ms": int((time.monotonic() - started) * 1000),
                        "detail": "未配置模型或真实链路不可用"}])
    return ans


async def stream(query: str, scope: str, mode: str | None, skill: str | None = None,
                 caps: dict | None = None,
                 session_id: str | None = None) -> AsyncGenerator[dict[str, Any], None]:
    from . import call_logs
    query, scope, mode, skill = _resolve(query, scope, mode, skill)
    started = time.monotonic()
    run_id, sid, trace_id, history = _begin_run(query, scope, mode, skill, session_id)
    ids = {"run_id": run_id, "session_id": sid, "trace_id": trace_id}
    tool_names: list[str] = []
    source_count = 0
    trust = "low"
    degraded = ""
    final_answer = ""
    usage: dict[str, int] = {}
    source_rows: list[dict] = []
    steps: list[dict] = []          # P2：运行步骤瀑布，真实链路与 demo 都会落库
    if _real_ok():
        try:
            async for ev in langgraph_agent.stream(query, scope, mode, skill, caps,
                                                   steps=steps, history=history):
                _track(ev, tool_names)
                _stamp(ev, ids)
                if ev.get("event") == "sources":
                    source_rows = ev.get("data") or []
                    source_count = len(source_rows)
                elif ev.get("event") == "done":
                    d = ev.get("data") or {}
                    trust = d.get("trust", trust)
                    degraded = d.get("degraded_reason", "") or degraded
                    final_answer = d.get("answer", "") or final_answer
                    usage = d.get("token_usage", usage) or usage
                    source_rows = d.get("sources", source_rows) or source_rows
                yield ev
            call_logs.record("boke", "stream", "ok", query=query)
            _record_chat(run_id, query, None, started, degraded,
                         tool_names=tool_names, source_count=source_count, trust=trust)
            _finish_run(sid, run_id, query=query, answer=final_answer,
                        tool_names=tool_names, sources=source_rows, usage=usage,
                        trust=trust, degraded=degraded, started=started,
                        steps=steps)
            return
        except Exception as e:  # noqa: BLE001
            degraded = _degraded_reason(e)
            logger.warning("langgraph agent 流式失败，回退 demo：%s", e)
            yield {"event": "plan_start",
                   "data": {"query": query, "scope": scope, "mode": mode,
                            **ids,
                            "note": "real agent 不可用，回退离线 demo",
                            "degraded_reason": degraded}}
    async for ev in _demo_stream(query, scope, mode, caps):
        _track(ev, tool_names)
        _stamp(ev, ids)
        if ev.get("event") == "sources":
            source_rows = ev.get("data") or []
            source_count = len(source_rows)
        elif ev.get("event") == "done":
            d = ev.setdefault("data", {})
            if degraded:
                d["degraded_reason"] = degraded
            trust = d.get("trust", trust)
            degraded = d.get("degraded_reason", "") or degraded
            final_answer = d.get("answer", "") or final_answer
            usage = d.get("token_usage", usage) or usage
            source_rows = d.get("sources", source_rows) or source_rows
        yield ev
    call_logs.record("boke", "stream", "demo", query=query)
    if not steps:
        steps.append({"kind": "model", "name": "offline-demo", "status": "ok",
                      "duration_ms": int((time.monotonic() - started) * 1000),
                      "detail": "未配置模型或真实链路不可用"})
    _record_chat(run_id, query, None, started, degraded,
                 tool_names=tool_names, source_count=source_count, trust=trust)
    _finish_run(sid, run_id, query=query, answer=final_answer, tool_names=tool_names,
                sources=source_rows, usage=usage, trust=trust, degraded=degraded,
                started=started, steps=steps)


def _stamp(ev: dict[str, Any], ids: dict[str, str]) -> None:
    """把运行标识补进对外事件：只增字段，不改事件名与既有语义。"""
    if ev.get("event") not in ("plan_start", "done"):
        return
    data = ev.setdefault("data", {})
    if isinstance(data, dict):
        for k, v in ids.items():
            data.setdefault(k, v)


# ---------- 会话与运行落库（P0）：失败只记 warning，绝不影响回答 ----------

def _begin_run(query: str, scope: str, mode: str, skill: str,
               session_id: str | None) -> tuple[str, str, str, list[dict]]:
    """创建/复用会话、读取历史并落运行起点；返回 (run_id, session_id, trace_id, history)。"""
    run_id = uuid.uuid4().hex
    trace_id = run_id
    history: list[dict] = []
    try:
        sid = session_store.ensure_session(session_id, scope=scope, skill=skill,
                                           title_hint=query)
        # 历史必须在写入本轮用户消息之前读，否则当前问题会被重复注入
        keep = (max(0, int(runtime_settings.get("agent_context_keep_turns") or 0))
                if bool(runtime_settings.get("agent_context_enabled")) else 0)
        if keep:
            history = session_store.recent_messages(sid, limit=keep * 2)
        session_store.start_run(run_id, trace_id, sid, query=query, scope=scope,
                                skill=skill, mode=mode)
        session_store.append_message(sid, "user", query, run_id=run_id)
    except Exception as e:  # noqa: BLE001 落库失败不影响对话
        logger.warning("会话落库失败，按临时会话继续：%s", e)
        sid = (session_id or "").strip() or uuid.uuid4().hex
    return run_id, sid, trace_id, history


def _finish_run(session_id: str, run_id: str, *, query: str, answer: str,
                tool_names: list[str], sources: list, usage: dict,
                trust: str, degraded: str, started: float,
                steps: list[dict] | None = None) -> None:
    """落助手消息 + 运行结果。sources 允许是 SourceRef 或 dict。"""
    try:
        rows = [_src_row(s) for s in (sources or [])]
        if answer:
            session_store.append_message(session_id, "assistant", answer, run_id=run_id,
                                         trust=trust, sources=rows or None)
        session_store.finish_run(
            run_id, status="degraded" if degraded else "ok", trust=trust,
            degraded_reason=degraded, token_usage=usage, tool_calls=tool_names,
            source_count=len(rows),
            duration_ms=int((time.monotonic() - started) * 1000))
        if steps:
            session_store.add_run_steps(run_id, steps)
    except Exception as e:  # noqa: BLE001
        logger.warning("运行记录落库失败：%s", e)


def _src_row(src: Any) -> dict[str, Any]:
    if isinstance(src, dict):
        return src
    dump = getattr(src, "model_dump", None)
    return dump(mode="json") if dump else {}


def _track(ev: dict[str, Any], tool_names: list[str]) -> None:
    if ev.get("event") == "tool_call":
        name = (ev.get("data") or {}).get("name")
        if name:
            tool_names.append(name)


def _degraded_reason(err: Exception) -> str:
    if isinstance(err, langgraph_agent.AgentRunError):
        return str(err)
    return "Agent 运行异常，已切换离线兜底"


def _record_chat(run_id: str, query: str, ans: AgentAnswer | None, started: float,
                 degraded: str, *, tool_names: list[str] | None = None,
                 source_count: int = 0, trust: str = "") -> None:
    """一次对话运行记一条人类可读活动；失败打点不影响主流程。"""
    try:
        if ans is not None:
            tool_names = [c.name for c in ans.tool_calls]
            source_count = len(ans.sources)
            trust = ans.trust
            degraded = ans.degraded_reason or degraded
        activity_log.record(
            "chat", activity_log.chat_title(query, source_count, tool_names, degraded),
            detail=("可信度：" + {"high": "高（库内来源）", "medium": "中（含外部/推断）",
                                  "low": "低（无依据或推断）"}.get(trust, trust)) if trust else "",
            status="degraded" if degraded else "ok",
            run_id=run_id, duration_ms=int((time.monotonic() - started) * 1000),
            refs={"source_count": source_count, "tools": tool_names or []},
        )
    except Exception:  # noqa: BLE001
        pass


# ---------- 离线 demo（原实现，保留为回退） ----------

def plan(query: str, scope: str, mode: str, caps: dict | None = None) -> dict[str, Any]:
    """离线/广播式规划：直接以检索结果构建回答（无需真实 LLM 也能演示完整管线）。"""
    # 查库关闭时不触达知识层，避免「关掉查库仍出库内来源」的自相矛盾
    use_library = True if caps is None else bool(caps.get("library", True))
    res = (search_service.unified_search(query, scope=scope, mode=mode)
           if use_library else {"hits": []})
    hits = [search_service.SearchHit(**h) for h in res["hits"]]
    calls = ([
        AgentToolCall(name="kb_search" if scope != "llmwiki" else "llmwiki_search",
                      params={"query": query, "scope": scope, "top_k": runtime_settings.get("top_k")},
                      result_summary=f"{len(hits)} 条来源"),
    ] if use_library else [])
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
    # demo 的来源全部来自库内检索，有来源即可信度高，无来源为低
    trust = "high" if sources else "low"
    for src in sources:
        src.trust = "library"
    return {"answer": answer, "tool_calls": calls, "sources": sources,
            "token_usage": _usage(query, context, answer), "mode": mode,
            "trust": trust}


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


async def _demo_stream(query: str, scope: str, mode: str,
                       caps: dict | None = None) -> AsyncGenerator[dict[str, Any], None]:
    """demo 的 SSE 流式（离线模板）。"""
    p = plan(query, scope, mode, caps)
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
                                     "token_usage": p["token_usage"],
                                     "trust": p["trust"],
                                     "degraded_reason": ""}}