"""博客前台只读接口 = 个人层 public 子集的动态投影（架构 A3：单一数据源，不设独立文章源）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..knowledge import markdown_util, personal_service
from ..models.schemas import BlogListResp, BlogPost

router = APIRouter(prefix="/api/blog", tags=["blog"])


@router.get("/posts", response_model=BlogListResp)
def list_posts(content_type: str | None = None,
               category: str | None = None,
               tag: str | None = None,
               q: str | None = Query(None, description="标题/正文关键词"),
               page: int = 1, page_size: int = 6):
    # P2-2：过滤与分页下推 SQL（命中 idx_documents_public_updated），仅当页读盘补摘要与字数；
    # 关键词走 FTS5，与 /api/search 同源。重建窗口由 service 内部回退扫盘。
    items, total = personal_service.list_docs_page(
        public_only=True, content_type=content_type, category=category,
        tag=tag, q=q, page=page, page_size=page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/posts/{doc_id}", response_model=BlogPost)
def get_post(doc_id: str):
    d = personal_service.get_doc(doc_id)
    if not d or not d.public:
        raise HTTPException(404, "文章不存在或未公开")
    body = d.body
    return BlogPost(
        id=d.id, title=d.title, content=body, content_type=d.content_type,
        tags=d.tags, category=d.category, created_at=d.created_at,
        updated_at=d.updated_at, word_count=markdown_util.word_count(body),
        read_minutes=markdown_util.read_minutes(body),
        toc=markdown_util.toc(body), source=d.source_ref())


@router.get("/stats")
def blog_stats():
    """公开文章统计（侧栏 Stats 组件 / 访客建站天数）。

    与 /meta 同源（同一趟 list_docs + 同一 word_count），只是口径更完整：
    分类/标签/形态全量（不截断）、近 12 月补零、真实字数。60s 进程内缓存。
    """
    return personal_service.public_stats()


@router.get("/meta")
def blog_meta():
    """博客侧栏聚合：分类/标签/最新/统计（提升前台加载，避免多次往返）。"""
    return personal_service.public_meta()