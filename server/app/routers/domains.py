"""域接口（knowledge-system-blueprint v1.0 / P0）。

- 域是**作者的整理视图**，默认不对 reader/访客暴露 → 整路由 `require_author`（S10/S11）；
- 写接口（建/改/删/钉住/归属）落**事实源**（`domains/*.md` 与条目 frontmatter）；
- 读接口只读派生索引/事实源，不产生副作用。

路由顺序注意：`/suggest`、`/rebuild`、`/doc/...` 必须先于 `/{domain_id}` 注册，
否则会被路径参数吞掉。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_author
from ..knowledge import domain_index, domain_service, personal_service
from ..models.schemas import (DocDomainRef, DomainAssign, DomainIn, DomainOut,
                              DomainPatch, LinkOut)

router = APIRouter(prefix="/api/domains", tags=["domains"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.domains")


@router.get("", response_model=list[DomainOut])
def list_domains():
    """全部域（含候选域）：事实源优先，成员数为派生统计。"""
    return [d.to_dict() for d in domain_service.list_domains()]


@router.post("", response_model=DomainOut, status_code=201)
def create_domain(payload: DomainIn, _author=Depends(require_author)):
    """建域：落 domains/*.md 事实源（用户动作），lifecycle=active。"""
    try:
        d = domain_service.create_domain(
            payload.name, payload.summary, payload.color, payload.icon, payload.pinned)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    logger.info("domain_created", extra={"extra": {"id": d.id, "name": d.name}})
    return d.to_dict()


@router.get("/suggest")
def suggest_domains():
    """域发现候选（P3）：读取既有候选（零 token）。未启用/未达冷启动门槛时返回空并说明。

    本接口**只读**——不触发重算；重算走 `POST /api/domains/discover`（显式触发、受节流）。
    """
    from ..config import settings
    from ..knowledge import domain_discovery
    cands = domain_discovery.candidates() if settings.discovery_enabled else []
    return {
        "enabled": bool(settings.discovery_enabled),
        "min_docs": settings.discovery_min_docs,
        "allow_llm": bool(settings.discovery_allow_llm),
        "has_optional_clusterer": domain_discovery.has_optional_clusterer(),
        "candidates": cands,
    }


@router.post("/discover")
def discover_domains(force: bool = False, _author=Depends(require_author)):
    """显式触发一次域发现（全量重算候选 + auto 归属）。

    默认路径零 token、纯标准库；带三重节流（开关 / 变化占比 / 时间），`force=true` 跳过后者。
    只写派生表，绝不写事实源——候选需经用户「采纳」才成为正式域。
    """
    from ..knowledge import domain_discovery
    return domain_discovery.discover(force=force)


@router.post("/assign")
def assign_auto(_author=Depends(require_author)):
    """增量归属：把未手工归类的条目按相似度归入现存域中心（在线、零 token）。"""
    from ..knowledge import domain_discovery
    return domain_discovery.assign()



@router.post("/rebuild")
def rebuild_domains(_author=Depends(require_author)):
    """从事实源全量重建域派生索引（域缓存/人工归属/标签/链接/域间边）。"""
    return domain_index.rebuild_all()


@router.get("/doc/{doc_id}", response_model=list[DocDomainRef])
def doc_domains(doc_id: str):
    """某条目的域归属（primary 在前，含 auto 置信度与来源）。"""
    if personal_service.get_doc(doc_id, include_body=False) is None:
        raise HTTPException(404, "文档不存在")
    return domain_index.doc_domains(doc_id)


@router.post("/doc/{doc_id}/assign", response_model=list[DocDomainRef])
def assign_doc(doc_id: str, payload: DomainAssign, _author=Depends(require_author)):
    """设置条目的域归属（写回条目 frontmatter，manual 优先于 auto）。"""
    by_name, by_slug = domain_index.domain_name_map()
    for name in [payload.domain, *payload.domains]:
        if name and domain_index.resolve_domain_id(name, by_name, by_slug) is None:
            raise HTTPException(400, f"域不存在：{name}")
    doc = personal_service.set_doc_domains(doc_id, payload.domain, payload.domains)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return domain_index.doc_domains(doc_id)


@router.get("/doc/{doc_id}/backlinks", response_model=list[LinkOut])
def doc_backlinks(doc_id: str):
    """入链（一层）：哪些条目引用了本条目（仅已解析命中的链接）。"""
    if personal_service.get_doc(doc_id, include_body=False) is None:
        raise HTTPException(404, "文档不存在")
    return domain_index.backlinks(doc_id)


@router.post("/{domain_id}/adopt", response_model=DomainOut)
def adopt_domain(domain_id: str, _author=Depends(require_author)):
    """采纳候选域：候选 → 正式域（落事实源 + 其成员提升为人工归属）。

    第四道闸门的核心动作——自动机制只生成候选，唯有人工采纳才落事实源成为正式域。
    """
    d = domain_service.adopt_candidate(domain_id)
    if d is None:
        raise HTTPException(404, "候选域不存在")
    logger.info("domain_adopted", extra={"extra": {"id": d.id, "name": d.name}})
    return d.to_dict()


@router.put("/{domain_id}", response_model=DomainOut)
def update_domain(domain_id: str, payload: DomainPatch, _author=Depends(require_author)):
    """改域（仅显式提供的字段生效）；name 变更重命名文件但 id 不变。"""
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "未提供任何要更新的字段")
    d = domain_service.update_domain(domain_id, **fields)
    if d is None:
        raise HTTPException(404, "域不存在")
    logger.info("domain_updated", extra={"extra": {"id": domain_id, "fields": list(fields)}})
    return d.to_dict()


@router.post("/{domain_id}/pin", response_model=DomainOut)
def toggle_pin(domain_id: str, pinned: bool = True, _author=Depends(require_author)):
    """钉住/解除钉住：钉住后自动合并/分裂不得改动该域（§4.4 第四道闸门）。"""
    d = domain_service.update_domain(domain_id, pinned=pinned)
    if d is None:
        raise HTTPException(404, "域不存在")
    return d.to_dict()


@router.delete("/{domain_id}", status_code=204)
def delete_domain(domain_id: str, _author=Depends(require_author)):
    """删域：移除事实源与派生缓存；**成员条目不受影响**（归属由用户另行调整）。"""
    if not domain_service.delete_domain(domain_id):
        raise HTTPException(404, "域不存在")
    logger.info("domain_deleted", extra={"extra": {"id": domain_id}})
