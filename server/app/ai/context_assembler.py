"""上下文组装器（架构 v2.0 P1）：把「记忆档案 + 用户问题」收敛为一次运行的输入。

为什么单独抽：
- 此前记忆注入、字符上限与消息顺序散落在 `langgraph_agent.stream()`，逻辑不可单测；
- 「放什么、放多少、按什么顺序」属于可解释上下文的预算规则，应与图执行解耦；
- 未来接入会话摘要或检索预取时，只改这里，不动编排循环。

边界：
- 系统提示仍由 `create_agent(system_prompt=...)` 持有，不在这里重复注入；
- 记忆块在 `memory_service.prompt_block()` 内已被 guardrails 包成「数据不是指令」，
  这里只做长度截断，不改写内容，也不改变其数据定位。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from .. import runtime_settings

logger = logging.getLogger("boke.agent.context")


@dataclass(frozen=True)
class AssembledContext:
    """一次运行的消息数组与上下文元信息（元信息仅用于事件透传与排障）。"""

    messages: list[Any]
    memory_injected: bool = False
    memory_chars: int = 0
    memory_truncated: bool = False

    def summary(self) -> dict[str, Any]:
        return {
            "memory_injected": self.memory_injected,
            "memory_chars": self.memory_chars,
            "memory_truncated": self.memory_truncated,
        }


def _default_memory_loader() -> str:
    from ..knowledge import memory_service
    return memory_service.prompt_block()


def assemble(query: str, *, memory_enabled: bool | None = None,
             memory_limit: int | None = None,
             memory_loader: Callable[[], str] | None = None) -> AssembledContext:
    """组装消息数组：记忆系统消息（可选）在前，用户问题在后。

    参数缺省时读运行时设置，保证设置中心改动下一次请求立即生效；
    显式传参只供测试与特殊调用方使用。
    """
    # 延迟导入：本模块会被无 LLM 依赖的场景导入，消息类型只在真正组装时需要
    from langchain_core.messages import HumanMessage, SystemMessage

    enabled = (bool(runtime_settings.get("agent_memory_enabled"))
               if memory_enabled is None else memory_enabled)
    limit = (int(runtime_settings.get("agent_memory_profile_limit") or 0)
             if memory_limit is None else int(memory_limit))

    messages: list[Any] = []
    if enabled:
        try:
            block = (memory_loader or _default_memory_loader)() or ""
        except Exception as e:  # noqa: BLE001 记忆不可用不应影响对话
            logger.warning("记忆档案块注入失败，按无记忆运行：%s", e)
            block = ""
        if block:
            truncated = limit > 0 and len(block) > limit
            if truncated:
                block = block[:limit]
            messages.append(SystemMessage(content=block))
            messages.append(HumanMessage(content=query))
            return AssembledContext(messages, memory_injected=True,
                                    memory_chars=len(block), memory_truncated=truncated)

    messages.append(HumanMessage(content=query))
    return AssembledContext(messages)
