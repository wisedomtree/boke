"""知识框架统一常量（P0 收敛：唯一来源，消除跨层重复字面量/魔法字符串）。

各层（storage / retriever / search_service / llmwiki_service / rebuild / evaluator）
一律从本模块引入，禁止各自硬编码或从彼此模块反向引用业务常量。
"""
from __future__ import annotations

# —— 分块形态（chunks.kind）——
KIND_COMPILED = "compiled"   # LLM 编译产物块（主检索对象）
KIND_RAW_CUT = "raw_cut"     # 直切块（待编译 md 直切 / 表格结构化直切 / 编译失败降级）
KIND_PERSONAL = "personal"   # 个人库文档分割块

# —— 检索模式（retrieval_mode：检索深度权衡）——
RETRIEVAL_MODES = ("fast", "balanced", "quality")
MODE_DEFAULT = "balanced"

# —— LLMwiki 编译置信度（confidence 等级 → 分数）——
CONFIDENCE_SCORES: dict[str, int] = {"high": 92, "medium": 72, "low": 52}
CONFIDENCE_ORDER = ("high", "medium", "low")

__all__ = [
    "KIND_COMPILED", "KIND_RAW_CUT", "KIND_PERSONAL",
    "RETRIEVAL_MODES", "MODE_DEFAULT", "CONFIDENCE_SCORES", "CONFIDENCE_ORDER",
]