"""fixed_window：固定字符窗口游走切分（size/overlap），无结构感知；最朴素、最快。"""
from __future__ import annotations

from ..protocols import Chunk
from .base import ChunkStrategy


class FixedWindow(ChunkStrategy):
    id = "fixed_window"
    name = "固定窗口切分"
    desc = "按固定字符窗口滑动切分，不解析结构，速度最快、最可预测。"
    scene = "只做关键词检索、不在乎语义边界的场景，或超大文本的兜底策略。"
    params = [
        {"name": "size", "label": "窗口大小(字符)", "type": "int", "default": 600,
         "min": 100, "max": 2000, "step": 100, "hint": "每窗字符数"},
        {"name": "overlap", "label": "重叠(字符)", "type": "int", "default": 80,
         "min": 0, "max": 400, "step": 20, "hint": "相邻窗口重叠，缓解边缘截断"},
    ]

    def chunk(self, text: str) -> list[Chunk]:
        text = text or ""
        chunks: list[Chunk] = []
        seq, start = 0, 0
        n = len(text)
        while start < n:
            end = min(start + self.size, n)
            chunks.append(Chunk(text=text[start:end], seq=seq,
                                position=start))
            seq += 1
            if end >= n:
                break
            step = self.size - self.overlap
            if step <= 0:
                step = 1
            start += step
        return chunks