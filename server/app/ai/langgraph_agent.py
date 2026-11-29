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
import time
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator

from .. import runtime_settings
from ..config import settings
from ..models.schemas import AgentAnswer, AgentToolCall, SourceRef
from . import context_assembler, mcp_client, skills, tools

logger = logging.getLogger("boke.agent.langgraph")

try:  # 依赖是可选的：缺任一离线能力仍可用 demo
    from langchain.agents import create_agent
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


class AgentRunError(RuntimeError):
    """带分类的 Agent 运行异常，供 agent_service 决定兜底与降级原因。"""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind  # input|dependency|permission|budget|internal


def classify_error(err: Exception) -> tuple[str, str]:
    """把底层异常归为可对用户解释的一类；不把技术堆栈直接抛给前端。"""
    text = f"{type(err).__name__} {err}".lower()
    if any(k in text for k in ("timeout", "timed out", "connection", "connect",
                               "rate limit", "429", "502", "503", "unavailable")):
        return "dependency", "模型服务连接异常，已切换离线兜底"
    if any(k in text for k in ("validationerror", "validation error", "invalid tool",
                               "invalid argument", "tool input")):
        return "input", "模型给出的工具参数不合法，已跳过该步"
    if "permission" in text or "unauthorized" in text or "forbidden" in text:
        return "permission", "权限不足，操作已中止"
    return "internal", "Agent 运行异常，已切换离线兜底"


def _build_bundle(name: str, tool_names: list[str],
                  extra_tools: tuple | list = ()) -> _SkillBundle:
    """按 skill + 当前设置收窄后的工具子集组装 agent。extra_tools 为只读 MCP 工具。"""
    bundle_tools = skills.resolve_tools(tool_names, tools.ALL_TOOLS) + list(extra_tools)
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
            from langgraph.checkpoint.memory import InMemorySaver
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


async def get_agent(skill: str, caps: dict | None = None) -> _SkillBundle:
    # 工具开关 / 写策略 / 本轮能力随时可能变，缓存键必须包含本次有效工具集；
    # MCP 配置或工具清单变化时 mcp_key 变化，自然重建 agent。
    tool_names = skills.effective_tool_names(skill, caps)
    extra_tools, mcp_key = await mcp_client.tools_for(skill, caps)
    key = f"{skill}:{'|'.join(tool_names)}:mcp={mcp_key}"
    if key not in _bundles:
        _bundles[key] = _build_bundle(skill, tool_names, extra_tools)
    return _bundles[key]


def _config(bundle: _SkillBundle) -> dict | None:
    if bundle.checkpointer is None:
        return None
    return {"configurable": {"thread_id": "boke-agent"}}

# ---------- SSE 事件映射 ----------


