"""关于页：about.md（知识库根目录）为单一事实来源。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import require_author
from ..config import settings

router = APIRouter(prefix="/api/about", tags=["about"])

_DEFAULT = """# 关于 Boke

Boke 是一个**本地优先**的个人知识库与博客系统，主张"一处沉淀，多形态绽放"。

## 这是什么

Boke 把写作、收集与知识管理收敛到同一个工作台上：

- **写作（我写的 · 公开）**：以 Markdown 为事实来源，所见即所得编辑，落笔即存档；
- **收集（不是我写的）**：扫描 `collect` 目录沉淀外部资料，原文与来源一并保留；
- **知识库（LLMwiki）**：按块整理知识，配合向量检索，支持问答式回顾；
- **博客投影**：知识库中"公开"的内容自动投影为博客首页，可自由组织栏目与组件。

## 技术栈

- 前端：Vue 3 + TypeScript + Vite + Pinia
- 后端：FastAPI + SQLite（轻量索引）+ LanceDB（向量检索）
- 设计：桌面端三栏舞台，支持强调色、圆角、密度、背景氛围与玻璃通透度个性化

## 数据与隐私

全部数据保存在本机，可随时迁移；"设置"里的 API Key 仅存在于本地浏览器，不会上传。

## 可以做什么

- 把文章设为"公开"，它会出现在博客花园里；
- 用工具栏记录想法，用收集沉淀他人文章；
- 用 LLMwiki 按块整理零散知识，为智能问答做准备。

编辑知识库根目录的 `about.md` 即可自定义本页内容。
"""


class AboutOut(BaseModel):
    title: str
    content: str


class AboutIn(BaseModel):
    content: str = Field(max_length=20000)


def ensure_about() -> None:
    """确保 about.md 存在（单一事实来源落地）。"""
    if not settings.about_path.is_file():
        settings.about_path.parent.mkdir(parents=True, exist_ok=True)
        settings.about_path.write_text(_DEFAULT, encoding="utf-8")


def _read() -> tuple[str, str]:
    ensure_about()
    content = settings.about_path.read_text(encoding="utf-8", errors="replace")
    lines = content.strip().splitlines()
    title = "关于"
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
    return title, content


@router.get("", response_model=AboutOut)
def get_about():
    title, content = _read()
    return AboutOut(title=title, content=content)


@router.put("", response_model=AboutOut)
def update_about(req: AboutIn, _: dict = Depends(require_author)):
    """作者更新关于页（落 about.md，单一事实来源）。仅作者可写。"""
    if not req.content.strip():
        raise HTTPException(400, "内容不能为空")
    settings.about_path.parent.mkdir(parents=True, exist_ok=True)
    settings.about_path.write_text(req.content, encoding="utf-8")
    title, content = _read()
    return AboutOut(title=title, content=content)
