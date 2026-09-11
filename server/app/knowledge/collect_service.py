"""收集（不是我写的）：扫描 collect 目录返回真实文件清单，前端不硬编码。"""
from __future__ import annotations

import html as _html
import re
import shutil
import urllib.parse
from pathlib import Path

from ..config import settings
from . import llmwiki_service
from .personal_service import create_doc
from ..models.schemas import DocUpsert

_ALLOWED = {".md", ".markdown", ".txt", ".pdf", ".doc", ".docx", ".ppt", ".pptx",
            ".xls", ".xlsx", ".html", ".htm", ".weblink"}


def _fmt(suffix: str) -> str:
    fmt = suffix.lstrip(".").lower()
    return "web" if fmt == "weblink" else fmt


def _wiki_tracks() -> tuple[set[str], set[str]]:
    """就绪 LLMwiki 词条集：返回 (索引轨 name 集, 编译轨 name 集)。

    与 `ai/ledger._sets` 同源规则（仅把 ready 计入索引轨；compiled 到位才计入编译轨）。
    """
    indexed: set[str] = set()
    compiled: set[str] = set()
    for w in llmwiki_service.list_wiki_docs():
        if w.get("status") != "ready":
            continue
        name = w["name"]
        if name.startswith("kb-") and name.endswith(".md"):   # 记录转来的不算收集
            continue
        indexed.add(name)
        if w.get("compiled"):
            compiled.add(name)
    return indexed, compiled


def list_collects() -> list[dict]:
    """递归扫描 collect 目录，按修改时间倒序返回文件元信息（含双轨状态）。"""
    out: list[dict] = []
    base = settings.collect_dir
    if not base.is_dir():
        return out
    indexed, compiled = _wiki_tracks()
    for f in base.rglob("*"):
        if not f.is_file():
            continue
        suffix = f.suffix.lower()
        if suffix not in _ALLOWED:
            continue
        item: dict[str, object] = {
            "name": f.name,
            "format": _fmt(suffix),
            "path": str(f.relative_to(base)).replace("\\", "/"),
            "size": f.stat().st_size,
            "in_wiki": f.name in indexed,
            "compiled": f.name in compiled,
        }
        if suffix == ".weblink":                      # web 收藏：带出原链接供前端「打开」
            item["url"] = _read_weblink(f).get("url", "")
        out.append(item)
    out.sort(key=lambda x: x["path"].lower())
    return out


def read_preview(rel: str) -> dict:
    """返回收集文件的文本预览：md/txt/html 可读，web(weblink) 渲染链接卡片，二进制格式标记不可预览。"""
    p = _resolve(rel)
    suffix = p.suffix.lower()
    fmt = _fmt(suffix)
    if fmt == "web":
        return _web_preview(p, rel)
    if suffix in (".md", ".markdown", ".txt", ".html", ".htm"):
        text = p.read_text(encoding="utf-8", errors="replace")
        return {"path": rel, "name": p.name, "format": fmt, "text": text, "preview": True}
    return {"path": rel, "name": p.name, "format": fmt, "text": "", "preview": False}


def _web_preview(p: Path, rel: str) -> dict:
    """weblink 文件 → 链接卡片。失败时退化为原始 URL 文本。"""
    meta = _read_weblink(p) if p.suffix.lower() == ".weblink" else {}
    url = meta.get("url") or rel
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    ttl = meta.get("title") or _host_of(url) or url
    desc = meta.get("description") or ""
    safe_url = _html.escape(url, quote=True)
    safe_ttl = _html.escape(ttl)
    safe_desc = _html.escape(desc)
    card = (
        "<div style='font-family:ui-sans-serif,system-ui;border:1px solid #e3e5ef;border-radius:12px;"
        "padding:18px 20px;background:#fff'>"
        "<div style='font-size:12px;color:#6b6b7b'>网页收藏 · " + _host_of(url) + "</div>"
        "<div style='font-size:16px;font-weight:700;margin:8px 0 4px'>" + safe_ttl + "</div>"
        "<div style='font-size:13px;color:#444;line-height:1.6;margin-bottom:14px'>" + safe_desc + "</div>"
        "<a href='" + safe_url + "' style='font-size:12px;color:#4f46e5;text-decoration:none'>" + safe_url + "</a>"
        "</div>"
    )
    return {"path": rel, "name": p.name, "format": "web", "text": card, "preview": True}


def _host_of(url: str, maxlen: int = 40) -> str:
    try:
        host = urllib.parse.urlparse(url).hostname or url
    except Exception:  # noqa: BLE001
        return url
    return host if len(host) <= maxlen else host[: maxlen - 1] + "…"


def _read_weblink(p: Path) -> dict[str, str]:
    """解析 weblink 文件的 `key: value` 元数据。"""
    meta: dict[str, str] = {}
    try:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^([a-zA-Z_]+)\s*:\s*(.*)$", line.strip())
            if m:
                meta[m.group(1).lower()] = m.group(2).strip()
    except Exception:  # noqa: BLE001
        pass
    return meta


