"""结构化输出 helper（v2.0 P0）：JSON → Pydantic，失败修复一次。

用途：需要机器可读结果的场景（记忆抽取、标题/标签生成、评测打分）。
不改变现有自由文本回答链路；调用方显式选择使用。
"""
from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel

from . import llm_adapter

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.I)


class StructuredOutputError(RuntimeError):
    """模型输出无法解析为约定的结构。"""


def parse_json(text: str, model_cls: type[T]) -> T:
    """宽容解析：去代码围栏、允许前后缀说明、再按 Pydantic 校验。"""
    raw = _FENCE.sub("", (text or "").strip())
    data: Any
    try:
        data = json.loads(raw)
    except Exception:
        i, j = raw.find("{"), raw.rfind("}")
        if i < 0 or j <= i:
            raise StructuredOutputError("输出中未找到 JSON 对象") from None
        try:
            data = json.loads(raw[i:j + 1])
        except Exception as e:
            raise StructuredOutputError(f"JSON 解析失败：{e}") from e
    try:
        return model_cls.model_validate(data)
    except Exception as e:
        raise StructuredOutputError(f"字段校验失败：{e}") from e


def complete_json(messages: list[dict[str, Any]], model_cls: type[T], *,
                  max_tokens: int = 2000, repair: bool = True,
                  task: str = "extract") -> T:
    """请求 JSON 输出并解析；失败时带着错误信息重试一次（仍失败则抛错）。"""
    raw = llm_adapter.chat(messages, json_mode=True, max_tokens=max_tokens, task=task)
    try:
        return parse_json(raw, model_cls)
    except Exception as first:  # noqa: BLE001 一次修复机会
        if not repair:
            raise StructuredOutputError(str(first)) from first
        retry = [
            *messages,
            {"role": "assistant", "content": raw or ""},
            {"role": "user", "content": f"上面的输出不合法（{first}）。"
                                        "请只输出符合要求的 JSON 对象，不要任何解释或代码围栏。"},
        ]
        raw2 = llm_adapter.chat(retry, json_mode=True, max_tokens=max_tokens, task=task)
        try:
            return parse_json(raw2, model_cls)
        except Exception as e:
            raise StructuredOutputError(f"结构化输出解析失败：{e}") from e
