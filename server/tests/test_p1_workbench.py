"""P1 工作台与导出回归：趋势解析/正文抽取/不可信包裹/草稿落库/目录导出/权限。"""
from __future__ import annotations

import io
import os
import sys
import zipfile

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _author(c) -> dict:
    token = c.post("/api/auth/register",
                   json={"username": "alice", "password": "secret1"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


# ---------- 纯函数：解析与信任边界 ----------

TRENDING_HTML = """
<article class="Box-row">
  <h2 class="h3 lh-condensed"><a href="/acme/demo" data-view-component="true"> acme / demo </a></h2>
  <p class="col-9 color-fg-muted my-1 pr-4">一个 <b>演示</b> 仓库</p>
  <span itemprop="programmingLanguage">Python</span>
  <span class="d-inline-block float-sm-right">1,234 stars today</span>
</article>
"""


def test_parse_trending_extracts_repo_fields():
    from app.knowledge.workbench_service import parse_trending

    items = parse_trending(TRENDING_HTML)
    assert len(items) == 1
    item = items[0]
    assert item["full_name"] == "acme/demo"
    assert item["url"] == "https://github.com/acme/demo"
    assert item["description"] == "一个 演示 仓库"
    assert item["language"] == "Python"
    assert item["stars_today"] == 1234


def test_extract_text_drops_scripts_and_nav():
    from app.knowledge.workbench_service import extract_text

    title, text = extract_text("""
        <html><head><title>示例页</title><style>.x{}</style></head>
        <body><nav>导航</nav><script>alert(1)</script>
        <p>第一段</p><p>第二段</p><footer>页脚</footer></body></html>
    """)
    assert title == "示例页"
    assert "第一段" in text and "第二段" in text
    assert "导航" not in text and "alert" not in text and "页脚" not in text


def test_untrusted_block_marks_url_and_time():
    from app.knowledge.workbench_service import build_untrusted_block

    block = build_untrusted_block({"url": "https://example.com/a", "title": "标题",
                                   "fetched_at": "2026-11-23T10:00:00", "text": "正文"})
    assert 'url="https://example.com/a"' in block
    assert 'fetched_at="2026-11-23T10:00:00"' in block
    assert block.startswith("<外部资料") and block.rstrip().endswith("</外部资料>")


@pytest.mark.parametrize("url", [
    "http://localhost/", "http://127.0.0.1:8765/", "http://10.0.0.5/",
    "file:///etc/passwd", "ftp://example.com/x",
])
def test_ssrf_guard_rejects_local_and_non_http(url):
    from app.knowledge.workbench_service import WorkbenchError, _assert_public_url

    with pytest.raises(WorkbenchError):
        _assert_public_url(url)


# ---------- 接口：权限 / 草稿 / 导出 ----------

def test_workbench_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        assert c.get("/api/workbench/trending").status_code == 401
        assert c.post("/api/workbench/page", json={"url": "https://example.com"}).status_code == 401
        assert c.get("/api/export/kb.zip").status_code == 401


def test_draft_saved_as_private_note_with_ai_source(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        r = c.post("/api/workbench/draft", headers=h, json={
            "title": "趋势要点", "content": "## 要点\n\n- 结论一",
            "source_url": "https://github.com/acme/demo",
            "fetched_at": "2026-11-23T10:00:00",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["kind"] == "note" and body["public"] is False
        files = list((tmp_path / "kb" / "工作台").glob("*.md"))
        assert len(files) == 1
        target = files[0]
        raw = target.read_text(encoding="utf-8")
        assert "public: false" in raw
        assert "source: ai" in raw
        assert "https://github.com/acme/demo" in raw

        # 默认不可见于公开列表
        assert c.get("/api/blog/posts").json()["total"] == 0


def test_export_zip_contains_markdown(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        c.post("/api/kb/docs", headers=h, json={
            "title": "导出样例", "content": "# 正文", "kind": "note",
            "content_type": "article", "tags": [], "category": "技术",
            "public": False, "source": "human", "version": 1,
        })
        scopes = c.get("/api/export/scopes", headers=h).json()
        assert {"kb", "all"} <= {s["key"] for s in scopes}

        r = c.get("/api/export/kb.zip", headers=h)
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            names = zf.namelist()
        assert any(n.startswith("kb/") and n.endswith(".md") for n in names)
        assert all(not n.startswith("settings") for n in names)


def test_draft_rejects_empty_content(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        assert c.post("/api/workbench/draft", headers=h,
                      json={"title": "x", "content": ""}).status_code == 422
