"""展示页（Showcase）：项目清单 + 介绍 HTML + 发布包，全部文件化管理。

- 事实来源：data_root/showcase/manifest.json（项目元数据）+ html/ + dl/ 两个子目录。
- 更新方式：增删项目、上传 HTML / 下载包，未来只需做增删关系，前端渲染自动适应。
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..auth import require_author
from ..config import settings

router = APIRouter(prefix="/api/showcase", tags=["showcase"])

_DIR = settings.data_root / "showcase"
_HTML_DIR = _DIR / "html"
_DL_DIR = _DIR / "dl"
_MANIFEST = _DIR / "manifest.json"
_lock = threading.Lock()

_MAX_HTML = 20 * 1024 * 1024    # 介绍 HTML ≤20MB
_MAX_DL = 200 * 1024 * 1024     # 发布包 ≤200MB


class ShowProject(BaseModel):
    id: str = ""
    name: str = Field(..., min_length=1, max_length=80)
    github: str = ""


def _ensure() -> None:
    settings.ensure_dirs()
    _HTML_DIR.mkdir(parents=True, exist_ok=True)
    _DL_DIR.mkdir(parents=True, exist_ok=True)


def _read_manifest() -> dict[str, Any]:
    _ensure()
    if not _MANIFEST.exists():
        return {"projects": [], "created": _now()}
    try:
        return json.loads(_MANIFEST.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"projects": [], "created": _now()}


def _write_manifest(data: dict[str, Any]) -> None:
    _ensure()
    _MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _now() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fa5.\-]", "-", Path(name).name or "file")


def _project_out(p: dict[str, Any]) -> dict[str, Any]:
    """附带文件存在性与访问 URL。"""
    pid = p["id"]
    html_f = _HTML_DIR / f"{pid}.html"
    dl_dir = _DL_DIR / pid
    dl_files = sorted(f.name for f in dl_dir.glob("*")) if dl_dir.is_dir() else []
    out = {
        "id": pid,
        "name": p.get("name", ""),
        "github": p.get("github", ""),
        "has_html": html_f.exists(),
        "html_url": f"/api/showcase/{pid}/html" if html_f.exists() else "",
        "downloads": [{"name": n, "url": f"/api/showcase/{pid}/download/{n}"} for n in dl_files],
    }
    return out


def seed_defaults() -> None:
    """首次使用写入一个默认项目，保证展示页不为空。"""
    data = _read_manifest()
    if data["projects"]:
        return
    data["projects"].append(
        {"id": _new_id(), "name": "Boke · 个人知识库与博客",
         "github": "", "seed": True, "about": True})
    _write_manifest(data)
    # 默认介绍页：一行引导，说明用上传 HTML 替换
    pid = data["projects"][0]["id"]
    html = _HTML_DIR / f"{pid}.html"
    if not html.exists():
        html.write_text(
            """<!doctype html><html lang="zh"><head><meta charset="utf-8">"""
            """<style>body{margin:0;font-family:system-ui;background:linear-gradient(135deg,#26264f,#8E7BFF);"""
            """color:#fff;display:grid;place-items:center;min-height:100vh;text-align:center}</style></head><body>"""
            """<div><h1>Boke · 知识博客</h1><p>这是一个用「上传的 HTML」介绍项目的容器。</p>"""
            """<p style="opacity:.8">去「设置 → 展示」里为项目上传介绍页面吧。</p></div></body></html>""",
            encoding="utf-8")


@router.get("")
def list_showcase() -> JSONResponse:
    seed_defaults()
    data = _read_manifest()
    return JSONResponse([_project_out(p) for p in data["projects"]])


class ShowUpsert(BaseModel):
    id: str = ""
    name: str
    github: str = ""


@router.post("")
def upsert_project(body: ShowUpsert, _: dict = Depends(require_author)) -> dict[str, Any]:
    with _lock:
        data = _read_manifest()
        if body.id:
            p = next((x for x in data["projects"] if x["id"] == body.id), None)
            if p is None:
                raise HTTPException(404, "项目不存在")
            p["name"] = body.name.strip()
            p["github"] = body.github.strip()
            _write_manifest(data)
            return _project_out(p)
        pid = _new_id()
        while any(x["id"] == pid for x in data["projects"]):
            pid = _new_id()
        p = {"id": pid, "name": body.name.strip(), "github": body.github.strip()}
        data["projects"].append(p)
        _write_manifest(data)
        return _project_out(p)


@router.delete("/{pid}")
def delete_project(pid: str, _: dict = Depends(require_author)) -> dict[str, bool]:
    with _lock:
        data = _read_manifest()
        p = next((x for x in data["projects"] if x["id"] == pid), None)
        if p is None:
            raise HTTPException(404, "项目不存在")
        data["projects"] = [x for x in data["projects"] if x["id"] != pid]
        _write_manifest(data)
        (_HTML_DIR / f"{pid}.html").unlink(missing_ok=True)
        dl = _DL_DIR / pid
        if dl.is_dir():
            for f in dl.glob("*"):
                f.unlink(missing_ok=True)
            dl.rmdir()
        return {"ok": True}


def _get_project(pid: str) -> dict[str, Any]:
    seed_defaults()
    data = _read_manifest()
    p = next((x for x in data["projects"] if x["id"] == pid), None)
    if p is None:
        raise HTTPException(404, "项目不存在")
    return p


@router.post("/{pid}/html")
async def upload_html(pid: str, file: UploadFile = File(...),
                      _: dict = Depends(require_author)) -> dict[str, Any]:
    _get_project(pid)
    raw = await file.read()
    if len(raw) > _MAX_HTML:
        raise HTTPException(413, "HTML 过大（≤20MB）")
    _ensure()
    (_HTML_DIR / f"{pid}.html").write_bytes(raw)
    return _project_out(_get_project(pid))


@router.post("/{pid}/download")
async def upload_download(pid: str, file: UploadFile = File(...),
                          _: dict = Depends(require_author)) -> dict[str, Any]:
    _get_project(pid)
    raw = await file.read()
    if len(raw) > _MAX_DL:
        raise HTTPException(413, "发布包过大（≤200MB）")
    _ensure()
    name = _safe_name(file.filename or "download")
    (_DL_DIR / pid).mkdir(parents=True, exist_ok=True)
    (_DL_DIR / pid / name).write_bytes(raw)
    return _project_out(_get_project(pid))


@router.delete("/{pid}/download/{name}")
def delete_download(pid: str, name: str, _: dict = Depends(require_author)) -> dict[str, bool]:
    _get_project(pid)
    target = (_DL_DIR / pid / _safe_name(name)).resolve()
    if _DL_DIR / pid not in target.parents:
        raise HTTPException(400, "非法文件名")
    target.unlink(missing_ok=True)
    return {"ok": True}


@router.get("/{pid}/html")
def serve_html(pid: str) -> FileResponse:
    """提供介绍 HTML（同源 iframe 嵌入）。"""
    _get_project(pid)
    path = _HTML_DIR / f"{pid}.html"
    if not path.exists():
        raise HTTPException(404, "该项目尚未上传介绍 HTML")
    return FileResponse(str(path), media_type="text/html")


@router.get("/{pid}/download/{name}")
def serve_download(pid: str, name: str) -> FileResponse:
    _get_project(pid)
    target = (_DL_DIR / pid / _safe_name(name)).resolve()
    if not target.is_file() or _DL_DIR / pid not in target.parents:
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(target), filename=target.name)