def dump_demo_collects() -> int:
    """预置演示文件（仅用于演示，非前端硬编码），全部为可在线预览的文本。"""
    samples = {
        "attention-is-all-you-need.md": (
            "Attention Is All You Need\n========================\n\n"
            "Transformer 论文速览：用自注意力机制（Self-Attention）替换循环与卷积结构。\n\n"
            "- 编码器-解码器由多层多头注意力 + 前馈网络堆叠\n"
            "- 位置编码保留词序信息\n"
            "- 并行度高，训练更快，长程依赖优于 RNN\n"
        ),
        "product-prd.md": (
            "产品 PRD 汇总\n============\n\n"
            "用于收集外部协作文档的演示。此处应粘贴真实需求文档正文。\n\n"
            "## 目标用户\n- 知识工作者\n\n## 核心流程\n收集 -> 整理 -> 检索\n",
        ),
        "notes/2026H1-report.txt": "2026 上半年产品汇报要点摘录：\n1. 知识收集统一入口完成；\n2. LLMwiki 接入 RAG 检索；\n3. 下一阶段聚焦性能与本地化。\n",
        "onboarding.html": (
            "<h2>新手指引</h2><p>本文为 HTML 演示，展示收集目录可容纳网页类文件。</p>"
            "<ul><li>点击左侧可预览文本内容</li><li>二进制格式仅提示不可预览</li></ul>",
        ),
    }
    count = 0
    for rel, text in samples.items():
        p = settings.collect_dir / rel
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
        count += 1
    return count


def save_upload(raw: bytes, filename: str) -> dict:
    """上传文件到 collect 目录，返回清单项。"""
    settings.ensure_dirs()
    name = Path(filename or "file").name        # 防路径穿越
    suffix = Path(name).suffix.lower()
    if suffix not in _ALLOWED:
        raise ValueError(f"不支持的格式：{suffix or '未知'}")
    dest = settings.collect_dir / name
    dest.write_bytes(raw)
    return {"name": dest.name, "format": _fmt(suffix), "path": dest.name, "size": len(raw)}


def add_web_clip(url: str, title: str = "") -> dict:
    """URL 收藏：轻量抓取标题/描述，存为 `web` 类型 weblink 收集项（不全文抓取）。"""
    settings.ensure_dirs()
    raw = (url or "").strip()
    if not raw:
        raise ValueError("请输入 URL")
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    if not (raw.startswith("http://") or raw.startswith("https://")):
        raise ValueError("仅支持 http/https 链接")
    try:
        parsed = urllib.parse.urlparse(raw)
        if not parsed.hostname:
            raise ValueError("链接无效")
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"链接无效：{e}")

    meta = _fetch_web_meta(raw) if not title.strip() else {"title": title.strip()}
    name = f"web-{_slug(meta.get('title') or _host_of(raw))}.weblink"
    dest = settings.collect_dir / name
    lines = [f"url: {raw}", f"title: {_safe_line(meta.get('title') or _host_of(raw))}"]
    dsc = (meta.get("description") or "").strip()
    if dsc:
        lines.append(f"description: {_safe_line(dsc)}")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"name": dest.name, "format": "web", "path": dest.name,
            "size": dest.stat().st_size, "url": raw}


def _fetch_web_meta(url: str, timeout: float = 4.0) -> dict[str, str]:
    """尽力抓取 <title>/<meta name=description>。离线或失败时静默退化为空（本地优先）。"""
    import socket
    socket.setdefaulttimeout(timeout)
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (BokeCollect)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype.lower():
                return {}
            data = resp.read(8192 * 16).decode("utf-8", errors="ignore")
    except Exception:  # noqa: BLE001
        return {}
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", data, re.IGNORECASE | re.DOTALL)
    if m:
        title = re.sub(r"\s+", " ", _html.unescape(m.group(1))).strip()[:120]
    desc = ""
    for mm in re.finditer(r'<meta[^>]+name=["\']description["\'][^>]*content=["\'](.*?)["\']',
                          data, re.IGNORECASE | re.DOTALL):
        desc = re.sub(r"\s+", " ", _html.unescape(mm.group(1))).strip()[:240]
        if desc:
            break
    return {"title": title, "description": desc}


def _safe_line(s: str) -> str:
    return (s or "").replace("\n", " ").replace("\r", " ")[:300]


def _slug(s: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fa5-]+", "-", (s or "").strip()).strip("-")[:40]
    return s or "link"


def _resolve(rel: str) -> Path:
    base = settings.collect_dir.resolve()
    p = (base / rel).resolve()
    if not p.is_file() or base not in p.parents:
        raise ValueError("文件不存在")
    return p


def import_to_kb(rel: str, title: str = "") -> dict:
    """转存为记录：把 collect 文本文件复制到 kb 并创建文档。"""
    p = _resolve(rel)
    suffix = p.suffix.lower()
    if suffix not in (".md", ".markdown", ".txt"):
        raise ValueError("仅 md/txt 可转存为记录")
    content = p.read_text(encoding="utf-8", errors="replace")
    doc = create_doc(DocUpsert(
        kind="note",
        title=(title.strip() or p.stem)[:300],
        content=content,
        category="收集",
        public=False,
        source="web",
    ))
    return {"id": doc.id, "title": doc.title}


def import_to_wiki(rel: str) -> dict:
    """摄入 LLMwiki：复制到 raw 目录并分块索引。"""
    p = _resolve(rel)
    suffix = p.suffix.lower()
    if suffix not in (".md", ".markdown", ".txt", ".pdf"):
        raise ValueError("仅 md/txt/pdf 可摄入 LLMwiki")
    dest = settings.llmwiki_raw_dir / p.name
    shutil.copy2(p, dest)
    return llmwiki_service.ingest_item(dest, copy=False)