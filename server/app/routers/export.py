"""目录级导出（作者专属）：把事实源打包为 zip，用于迁移/备份/脱离系统保存。

范围只含 Markdown 事实源（不含 boke.db、collect_md、web_dist 等派生数据），
且不包含 settings.json（含 LLM Key 明文）。
"""
from __future__ import annotations

import os
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from ..auth import require_author
from ..config import settings
from ..security import path_within

router = APIRouter(prefix="/api/export", tags=["export"],
                   dependencies=[Depends(require_author)])

# key → (zip 内前缀, 目录)
_DIR_SCOPES: dict[str, tuple[str, Path]] = {
    "kb": ("kb", settings.kb_dir),
    "domains": ("domains", settings.domains_dir),
    "wiki": ("llmwiki", settings.llmwiki_raw_dir.parent),
    "memory": ("memory", settings.memory_dir),
    "collect": ("collect", settings.collect_dir),
}
_FILE_SCOPES = {"about": ("about.md", settings.about_path),
                "account": ("account.md", settings.account_path)}
# 一键导出：只含可读事实源，避免把大体积媒体与密钥一起打包
_ALL_KEYS = ("kb", "domains", "wiki", "memory", "about", "account")


def _iter_files(root: Path):
    if not root.exists():
        return
    if root.is_file():
        yield root
        return
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.name.startswith(".") or "__pycache__" in p.parts:
            continue
        if not path_within(p, root):
            continue
        yield p


def _collect_members(keys: list[str]) -> list[tuple[Path, str]]:
    members: list[tuple[Path, str]] = []
    for key in keys:
        if key in _DIR_SCOPES:
            prefix, root = _DIR_SCOPES[key]
            members.extend((p, f"{prefix}/{p.relative_to(root).as_posix()}")
                           for p in _iter_files(root))
        elif key in _FILE_SCOPES:
            arcname, path = _FILE_SCOPES[key]
            if path.is_file():
                members.append((path, arcname))
    return members


@router.get("/scopes")
def scopes() -> list[dict]:
    out = []
    for key, (_, root) in {**_DIR_SCOPES, **_FILE_SCOPES}.items():
        files = list(_iter_files(root))
        out.append({"key": key,
                    "files": len(files),
                    "bytes": sum(p.stat().st_size for p in files)})
    out.append({"key": "all", "files": sum(i["files"] for i in out),
                "bytes": sum(i["bytes"] for i in out)})
    return out


@router.get("/{scope}.zip")
def export_zip(scope: str):
    if scope == "all":
        keys = list(_ALL_KEYS)
    elif scope in _DIR_SCOPES or scope in _FILE_SCOPES:
        keys = [scope]
    else:
        raise HTTPException(404, "未知导出范围")
    members = _collect_members(keys)
    if not members:
        raise HTTPException(404, "该范围暂无可导出文件")

    settings.ensure_dirs()
    fd, tmp = tempfile.mkstemp(prefix="boke-export-", suffix=".zip", dir=settings.data_root)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for src, arcname in members:
                zf.write(src, arcname)
    except Exception:
        Path(tmp).unlink(missing_ok=True)
        raise

    name = f"boke-{scope}-{time.strftime('%Y%m%d-%H%M')}.zip"
    return FileResponse(tmp, media_type="application/zip", filename=name,
                        background=BackgroundTask(lambda: Path(tmp).unlink(missing_ok=True)))
