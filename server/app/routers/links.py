"""双向链接接口（knowledge-system-blueprint v1.0 / P2）。

- 链接是**作者的整理视图**，默认不对 reader/访客暴露 → 整路由 `require_author`（S10/S11）；
- 全部为**只读**派生查询（`links` 表由 domain_index 从正文 `[[标题]]` 重算），无副作用；
- 目标**按标题解析**：改名不改文，未命中即悬空（`to_doc=NULL`，属「待创建」提示）。

路由：
  GET /api/links/backlinks?doc_id=  → 入链（谁引用了本条目）
  GET /api/links/outlinks?doc_id=   → 出链（本条目引用了谁，含悬空占位）
  GET /api/links/dangling           → 全库悬空链汇总（待创建条目清单）
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_author
from ..knowledge import domain_index, personal_service
from ..models.schemas import DanglingLinkOut, LinkOut, OutLinkOut

router = APIRouter(prefix="/api/links", tags=["links"],
                   dependencies=[Depends(require_author)])


def _ensure_doc(doc_id: str) -> None:
    """存在性校验：不存在返回 404（避免对空 id 做全表扫描）。"""
    if personal_service.get_doc(doc_id, include_body=False) is None:
        raise HTTPException(404, "文档不存在")


@router.get("/backlinks", response_model=list[LinkOut])
def backlinks(doc_id: str, limit: int = 50):
    """入链（一层）：哪些条目引用了本条目（仅已解析命中的链接）。"""
    _ensure_doc(doc_id)
    return domain_index.backlinks(doc_id, limit=max(1, min(limit, 200)))


@router.get("/outlinks", response_model=list[OutLinkOut])
def outlinks(doc_id: str, limit: int = 100):
    """出链：本条目引用的目标（`doc_id` 为空即悬空「待创建」）。"""
    _ensure_doc(doc_id)
    return domain_index.outlinks(doc_id, limit=max(1, min(limit, 300)))


@router.get("/dangling", response_model=list[DanglingLinkOut])
def dangling(limit: int = 100):
    """悬空链汇总：被引用但尚无对应条目的标题（按被引次数降序）。"""
    return domain_index.dangling_links(limit=max(1, min(limit, 300)))
