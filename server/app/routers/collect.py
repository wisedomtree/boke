"""收集接口：扫描 collect 目录 + 上传 + 转存为记录 + 摄入 LLMwiki。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..knowledge import collect_service
from ..models.schemas import CollectFile
from ..auth import require_author

router = APIRouter(prefix="/api/kb/collect", tags=["collect"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.collect")

_MAX_UPLOAD = 50 * 1024 * 1024   # 收集文件 ≤50MB


class ImportReq(BaseModel):
    path: str
    title: str = ""


class ImportOut(BaseModel):
    id: str = ""
    title: str = ""


class WebClipReq(BaseModel):
    url: str
    title: str = ""


@router.get("", response_model=list[CollectFile])
def list_collects():
    items = collect_service.list_collects()
    return [CollectFile(**i) for i in items]


@router.get("/content")
def collect_content(path: str):
    try:
        return collect_service.read_preview(path)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/upload", response_model=CollectFile)
async def upload_collect(file: UploadFile = File(...), _author=Depends(require_author)):
    raw = await file.read()
    if len(raw) > _MAX_UPLOAD:
        raise HTTPException(413, "文件过大（≤50MB）")
    try:
        item = collect_service.save_upload(raw, file.filename or "file")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return CollectFile(**item)


@router.post("/web", response_model=CollectFile)
def collect_web_clip(req: WebClipReq, _author=Depends(require_author)):
    try:
        item = collect_service.add_web_clip(req.url, req.title)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return CollectFile(**item)


@router.post("/import", response_model=ImportOut)
def import_to_kb(req: ImportReq, _author=Depends(require_author)):
    try:
        res = collect_service.import_to_kb(req.path, req.title)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return ImportOut(**res)


@router.post("/to-wiki")
def import_to_wiki(req: ImportReq, _author=Depends(require_author)):
    try:
        return collect_service.import_to_wiki(req.path)
    except ValueError as e:
        raise HTTPException(400, str(e))
