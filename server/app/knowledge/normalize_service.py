"""收集归一化：原始文件 → 大模型可读的 Markdown。

为什么单独一层：
- 原始文件是事实源，永不修改；收集里可能是我下载的 PDF、别人的 Word/PPT、网页，
  它们对 LLM 并不友好（二进制 / 版式 / 导航噪声）。
- 记录本身就是 Markdown，收集则需要「先转换再入库」；两者最终都走同一条
  `collect_md → llmwiki/raw → 直切块 → 编译词条 + 图谱` 管线。
- 产物落在独立的 `collect_md/` 镜像目录：可预览、可删库重建、不污染原始收集目录。

转换器全部零依赖：docx/pptx/xlsx 复用 `office_preview` 的 zip+XML 解析，
pdf 用可选依赖 pypdf，html 用标准库正则降噪，md/txt 直通。
"""
from __future__ import annotations

import csv
import hashlib
import html as _html
import io
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ..config import settings
from . import office_preview

# 原文即 Markdown（txt 也按纯文本直通）：不需要派生文件
_NATIVE = {".md", ".markdown", ".txt"}
# 只作为附件，不参与 RAG（浏览器原生预览已足够）
_MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif",
          ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg",
          ".mp4", ".webm", ".mov", ".m4v"}
# 旧版二进制 Office：标准库无法解析，明确提示另存为新格式
_LEGACY = {".doc", ".ppt", ".xls"}

STATUS_NATIVE = "native"          # 原文即 Markdown
STATUS_READY = "ready"            # 已生成归一化 Markdown
STATUS_MISSING = "missing"        # 尚未转换
STATUS_UNSUPPORTED = "unsupported"
STATUS_ERROR = "error"

