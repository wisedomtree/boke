"""评估（M5）测试：健康度结构 / 检索指标（Hit@K·MRR·NDCG）/ 评估集解析 / API 与设置分区。

验收：零 LLM 成本、只读、评估集缺失时优雅降级（evaluated=False，绝不抛异常）。
"""
from __future__ import annotations

import json
import math
import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")
os.environ.setdefault("BOKE_EVAL_SET_PATH", "eval/set.json")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def _ingest(c, h, name="doc.md", body="# 文档\n\n内容。"):
    return c.post("/api/llmwiki/ingest",
                  files={"files": (name, body.encode("utf-8"), "text/markdown")}, headers=h).json()


def _write_eval_set(tmp_path, queries):
    p = tmp_path / "eval" / "set.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 1, "queries": queries}, ensure_ascii=False), encoding="utf-8")


# ---------- 指标纯函数（手算可验证的正确性） ----------

def test_health_snapshot_shape(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge.evaluator.health import health
        c.get("/api/health")
        snap = health()
    assert set(["index", "vectors", "facts", "fts", "graph", "rebuild", "git",
                "eval_set_path"]).issubset(snap)
    assert "version" in snap["index"] and "backend" in snap["vectors"]
    assert "compiled" in snap["vectors"] and "raw_cut" in snap["vectors"]


def test_metrics_degraded_without_eval_set(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge.evaluator.metrics import metrics
        c.get("/api/health")
        out = metrics(None)
    assert out["evaluated"] is False and out["queries"] == 0
    assert out["per_retriever"] == {}


def test_eval_set_parsing_skips_bad_entries(tmp_path):
    from app.knowledge.evaluator.metrics import EvalSet
    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "queries": [
            {"query": "  怎么搜  ", "relevant_docs": ["a", "b"]},
            {"query": "", "relevant_docs": ["z"]},                 # 空 query 跳过
            {"query": "ok", "relevant_docs": ["c"], "k": [0, 1, 5, -1]},  # 非法 k 过滤
        ]}), encoding="utf-8")
    es = EvalSet.load_from(good)
    assert es is not None and len(es.queries) == 2
    assert es.queries[0]["query"] == "怎么搜" and es.queries[0]["k"] == [1, 3, 5]
    assert es.queries[1]["k"] == [1, 5]


# ---------- 端到端：真实检索 → 指标（有数据时 evaluated=True，分数 0..1） ----------

