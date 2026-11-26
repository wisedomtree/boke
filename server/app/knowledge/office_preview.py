"""Office 结构化预览（零依赖）。

为什么不用 python-docx / openpyxl / python-pptx / 前端 docx-preview 等库：
本机可能离线，新增依赖会让「预览一个 word」变成环境问题；而 docx/xlsx/pptx
本质都是 zip + XML，用标准库 zipfile + ElementTree 就能取出「标题/列表/表格/
工作表/分页」这些决定版式的结构。仍不做像素级还原——需要精确保真时走 raw
下载用本机 Office 打开。
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


# ==================== 结构化提取 ====================
# 纯文本预览对 Word/Excel/PPT 太吃亏：一层层文字堆在一起，看不出层级与表格。
# 这里在「零依赖」前提下多保留一点结构（标题级别/列表/表格/工作表/分页），
# 前端据此做版式；仍然不做像素级还原，精确保真走 raw 下载。

_XLSX_MAX_ROWS = 400      # 单个工作表最多回传的行数：预览足够，避免超大表把响应撑爆
_XLSX_MAX_COLS = 40


def docx_blocks(path: Path) -> list[dict]:
    """docx → 有序块列表：h(标题) / p(段落) / li(列表项) / table(表格)。"""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(_W + "body")
    if body is None:
        return []
    out: list[dict] = []
    for node in body:
        if node.tag == _W + "p":
            text = "".join(t.text or "" for t in node.iter(_W + "t")).strip()
            if not text:
                continue
            level = _docx_heading_level(node)
            if level:
                out.append({"t": "h", "lv": level, "text": text})
            elif node.find(f"{_W}pPr/{_W}numPr") is not None:
                out.append({"t": "li", "text": text})
            else:
                out.append({"t": "p", "text": text})
        elif node.tag == _W + "tbl":
            rows: list[list[str]] = []
            for tr in node.findall(_W + "tr"):
                cells: list[str] = []
                for tc in tr.findall(_W + "tc"):
                    parts = [
                        "".join(t.text or "" for t in p.iter(_W + "t")).strip()
                        for p in tc.findall(_W + "p")
                    ]
                    cells.append(" ".join(x for x in parts if x))
                if any(cells):
                    rows.append(cells)
            if rows:
                out.append({"t": "table", "rows": rows})
    return out


def _docx_heading_level(p) -> int:
    """从 pStyle / outlineLvl 推断标题级别（1-6，非标题返回 0）。"""
    ppr = p.find(_W + "pPr")
    if ppr is None:
        return 0
    style = ppr.find(_W + "pStyle")
    if style is not None:
        val = (style.get(_W + "val") or "").lower().replace(" ", "")
        # Word 的「标题/Title」样式不带序号，但仍应作为一级标题展示
        if val in ("title", "标题"):
            return 1
        m = re.search(r"(?:heading|标题)([1-6])", val) or re.fullmatch(r"([1-6])", val)
        if m:
            return int(m.group(1))
    lvl = ppr.find(_W + "outlineLvl")
    if lvl is not None:
        try:
            return min(6, int(lvl.get(_W + "val") or "0") + 1)
        except ValueError:
            return 0
    return 0


def blocks_text(blocks: list[dict]) -> str:
    """块列表 → 纯文本（保留给搜索/复制/LLM 摄入的兜底字段）。"""
    lines: list[str] = []
    for b in blocks:
        if b.get("t") == "table":
            lines.extend(" | ".join(r) for r in b.get("rows") or [])
        else:
            lines.append(str(b.get("text") or ""))
    return "\n".join(x for x in lines if x).strip()


def xlsx_sheets(path: Path) -> list[dict]:
    """xlsx → 工作表列表：[{name, rows:[[cell,...]]}]，空单元格补空串以保持列对齐。"""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.iter(_X + "si"):
                shared.append("".join(t.text or "" for t in si.iter(_X + "t")))
        titles: list[str] = []
        if "xl/workbook.xml" in names:
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            titles = [s.get("name") or "" for s in wb.iter(_X + "sheet")]
        files = [n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
        files.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        out: list[dict] = []
        for i, n in enumerate(files):
            root = ET.fromstring(z.read(n))
            rows: list[list[str]] = []
            for row in root.iter(_X + "row"):
                cells: dict[int, str] = {}
                for c in row.iter(_X + "c"):
                    col = _col_index(c.get("r") or "")
                    val = _xlsx_cell_text(c, shared)
                    if val:
                        cells[col] = val
                if not cells:
                    continue
                width = min(max(cells) + 1, _XLSX_MAX_COLS)
                rows.append([cells.get(j, "") for j in range(width)])
                if len(rows) >= _XLSX_MAX_ROWS:
                    break
            out.append({"name": titles[i] if i < len(titles) and titles[i] else f"工作表 {i + 1}", "rows": rows})
        return out


def _xlsx_cell_text(c, shared: list[str]) -> str:
    v = c.find(_X + "v")
    if c.get("t") == "s" and v is not None and v.text:
        try:
            idx = int(v.text)
        except ValueError:
            return ""
        return shared[idx] if idx < len(shared) else ""
    inline = c.find(_X + "is")
    if inline is not None:
        return "".join(t.text or "" for t in inline.iter(_X + "t"))
    return (v.text or "") if v is not None else ""


def _col_index(ref: str) -> int:
    """单元格引用（如 C5）→ 列下标（从 0 开始）。"""
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + (ord(ch.upper()) - 64)
    return max(0, n - 1)


def pptx_slides(path: Path) -> list[dict]:
    """pptx → 分页列表：[{title, lines}]，第一段当标题，其余当条目。"""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        names.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        out: list[dict] = []
        for n in names:
            root = ET.fromstring(z.read(n))
            paras: list[str] = []
            for p in root.iter(_A + "p"):
                line = "".join(t.text or "" for t in p.iter(_A + "t")).strip()
                if line:
                    paras.append(line)
            if not paras:
                continue
            out.append({"title": paras[0], "lines": paras[1:]})
        return out


def structured(path: Path) -> dict:
    """按扩展名返回结构化载荷 + 纯文本兜底；解析失败返回空 dict（预览降级为下载提示）。"""
    suffix = path.suffix.lower()
    try:
        if suffix == ".docx":
            blocks = docx_blocks(path)
            return {"blocks": blocks, "text": blocks_text(blocks)}
        if suffix == ".xlsx":
            sheets = xlsx_sheets(path)
            text = "\n\n".join(
                "\n".join(" | ".join(r) for r in s["rows"]) for s in sheets if s["rows"]
            )
            return {"sheets": sheets, "text": text}
        if suffix == ".pptx":
            slides = pptx_slides(path)
            text = "\n\n".join(
                "\n".join([s["title"], *s["lines"]]) for s in slides
            )
            return {"slides": slides, "text": text}
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError, ValueError):
        return {}
    return {}
