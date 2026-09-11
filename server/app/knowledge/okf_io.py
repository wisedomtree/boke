"""OKF bundle 事实源 IO（kb-framework-okf-git M1）。

职责：把 `llmwiki/raw` + `llmwiki/wiki` 视为 OKF 概念文件事实源——
  扫描、路径安全、内容哈希、`index.md`（渐进披露清单）/`log.md`（变更历史）生成。

安全哲学（把 OKF 文件当不可信输入，见设计 §11）：
  - 所有引用路径 resolve() 后强制校验在库根内（relative_to），否则拒绝；
  - 扫描跳过 symlink、隐藏文件、非常规扩展名白名单，防路径穿越/越权。

本模块只做「文件侧」的事实源操作，不写派生索引（那归 rebuild 管）。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from ..config import settings

# 事实源目录（相对数据根）
RAW_DIR = "llmwiki/raw"
WIKI_DIR = "llmwiki/wiki"
# OKF 概念文件扩展名白名单（raw 支持导入形态 + markdown 词条；wiki 仅 markdown）
RAW_EXTS = (".md", ".markdown", ".txt", ".pdf", ".xlsx", ".xls", ".csv")
WIKI_EXTS = (".md", ".markdown")
# 生成物 / 非事实源文件，扫描时排除
_GENERATED = ("index.md", "log.md")


@dataclass(frozen=True)
class FactsFile:
    path: Path          # 绝对路径
    rel: str            # 相对数据根 posix 路径（manifest 主键）
    kind: str           # raw|wiki
    content_hash: str   # sha256


def safe_rel(root: Path, target: Path) -> str:
    """把 target 相对 root 归一为 posix rel；若不慎越出 root 则抛 ValueError（防路径穿越）。"""
    root = root.resolve()
    t = target.resolve()
    try:
        return t.relative_to(root).as_posix()
    except ValueError:
        raise ValueError(f"路径越出事实源根目录：{target}")


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    """流式算文件哈希，避免把大文件整读进内存（50MB pdf/xlsx 场景）。"""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ts_utcnow() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_ok_entry(path: Path) -> bool:
    """事实源白名单过滤：非常规扩展名/隐藏文件/符号链接一律跳过。"""
    if path.is_symlink():
        return False
    if any(part.startswith(".") for part in path.parts):
        return False
    return path.suffix.lower() in (RAW_EXTS + WIKI_EXTS)


def _existing_raw_files() -> list[Path]:
    root = settings.llmwiki_raw_dir
    if not root.is_dir():
        return []
    return [p for p in root.rglob("*") if p.is_file() and _is_ok_entry(p)]


def _existing_wiki_files() -> list[Path]:
    root = settings.llmwiki_wiki_dir
    if not root.is_dir():
        return []
    return [p for p in root.rglob("*") if p.is_file() and _is_ok_entry(p)
            and p.name not in _GENERATED]


def scan_factsource() -> list[FactsFile]:
    """扫描 llmwiki/raw + wiki，返回事实源文件清单（绝对路径 + rel + kind + sha256）。

    rel 以数据根为基准，保证 raw/wiki 两类在主键空间内不冲突且可跨库迁移。
    """
    out: list[FactsFile] = []
    root = settings.data_root.resolve()
    for p in _existing_raw_files():
        try:
            rel = safe_rel(root, p)
        except ValueError:
            continue
        out.append(FactsFile(path=p, rel=rel, kind="raw",
                             content_hash=file_sha256(p)))
    for p in _existing_wiki_files():
        try:
            rel = safe_rel(root, p)
        except ValueError:
            continue
        out.append(FactsFile(path=p, rel=rel, kind="wiki",
                             content_hash=file_sha256(p)))
    # 稳定排序，保证重建 index.md 顺序可复现
    out.sort(key=lambda f: f.rel)
    return out


# ---------- 渐进披露清单 / 变更历史（OKF bundle 内 index.md / log.md） ----------

def write_index_md(labels: dict[str, str] | None = None) -> Path:
    """生成 llmwiki/index.md 渐进披露清单。

    labels: {rel_path: 显示标题}，通常来自 wiki 词条 frontmatter。仅作为事实源清单，
    不参与派生索引（扫描时排除）。
    """
    labels = labels or {}
    files = scan_factsource()
    lines = [
        "# LLMwiki 索引（自动生成，勿手改）",
        "",
        f"- 事实源文件数：{len(files)}",
        "",
        "## 概念条目（wiki/）",
    ]
    wiki = [f for f in files if f.kind == "wiki"]
    if wiki:
        lines.append("")
        for f in wiki:
            title = labels.get(f.rel, f.path.stem)
            lines.append(f"- [{title}]({f.rel})")
    else:
        lines.append("")
        lines.append("（暂无编译词条，导入后在「知识库」确认编译生成）")
    lines.append("")
    raw = [f for f in files if f.kind == "raw"]
    if raw:
        lines.append("## 原始文档（raw/）")
        for f in raw:
            lines.append(f"- `{f.rel}`")
    path = settings.llmwiki_wiki_dir.parent / "index.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def append_log(action: str, detail: str = "") -> None:
    """追加一条变更历史到 llmwiki/log.md（OKF 变更记录；可复用于 M2 Git 提交说明）。"""
    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = settings.llmwiki_wiki_dir.parent / "log.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = f"- `{ts}` {action}"
    if detail:
        line += f" — {detail}"
    try:
        existing = path.read_text(encoding="utf-8", errors="ignore")
    except FileNotFoundError:
        existing = ""
    head = "# 变更历史（自动追加）\n" if "变更历史" not in existing else ""
    path.write_text((head + existing.rstrip("\n") + "\n" + line + "\n") if existing else
                    f"# 变更历史（自动追加）\n\n{line}\n", encoding="utf-8")