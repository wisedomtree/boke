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
    # 动态域（用户意图）：主域名称、从属域名称列表、双向链接（[[标题]] 字符串）
    domain: str = ""
    domains: list[str] = []
    related: list[str] = []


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
    domain: str = ""
    domains: list[str] = []
    related: list[str] = []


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
    # 列表项字数：仅在正文已加载时计算（博客公开链路），后台列表不做额外读盘
    words: int = 0
    folder: str = ""
    cover: str = ""
    domain: str = ""
    domains: list[str] = []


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
    # 可信度四级（v2.0 M2）：library=库内原文 / external=外部抓取 / inference=推断 / none=无依据
    trust: Literal["library", "external", "inference", "none"] = "library"


class SearchHit(BaseModel):
    doc_id: str
    title: str
    kind: str
    snippet: str
    tags: list[str] = []
    category: str = ""
    domain: str = ""                       # 条目主域（P4 结果标注）
    hit_via: str = "keyword"               # keyword|vector|graph（P4 召回来源）
    public: bool = False
    score: float
    source: SourceRef


class SearchResp(BaseModel):
    query: str
    rewritten_query: str = ""              # 开启查询改写且实际发生变化时非空
    hits: list[SearchHit]
    mode: str


# ---------- AI Agent ----------
SKILL_NAME = Literal["general_qa", "wiki_maintain", "summarize", "writing"]


class AgentRequest(BaseModel):
    # 输入边界在入口校验：空问题/超长问题直接 422，不进入 Agent 循环
    query: str = Field(min_length=1, max_length=4000)
    scope: Literal["unified", "personal", "llmwiki"] = "unified"
    mode: Literal["fast", "balanced", "quality"] | None = None
    skill: SKILL_NAME | None = None       # 显式能力包；缺省按 scope 推导
    stream: bool = True
    # 本轮能力开关（v2.0 M4）：查库 / 联网 / 工具 / 工作流；缺省按默认值
    capabilities: dict[str, bool] | None = None
    # 服务端会话（v2.0 P0）：前端持久化后回传即可续聊；缺省由后端新建
    session_id: str | None = None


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
    # 可信度三档与降级原因（v2.0 M2）：只增字段，不改既有事件名
    trust: Literal["high", "medium", "low"] = "medium"
    degraded_reason: str = ""
    # 运行标识（v2.0 P0）：单进程内 trace_id 与 run_id 同源，session_id 用于多轮续聊与回放
    run_id: str = ""
    session_id: str = ""
    trace_id: str = ""


# ---------- 图谱 ----------
class GraphNode(BaseModel):
    id: str
    label: str
    kind: str
    weight: int = 1


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: float = 1   # 条目级为共现次数（整数）；域折叠视图为标签共现相似度（0~1 浮点）


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ---------- 动态域（knowledge-system-blueprint v1.0 / P0） ----------
class DomainOut(BaseModel):
    """域视图：事实源字段 + 派生统计（members 由 domain_members 聚合）。"""
    id: str
    slug: str = ""
    name: str
    summary: str = ""
    color: str = ""
    icon: str = ""
    pinned: bool = False
    parent_id: str | None = None
    merged_into: str | None = None
    lifecycle: str = "active"                 # candidate|active|deprecated
    stability: float = 0.0
    sort: int = 0
    created_at: str = ""
    updated_at: str = ""
    members: int = 0
    auto_members: int = 0


class DomainIn(BaseModel):
    """建域请求（用户动作，落 domains/*.md 事实源）。"""
    name: str = Field(min_length=1, max_length=60)
    summary: str = Field(default="", max_length=400)
    color: str = Field(default="", max_length=16)
    icon: str = Field(default="", max_length=8)
    pinned: bool = False


class DomainPatch(BaseModel):
    """改域请求（仅显式提供的字段生效；name 变更会重命名文件但 id 不变）。"""
    name: str | None = Field(default=None, max_length=60)
    summary: str | None = Field(default=None, max_length=400)
    color: str | None = Field(default=None, max_length=16)
    icon: str | None = Field(default=None, max_length=8)
    pinned: bool | None = None
    merged_into: str | None = None


class DomainAssign(BaseModel):
    """条目归属设置（写回条目 frontmatter，manual 归属优先于 auto）。"""
    domain: str = ""                          # 主域名称；"" = 置为未归类
    domains: list[str] = []                   # 从属域名称


class DocDomainRef(BaseModel):
    """条目的域归属（含置信度与来源，供关联面板展示确定/待定）。"""
    domain_id: str
    name: str = ""
    role: str = "primary"
    confidence: float = 0.0
    source: str = "manual"                    # manual|auto
    color: str = ""
    icon: str = ""


class LinkOut(BaseModel):
    """入链（backlink）：谁引用了本条目（title=引用方标题，anchor=引用处文本）。"""
    doc_id: str | None = None
    title: str = ""
    anchor: str = ""


# ---------- 双向链接（knowledge-system-blueprint v1.0 / P2） ----------
class OutLinkOut(BaseModel):
    """出链：本条目引用了谁；`doc_id` 为空即悬空（目标标题尚不存在，属「待创建」）。"""
    title: str = ""
    doc_id: str | None = None


class DanglingLinkOut(BaseModel):
    """悬空链汇总：被引用但尚无对应条目的标题（可据此提示「待创建」）。"""
    title: str = ""
    count: int = 0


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
    folder: str = ""                       # 所属文件夹（真实子目录相对路径；空=未归类）
    size: int = 0
    url: str = ""                          # web 类型收藏的原链接
    in_wiki: bool = False                # 索引轨：是否已进入 LLMwiki（就绪词条）
    compiled: bool = False               # 编译轨：是否已生成整理词条
    # 归一化状态：native=原文即 Markdown / ready=已转换 / missing=待转换 / unsupported
    md_status: str = ""
    md_size: int = 0


def ts() -> str:
    return datetime.now().isoformat(timespec="seconds")