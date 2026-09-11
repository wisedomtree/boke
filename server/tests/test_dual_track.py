"""精选入库模型（双轨流水线）回归：两阶段状态机 / 表格直切 / RRF 去重 / 编译容错 / FTS 兜底。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_dual_track.py -q
说明：每个用例独立临时 BOKE_DATA_ROOT 并重载 app；LLM 用 monkeypatch 模拟，不产生外部调用。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    """隔离数据目录并重载 app，返回已进入 lifespan 的客户端。"""
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _reg(c, name, pw="secret1"):
    r = c.post("/api/auth/register", json={"username": name, "password": pw})
    return r.json()


def _ingest_md(c, token, name, content, track="auto"):
    q = f"?track={track}" if track != "auto" else ""
    return c.post(f"/api/llmwiki/ingest{q}",
                  files={"files": (name, content.encode("utf-8"), "text/markdown")},
                  headers=_headers(token))


_GOOD_ENTRY = {
    "title": "测试词条",
    "summary": "这是一段用于测试词条编译流程的摘要内容，长度足够覆盖各种校验路径。",
    "type": "concept",
    "category": "测试",
    "aliases": ["别名A", "Test Entry"],
    "confidence": "high",
    "sections": [{"heading": "第一节", "content": "这是第一节的内容，足够长以通过校验。", "source_anchor": "L1-10"}],
    "key_points": ["要点一", "要点二", "要点三"],
    "tags": ["test", "pytest"],
    "links": [{"text": "示例", "url": "https://example.com"}],
    "source_note": "测试来源",
}


def _fake_llm(entry):
    from app.knowledge import llmwiki_service
    llmwiki_service.llm_adapter.has_llm = lambda: True
    llmwiki_service.llm_adapter.chat = lambda messages, **kw: json.dumps(entry, ensure_ascii=False)


# ---------- 两阶段状态机 ----------

def test_text_ingest_goes_pending_compile(tmp_path):
    """文字类摄入：零 token 直切入库（raw_cut 可检索），状态 pending_compile 等待确认。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        r = _ingest_md(c, t, "note.md", "# 标题\n\n正文内容，包含一个独特关键词云际飞鸿。")
        assert r.status_code == 200
        body = r.json()
        assert body["accepted"] == 1
        item = body["items"][0]
        assert item["status"] == "pending_compile"
        assert item["compiled"] == 0
        assert item["chunk_count"] >= 1

        docs = c.get("/api/llmwiki/docs", headers=_headers(t)).json()
        w = docs[0]
        assert w["kind"] == "pending_compile"
        # 直切块已入库且可检索
        hits = c.get("/api/search", params={"q": "云际飞鸿", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        assert any(h["kind"] == "llmwiki" for h in hits)


def test_compile_without_llm_keeps_pending(tmp_path):
    """未配置 LLM：编译请求不抛异常，保持 pending_compile 且直切内容仍可用（降级兜底）。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        doc = _ingest_md(c, t, "a.md", "# 无 LLM 词条\n\n一些内容。").json()["items"][0]
        r = c.post(f"/api/llmwiki/docs/{doc['id']}/compile", headers=_headers(t))
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "pending_compile"
        assert "未配置" in (body.get("error") or "")
        # 直切内容仍可检索
        hits = c.get("/api/search", params={"q": "无 LLM", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        assert hits


def test_compile_success_supersedes_raw(tmp_path, monkeypatch):
    """编译成功：compiled 块入库，同源 raw_cut 标记 superseded，检索不重复召回。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        doc = _ingest_md(c, t, "b.md", "# 词条B\n\n原始内容含独特词：金戈铁马。").json()["items"][0]
        _fake_llm(_GOOD_ENTRY)
        r = c.post(f"/api/llmwiki/docs/{doc['id']}/compile", headers=_headers(t))
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "compiled"
        assert body["compiled"] == 1

        docs = c.get("/api/llmwiki/docs", headers=_headers(t)).json()
        assert docs[0]["kind"] == "compiled"

        # 编译后的词条与别名可被检索（compiled 块）
        for q in ("测试词条", "别名A"):
            hits = c.get("/api/search", params={"q": q, "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
            assert any(h["kind"] == "llmwiki" for h in hits), f"q={q} 应命中 compiled 块"
        # 同源 raw_cut 被 superseded 排除：查原始词不应再出现两份
        hits = c.get("/api/search", params={"q": "金戈铁马", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        llmwiki_kinds = [h["source"]["kind"] for h in hits if h["kind"] == "llmwiki"]
        assert "raw_cut" not in llmwiki_kinds


def test_compile_invalid_json_falls_back(tmp_path, monkeypatch):
    """LLM 输出无法解析：三层容错后降级 failed，raw_cut 直切块继续可用（G6）。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        doc = _ingest_md(c, t, "c.md", "# 降级测试\n\n内容保留词：凤舞九天。").json()["items"][0]

        from app.knowledge import llmwiki_service
        llmwiki_service.llm_adapter.has_llm = lambda: True
        llmwiki_service.llm_adapter.chat = lambda messages, **kw: "不是 JSON 的输出内容"
        r = c.post(f"/api/llmwiki/docs/{doc['id']}/compile", headers=_headers(t))
        assert r.status_code == 200
        assert r.json()["status"] == "failed"

        # 降级后直切块未被 superseded，仍可检索
        hits = c.get("/api/search", params={"q": "凤舞九天", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        assert any(h["kind"] == "llmwiki" for h in hits)


def test_compile_route_requires_auth(tmp_path):
    """编译端点需要登录（匿名 401）与 author 角色。"""
    with _fresh_client(tmp_path) as c:
        assert c.post("/api/llmwiki/docs/abc/compile").status_code == 401
        assert c.post("/api/llmwiki/compile-docs", json={"doc_ids": ["x"]}).status_code == 401
        # reader 角色 403
        _reg(c, "author1")
        reader = _reg(c, "reader1")
        assert c.post("/api/llmwiki/compile-docs", json={"doc_ids": ["x"]},
                      headers=_headers(reader["token"])).status_code == 403


# ---------- 表格直切轨 ----------

def test_csv_table_ingest_ready(tmp_path):
    """表格直切：csv → 结构化块（含表头），状态 ready，不进入待编译。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        csv_content = "名称,数值,备注\n甲,10,首批\n乙,20,次批\n丙,30,末批\n"
        r = c.post("/api/llmwiki/ingest",
                   files={"files": ("data.csv", csv_content.encode("utf-8"), "text/csv")},
                   headers=_headers(t))
        assert r.status_code == 200
        item = r.json()["items"][0]
        assert item["status"] == "ready"
        assert item["chunk_count"] >= 1

        docs = c.get("/api/llmwiki/docs", headers=_headers(t)).json()
        assert docs[0]["kind"] == "raw_cut"   # 直切轨徽标
        # 表头在块内容中，可检索
        hits = c.get("/api/search", params={"q": "名称", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        assert any(h["kind"] == "llmwiki" for h in hits)


def test_track_raw_cut_forces_direct(tmp_path):
    """track 覆盖：'raw_cut' 强制文字类直切（ready），不进入待编译。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        item = _ingest_md(c, t, "d.md", "# 直切文档\n\n内容。", track="raw_cut").json()["items"][0]
        assert item["status"] == "ready"
        assert item["compiled"] == 0


# ---------- FTS 兜底（G5） ----------

def test_fts_fallback_returns_raw_snippet(tmp_path, monkeypatch):
    """编译摘要未覆盖的原文细节：FTS 兜底召回原文片段（llmwiki_raw 命中）。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        # 原文含编译摘要不覆盖的冷门细节词
        doc = _ingest_md(c, t, "long.md",
                         "# 长文\n\n核心内容摘要化。\n\n细节段落包含冷门词：奎托斯远征记。").json()["items"][0]
        entry = dict(_GOOD_ENTRY)
        entry["title"] = "长文"
        entry["summary"] = "精简摘要，不包含冷门细节词。"
        entry["sections"] = [{"heading": "概览", "content": "只有概览，没有细节词。"}]
        _fake_llm(entry)
        c.post(f"/api/llmwiki/docs/{doc['id']}/compile", headers=_headers(t))

        # 主召回（compiled）覆盖不到 → FTS 兜底命中原文
        hits = c.get("/api/search", params={"q": "奎托斯远征记", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        raw = [h for h in hits if h["kind"] == "llmwiki_raw"]
        assert raw, "原文 FTS 兜底应命中 llmwiki_raw"
        assert "奎托斯远征记" in raw[0]["snippet"] or "奎托斯远征记" in raw[0]["source"]["source_content"]
        assert raw[0]["source"]["source_path"]


def test_delete_wiki_removes_fts(tmp_path):
    """删除词条：原文 FTS 记录一并清除，不再被兜底召回。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice")["token"]
        doc = _ingest_md(c, t, "gone.md", "# 待删除\n\n独特词：九霄云外。").json()["items"][0]
        assert c.delete(f"/api/llmwiki/docs/{doc['id']}", headers=_headers(t)).status_code == 200
        hits = c.get("/api/search", params={"q": "九霄云外", "scope": "llmwiki"}, headers=_headers(t)).json()["hits"]
        assert all(h["kind"] != "llmwiki_raw" for h in hits)


# ---------- Schema 校验（调研落地） ----------

def test_schema_sanitize_normalizes_fields(tmp_path):
    """_sanitize_entry：type/aliases/confidence 非法值归一，非法链接过滤。"""
    from app.knowledge.llmwiki_service import _sanitize_entry
    with _fresh_client(tmp_path) as c:
        raw = {
            "title": "T", "summary": "S",
            "type": "NOT_A_TYPE", "aliases": ["好别名", "", "好别名"],
            "confidence": "huge", "tags": ["A", "a"],
            "links": [{"text": "ok", "url": "https://example.com"},
                      {"text": "bad", "url": "javascript:alert(1)"}],
            "sections": [{"heading": "H", "content": "C" * 12}],
        }
        out = _sanitize_entry(raw)
        assert out["type"] == "summary"        # 非法类型归一默认
        assert out["confidence"] == "medium"   # 非法置信度归一默认
        assert out["aliases"] == ["好别名"]     # 去空去重
        assert out["tags"] == ["a"]            # 小写去重
        assert len(out["links"]) == 1          # 非 http(s) 链接被过滤
        assert out["links"][0]["url"].startswith("https://")


def test_wiki_entry_frontmatter_schema(tmp_path):
    """词条文件 frontmatter：含 summary（LLM Wiki 生态必含字段），标量单行化+引号包裹，数组过滤 YAML 敏感项。"""
    from app.knowledge import llmwiki_service
    entry = {
        "title": '词条"标题"\n第二行', "summary": "摘要含:冒号与\n换行",
        "type": "concept", "category": "技术", "confidence": "high",
        "aliases": ["好别名", "坏,别名", "坏]别名"],
        "tags": ["ok", "bad,comma"],
        "sections": [{"heading": "H", "content": "C" * 12}], "key_points": ["K1"],
        "links": [{"text": "L", "url": "https://example.com"}],
    }
    path = llmwiki_service._write_wiki_entry("doc123", entry, "raw.md")
    text = path.read_text(encoding="utf-8")
    fm = text.split("---")[1]
    assert 'summary: "摘要含:冒号与 换行"' in fm      # summary 入 frontmatter，换行归一
    assert 'title: "词条\'标题\' 第二行"' in fm        # 双引号转义 + 换行归一
    assert "aliases: [好别名]" in fm                  # 含逗号/方括号的别名被过滤
    assert "tags: [ok]" in fm
    assert "confidence: high" in fm
    assert text.split("---")[2].lstrip().startswith("# ")  # 正文不受影响
    assert path.name == "词条标题第二行-doc123.md"      # 文件名剔除非法字符，写盘不崩溃
