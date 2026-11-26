"""收集接口：扫描 collect 目录 + 上传 + 转存为记录 + 摄入 LLMwiki。"""
from __future__ import annotations

import logging
import mimetypes
import urllib.parse

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..knowledge import collect_service, normalize_service
from ..models.schemas import CollectFile
from ..auth import require_author, require_author_qs

router = APIRouter(prefix="/api/kb/collect", tags=["collect"],
                   dependencies=[Depends(require_author)])
# 原始文件流单独成组：<iframe> 带不了 Authorization 头，只能走查询令牌；
# 但不应把整个 collect 组都降级成 query token，所以仅这一个只读接口开 qs 认证。
raw_router = APIRouter(prefix="/api/kb/collect", tags=["collect"])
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


class FolderReq(BaseModel):
    name: str
    parent: str = ""


class RenameFolderReq(BaseModel):
    path: str
    name: str


class MoveReq(BaseModel):
    path: str
    folder: str = ""


class NormalizeReq(BaseModel):
    path: str
    force: bool = False


@router.get("", response_model=list[CollectFile])
def list_collects():
    items = collect_service.list_collects()
    return [CollectFile(**i) for i in items]


# ---- 文件夹（真实子目录）：左栏只展示文件夹，文件在中栏浏览器里查看/排序 ----
@router.get("/folders")
def list_folders():
    return collect_service.list_folders()


@router.post("/folders")
def create_folder(req: FolderReq):
    try:
        return collect_service.create_folder(req.name, req.parent)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/folders")
def delete_folder(path: str):
    try:
        collect_service.delete_folder(path)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@router.post("/move")
def move_item(req: MoveReq):
    try:
        return collect_service.move_item(req.path, req.folder)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/folders/rename")
def rename_folder(req: RenameFolderReq):
    try:
        return collect_service.rename_folder(req.path, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/content")
def collect_content(path: str):
    try:
        return collect_service.read_preview(path)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/normalize")
def normalize_collect(req: NormalizeReq, _author=Depends(require_author)):
    """归一化：原始文件 → LLM 可读 Markdown（派生层，可重建）。

    详情页首次打开时调用（懒转换）；已存在且源文件未更新时直接复用。
    """
    try:
        r = normalize_service.ensure_markdown(req.path, force=req.force)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"status": r.get("status", ""), "md_path": r.get("md_path", ""),
            "md_size": r.get("md_size", 0), "reason": r.get("reason", ""),
            "text": r.get("body", "")}


@router.post("/upload", response_model=CollectFile)
async def upload_collect(file: UploadFile = File(...), folder: str = Form(""),
                         _author=Depends(require_author)):
    raw = await file.read()
    if len(raw) > _MAX_UPLOAD:
        raise HTTPException(413, "文件过大（≤50MB）")
    try:
        item = collect_service.save_upload(raw, file.filename or "file", folder)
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


@raw_router.get("/raw")
def collect_raw(path: str, _author=Depends(require_author_qs)):
    """原始文件流：PDF 交给浏览器原生阅读器（inline），不做任何解析。"""
    try:
        p = collect_service.resolve_file(path)
    except ValueError as e:
        raise HTTPException(404, str(e))
    media, _enc = mimetypes.guess_type(p.name)
    return FileResponse(
        p,
        media_type=media or "application/octet-stream",
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{urllib.parse.quote(p.name)}"},
    )
