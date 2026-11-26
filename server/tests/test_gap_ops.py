"""本阶段整改的定点测试：B-4 启发式 rerank / B-9·D-7 量化汇总。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_gap_ops.py -q
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")

from fastapi.testclient import TestClient

from app.models.schemas import SearchHit, SourceRef
from app.knowledge.search_service import _heuristic_rerank


def _hit(doc_id: str, title: str, snippet: str, score: float) -> SearchHit:
    return SearchHit(doc_id=doc_id, title=title, kind="note", snippet=snippet, score=score,
                     source=SourceRef(source_id=doc_id, source_path=f"{doc_id}.md",
                                      source_content=snippet))


def test_heuristic_rerank_prefers_title_and_phrase_hits():
    weak = _hit("a", "无关标题", "这里只提到一次 检索", 1.0)
    strong = _hit("b", "检索 基线", "检索 基线 说明", 1.0)
    hits = [weak, strong]
    _heuristic_rerank(hits, "检索 基线", ["检索", "基线"])
    assert strong.score > weak.score


def test_heuristic_rerank_keeps_original_when_no_keyword():
    hit = _hit("a", "标题", "片段", 0.5)
    _heuristic_rerank([hit], "", [])
    assert hit.score == 0.5


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def test_ops_summary_requires_author_and_reports_keys(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/eval/ops-summary").status_code in (401, 403)
        token = c.post("/api/auth/register",
                       json={"username": "alice", "password": "secret1"}).json()["token"]
        r = c.get("/api/eval/ops-summary?days=7",
                  headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        body = r.json()
        assert body["window_days"] == 7
        assert set(body) >= {"documents", "index", "llm", "traffic", "activity"}
        assert body["documents"]["total"] == 0
        assert body["llm"]["calls"] == 0


def test_demo_seed_writes_collect_samples(tmp_path):
    """C-10：seed 是演示脚本的核心，必须可在空数据根一次跑通（曾因 tuple/links 漂移失败）。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.cli.main import seed
        seed()
        from app.config import settings
        assert (settings.collect_dir / "product-prd.md").is_file()
        assert (settings.collect_dir / "onboarding.html").is_file()
        assert (settings.kb_dir).is_dir()