def test_metrics_runs_on_real_retrieval(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge.evaluator.metrics import metrics
        h = _auth(c)
        c.get("/api/health")
        # doc 文档 id 由 ingest 返回；这里用查询命中相关词验证相关判定
        _ingest(c, h, body="# 苹果\n\n苹果的种植与营养、储存方法。"),
        r = c.get("/api/search", params={"q": "苹果"}, headers=h)
        doc_ids = {d.get("doc_id") or d.get("source", {}).get("id") for d in r.json().get("results", [])}
        doc_ids = [d for d in doc_ids if d]
        relevant = list(doc_ids) if doc_ids else []
        _write_eval_set(tmp_path, [{"query": "苹果", "relevant_docs": relevant}])

        out = metrics(None)
    assert out["evaluated"] is True and out["queries"] == 1
    for name in ("bm25", "vector", "hybrid"):
        assert name in out["per_retriever"]
        m = out["per_retriever"][name]
        # 指标应在 0..1 内且类型正确
        assert 0.0 <= m.get("mrr", 0.0) <= 1.0
        assert 0.0 <= m.get("hit@1", 0.0) <= 1.0
        assert 0.0 <= m.get("hit@3", 0.0) <= 1.0
        assert 0.0 <= m.get("ndcg@5", 0.0) <= 1.0


def test_manual_relevance_math(tmp_path):
    """直接构造 Hit 验证 MRR/NDCG 手算值，确保公式正确。"""
    from app.knowledge.evaluator.metrics import _hit_at_k, _ndcg_at_k, _reciprocal_rank
    from app.knowledge.protocols import Hit

    def h(doc_id):
        return Hit(doc_id=doc_id, chunk_id=doc_id, kind="compiled", content="", score=0)

    ranked = [h("x"), h("c"), h("a")]            # x,c,a 依次位于 1,2,3 位
    # MRR：首个相关 doc 的倒数排名
    assert _reciprocal_rank(ranked, ["x"]) == 1.0
    assert _reciprocal_rank(ranked, ["c"]) == 0.5
    assert round(_reciprocal_rank(ranked, ["a"]), 4) == round(1 / 3, 4)
    assert _reciprocal_rank(ranked, ["zz"]) == 0.0
    # Hit@K：前 K 是否含相关
    assert _hit_at_k(ranked, ["x"], 1) == 1
    assert _hit_at_k(ranked, ["c"], 1) == 0
    assert _hit_at_k(ranked, ["c"], 2) == 1
    # NDCG@2（relevant=[c]）：DCG=0/1 + 1/log2(3)=0.6309；IDCG(rel=1)=1/log2(2)=1 → 0.6309
    ndcg = _ndcg_at_k(ranked, ["c"], 2)
    assert round(ndcg, 4) == round(1 / math.log2(3), 4)


# ---------- API：健康度 / 指标 / 评估集 / 设置分区 ----------

def test_eval_api_endpoints(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")
        rh = c.get("/api/eval/health", headers=h)
        assert rh.status_code == 200 and "index" in rh.json()
        rm = c.get("/api/eval/metrics", headers=h)
        assert rm.status_code == 200 and rm.json()["evaluated"] is False  # 未配置评估集降级
        rs = c.get("/api/eval/eval-set", headers=h)
        assert rs.status_code == 200 and rs.json()["configured"] is False    # 数据根内相对路径


# ---------- P0：评估集引导生成 / 分层运行 / 延迟与 trace ----------

def test_eval_bootstrap_then_run(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")
        # 先造一篇个人层文档，保证语料非空
        c.post("/api/kb/docs", headers=h, json={
            "title": "苹果种植笔记", "kind": "note", "category": "生活",
            "content": "# 苹果\n\n苹果的种植与营养、储存方法。", "tags": ["水果", "种植"],
        })
        b = c.post("/api/eval/eval-set/bootstrap", headers=h, json={"target": 20})
        assert b.status_code == 200
        body = b.json()
        assert body["written"] is True and body["queries"] >= 1
        assert body["gap_to_target"] >= 0 and "by_layer" in body

        info = c.get("/api/eval/eval-set", headers=h).json()
        assert info["configured"] is True and info["queries"] == body["queries"]
        assert info["target"] == 120 and "gap_to_target" in info

        run = c.post("/api/eval/run", headers=h,
                     json={"retrievers": ["production"], "trace": True}).json()
        assert run["evaluated"] is True and run["queries"] >= 1
        assert "production" in run["per_retriever"]
        # 新指标与延迟字段齐全
        assert "recall@10" in run["per_retriever"]["production"]
        assert "p95" in run["latency_ms"]["production"]
        assert run["trace"] and "hits" in run["trace"][0]

        # 已存在时默认不覆盖，避免冲掉人工标注
        again = c.post("/api/eval/eval-set/bootstrap", headers=h, json={"target": 20}).json()
        assert again["written"] is False


def test_eval_set_relevant_titles_resolve(tmp_path):
    """relevant_titles 在评估时解析为真实 doc_id：CI 用 seed 语料复现基线的前提。"""
    with _fresh_client(tmp_path) as c:
        from app.knowledge.evaluator.metrics import metrics
        h = _auth(c)
        c.get("/api/health")
        c.post("/api/kb/docs", headers=h, json={
            "title": "苹果种植笔记", "kind": "note", "category": "生活",
            "content": "# 苹果\n\n苹果的种植与营养、储存方法。", "tags": ["水果", "种植"],
        })
        _write_eval_set(tmp_path, [{"query": "苹果", "relevant_titles": ["苹果种植笔记"]}])
        out = metrics(None)
    assert out["evaluated"] is True and out["queries"] == 1
    assert any(row.get("hit@5", 0) > 0 for row in out["per_retriever"].values())


def test_infra_settings_partitions(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")
        # 匿名不可写
        assert c.put("/api/settings/kb", json={}).status_code in (401, 403)
        g0 = c.get("/api/settings/kb", headers=h)
        assert g0.status_code == 200 and "git_enabled" in g0.json()
        assert g0.json()["data_root"] == str(tmp_path)  # N19 数据位置透明化（只读返回）
        p = c.put("/api/settings/kb", headers=h, json={
            "vector_backend": "bruteforce", "git_enabled": True,
            "git_auto_commit": False, "git_ignore": "tmp/\nlog.txt",
            "eval_set_path": "eval/qa.json", "eval_dashboard": True,
            "rebuild_on_startup": False, "rebuild_batch": 100, "embed_batch_size": 32,
        })
        assert p.status_code == 200 and p.json()["git_enabled"] is True
        assert p.json()["git_ignore"] == "tmp/\nlog.txt"
        # git_ignore 应用到 .gitignore（开启 git 后）
        from app.config import settings as cfg
        gi = cfg.data_root / ".gitignore"
        assert gi.exists() and "tmp/" in gi.read_text(encoding="utf-8")