"""模型路由（v2.0 P0）：按任务与模式给出「模型 + 温度 + 上限」档位。

设计约束：
- **默认行为不变**：chat / balanced 下与旧实现完全一致（运行时模型 + 运行时温度）；
- 强/小模型分工是「可选增强」：只有显式配置 `BOKE_LLM_MODEL_SMALL` 时，
  title / extract / summarize 这类轻任务才切小模型；
- 不引入新依赖，路由是纯函数，便于单测。
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from .. import runtime_settings
from ..config import settings

# 任务 → 默认档位（调用方可显式覆盖）
TASK_MODE: dict[str, str] = {
    "chat": "balanced",
    "plan": "quality",
    "compile": "quality",
    "judge": "quality",
    "summarize": "fast",
    "title": "fast",
    "extract": "fast",
}

# 档位的默认 token 上限：None = 沿用调用方/服务端默认，避免改变既有行为
MODE_MAX_TOKENS: dict[str, int | None] = {
    "fast": 1200,
    "balanced": None,
    "quality": None,
}

# 轻任务：配置了小模型时优先走小模型
_LIGHT_TASKS = frozenset({"title", "extract", "summarize"})


@dataclass(frozen=True)
class ModelProfile:
    model: str
    temperature: float
    max_tokens: int | None
    mode: str
    reason: str


def small_model() -> str:
    return (os.getenv("BOKE_LLM_MODEL_SMALL") or "").strip()


def resolve(task: str = "chat", mode: str | None = None, *, model: str | None = None,
            temperature: float | None = None,
            max_tokens: int | None = None) -> ModelProfile:
    """解析本次调用应使用的档位；显式参数优先于路由默认值。"""
    resolved_mode = mode or TASK_MODE.get(task) or "balanced"
    if resolved_mode not in MODE_MAX_TOKENS:
        resolved_mode = "balanced"

    conf = runtime_settings.llm_config()
    chosen_model = model or conf.get("model") or settings.llm_model
    reason = "runtime"
    small = small_model()
    if not model and small and task in _LIGHT_TASKS:
        chosen_model = small
        reason = "small-model"

    chosen_temp = (float(temperature) if temperature is not None
                   else float(runtime_settings.get("temperature") or settings.llm_temperature))
    chosen_max = max_tokens if max_tokens is not None else MODE_MAX_TOKENS.get(resolved_mode)
    return ModelProfile(model=chosen_model, temperature=chosen_temp,
                        max_tokens=chosen_max, mode=resolved_mode, reason=reason)