async def stream(query: str, scope: str, mode: str, skill: str,
                 caps: dict | None = None,
                 steps: list[dict] | None = None,
                 history: list[dict] | None = None) -> AsyncGenerator[dict[str, Any], None]:
    """产出现有契约的 SSE 事件序列。

    steps：可选的外部收集器；传入时写入本次运行的步骤瀑布（模型轮次 / 工具调用），
    由调用方在结束后落库。默认 None，不改变既有调用行为。
    history：可选的会话历史（agent_messages 原文），由 context_assembler 按预算装配。
    """
    bundle = await get_agent(skill, caps)
    # 上下文组装（记忆块 + 会话历史 + 用户问题）：预算与顺序规则收敛到 context_assembler
    ctx = context_assembler.assemble(query, history=history)
    inputs = {"messages": ctx.messages}
    cfg = _config(bundle)

    yield {"event": "plan_start", "data": {"query": query, "scope": scope,
                                           "mode": mode, "skill": skill,
                                           "context": ctx.summary()}}

    answer_parts: list[str] = []
    last_content: str = ""          # 非流式模型的完整内容兜底
    token_usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0,
                                   "total_tokens": 0}
    seen_sources: dict[tuple[str, str, str], SourceRef] = {}
    pending_tool: tuple[str, dict] | None = None
    degraded_reason = ""
    model_start: float | None = None
    model_name = ""
    model_tokens = (0, 0)          # (prompt, completion) 上一轮模型结束时的累计值
    tool_start: float | None = None

    max_steps = max(0, int(runtime_settings.get("agent_max_steps") or 0))
    max_tokens = max(0, int(runtime_settings.get("agent_max_tokens") or 0))
    attempts = max(0, int(runtime_settings.get("agent_retry_attempts") or 0)) + 1
    step_count = 0
    wrote = False
    emitted_tool = False

    for attempt in range(attempts):
        tools.reset_sources()
        mark = len(steps) if steps is not None else 0   # 重试时丢弃上一轮半成品步骤
        if attempt:
            # 重试前清空半成品，避免来源与回答重复
            seen_sources.clear()
            pending_tool = None
            step_count = 0
            last_content = ""       # 上一轮已结束子步骤的兜底文本不应混入新一轮
        try:
            async for ev in bundle.agent.astream_events(inputs, version="v2", config=cfg):
                et = ev.get("event")
                data = ev.get("data") or {}

                if et == "on_chat_model_start":
                    # 记录模型轮次耗时：end 时结算；langgraph 可能多轮调用
                    model_start = time.monotonic()
                    model_name = str(ev.get("name") or "model")

                elif et == "on_chat_model_stream":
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
                    if steps is not None and model_start is not None:
                        tin = token_usage["prompt_tokens"] - model_tokens[0]
                        tout = token_usage["completion_tokens"] - model_tokens[1]
                        model_tokens = (token_usage["prompt_tokens"],
                                        token_usage["completion_tokens"])
                        steps.append({
                            "kind": "model", "name": model_name, "status": "ok",
                            "duration_ms": int((time.monotonic() - model_start) * 1000),
                            "detail": f"{tin}+{tout} tok" if (tin or tout) else "",
                        })
                    model_start = None
                    if max_tokens and token_usage["total_tokens"] > max_tokens:
                        degraded_reason = f"已达 token 预算 {max_tokens}，提前收尾"
                        break

                elif et == "on_tool_start":
                    name = ev.get("name", "")
                    args = data.get("input") or data.get("args") or {}
                    pending_tool = (name, _params_of(args))
                    tool_start = time.monotonic()
                    step_count += 1
                    if max_steps and step_count > max_steps:
                        degraded_reason = f"已达步数上限 {max_steps}，提前收尾"
                        break

                elif et == "on_tool_end":
                    name, params = pending_tool or (ev.get("name", ""), {})
                    pending_tool = None
                    out = data.get("output")
                    summary = _tool_summary(out)
                    for src in tools._collect_sources():
                        _remember(seen_sources, src)
                    # confirm 策略：写工具只排队不执行，事件上标待确认
                    need = skills.needs_approval(name)
                    wrote = wrote or (name in bundle.write_names and not need)
                    emitted_tool = True
                    if steps is not None:
                        steps.append({
                            "kind": "tool", "name": name,
                            "status": "pending" if need else "ok",
                            "duration_ms": (int((time.monotonic() - tool_start) * 1000)
                                            if tool_start is not None else None),
                            "detail": "待确认（写回）" if need else "",
                        })
                    tool_start = None
                    yield {"event": "tool_call",
                           "data": {"name": name, "params": params,
                                    "result_summary": summary, "need_approval": need}}

                elif et == "on_tool_error":
                    name, params = pending_tool or (ev.get("name", ""), {})
                    pending_tool = None
                    emitted_tool = True
                    if steps is not None:
                        steps.append({
                            "kind": "tool", "name": name, "status": "failed",
                            "duration_ms": (int((time.monotonic() - tool_start) * 1000)
                                            if tool_start is not None else None),
                            "detail": str(data.get("error", ""))[:200],
                        })
                    tool_start = None
                    logger.exception("agent tool error: %s", data.get("error", ""))
                    yield {"event": "tool_call",
                           "data": {"name": name, "params": params,
                                    "result_summary": "执行出错，详情见日志",
                                    "need_approval": False}}
            break
        except Exception as err:  # noqa: BLE001 统一分类，不把堆栈抛给前端
            kind, reason = classify_error(err)
            # 只有依赖类错误、且尚未产出可见内容时才自动重试（只读幂等）
            can_retry = (kind == "dependency" and not wrote and not emitted_tool
                         and not answer_parts and not seen_sources
                         and attempt < attempts - 1)
            if can_retry:
                logger.warning("Agent 依赖异常，第 %s 次重试：%s", attempt + 1, err)
                if steps is not None:
                    del steps[mark:]      # 丢弃失败轮的半成品步骤，时间线只留最终一轮
                    model_start = None
                    tool_start = None
                continue
            raise AgentRunError(kind, reason) from err

    sources = _ordered_sources(seen_sources)
    answer = "".join(answer_parts).strip() or last_content.strip()
    sources_payload = [s.model_dump(mode="json") for s in sources]
    yield {"event": "sources", "data": sources_payload}
    yield {"event": "done", "data": {"answer": answer or "（模型未输出内容）",
                                     "sources": sources_payload,
                                     "token_usage": token_usage,
                                     "trust": _answer_trust(sources, answer),
                                     "degraded_reason": degraded_reason}}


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
        trust = r.get("trust") or "library"
        seen[key] = SourceRef(**{k: (r.get(k) or "") for k in (
            "source_type", "source_id", "source_path", "source_content",
            "source_chunk_id", "kind")}, score=float(r.get("score", 0.0) or 0.0),
            trust=trust if trust in ("library", "external", "inference", "none") else "library")


def _ordered_sources(seen: dict[tuple[str, str, str], SourceRef]) -> list[SourceRef]:
    return list(seen.values())


def _answer_trust(sources: list[SourceRef], answer: str) -> str:
    """答案级可信度：全库内=high；有外部/推断=medium；无来源或空答=low。"""
    if not sources or not (answer or "").strip():
        return "low"
    if all(s.trust == "library" for s in sources):
        return "high"
    return "medium"


async def run(query: str, scope: str, mode: str, skill: str,
              caps: dict | None = None,
              history: list[dict] | None = None) -> AgentAnswer:
    """非流式闭包：消费 stream 事件，归并为 AgentAnswer（供同步端点 asyncio.run 调用）。"""
    calls: list[AgentToolCall] = []
    delta = ""
    sources: list[dict] = []
    usage: dict[str, int] = {}
    trust = "medium"
    degraded = ""
    async for ev in stream(query, scope, mode, skill, caps, history=history):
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
            trust = d.get("trust", trust)
            degraded = d.get("degraded_reason", "")
    return AgentAnswer(answer=delta, tool_calls=calls, sources=sources,
                       token_usage=usage, mode=mode, trust=trust,
                       degraded_reason=degraded)