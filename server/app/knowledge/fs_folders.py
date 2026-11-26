"""知识库文件夹（真实子目录）通用工具：命名安全化 / 子目录清单 / 建目录 / 移动 / 删目录。

为什么单独抽一层：收集（`collect/`）与 LLMwiki（`llmwiki/raw/`）各自是一棵真实目录树，
「新建文件夹 / 把文件拖进文件夹 / 删除文件夹」的规则必须完全一致——
尤其安全规则：任何来自前端的目录名都不可信，一律清洗后再落盘（防目录穿越 / Windows 非法字符）。
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

# Windows 非法字符 + 控制符：文件名里出现就会写盘失败，这里统一剔除而不是报错
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_seg(name: str) -> str:
    """单段目录名安全化：剔除路径分隔符与非法字符，去掉首尾空格/点，限制长度。"""
    s = _BAD.sub("", (name or "").strip()).strip(" .")
    return s[:40]


def norm_folder(folder: str) -> str:
    """把相对目录（可含多级）归一为安全形式；非法段清洗后丢弃（不会是绝对路径）。"""
    segs = [safe_seg(s) for s in (folder or "").replace("\\", "/").split("/")]
    return "/".join([s for s in segs if s])


def folder_of(rel: str) -> str:
    """相对文件路径 → 所属文件夹相对路径（根目录返回空串）。"""
    p = (rel or "").replace("\\", "/")
    return p.rsplit("/", 1)[0] if "/" in p else ""


def resolve_dir(base: Path, rel: str) -> Path:
    """解析 base 内的相对目录（可不存在）；越界一律拒绝。"""
    rb = base.resolve()
    safe = norm_folder(rel)
    p = (rb / safe) if safe else rb
    rp = p.resolve()
    if rp != rb and rb not in rp.parents:
        raise ValueError("目录不合法")
    return rp


def resolve_file(base: Path, rel: str) -> Path:
    """解析 base 内的相对文件路径；不存在或越界一律拒绝。"""
    rb = base.resolve()
    p = (rb / (rel or "")).resolve()
    if not p.is_file() or rb not in p.parents:
        raise ValueError("文件不存在")
    return p


def sub_dirs(base: Path, count_exts: set[str] | None = None) -> list[dict]:
    """递归列出 base 下的全部子目录（不含 base 自身），带「直属文件数」供导航提示。"""
    if not base.is_dir():
        return []
    out: list[dict] = []
    for d in sorted((p for p in base.rglob("*") if p.is_dir()), key=lambda p: str(p).lower()):
        rel = str(d.relative_to(base)).replace("\\", "/")
        count = sum(1 for f in d.iterdir()
                    if f.is_file() and (count_exts is None or f.suffix.lower() in count_exts))
        out.append({"path": rel, "name": d.name, "count": count})
    return out


def make_dir(base: Path, name: str, parent: str = "") -> dict:
    """在 parent 下新建一层目录（已存在则报错，不静默复用）。"""
    seg = safe_seg(name)
    if not seg:
        raise ValueError("文件夹名不能为空")
    target = resolve_dir(base, parent) / seg
    if target.exists():
        raise ValueError("同名文件夹已存在")
    target.mkdir(parents=True)
    rel = str(target.relative_to(base.resolve())).replace("\\", "/")
    return {"path": rel, "name": seg, "count": 0}


def remove_dir(base: Path, rel: str) -> None:
    """只删空目录：非空时提示先移动文件，避免一次操作误删整箱资料。"""
    if not norm_folder(rel):
        raise ValueError("不能删除根目录")
    d = resolve_dir(base, rel)
    if not d.is_dir():
        raise ValueError("文件夹不存在")
    if any(d.iterdir()):
        raise ValueError("文件夹非空，请先移动或删除其中的文件")
    d.rmdir()


def rename_dir(base: Path, rel: str, name: str) -> dict:
    """重命名目录的最后一段（父目录不变），返回新相对路径。

    注意：改名会让目录内所有文件的相对路径整体变化；凡是「由路径派生主键」的下游
    （如 LLMwiki 的 doc_id）必须由调用方同步迁移，否则派生索引会全部落空。
    """
    safe = norm_folder(rel)
    if not safe:
        raise ValueError("不能重命名根目录")
    src = resolve_dir(base, safe)
    if not src.is_dir():
        raise ValueError("文件夹不存在")
    seg = safe_seg(name)
    if not seg:
        raise ValueError("文件夹名不能为空")
    if seg == src.name:
        return {"path": safe, "name": seg, "count": sum(1 for f in src.iterdir() if f.is_file())}
    dst = src.with_name(seg)
    if dst.exists():
        raise ValueError("同名文件夹已存在")
    src.rename(dst)
    parent = str(Path(safe).parent).replace("\\", "/")
    rel_new = seg if parent in ("", ".") else f"{parent}/{seg}"
    return {"path": rel_new, "name": seg, "count": sum(1 for f in dst.iterdir() if f.is_file())}


def unique_path(dest: Path) -> Path:
    """同名冲突时追加序号（绝不覆盖既有文件）。"""
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for i in range(2, 1000):
        cand = dest.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
    raise ValueError("目标目录同名文件过多")


def move_file(base: Path, rel: str, folder: str) -> Path:
    """把 base 内的既有文件移到目标文件夹，返回移动后的绝对路径（同目录则原样返回）。"""
    src = resolve_file(base, rel)
    dest_dir = resolve_dir(base, folder)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = unique_path(dest_dir / src.name)
    if dest.resolve() != src.resolve():
        shutil.move(str(src), str(dest))
    return dest
