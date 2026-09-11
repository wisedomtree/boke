"""markdown_structural：默认策略，行为与既有 chunk_document() 完全一致（代码块保护+标题/空行分段+滑窗聚合）。

回归锁：本策略切分结果必须与重构前 chunk_document() 输出逐块一致（见 test_g5_chunkers.py）。
"""
from __future__ import annotations

import re

from ..protocols import Chunk
from .base import ChunkStrategy

_FENCE = re.compile(r"^(`{3,}|~{3,})", re.MULTILINE)
_TITLE = re.compile(r"^(#{1,6})\s+(.*)$")


def _split_code_blocks(text: str) -> list[tuple[str, bool]]:
    parts: list[tuple[str, bool]] = []
    lines = text.split("\n")
    in_code, buf = False, []
    for ln in lines:
        if _FENCE.match(ln):
            if in_code:
                buf.append(ln)
                parts.append(("\n".join(buf), True))
                buf, in_code = [], False
            else:
                if buf:
                    parts.append(("\n".join(buf), False))
                    buf = []
                buf.append(ln)
                in_code = True
        else:
            buf.append(ln)
    if buf:
        parts.append(("\n".join(buf), in_code))
    return parts


def _split_by_semantics(text: str, size: int, overlap: int) -> list[str]:
    segments: list[str] = []
    sections: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        if _TITLE.match(line) and current:
            sections.append("\n".join(current))
            current = []
        current.append(line)
    if current:
        sections.append("\n".join(current))

    buf = ""
    for sec in sections:
        buf = (buf + "\n\n" + sec) if buf else sec
        while len(buf) >= size:
            segments.append(buf[:size])
            buf = buf[size - overlap:] if overlap else ""
    if buf:
        segments.append(buf)
    return segments


class MarkdownStructural(ChunkStrategy):
    id = "markdown_structural"
    name = "Markdown 结构切分"
    desc = "保护代码块完整，非代码按标题/空行分段后滑窗聚合。默认策略，行为稳定。"
    scene = "Markdown 笔记/文档最常用，能保留结构语义且不截断代码。"
    params = [
        {"name": "size", "label": "块大小(字符)", "type": "int", "default": 600,
         "min": 100, "max": 2000, "step": 100, "hint": "每块目标字符数"},
        {"name": "overlap", "label": "重叠(字符)", "type": "int", "default": 80,
         "min": 0, "max": 400, "step": 20, "hint": "相邻块重叠长度，减少语义断裂"},
    ]

    def chunk(self, text: str) -> list[Chunk]:
        chunks: list[Chunk] = []
        seq = 0
        for seg, is_code in _split_code_blocks(text or ""):
            if is_code:
                chunks.append(Chunk(text=seg, seq=seq, meta={"is_code": True}))
                seq += 1
            else:
                for piece in _split_by_semantics(seg, self.size, self.overlap):
                    chunks.append(Chunk(text=piece, seq=seq))
                    seq += 1
        return chunks