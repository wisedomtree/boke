"""recursive：按分隔符层级递归切分（段落→行→句→标点→字符），优先保持语义完整，小碎片向相邻块合并。"""
from __future__ import annotations

from ..protocols import Chunk
from .base import ChunkStrategy

_SEPARATORS = ["\n\n", "\n", "。", "，", " ", ""]


class Recursive(ChunkStrategy):
    id = "recursive"
    name = "递归切分"
    desc = "按分隔符层级递归（段落→行→句→标点），尽可能在语义边界切开，必要时合并小碎片。"
    scene = "对语义完整性要求高、允许略慢的场景（论文、长文、代码混排）。"
    params = [
        {"name": "size", "label": "目标块大小(字符)", "type": "int", "default": 600,
         "min": 100, "max": 2000, "step": 100, "hint": "每块目标字符数"},
        {"name": "overlap", "label": "重叠(字符)", "type": "int", "default": 80,
         "min": 0, "max": 400, "step": 20, "hint": "相邻块重叠长度"},
        {"name": "recursive_min_chunk_size", "label": "最小块(字符)", "type": "int", "default": 100,
         "min": 0, "max": 300, "step": 20, "hint": "小于此的碎片将向相邻块合并"},
    ]

    def __init__(self, size: int, overlap: int, **extra) -> None:
        ChunkStrategy.__init__(self, size, overlap)
        self.min_chunk_size = int(extra.get("recursive_min_chunk_size") or 100)

    def _recursive_split(self, text: str, idx: int) -> list[str]:
        """按当前分隔符切；若块仍超长且还有更细分隔符，则递归降级。"""
        if idx >= len(_SEPARATORS) or not text:
            return [text]
        sep = _SEPARATORS[idx]
        parts = text.split(sep) if sep else [text[i:i + self.size]
                                             for i in range(0, len(text), self.size)]
        out: list[str] = []
        for p in parts:
            if p and len(p) > self.size and idx < len(_SEPARATORS) - 1:
                out.extend(self._recursive_split(p, idx + 1))
            else:
                out.append(p)
        return out

    def _merge(self, frags: list[str]) -> list[str]:
        out: list[str] = []
        for f in frags:
            if not f:
                continue
            if out and (len(out[-1]) + len(f) <= self.size
                        or len(f) < self.min_chunk_size):
                out[-1] += "\n\n" + f
            else:
                out.append(f)
        return out or [" "]

    def chunk(self, text: str) -> list[Chunk]:
        text = text or ""
        frags = self._recursive_split(text, 0)
        merged = self._merge(frags)
        chunks: list[Chunk] = []
        seq = 0
        buf = ""
        for piece in merged:
            buf = (buf + "\n\n" + piece) if buf else piece
            while len(buf) >= self.size:
                chunks.append(Chunk(text=buf[:self.size], seq=seq))
                seq += 1
                buf = buf[self.size - self.overlap:] if self.overlap else ""
        if buf:
            chunks.append(Chunk(text=buf, seq=seq))
        return chunks