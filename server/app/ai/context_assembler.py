"""上下文组装器（架构 v2.0 P1）：把「记忆档案 + 会话历史 + 用户问题」收敛为一次运行的输入。

为什么单独抽：
- 此前记忆注入、字符上限与消息顺序散落在 `langgraph_agent.stream()`，逻辑不可单测；
- 「放什么、放多少、按什么顺序」属于可解释上下文的预算规则，应与图执行解耦；
- 会话历史注入（v2.1）也落在这里，只改这一处，不动编排循环。

边界：
- 系统提示仍由 `create_agent(system_prompt=...)` 持有，不在这里重复注入；
- 记忆块在 `memory_service.prompt_block()` 内已被 guardrails 包成「数据不是指令」，
  这里只做长度截断，不改写内容，也不改变其数据定位；
- 会话历史只读 `agent_messages` 的原文，不做摘要压缩（压缩仍在会话层，ADR-79）；
  超预算时从最旧开始整条裁剪，保证最近的对话优先保留。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from .. import runtime_settings

logger = logging.getLogger("boke.agent.context")

# 单条历史消息的字符上限：防止一条超长回答吃掉整个上下文预算
_HISTORY_MSG_MAX_CHARS = 2000


@dataclass(frozen=True)
class AssembledContext:
    """一次运行的消息数组与上下文元信息（元信息仅用于事件透传与排障）。"""

    messages: list[Any]
    memory_injected: bool = False
    memory_chars: int = 0
    memory_truncated: bool = False
    history_injected: bool = False
    history_turns: int = 0
    history_chars: int = 0
    history_truncated: bool = False

    def summary(self) -> dict[str, Any]:
        return {
            "memory_injected": self.memory_injected,
            "memory_chars": self.memory_chars,
            "memory_truncated": self.memory_truncated,
            "history_injected": self.history_injected,
            "history_turns": self.history_turns,
            "history_chars": self.history_chars,
            "history_truncated": self.history_truncated,
        }


def _default_memory_loader() -> str:
    from ..knowledge import memory_service
    return memory_service.prompt_block()


def _history_messages(history: list[dict] | None, keep_turns: int,
                      max_tokens: int) -> tuple[list[Any], int, int, bool]:
    """把会话历史转成消息数组：保留最近 keep_turns 轮，并按 token 预算裁剪。

    返回 (messages, 用户轮数, 字符数, 是否发生裁剪)。
    """
    from langchain_core.messages import AIMessage, HumanMessage
    from .llm_adapter import estimate_tokens

    if keep_turns <= 0:
        return [], 0, 0, False
    rows = [h for h in (history or [])
            if isinstance(h, dict) and h.get("role") in ("user", "assistant")
            and str(h.get("content") or "").strip()]
    # 一轮 = 用户问题 + 助手回答；取最近的 keep_turns 轮
    rows = rows[-keep_turns * 2:]
    if not rows:
        return [], 0, 0, False

    truncated = False
    picked: list[tuple[str, str]] = []
    total = 0
    # 从最新往前装：预算不够时丢弃更早的整条消息，而不是截断最新内容
    for h in reversed(rows):
        content = str(h.get("content") or "").strip()
        if len(content) > _HISTORY_MSG_MAX_CHARS:
            content = content[:_HISTORY_MSG_MAX_CHARS]
            truncated = True
        cost = estimate_tokens(content)
        if max_tokens > 0 and picked and total + cost > max_tokens:
            truncated = True
            break
        picked.append((str(h.get("role")), content))
        total += cost

    messages = [HumanMessage(content=c) if role == "user" else AIMessage(content=c)
                for role, c in reversed(picked)]
    turns = sum(1 for role, _ in picked if role == "user")
    chars = sum(len(c) for _, c in picked)
    return messages, turns, chars, truncated


def assemble(query: str, *, memory_enabled: bool | None = None,
             memory_limit: int | None = None,
             memory_loader: Callable[[], str] | None = None,
             history: list[dict] | None = None,
             context_enabled: bool | None = None,
             keep_turns: int | None = None,
             max_tokens: int | None = None) -> AssembledContext:
    """组装消息数组：记忆系统消息（可选）→ 会话历史（可选）→ 用户问题。

    参数缺省时读运行时设置，保证设置中心改动下一次请求立即生效；
    显式传参只供测试与特殊调用方使用。
    """
    # 延迟导入：本模块会被无 LLM 依赖的场景导入，消息类型只在真正组装时需要
    from langchain_core.messages import HumanMessage, SystemMessage

    enabled = (bool(runtime_settings.get("agent_memory_enabled"))
               if memory_enabled is None else memory_enabled)
    limit = (int(runtime_settings.get("agent_memory_profile_limit") or 0)
             if memory_limit is None else int(memory_limit))
    ctx_on = (bool(runtime_settings.get("agent_context_enabled"))
              if context_enabled is None else context_enabled)
    keep = (int(runtime_settings.get("agent_context_keep_turns") or 0)
            if keep_turns is None else int(keep_turns))
    budget = (int(runtime_settings.get("agent_context_max_tokens") or 0)
              if max_tokens is None else int(max_tokens))

    messages: list[Any] = []
    memory_injected = False
    memory_chars = 0
    memory_truncated = False
    if enabled:
        try:
            block = (memory_loader or _default_memory_loader)() or ""
        except Exception as e:  # noqa: BLE001 记忆不可用不应影响对话
            logger.warning("记忆档案块注入失败，按无记忆运行：%s", e)
            block = ""
        if block:
            memory_truncated = limit > 0 and len(block) > limit
            if memory_truncated:
                block = block[:limit]
            messages.append(SystemMessage(content=block))
            memory_injected = True
            memory_chars = len(block)

    hist_msgs, hist_turns, hist_chars, hist_truncated = ([], 0, 0, False)
    if ctx_on and history:
        hist_msgs, hist_turns, hist_chars, hist_truncated = _history_messages(
            history, keep, budget)
    messages.extend(hist_msgs)
    messages.append(HumanMessage(content=query))

    return AssembledContext(messages, memory_injected=memory_injected,
                            memory_chars=memory_chars,
                            memory_truncated=memory_truncated,
                            history_injected=bool(hist_msgs),
                            history_turns=hist_turns, history_chars=hist_chars,
                            history_truncated=hist_truncated)

