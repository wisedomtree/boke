"""分块门面（设置中心重设计 G5）：兼容入口 chunk_document()，委托给 chunkers 策略注册表。
策略/参数统一取自 runtime_settings；默认 markdown_structural 行为与历史一致。
"""
from __future__ import annotations

from .. import runtime_settings
from .protocols import Chunk  # noqa: F401 兼容旧导出
from .chunkers import build_chunker


def chunk_document(text: str, size: int | None = None, overlap: int | None = None,
                   strategy: str | None = None) -> list[Chunk]:
    """统一入口：按当前运行时策略切分，返回值统一为 protocols.Chunk。"""
    size = int(size if size is not None else runtime_settings.get("chunk_size"))
    overlap = int(overlap if overlap is not None else runtime_settings.get("chunk_overlap"))
    strategy = strategy or runtime_settings.get("chunker_strategy")
    params = runtime_settings.get("chunker_params")
    c = build_chunker(strategy, size=size, overlap=overlap,
                      params=params if isinstance(params, dict) else None)
    return c.chunk(text or "")


def list_strategies() -> list[dict]:
    """注册表清单（含参数 schema），经 /api/settings/strategies 暴露给前端。"""
    from .chunkers import strategy_manifest
    return strategy_manifest()