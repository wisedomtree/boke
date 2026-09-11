"""个人层 CRUD / 索引接口（作者侧，可读写）。"""
from __future__ import annotations

import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Query

from ..knowledge import personal_service
from ..models.schemas import DocListItem, DocOut, DocUpsert
from ..security import require_local_fs
from ..auth import require_author

router = APIRouter(prefix="/api/kb", tags=["personal"], dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.personal")


@router.get("/docs", response_model=list[DocListItem])
def list_docs(kind: str | None = None, category: str | None = None,
              tag: str | None = None):
    docs = personal_service.list_docs(kind=kind, category=category, tag=tag)
    return [d.to_list_item() for d in docs]


@router.post("/docs", response_model=DocOut, status_code=201)
def create_doc(payload: DocUpsert, _author=Depends(require_author)):
    d = personal_service.create_doc(payload)
    logger.info("created_doc", extra={"extra": {"id": d.id, "title": d.title,
                                               "public": d.public}})
    return DocOut(**d.to_full())


@router.get("/docs/{doc_id}", response_model=DocOut)
def get_doc(doc_id: str):
    d = personal_service.get_doc(doc_id)
    if not d:
        raise HTTPException(404, "文档不存在")
    return DocOut(**d.to_full())


@router.put("/docs/{doc_id}", response_model=DocOut)
def update_doc(doc_id: str, payload: DocUpsert, _author=Depends(require_author)):
    d = personal_service.update_doc(doc_id, payload)
    if not d:
        raise HTTPException(404, "文档不存在")
    return DocOut(**d.to_full())


@router.delete("/docs/{doc_id}", status_code=204)
def delete_doc(doc_id: str, _author=Depends(require_author)):
    if not personal_service.delete_doc(doc_id):
        raise HTTPException(404, "文档不存在")


@router.post("/docs/{doc_id}/open-folder")
def open_folder(doc_id: str, _guard=Depends(require_local_fs),
                _author=Depends(require_author)):
    """在系统文件管理器中打开该文档所在文件夹（仅作者侧、仅本机使用）。"""
    d = personal_service.get_doc(doc_id)
    if not d:
        raise HTTPException(404, "文档不存在")
    folder = d.abs_path.parent
    if not folder.exists():
        raise HTTPException(404, "文件所在目录不存在")
    try:
        if os.name == "nt":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"无法打开文件夹: {e}") from e
    return {"ok": True, "path": str(folder)}


@router.post("/rebuild-index")
def rebuild_index(_guard=Depends(require_local_fs), _author=Depends(require_author)):
    n = personal_service.rebuild_index()
    return {"indexed": n}