_CONVERTERS = {
    ".docx": "office_preview/docx",
    ".pptx": "office_preview/pptx",
    ".xlsx": "office_preview/xlsx",
    ".csv": "csv",
    ".pdf": "pypdf",
    ".html": "html",
    ".htm": "html",
    ".weblink": "web",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def md_rel(rel: str) -> str:
    """collect 相对路径 → collect_md 镜像相对路径（统一 .md 后缀）。"""
    return str(Path(rel).with_suffix(".md")).replace("\\", "/")


def _src(rel: str) -> Path:
    base = settings.collect_dir.resolve()
    p = (base / rel).resolve()
    if not p.is_file() or base not in p.parents:
        raise ValueError("文件不存在")
    return p


def _md_path(rel: str) -> Path:
    return settings.collect_md_dir / md_rel(rel)


def state(rel: str) -> dict:
    """只读状态（不触发转换），供列表与详情判断是否已有派生 Markdown。"""
    try:
        src = _src(rel)
    except ValueError as e:
        return {"status": STATUS_ERROR, "reason": str(e)}
    ext = src.suffix.lower()
    if ext in _NATIVE:
        return {"status": STATUS_NATIVE, "md_path": rel, "md_size": src.stat().st_size}
    if ext in _MEDIA:
        return {"status": STATUS_UNSUPPORTED, "reason": "媒体文件仅作附件，不参与检索"}
    if ext in _LEGACY:
        return {"status": STATUS_UNSUPPORTED, "reason": "旧版 Office 格式，请另存为 docx/pptx/xlsx"}
    if ext not in _CONVERTERS:
        return {"status": STATUS_UNSUPPORTED, "reason": f"暂不支持转换为 Markdown：{ext or '未知格式'}"}
    md = _md_path(rel)
    if md.is_file() and md.stat().st_mtime >= src.stat().st_mtime:
        return {"status": STATUS_READY, "md_path": md_rel(rel), "md_size": md.stat().st_size}
    return {"status": STATUS_MISSING, "reason": "尚未转换为 Markdown"}


def ensure_markdown(rel: str, force: bool = False) -> dict:
    """确保派生 Markdown 存在（首次打开详情 / 摄入前调用），返回状态与正文。"""
    st = state(rel)
    if st["status"] == STATUS_NATIVE:
        text = _src(rel).read_text(encoding="utf-8", errors="replace")
        return {**st, "text": text, "body": text}
    if st["status"] in (STATUS_UNSUPPORTED, STATUS_ERROR):
        return st
    if st["status"] == STATUS_READY and not force:
        text = _md_path(rel).read_text(encoding="utf-8", errors="replace")
        return {**st, "text": text, "body": split_frontmatter(text)}

    src = _src(rel)
    try:
        body, converter = _convert(src)
    except Exception as e:  # noqa: BLE001
        return {"status": STATUS_ERROR, "reason": f"转换失败：{e}"}
    body = body.strip()
    if not body:
        return {"status": STATUS_ERROR, "reason": "未提取到可用文本（可能是扫描件或空文档）"}

    heading = f"# {src.stem}\n"
    if body.startswith("# ") and body.splitlines()[0].strip() == f"# {src.stem}":
        heading = ""
    text = _frontmatter(src, rel, converter) + heading + ("\n" + body + "\n")
    md = _md_path(rel)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(text, encoding="utf-8")
    return {"status": STATUS_READY, "md_path": md_rel(rel), "md_size": md.stat().st_size,
            "converter": converter, "text": text, "body": split_frontmatter(text)}


def preview(rel: str, force: bool = False) -> dict:
    """详情页「Markdown」页签：返回去掉 frontmatter 的正文。"""
    r = ensure_markdown(rel, force=force)
    return {"status": r["status"], "md_path": r.get("md_path", ""),
            "text": r.get("body", ""), "reason": r.get("reason", "")}


def markdown_body(rel: str) -> str:
    """摄入 LLMwiki 用：只取正文，frontmatter 不进入分块。"""
    r = ensure_markdown(rel)
    if r["status"] in (STATUS_UNSUPPORTED, STATUS_ERROR):
        raise ValueError(r.get("reason") or "该文件无法转换为 Markdown")
    return r.get("body", "")


def split_frontmatter(text: str) -> str:
    """去掉 YAML frontmatter（预览/分块不需要元数据行）。"""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end >= 0:
            return text[end + 5:].lstrip("\n")
    return text


def _frontmatter(src: Path, rel: str, converter: str) -> str:
    digest = hashlib.sha1(src.read_bytes()).hexdigest()[:16]
    return (
        "---\n"
        f"title: {_safe(src.stem)}\n"
        f"source_path: {_safe(rel)}\n"
        f"source_format: {src.suffix.lower().lstrip('.')}\n"
        f"converter: {converter}\n"
        f"converted_at: {_now()}\n"
        f"source_hash: {digest}\n"
        "source_kind: collect\n"
        "---\n\n"
    )


def _safe(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


# ==================== 各格式 → Markdown ====================

def _convert(src: Path) -> tuple[str, str]:
    ext = src.suffix.lower()
    converter = _CONVERTERS.get(ext, ext.lstrip("."))
    if ext == ".docx":
        return _docx_md(src), converter
    if ext == ".pptx":
        return _pptx_md(src), converter
    if ext == ".xlsx":
        return _xlsx_md(src), converter
    if ext == ".csv":
        return _csv_md(src), converter
    if ext == ".pdf":
        return _pdf_md(src), converter
    if ext in (".html", ".htm"):
        return _html_md(src.read_text(encoding="utf-8", errors="replace")), converter
    if ext == ".weblink":
        return _weblink_md(src), converter
    raise ValueError(f"暂不支持转换为 Markdown：{ext}")


def _docx_md(src: Path) -> str:
    out: list[str] = []
    for b in office_preview.docx_blocks(src):
        t = b.get("t")
        if t == "h":
            lv = min(max(int(b.get("lv") or 1), 1), 6)
            out.append("#" * lv + " " + _safe(b.get("text") or ""))
        elif t == "li":
            out.append("- " + _safe(b.get("text") or ""))
        elif t == "table":
            out.append(_md_table(b.get("rows") or []))
        else:
            out.append(_safe(b.get("text") or ""))
    return "\n\n".join(x for x in out if x.strip())


def _pptx_md(src: Path) -> str:
    out: list[str] = []
    for i, s in enumerate(office_preview.pptx_slides(src), 1):
        title = _safe(s.get("title") or "") or f"第 {i} 页"
        out.append(f"## 第 {i} 页 · {title}")
        lines = [_safe(x) for x in (s.get("lines") or []) if _safe(x)]
        if lines:
            out.append("\n".join("- " + x for x in lines))
    return "\n\n".join(out)


def _xlsx_md(src: Path) -> str:
    out: list[str] = []
    for s in office_preview.xlsx_sheets(src):
        rows = s.get("rows") or []
        if not rows:
            continue
        out.append(f"## {_safe(s.get('name') or '工作表')}")
        out.append(_md_table(rows))
    return "\n\n".join(out)


def _csv_md(src: Path) -> str:
    raw = src.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    rows = [r for r in csv.reader(io.StringIO(text)) if any((c or "").strip() for c in r)]
    return _md_table(rows)


def _pdf_md(src: Path) -> str:
    try:
        from pypdf import PdfReader  # 可选依赖
    except Exception as e:  # noqa: BLE001
        raise ValueError("需要安装 pypdf 才能提取 PDF 文本") from e
    reader = PdfReader(str(src))
    pages = []
    for p in reader.pages:
        t = (p.extract_text() or "").strip()
        if t:
            pages.append(t)
    if not pages:
        raise ValueError("PDF 无可提取文本（可能是扫描件）")
    return "\n\n".join(re.sub(r"[ \t]+\n", "\n", p) for p in pages)


def _weblink_md(src: Path) -> str:
    meta: dict[str, str] = {}
    for line in src.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    url = meta.get("url", "")
    title = meta.get("title") or url
    desc = meta.get("description", "")
    body = _fetch_page_text(url) if url else ""
    parts = [f"原文链接：{url}" if url else ""]
    if desc:
        parts.append(desc)
    if body:
        parts.append(body)
    else:
        parts.append("（未能抓取正文，仅保留链接与摘要）")
    return "\n\n".join(p for p in parts if p.strip())


def _fetch_page_text(url: str, timeout: float = 6.0) -> str:
    """尽力抓正文；离线或失败静默返回空（本地优先，不阻塞转换）。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (BokeCollect)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            raw = resp.read(2 * 1024 * 1024)
        return _html_md(raw.decode("utf-8", errors="ignore"))
    except Exception:  # noqa: BLE001
        return ""


def _html_md(raw: str) -> str:
    """HTML → 粗粒度 Markdown：标题/列表/段落/表格单元格，去掉脚本与样式。"""
    text = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    for lv in range(1, 7):
        text = re.sub(
            rf"<h{lv}[^>]*>(.*?)</h{lv}>",
            lambda m, n=lv: "\n" + "#" * n + " " + _strip_tags(m.group(1)) + "\n",
            text, flags=re.S | re.I)
    text = re.sub(r"<li[^>]*>(.*?)</li>",
                  lambda m: "- " + _strip_tags(m.group(1)) + "\n", text, flags=re.S | re.I)
    text = re.sub(r"<t[dh][^>]*>", " | ", text, flags=re.I)
    text = re.sub(r"</tr>", "\n", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|section|article|blockquote|pre|ul|ol)>", "\n", text, flags=re.I)
    text = _strip_tags(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _strip_tags(s: str) -> str:
    return _html.unescape(re.sub(r"<[^>]+>", " ", s))


def _md_table(rows: list) -> str:
    cleaned = [[_safe(c).replace("|", "\\|") for c in r] for r in rows if any(_safe(c) for c in r)]
    if not cleaned:
        return ""
    width = min(max(len(r) for r in cleaned), 20)
    norm = [(r + [""] * width)[:width] for r in cleaned]
    head = norm[0]
    lines = ["| " + " | ".join(head) + " |",
             "| " + " | ".join(["---"] * width) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in norm[1:]]
    return "\n".join(lines)
