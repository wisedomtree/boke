"""表格结构化抽取（精选模型直切轨）：xlsx/csv/md 表格 → 结构化表格块。

方案依据（探讨稿 v0.3 §5）：结构化表格对象为主（表名/表头/行组/单位/来源），
行组分批时每批顶部重复表头，单元格过长截断、全文留 metadata（表头绑定行级切分规则）。
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..config import settings


@dataclass
class Table:
    name: str                      # 表名（文件名 / sheet 名）
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    source_path: str = ""          # 相对 llmwiki_raw_dir
    sheet: str = ""                # 来源 sheet（xlsx）

    @property
    def row_count(self) -> int:
        return len(self.rows)


def is_table_file(path: Path) -> bool:
    return path.suffix.lower() in (".xlsx", ".xls", ".csv")


def _is_markdown_table(text: str) -> bool:
    return bool(re.search(r"^\s*\|.*\|\s*$", text, re.MULTILINE))


def extract_tables(path: Path) -> list[Table]:
    """按扩展名抽取表格。md 内嵌表格与 xlsx 可含多表，csv 单表。"""
    ext = path.suffix.lower()
    rel = str(path.relative_to(settings.llmwiki_raw_dir)) if path.is_relative_to(settings.llmwiki_raw_dir) else path.name
    if ext in (".xlsx", ".xls"):
        return _from_xlsx(path, rel)
    if ext == ".csv":
        t = _from_csv(path, rel)
        return [t] if t.headers or t.rows else []
    if ext in (".md", ".markdown", ".txt"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        return _from_markdown(text, rel, path.stem)
    return []


def _from_csv(path: Path, rel: str) -> Table:
    try:
        raw = path.read_text(encoding="utf-8-sig", errors="ignore")
        reader = csv.reader(io.StringIO(raw))
        grid = [r for r in reader if any(c.strip() for c in r)]
    except Exception:  # noqa: BLE001
        return Table(name=path.stem, source_path=rel)
    if not grid:
        return Table(name=path.stem, source_path=rel)
    return Table(name=path.stem, headers=grid[0], rows=grid[1:], source_path=rel)


def _from_xlsx(path: Path, rel: str) -> list[Table]:
    tables: list[Table] = []
    try:
        from openpyxl import load_workbook  # 可选依赖
    except Exception:  # noqa: BLE001
        return [Table(name=path.stem, source_path=rel)]
    try:
        wb = load_workbook(str(path), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001
        return [Table(name=path.stem, source_path=rel)]
    for ws in wb.worksheets:
        grid = [[("" if c is None else str(c)).strip() for c in row] for row in ws.iter_rows(values_only=True)]
        grid = [r for r in grid if any(r)]
        if not grid:
            continue
        tables.append(Table(name=path.stem, headers=grid[0], rows=grid[1:],
                            source_path=rel, sheet=ws.title))
    wb.close()
    return tables or [Table(name=path.stem, source_path=rel)]


_MD_TABLE_RE = re.compile(r"^\s*\|(.+)\|\s*$")


def _from_markdown(text: str, rel: str, name: str) -> list[Table]:
    """解析 md 内嵌表格：连续的 | 行构成一张表（第二行 `|---|` 分隔行忽略为表头）。"""
    tables: list[Table] = []
    cur_rows: list[list[str]] = []
    for line in text.splitlines():
        m = _MD_TABLE_RE.match(line)
        if not m:
            if len(cur_rows) >= 2:  # 表结束：表头 + 至少一行数据
                _flush_md_table(tables, cur_rows, rel, name)
            cur_rows = []
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        if len(cells) >= 2 and all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue  # 分隔行
        cur_rows.append(cells)
    if len(cur_rows) >= 2:
        _flush_md_table(tables, cur_rows, rel, name)
    return tables


def _flush_md_table(tables: list[Table], rows: list[list[str]], rel: str, name: str) -> None:
    tables.append(Table(name=name, headers=rows[0], rows=rows[1:], source_path=rel))


def table_chunks(table: Table, chunk_size: int = 600, max_rows_per_block: int = 30,
                 cell_limit: int = 120) -> list[dict]:
    """转结构化表格块：表名 + 表头 + 行组；每批重复表头；长单元格截断（全文留 meta）。"""
    if not table.headers:
        head = f"# 表格：{table.name}\n\n（无法解析表头，仅 {table.row_count} 行原始数据）"
        if table.rows:
            head += "\n\n" + "\n".join(" | ".join(_cell(r, cell_limit) for r in row) for row in table.rows[:50])
        return [{"content": head, "meta": {"table_name": table.name, "row_start": 0, "row_end": table.row_count}}]

    chunks: list[dict] = []
    rows = table.rows
    if not rows:
        return [{"content": f"# 表格：{table.name}\n\n（空表）",
                 "meta": {"table_name": table.name, "row_start": 0, "row_end": 0}}]

    # 按行分批：每批重复表头；批大小按 max_rows_per_block 与 token 预算双约束
    batch = 1
    i = 0
    while i < len(rows):
        j = i
        budget = chunk_size
        header_lines = len(_render_header(table))
        while j < len(rows) and (j - i) < max_rows_per_block:
            line_len = sum(len(_cell(c, cell_limit)) + 2 for c in rows[j])
            if j > i and budget - line_len < 0:
                break
            budget -= line_len
            j += 1
        j = max(j, i + 1)
        block = _render_block(table, rows[i:j], batch, cell_limit)
        chunks.append({
            "content": block,
            "meta": {
                "table_name": table.name,
                "sheet": table.sheet,
                "row_start": i,
                "row_end": j - 1,
                "batch": batch,
                "header_lines": header_lines,
            },
        })
        batch += 1
        i = j
    return chunks


def _cell(c: str, limit: int) -> str:
    c = re.sub(r"\s+", " ", c).strip()
    return c if len(c) <= limit else c[:limit] + "…"


def _render_header(table: Table) -> list[str]:
    return ["| " + " | ".join(table.headers) + " |", "| " + " | ".join("---" for _ in table.headers) + " |"]


def _render_block(table: Table, rows: list[list[str]], batch: int, cell_limit: int) -> str:
    lines = [f"# 表格：{table.name}"]
    if table.sheet:
        lines.append(f"来源 sheet：{table.sheet}")
    if table.source_path:
        lines.append(f"来源：{table.source_path}")
    lines.extend(_render_header(table))
    for r in rows:
        lines.append("| " + " | ".join(_cell(c, cell_limit) for c in r) + " |")
    return "\n".join(lines)


def tables_to_text(tables: list[Table], cell_limit: int = 200, max_rows: int = 2000) -> str:
    """把表格渲染为纯文本（原文 FTS 兜底索引用）：表名 + 表头 + 行数据，行数封顶防超限。"""
    parts: list[str] = []
    for t in tables:
        parts.append(f"# 表格：{t.name}" + (f"（sheet：{t.sheet}）" if t.sheet else ""))
        if t.headers:
            parts.append(" | ".join(_cell(c, cell_limit) for c in t.headers))
        for row in t.rows[:max_rows]:
            parts.append(" | ".join(_cell(c, cell_limit) for c in row))
        if t.row_count > max_rows:
            parts.append(f"（共 {t.row_count} 行，仅索引前 {max_rows} 行）")
    return "\n".join(parts)
