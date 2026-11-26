"""评估子包：健康度快照 + 检索质量指标 + 六维质量（M5/P4，可观测/可替换 Evaluator）。

对外暴露 `get_evaluator()`——一个实现 Evaluator Protocol 的只读门面，供 API 层统一调用。

三个子模块 `health` / `metrics` / `quality` 各自提供独立函数（`health()` / `metrics()` /
`quality()`），供测试与看板直接按模块路径调用（如 `from .evaluator.health import health`）。

注意：**只导出子模块，不在此处再导出与子模块同名的函数**——否则会遮蔽子模块名，
导致 `from . import health` 取到函数而非模块（历史缺陷）。
"""
from __future__ import annotations

from . import health, metrics, quality
from .health import get_evaluator

__all__ = ["get_evaluator", "health", "metrics", "quality"]
