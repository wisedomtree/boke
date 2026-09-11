"""Pydantic 契约：个人层 / 博客 / LLMwiki / 检索 / agent 的统一 schema。

所有"检索/读取"类响应内置 source 字段（source_type/source_id/source_path/source_content），
供 Web 溯源面板与后续 dsh 工具直接复用（架构 §11.4 MUST）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

DocKind = Literal["article", "note", "preference", "habit", "memory", "wiki"]
ContentType = Literal["article", "video", "music", "link", "project"]  # 博客展示形态


# ---------- 个人层 ----------
class DocUpsert(BaseModel):
    kind: DocKind = "note"
    title: str = Field(min_length=1, max_length=300)
    content: str = ""                       # Markdown 正文
    content_type: ContentType = "article"   # 博客卡片展示形态
    tags: list[str] = []
    category: str = ""
    public: bool = False
    source: str = "human"
    version: Optional[int] = 1
    folder: str = ""                        # 所属文件夹（空=未分组）
    doc_meta: dict[str, Any] = Field(default_factory=dict)


class DocOut(BaseModel):
    id: str
    kind: DocKind
    title: str
    content: str
    content_type: ContentType
    tags: list[str]
    category: str
    public: bool
    source: str
    version: int
    created_at: str
    updated_at: str
    folder: str = ""
    doc_meta: dict[str, Any] = Field(default_factory=dict)


class DocListItem(BaseModel):
    id: str
    kind: DocKind
    title: str
    content_type: ContentType
    tags: list[str]
    category: str
    public: bool
    source: str
    created_at: str
    updated_at: str
    excerpt: str = ""
    folder: str = ""
    cover: str = ""


# ---------- 博客（public 投影） ----------
class BlogPost(BaseModel):
    id: str
    title: str
    content: str
    content_type: ContentType
    tags: list[str]
    category: str
    created_at: str
    updated_at: str
    word_count: int = 0
    read_minutes: int = 0
    toc: list[dict[str, Any]] = Field(default_factory=list)
    source: dict[str, Any] | None = None


class BlogListResp(BaseModel):
    items: list[DocListItem]
    total: int
    page: int
    page_size: int


# ---------- LLMwiki ----------
class WikiDoc(BaseModel):
    id: str
    name: str
    format: str                          # md|pdf|txt|xlsx|csv
    status: Literal["pending", "indexing", "ready", "pending_compile", "compiled",
                    "failed", "superseded"] = "pending"
    compiled: bool = False               # 编译轨：是否已生成整理词条(Raw→Wiki)
    chunk_count: int = 0
    wiki_title: str = ""
    kind: str = ""                       # 前端徽标语义：compiled|pending_compile|raw_cut|pending|indexing|failed
    meta: dict[str, Any] = Field(default_factory=dict)


class WikiIngestResp(BaseModel):
    accepted: int = 0
    skipped: int = 0
    items: list[WikiDoc] = Field(default_factory=list)


class CompileReq(BaseModel):
    doc_ids: list[str] = Field(default_factory=list)


# ---------- 检索 / RAG ----------
class SourceRef(BaseModel):
    source_type: str = "kb"
    source_id: str
    source_path: str
    source_content: str
    source_chunk_id: str = ""
    kind: str = "personal"
    score: float = 0.0


class SearchHit(BaseModel):
    doc_id: str
    title: str
    kind: str
    snippet: str
    tags: list[str] = []
    category: str = ""
    public: bool = False
    score: float
    source: SourceRef


class SearchResp(BaseModel):
    query: str
    hits: list[SearchHit]
    mode: str


# ---------- AI Agent ----------
SKILL_NAME = Literal["general_qa", "wiki_maintain", "summarize", "writing"]


class AgentRequest(BaseModel):
    query: str
    scope: Literal["unified", "personal", "llmwiki"] = "unified"
    mode: Literal["fast", "balanced", "quality"] | None = None
    skill: SKILL_NAME | None = None       # 显式能力包；缺省按 scope 推导
    stream: bool = True


class AgentToolCall(BaseModel):
    name: str
    params: dict[str, Any]
    result_summary: str = ""
    need_approval: bool = False            # 写回工具置 True，前端可据此展示"待确认"


class AgentAnswer(BaseModel):
    answer: str
    tool_calls: list[AgentToolCall] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)
    mode: str


# ---------- 图谱 ----------
class GraphNode(BaseModel):
    id: str
    label: str
    kind: str
    weight: int = 1


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: int = 1


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ---------- 账号（account.md 单一事实来源） ----------
_LINK_SCHEMES = {"https", "http", "mailto", "tel"}
_MAX_LINKS = 8


class AccountLink(BaseModel):
    """可配置社交链接：id 唯一、label 展示名、url 地址、show 是否在博客展示。"""
    id: str = Field(..., min_length=1, max_length=32)
    label: str = Field(default="", max_length=30)
    url: str = Field(default="", max_length=500)
    show: bool = True

    @field_validator("url")
    @classmethod
    def _url_scheme_safe(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            return ""
        scheme = v.split(":", 1)[0].lower()
        if scheme not in _LINK_SCHEMES:
            raise ValueError("链接仅支持 https/http/mailto/tel 协议")
        return v


class AccountIn(BaseModel):
    name: str = Field(default="", max_length=80)
    bio: str = Field(default="", max_length=500)
    avatar: str = ""                       # 头像 URL（相对 /api/static/...）
    avatar_style: str = Field(default="ring", pattern="^(none|ring|accent|gradient)$")
    links: list[AccountLink] = Field(default_factory=list, max_length=_MAX_LINKS)


class AccountOut(BaseModel):
    name: str
    bio: str
    avatar: str
    avatar_style: str = "ring"
    links: list[AccountLink] = Field(default_factory=list)
    updated_at: str


class AvatarOut(BaseModel):
    url: str


# ---------- 收集（扫描 collect 目录，不硬编码） ----------
class CollectFile(BaseModel):
    name: str
    format: str
    path: str
    size: int = 0
    url: str = ""                          # web 类型收藏的原链接
    in_wiki: bool = False                # 索引轨：是否已进入 LLMwiki（就绪词条）
    compiled: bool = False               # 编译轨：是否已生成整理词条


def ts() -> str:
    return datetime.now().isoformat(timespec="seconds")