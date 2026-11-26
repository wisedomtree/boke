"""P3 详情数据（第72轮）：列表项真实字数 + 按文章 ID 精确取阅读数。

隔离方式同 test_p2_activity_range.py：独立 BOKE_DATA_ROOT + 重载 app。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _seed(client: TestClient):
    author = client.post("/api/auth/register", json={"username": "boss", "password": "secret1"}).json()
    from app.knowledge import personal_service
    from app.models.schemas import DocUpsert
    d = personal_service.create_doc(DocUpsert(
        kind="article", title="字数文章", content="你好 world 世界", public=True))
    return author, d


def test_blog_list_returns_real_words(tmp_path):
    """/blog/posts 的 words 来自正文真实字数，不是摘要长度估算。"""
    with _fresh_client(tmp_path) as c:
        _author, d = _seed(c)
        items = c.get("/api/blog/posts", params={"page_size": 10}).json()["items"]
        row = next(i for i in items if i["id"] == d.id)
        assert row["words"] == 5          # 你/好/世/界/world
        assert row["excerpt"]


def test_post_views_exact_and_bot_excluded(tmp_path):
    with _fresh_client(tmp_path) as c:
        author, d = _seed(c)
        from app.knowledge import stats_service
        stats_service.track(page="", post_id=d.id, session_id="s1", ua="Mozilla/5.0 Chrome")
        stats_service.track(page="", post_id=d.id, session_id="s2", ua="Mozilla/5.0 Safari")
        # 同一 session 30 分钟内重复只算一次
        stats_service.track(page="", post_id=d.id, session_id="s2", ua="Mozilla/5.0 Safari")
        # 爬虫不计入阅读数
        stats_service.track(page="", post_id=d.id, session_id="s3", ua="Googlebot/2.1")

        r = c.get("/api/stats/post-views", params={"ids": f"{d.id},missing-id"},
                  headers=_headers(author["token"]))
        assert r.status_code == 200
        got = {i["post_id"]: i["views"] for i in r.json()["items"]}
        assert got[d.id] == 2
        # 未上榜/无记录也要显式返回 0，而不是缺项
        assert got["missing-id"] == 0


def test_post_views_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        _seed(c)
        assert c.get("/api/stats/post-views", params={"ids": "x"}).status_code in (401, 403)


def test_post_views_clamps_ids(tmp_path):
    with _fresh_client(tmp_path) as c:
        author, _d = _seed(c)
        ids = ",".join(f"id{i}" for i in range(80))
        r = c.get("/api/stats/post-views", params={"ids": ids}, headers=_headers(author["token"]))
        assert r.status_code == 200
        assert len(r.json()["items"]) == 50
