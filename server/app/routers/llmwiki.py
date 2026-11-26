"""LLMwiki：上传/目录导入 + 列表 + 词条层浏览。"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from ..config import settings
from ..knowledge import fs_folders, llmwiki_service
from ..models.schemas import CompileReq, WikiIngestResp
from ..security import require_local_fs, resolve_allowed
from ..auth import require_author

router = APIRouter(prefix="/api/llmwiki", tags=["llmwiki"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.llmwiki")


def _auto_commit(msg: str) -> None:
    """M2：git_auto_commit 开启时自动提交；否则/失败均静默（不影响业务）。"""
    from ..knowledge import git_service
    git_service.auto_commit(msg)

_ALLOWED = {".md", ".markdown", ".txt", ".pdf", ".csv", ".xlsx", ".xls"}
_MAX_UPLOAD = 50 * 1024 * 1024  # 单文件 ≤50MB，防内存耗尽


@router.get("/schema")
def get_wiki_schema() -> dict:
    """完整 Schema 规则（设置中心重设计 G5）：字段约束 + 示例 + frontmatter 规则 + 编译约束。"""
    return llmwiki_service.schema_manifest()


@router.post("/ingest", response_model=WikiIngestResp)
def ingest_files(files: list[UploadFile] = File(...), track: str = "auto", folder: str = "",
                 _author=Depends(require_author)):
    """track 类型覆盖（G7）：auto 自动判定 / compile 强制编译轨 / raw_cut 强制直切。
    folder：目标文件夹（`llmwiki/raw` 下的真实子目录相对路径，空 = 根目录）。"""
    settings.ensure_dirs()
    dest_dir = fs_folders.resolve_dir(settings.llmwiki_raw_dir, folder)
    dest_dir.mkdir(parents=True, exist_ok=True)
    accepted, skipped = 0, 0
    items = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in _ALLOWED:
            skipped += 1
            continue
        # 只取 basename，杜绝 `../` 路径穿越写盘到数据根之外
        dest = resolve_allowed(dest_dir / Path(f.filename or "file").name)
        data = f.file.read(_MAX_UPLOAD + 1)
        if len(data) > _MAX_UPLOAD:
            skipped += 1
            items.append({"id": "", "name": f.filename, "format": ext.lstrip("."),
                          "status": "failed", "chunk_count": 0, "wiki_title": "",
                          "meta": {"error": "文件超过 50MB 上限"}})
            continue
        dest.write_bytes(data)
        try:
            r = llmwiki_service.ingest_item(dest, copy=False, track=track)
            accepted += 1
            items.append(r)
        except Exception as e:  # noqa: BLE001
            logger.error("ingest_failed", extra={"extra": {"file": f.filename, "err": str(e)}})
            skipped += 1
            items.append({"id": "", "name": f.filename, "format": ext.lstrip("."),
                          "status": "failed", "chunk_count": 0, "wiki_title": "",
                          "meta": {"error": str(e)}})
    if accepted:
        _auto_commit(f"导入 {accepted} 份文档")
    return {"accepted": accepted, "skipped": skipped, "items": items}


@router.post("/ingest-folder")
def ingest_folder(path: str, request: Request, _guard=Depends(require_local_fs),
                  _author=Depends(require_author)):
    """按受控路径导入本地目录（目录级批量导入）。仅允许数据根内目录 + 回环访问。"""
    folder = resolve_allowed(Path(path))
    if not folder.is_dir():
        raise HTTPException(400, "目录不存在")
    res = llmwiki_service.ingest_folder(folder)
    if res.get("accepted"):
        _auto_commit(f"目录导入 {res['accepted']} 份文档")
    return res


@router.get("/docs")
def list_docs():
    return llmwiki_service.list_wiki_docs()


# ---- 文件夹（真实子目录）：左栏只展示文件夹，文件在中栏浏览器里查看/排序 ----
class FolderReq(BaseModel):
    name: str
    parent: str = ""


class MoveReq(BaseModel):
    folder: str = ""


class RenameFolderReq(BaseModel):
    path: str
    name: str


@router.get("/folders")
def list_folders():
    return llmwiki_service.list_wiki_folders()


@router.post("/folders")
def create_folder(req: FolderReq):
    try:
        return llmwiki_service.create_wiki_folder(req.name, req.parent)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/folders/rename")
def rename_folder(req: RenameFolderReq, _author=Depends(require_author)):
    """重命名词条文件夹：真实目录改名 + 迁移子树内全部 doc_id（见 service 注释）。"""
    try:
        return llmwiki_service.rename_wiki_folder(req.path, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/folders")
def delete_folder(path: str):
    try:
        llmwiki_service.delete_wiki_folder(path)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@router.post("/docs/{doc_id}/move")
def move_doc(doc_id: str, req: MoveReq, _author=Depends(require_author)):
    """把词条原文移入文件夹（真实落盘）；doc_id 会随路径变化，返回新 id。"""
    try:
        res = llmwiki_service.move_wiki_doc(doc_id, req.folder)
    except KeyError:
        raise HTTPException(404, "词条不存在")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return res


@router.post("/docs/{doc_id}/reingest")
def reingest_doc(doc_id: str, _author=Depends(require_author)):
    """按原文件重新摄入（重新分块+向量化+重写整理词条）。"""
    for f in settings.llmwiki_raw_dir.rglob("*"):
        if f.is_file() and llmwiki_service._stable_id(f) == doc_id:
            return llmwiki_service.ingest_item(f, copy=False)
    raise HTTPException(404, "词条不存在")


@router.get("/docs/{doc_id}/detail")
def doc_detail(doc_id: str):
    """词条详情：原始依据(chunks) + 关联知识(向量近邻) + 置信度占位。"""
    try:
        return llmwiki_service.wiki_detail(doc_id)
    except KeyError:
        raise HTTPException(404, "词条不存在")


@router.get("/docs/{doc_id}/lineage")
def doc_lineage(doc_id: str):
    """词条血缘（P5）：来源类型 + Raw→Wiki 阶段轨迹（由 superseded 派生，不新写状态）。"""
    try:
        return llmwiki_service.wiki_lineage(doc_id)
    except KeyError:
        raise HTTPException(404, "词条不存在")


@router.delete("/docs/{doc_id}")
def delete_doc(doc_id: str, _author=Depends(require_author)):
    if not llmwiki_service.delete_wiki_doc(doc_id):
        raise HTTPException(404, "词条不存在")
    _auto_commit(f"删除词条 {doc_id}")
    return {"ok": True}


@router.get("/wiki")
def read_wiki():
    return llmwiki_service.read_wiki_entries()


@router.post("/docs/{doc_id}/compile")
def compile_doc(doc_id: str, force: bool = False, _author=Depends(require_author)):
    """阶段 2：用户确认后 LLM 按词条 Schema 编译（structured output）。
    - 未配置 LLM / 编译失败：保持直切可用并返回原因（不抛异常）；
    - force=True 对已编译词条重编译（更新词条与 compiled 块）。"""
    try:
        res = llmwiki_service.compile_doc(doc_id, force=force)
    except KeyError:
        raise HTTPException(404, "词条不存在")
    if res.get("status") == "compiled":
        _auto_commit(f"编译词条 {doc_id}")
    return res


@router.post("/compile-docs")
def compile_docs(body: CompileReq, _author=Depends(require_author)):
    """批量确认编译（逐个独立，互不阻塞）。"""
    res = llmwiki_service.compile_docs(body.doc_ids)
    if res.get("compiled"):
        _auto_commit(f"批量编译 {res['compiled']} 条词条")
    return res