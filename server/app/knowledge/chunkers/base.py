"""Chunker 策略注册表（设置中心重设计 G5）：Strategy ABC + REGISTRY + build_chunker 工厂。

设计原则（ADR）：CHUNK 抽象统一复用 knowledge/protocols.Chunk（含 text/seq/meta/…），
各策略只声明式描述「名称/描述/适用场景 + 参数 schema」，工厂按 id 实例化。
默认策略 markdown_structural 行为与既有 chunk_document() 完全一致（回归测试锁定）。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..protocols import Chunk


class ChunkStrategy(ABC):
    """切分策略基类：把一段文本按自身规则切成 protocols.Chunk 列表。"""

    id: str = ""
    name: str = ""
    desc: str = ""
    scene: str = ""
    # 每个参数：{name, label, type, default, min, max, step, hint}
    params: list[dict] = []

    def __init__(self, size: int, overlap: int, **extra: Any) -> None:
        self.size = max(100, int(size))
        self.overlap = max(0, int(overlap))

    @abstractmethod
    def chunk(self, text: str) -> list[Chunk]:
        ...


def build_chunker(strategy: str, size: int = 600, overlap: int = 80,
                  params: dict[str, Any] | None = None) -> ChunkStrategy:
    """按策略 id 实例化；未知 id 回退默认 markdown_structural。"""
    cls = REGISTRY.get(strategy) or REGISTRY["markdown_structural"]
    kw = dict(params or {})
    return cls(size=size, overlap=overlap, **{k: v for k, v in kw.items()
                                              if k in {p["name"] for p in cls.params}})


def strategy_manifest() -> list[dict]:
    """注册表清单（含参数 schema），供 /api/settings/strategies 前端动态渲染。"""
    out = []
    for cid, cls in REGISTRY.items():
        out.append({"id": cid, "name": cls.name, "desc": cls.desc, "scene": cls.scene,
                    "params": cls.params})
    return out


# 延迟导入以打破循环（各策略 import base 的 REGISTRY）
from . import fixed_window, recursive, markdown_structural, semantic  # noqa: E402

REGISTRY: dict[str, type[ChunkStrategy]] = {
    "markdown_structural": markdown_structural.MarkdownStructural,
    "fixed_window": fixed_window.FixedWindow,
    "recursive": recursive.Recursive,
    "semantic": semantic.Semantic,
}
DEFAULT = "markdown_structural"