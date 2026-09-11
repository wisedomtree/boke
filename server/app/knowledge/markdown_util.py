"""Markdown 轻量元数据：目录(TOC)/字数/阅读时长。渲染由前端 markdown-it+DOMPurify 承担（XSS 防护在渲染边界）。
"""
from __future__ import annotations

import re

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_WORD = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")


def toc(text: str) -> list[dict]:
    out = []
    for line in (text or "").split("\n"):
        m = _HEADING.match(line.strip())
        if not m:
            continue
        level = len(m.group(1))
        out.append({"level": level, "text": m.group(2).strip(),
                    "anchor": _slug(m.group(2).strip())})
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fa5]+", "-", text).strip("-").lower() or "sec"


def word_count(text: str) -> int:
    return len(_WORD.findall(text or ""))


def read_minutes(text: str) -> int:
    # 中文阅读 ~ 400 字/分钟，英文 ~ 200 wpm；粗估取 300
    return max(1, round(word_count(text) / 300))


def excerpt(text: str, n: int = 140) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[:n] + "…"