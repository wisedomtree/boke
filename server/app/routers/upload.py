"""通用文件上传：编辑器图片 / 收集文件等，统一落盘与 URL 生成。

安全设计（对"仅凭后缀/大小"的上下校验的补强）：
- 扩展名白名单 + 魔数内容嗅探双重校验，拦截"改名伪装"的脚本文件；
- SVG 为文本格式，落地前剥离脚本、事件处理器与 javascript: URI，防存储型 XSS；
- 分块流式读取并按上限截断，阻断超大文件一次性读入内存的内存风险。
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..auth import require_author
from ..config import settings

# 上传属知识库私域功能（编辑器插图/收集文件等）：仅作者可用。
router = APIRouter(prefix="/api/upload", tags=["upload"],
                   dependencies=[Depends(require_author)])

_MAX_IMAGE = 8 * 1024 * 1024          # 图片 ≤8MB
_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
_CHUNK = 64 * 1024                     # 流式读取块大小

# 各格式魔数（内容嗅探，不信任扩展名）
_MAGIC = [
    (".png", b"\x89PNG\r\n\x1a\n"),
    (".jpg", b"\xff\xd8\xff"),
    (".jpeg", b"\xff\xd8\xff"),
    (".gif", b"GIF87a"),
    (".gif", b"GIF89a"),
    (".webp", b"RIFF"),
]
_WEBP = b"WEBP"                         # WebP 结构为 RIFF....WEBP
_SVG_TAG = re.compile(rb"<svg\b", re.IGNORECASE)

# SVG 内容消毒：移除脚本块、on* 事件、javascript: 伪协议（字节模式，作用于 bytes）
_SVG_SCRIPT = re.compile(rb"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_SVG_EVENT_ATTR = re.compile(rb"\bon\w+\s*=\s*[\"'][^\"']*[\"']", re.IGNORECASE)
_SVG_BAD_URI = re.compile(rb'(?:href|xlink:href)\s*=\s*["\']\s*javascript:', re.IGNORECASE)


class ImageOut(BaseModel):
    url: str


def _read_capped(file: UploadFile, cap: int) -> bytes | None:
    """分块读取并在超过 cap 时返回 None，避免整文件读入内存。"""
    parts: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > cap:
            return None
        parts.append(chunk)
    return b"".join(parts)


def _sniff_type(raw: bytes) -> str | None:
    """按魔数识别真实类型；无法可靠识别（文本 SVG）返回其扩展名以示准允，其它返回 None。"""
    if raw.startswith(_MAGIC[0][1]):
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw.startswith(b"GIF87a") or raw.startswith(b"GIF89a"):
        return ".gif"
    if raw.startswith(b"RIFF") and len(raw) >= 12 and raw[8:12] == _WEBP:
        return ".webp"
    if _SVG_TAG.search(raw[:4096]):
        return ".svg"
    return None


def _sanitize_svg(raw: bytes) -> bytes:
    raw = _SVG_SCRIPT.sub(b"", raw)
    raw = _SVG_EVENT_ATTR.sub(b"", raw)
    raw = _SVG_BAD_URI.sub(b"", raw)
    return raw


@router.post("/image", response_model=ImageOut)
def upload_image(file: UploadFile = File(...)):
    """编辑器图片上传：落 images/，返回 /api/images/<name> 供 Markdown 引用。

    纯同步实现（`file.file.read` + 写盘），用 `def` 交给 FastAPI 线程池，
    避免大图上传期间阻塞事件循环（P2-5）。
    """
    settings.ensure_dirs()
    name = (file.filename or "").lower()
    suffix = Path(name).suffix.lower()
    if suffix not in _IMG_EXT:
        raise HTTPException(400, "仅支持图片格式（png/jpg/webp/gif/svg）")

    raw = _read_capped(file, _MAX_IMAGE)
    if raw is None:
        raise HTTPException(413, "图片过大（≤8MB）")
    if not raw:
        raise HTTPException(400, "文件为空")

    real_type = _sniff_type(raw)
    if real_type is None:
        raise HTTPException(415, "文件内容与图片格式不符")
    # 扩展名与真实类型必须一致（.jpg/.jpeg 视为同一 JPEG 组；svg 特例规整到 .svg）
    norm_suffix = ".jpg" if suffix in (".jpg", ".jpeg") else suffix
    if real_type != norm_suffix:
        raise HTTPException(415, f"文件内容检测为 {real_type}，与扩展名 {suffix} 不一致")

    payload = _sanitize_svg(raw) if real_type == ".svg" else raw
    ext = ".svg" if real_type == ".svg" else real_type
    safe = f"img-{uuid.uuid4().hex[:8]}{ext}"
    (settings.images_dir / safe).write_bytes(payload)
    return ImageOut(url=f"/api/images/{safe}")