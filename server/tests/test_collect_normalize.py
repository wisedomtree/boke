"""收集归一化：原始文件 → LLM 可读 Markdown 的单元测试。

归一化是「记录 / 收集 → LLMwiki」管线的第一段，规则稳定但细节多（空文本、
frontmatter、表格转义、不支持格式），因此单独覆盖，避免回归时静默喂给 RAG 垃圾块。
"""
import os
from dataclasses import replace
from pathlib import Path

from app.config import settings
from app.knowledge import normalize_service


def _setup(tmp_path: Path, monkeypatch) -> Path:
    collect = tmp_path / "collect"
    collect.mkdir()
    md = tmp_path / "collect_md"
    # Settings 是 frozen dataclass：换一份隔离配置，而不是改字段
    monkeypatch.setattr(normalize_service, "settings",
                        replace(settings, collect_dir=collect, collect_md_dir=md))
    return collect


def test_native_markdown_and_txt(tmp_path, monkeypatch):
    collect = _setup(tmp_path, monkeypatch)
    (collect / "a.md").write_text("# 标题\n\n正文\n", encoding="utf-8")
    (collect / "b.txt").write_text("纯文本\n", encoding="utf-8")

    assert normalize_service.state("a.md")["status"] == "native"
    r = normalize_service.ensure_markdown("b.txt")
    assert r["status"] == "native" and r["body"].startswith("纯文本")


def test_html_to_markdown_strips_noise(tmp_path, monkeypatch):
    collect = _setup(tmp_path, monkeypatch)
    (collect / "page.html").write_text(
        "<h1>网页标题</h1><p>第一段</p><ul><li>要点一</li></ul><script>x()</script>",
        encoding="utf-8")

    r = normalize_service.ensure_markdown("page.html")
    assert r["status"] == "ready"
    assert "# 网页标题" in r["body"]
    assert "- 要点一" in r["body"]
    assert "x()" not in r["body"]
    # 预览不暴露 frontmatter，避免详情页出现元数据噪声
    assert "source_path" not in normalize_service.preview("page.html")["text"]
    # 派生文件落在独立镜像目录
    assert (normalize_service.settings.collect_md_dir / "page.md").is_file()


def test_csv_to_markdown_table(tmp_path, monkeypatch):
    collect = _setup(tmp_path, monkeypatch)
    (collect / "score.csv").write_text("name,score\n张三,90\n李四,85\n", encoding="utf-8")

    r = normalize_service.ensure_markdown("score.csv")
    assert "| name | score |" in r["body"]
    assert "| 张三 | 90 |" in r["body"]


def test_media_is_unsupported_and_empty_text_is_error(tmp_path, monkeypatch):
    collect = _setup(tmp_path, monkeypatch)
    (collect / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    assert normalize_service.state("pic.png")["status"] == "unsupported"
    with_empty = normalize_service.ensure_markdown("pic.png")
    assert with_empty["status"] == "unsupported"

    (collect / "empty.html").write_text("<html><body><script>x()</script></body></html>",
                                        encoding="utf-8")
    r = normalize_service.ensure_markdown("empty.html")
    assert r["status"] == "error"
    assert not (normalize_service.settings.collect_md_dir / "empty.md").exists()


def test_state_reconverts_when_source_newer(tmp_path, monkeypatch):
    collect = _setup(tmp_path, monkeypatch)
    src = collect / "note.html"
    src.write_text("<p>旧内容</p>", encoding="utf-8")
    normalize_service.ensure_markdown("note.html")
    assert normalize_service.state("note.html")["status"] == "ready"

    src.write_text("<p>新内容</p>", encoding="utf-8")
    # Windows 文件时间戳精度有限，显式后移 mtime 模拟「源文件被外部修改」
    newer = src.stat().st_mtime + 2
    os.utime(src, (newer, newer))
    # 源文件更新后状态回到待转换，保证不会继续吃旧派生内容
    assert normalize_service.state("note.html")["status"] == "missing"
    r = normalize_service.ensure_markdown("note.html")
    assert "新内容" in r["body"]
