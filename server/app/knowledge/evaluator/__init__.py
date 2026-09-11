"""评估子包：健康度快照 + 检索质量指标（M5，可观测/可替换 Evaluator）。

对外暴露 `get_evaluator()`——一个实现 Evaluator Protocol 的只读门面，
供 API 层统一调用，同时保留独立函数以便测试与看板直接使用。
"""
from __future__ import annotations

from .health import get_evaluator, health, manifest_scan_kind  # noqa: F401
from .metrics import (  # noqa: F401
    DEFAULT_K, EvalSet, metrics, resolve_eval_set,
)

__all__ = ["get_evaluator", "health", "manifest_scan_kind",
           "metrics", "resolve_eval_set", "EvalSet", "DEFAULT_K"]