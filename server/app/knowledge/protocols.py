"""可替换框架的 6 个核心 Protocol + Chunk/Hit（M3）。

克制：只定义**形状**（typing.Protocol 结构性类型），不做注册表/工厂/插件膨胀（ADR-12）。
默认实现不改现有行为（M3 验收 = 行为不变）；新实现遵循同一形状即可替换。

消费约定：
 - 检索一侧统一产出 `Hit`（含 meta.kind / source_path，供溯源）；
 - 建索引一侧统一消费 `Chunk`（dict/meta 透传到 DB）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@dataclass
class Chunk:
    """框架统一分块：text 为内容，meta 携带 kind/source_* 等透传属性。

    content 为 text 的别名属性，兼容旧 chunker.Chunk 消费方（llmwiki_service/rebuild 等）；
    新代码一律使用 text。
    """
    text: str
    doc_id: str = ""
    kind: str = "text"
    seq: int = 0
    meta: dict[str, Any] = field(default_factory=dict)
    source_path: str = ""
    position: int | None = None   # 原始偏移（可选，语义切分预留）

    @property
    def content(self) -> str:
        return self.text


@dataclass
class Hit:
    """检索命中：跨引擎统一返回，meta.kind / meta.source_path 供溯源与重排。"""
    doc_id: str
    chunk_id: str
    kind: str
    content: str
    meta: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    source_path: str = ""


@runtime_checkable
class Parser(Protocol):
    """原文 → 归一化文本/结构化对象（markdown/pdf/表格各自默认实现）。"""
    def parse(self, raw: bytes | Path, fmt: str) -> str | dict: ...


@runtime_checkable
class Chunker(Protocol):
    def chunk(self, text: str, **kw: Any) -> list[Chunk]: ...


@runtime_checkable
class Embedder(Protocol):
    def embed(self, text: str) -> list[float]: ...
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class VectorStorage(Protocol):
    def add(self, doc_id: str, kind: str,
            chunks: list[tuple[str, dict[str, Any], list[float]]]) -> None: ...
    def delete(self, doc_id: str) -> None: ...
    def delete_kind(self, doc_id: str, kind: str) -> None: ...
    def mark_superseded(self, doc_id: str, kind: str) -> None: ...
    def search(self, query_vec: list[float], kind: str | list[str] | None = None,
               top_k: int = 5, where: dict[str, Any] | None = None) -> list[Hit]: ...
    def count(self, kind: str | None = None) -> int: ...


@runtime_checkable
class Retriever(Protocol):
    def retrieve(self, query: str, top_k: int = 5) -> list[Hit]: ...


@runtime_checkable
class Evaluator(Protocol):
    def health(self) -> dict[str, Any]: ...
    def metrics(self, eval_set: Any) -> dict[str, Any]: ...
    def quality(self) -> dict[str, Any]: ...


@runtime_checkable
class DomainDiscovery(Protocol):
    """域发现（动态涌现 / P3）：从内容产出候选域，**绝不写事实源**。

    约定：`discover` 全量重算候选（含代际匹配沿袭 id）；`assign` 增量把条目归入现存域中心。
    默认实现零依赖、零 token（哈希向量 + 密度聚类 + c-TF-IDF 命名）；可选依赖惰性导入。
    """
    def discover(self, force: bool = False) -> dict[str, Any]: ...
    def assign(self, doc_ids: list[str] | None = None) -> dict[str, Any]: ...


@runtime_checkable
class GraphStore(Protocol):
    """图谱存取（P5）：读/重建概念图；域折叠由上层在此之上派生，不改底座。"""
    def get(self) -> dict[str, Any]: ...
    def rebuild(self) -> dict[str, Any]: ...
