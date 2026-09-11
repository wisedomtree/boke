"""真 LangGraph Agent：多轮工具调用 + Skill 能力包 + astream_events→既有 SSE 契约。

设计（`docs/design/5-backend/ai-agent-design_v1.0.md`）：
- 用 `langchain.agents.create_agent`（LangChain 1.0+；`create_react_agent` 已弃用）编排；
- 工具层 `tools.py` 为原子能力（含来源溯源）；能力包 `skills.py` 选子集+拼系统提示；
- SSE 事件契约与前 `agent_service.stream` 完全一致：plan_start→tool_call*→sources→delta*→done；
  前端 `normalizeStream` 无需改动；
- 缺依赖 / 未配置 LLM key 时 `AVAILABLE=False`，由 `agent_service` 回退离线 demo，绝不抛异常。

写回权限：仅当 `settings.agent_allow_write` 开启且 skill 可写时，写回工具进入工具集，
并在 `tool_call` 事件上报 `need_approval=True`（前端据此展示"待确认"）。HITL interrupt 权限门
在 `settings.agent_hitl` 开启时挂载 checkpointer + interrupt_before，下期接前端审批面板。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator

from .. import runtime_settings
from ..models.schemas import AgentAnswer, AgentToolCall, SourceRef
from . import skills, tools

logger = logging.getLogger("boke.agent.langgraph")

try:  # 依赖是可选的：缺任一离线能力仍可用 demo
    from langchain.agents import create_agent
    from langchain_core.messages import HumanMessage
    from langchain_openai import ChatOpenAI

    AVAILABLE = True
except Exception as e:  # noqa: BLE001
    AVAILABLE = False
    _IMPORT_ERR = str(e)


@dataclass
class _SkillBundle:
    name: str
    agent: Any                      # CompiledStateGraph
    tool_names: list[str]
    writable: bool
    write_names: frozenset[str] = frozenset()
    checkpointer: Any | None = None


_bundles: dict[str, _SkillBundle] = {}


def _build_bundle(name: str) -> _SkillBundle:
    """按 skill 组装编译后的 agent（工具子集 + 能力包系统提示 + 可选 HITL）。"""
    tool_names = skills.SKILL_TOOLS[name]
    bundle_tools = skills.resolve_tools(tool_names, tools.ALL_TOOLS)
    writable = skills.WRITABLE[name]
    sys_prompt = skills.build_system_prompt(name)

    _llm = runtime_settings.llm_config()
    model = ChatOpenAI(model=_llm["model"], base_url=_llm["base_url"],
                       temperature=float(runtime_settings.get("temperature")),
                       # 未配置 key 时用占位串使图可离线构建；真实调用由 agent_service 的 has_llm() 门控
                       api_key=_llm["api_key"] or "empty-key-placeholder")

    checkpointer = None
    interrupt_before: list[str] | None = None
    if writable and settings.agent_hitl:
        try:
            from langgraph.checkpoint import InMemorySaver
            checkpointer = InMemorySaver()
            interrupt_before = ["tools"]
        except Exception as e:  # noqa: BLE001
            logger.warning("HITL 依赖不可用，回退无中断模式：%s", e)

    agent = create_agent(
        model=model,
        tools=bundle_tools,
        system_prompt=sys_prompt,
        checkpointer=checkpointer,
        interrupt_before=interrupt_before,
        name=f"boke_{name}",
    )
    write_names = frozenset(tool_names) & skills.WRITE_TOOLS
    return _SkillBundle(name=name, agent=agent, tool_names=tool_names,
                        writable=writable, write_names=write_names,
                        checkpointer=checkpointer)


def get_agent(skill: str) -> _SkillBundle:
    if skill not in _bundles:
        _bundles[skill] = _build_bundle(skill)
    return _bundles[skill]


def _config(bundle: _SkillBundle) -> dict | None:
    if bundle.checkpointer is None:
        return None
    return {"configurable": {"thread_id": "boke-agent"}}

# ---------- SSE 事件映射 ----------


async def stream(query: str, scope: str, mode: str, skill: str
                 ) -> AsyncGenerator[dict[str, Any], None]:
    """产出现有契约的 SSE 事件序列。"""
    bundle = get_agent(skill)
    inputs = {"messages": [HumanMessage(content=query)]}
    cfg = _config(bundle)
    tools.reset_sources()

    yield {"event": "plan_start", "data": {"query": query, "scope": scope,
                                           "mode": mode, "skill": skill}}

    answer_parts: list[str] = []
    last_content: str = ""          # 非流式模型的完整内容兜底
    token_usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0,
                                   "total_tokens": 0}
    seen_sources: dict[tuple[str, str, str], SourceRef] = {}
    pending_tool: tuple[str, dict] | None = None

    async for ev in bundle.agent.astream_events(inputs, version="v2", config=cfg):
        et = ev.get("event")
        data = ev.get("data") or {}

        if et == "on_chat_model_stream":
            chunk = data.get("chunk")
            content = getattr(chunk, "content", None) or (chunk or {}).get("content")
            if content:
                answer_parts.append(str(content))
                yield {"event": "delta", "data": str(content)}

        elif et == "on_chat_model_end":
            # langgraph 把单轮模型完成都映射到此（无 on_llm_end）；用于：
            #  1) 非流式模型的内容兜底  2) token 用量统计（真实模型带 usage_metadata）
            out = data.get("output")
            content = _chat_end_content(out)
            if content:
                last_content = content
            usage = _extract_usage(out)
            if usage:
                token_usage["prompt_tokens"] += usage.get("input_tokens", 0) or 0
                token_usage["completion_tokens"] += usage.get("output_tokens", 0) or 0
                token_usage["total_tokens"] += usage.get("total_tokens", 0) or 0

        elif et == "on_tool_start":
            name = ev.get("name", "")
            args = data.get("input") or data.get("args") or {}
            pending_tool = (name, _params_of(args))

        elif et == "on_tool_end":
            name, params = pending_tool or (ev.get("name", ""), {})
            pending_tool = None
            out = data.get("output")
            summary = _tool_summary(out)
            for src in tools._collect_sources():
                _remember(seen_sources, src)
            need = (name in bundle.write_names and runtime_settings.get("agent_allow_write"))
            yield {"event": "tool_call",
                   "data": {"name": name, "params": params,
                            "result_summary": summary, "need_approval": need}}

        elif et == "on_tool_error":
            name, params = pending_tool or (ev.get("name", ""), {})
            pending_tool = None
            logger.exception("agent tool error: %s", data.get("error", ""))
            yield {"event": "tool_call",
                   "data": {"name": name, "params": params,
                            "result_summary": "执行出错，详情见日志",
                            "need_approval": False}}

    sources = _ordered_sources(seen_sources)
    answer = "".join(answer_parts).strip() or last_content.strip()
    sources_payload = [s.model_dump(mode="json") for s in sources]
    yield {"event": "sources", "data": sources_payload}
    yield {"event": "done", "data": {"answer": answer or "（模型未输出内容）",
                                     "sources": sources_payload,
                                     "token_usage": token_usage}}


def _params_of(args: Any) -> dict[str, Any]:
    if isinstance(args, dict):
        return args
    return {"input": str(args)}


def _chat_end_content(out: Any) -> str:
    """从 on_chat_model_end 的 output 深挖最终文本内容（兼容多种结构）。"""
    if isinstance(out, list):
        out = out[0] if out else None
    if out is None:
        return ""
    for attr in ("content",):
        v = getattr(out, attr, None)
        if v:
            return str(v)
    msg = getattr(out, "message", None)
    if msg is not None and getattr(msg, "content", None):
        return str(msg.content)
    gener = getattr(out, "generations", None)
    if gener:
        first = gener[0]
        m = getattr(first, "message", None) or first
        v = getattr(m, "content", None)
        if v:
            return str(v)
    return ""


def _extract_usage(out: Any) -> dict | None:
    """从 on_chat_model_end 的 output 深挖 usage_metadata（兼容列表/消息/生成块）。"""
    if isinstance(out, list):
        out = out[0] if out else None
    if out is None:
        return None
    u = getattr(out, "usage_metadata", None)
    if u:
        return u
    msg = getattr(out, "message", None)
    u = getattr(msg, "usage_metadata", None) if msg is not None else None
    if u:
        return u
    gener = getattr(out, "generations", None)
    if gener:
        g0 = gener[0]
        m = getattr(g0, "message", None) or g0
        u = getattr(m, "usage_metadata", None)
        if u:
            return u
    return None


def _tool_summary(out: Any) -> str:
    if out is None:
        return ""
    if isinstance(out, str):
        return out[:200]
    # ToolMessage / 结构化对象
    if hasattr(out, "content"):
        c = out.content
        return (c[:200] if isinstance(c, str) else str(c)[:200]) if c else ""
    return str(out)[:200]


def _remember(seen: dict, src: Any) -> None:
    r = src if isinstance(src, dict) else src.model_dump(mode="json")
    key = (r.get("source_type", ""), r.get("source_id", ""), r.get("source_chunk_id", ""))
    if key not in seen:
        seen[key] = SourceRef(**{k: (r.get(k) or "") for k in (
            "source_type", "source_id", "source_path", "source_content",
            "source_chunk_id", "kind")}, score=float(r.get("score", 0.0) or 0.0))


def _ordered_sources(seen: dict[tuple[str, str, str], SourceRef]) -> list[SourceRef]:
    return list(seen.values())


async def run(query: str, scope: str, mode: str, skill: str) -> AgentAnswer:
    """非流式闭包：消费 stream 事件，归并为 AgentAnswer（供同步端点 asyncio.run 调用）。"""
    calls: list[AgentToolCall] = []
    delta = ""
    sources: list[dict] = []
    usage: dict[str, int] = {}
    async for ev in stream(query, scope, mode, skill):
        d = ev["data"]
        if ev["event"] == "tool_call":
            calls.append(AgentToolCall(name=d["name"], params=d.get("params", {}),
                                       result_summary=d.get("result_summary", ""),
                                       need_approval=d.get("need_approval", False)))
        elif ev["event"] == "delta":
            delta += d
        elif ev["event"] == "sources":
            sources = d
        elif ev["event"] == "done":
            if d.get("answer"):
                delta = d["answer"]
            sources = d.get("sources", sources)
            usage = d.get("token_usage", {})
    return AgentAnswer(answer=delta, tool_calls=calls, sources=sources,
                       token_usage=usage, mode=mode)