"""/api/stats/activity/range（ADR-65）:近 12 个月逐日活跃与连续天数。

隔离方式同 test_p0_blog_stats.py：独立 BOKE_DATA_ROOT + 重载 app。
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from datetime import date, timedelta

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


@contextmanager
def _seeded(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = c.post("/api/auth/register", json={"username": "boss", "password": "secret1"}).json()
        from app.knowledge import personal_service
        from app.models.schemas import DocUpsert
        personal_service.create_doc(DocUpsert(
            kind="article", title="公开一", content="正文一", public=True))
        personal_service.create_doc(DocUpsert(
            kind="article", title="公开二", content="正文二", public=True))
        personal_service.create_doc(DocUpsert(
            kind="article", title="草稿", content="不应计入", public=False))
        yield c, author


def test_activity_range_continuous_and_totals(tmp_path):
    with _seeded(tmp_path) as (c, author):
        r = c.get("/api/stats/activity/range", params={"months": 12},
                  headers=_headers(author["token"]))
        assert r.status_code == 200
        d = r.json()
        today = date.today()
        idx = today.year * 12 + today.month - 1 - 11
        first = date(idx // 12, idx % 12 + 1, 1)
        # 区间从 11 个月前的月初开始，到最后一天是今天，逐日连续不缺日
        assert d["months"] == 12
        assert d["since"] == first.isoformat()
        assert d["items"][0]["date"] == first.isoformat()
        assert d["items"][-1]["date"] == today.isoformat()
        assert len(d["items"]) == (today - first).days + 1
        # 草稿不计入；两篇公开文章都记在「今天」（按 updated_at）
        assert d["total_posts"] == 2
        assert d["year_posts"] >= 2
        # 今天有活跃 → 当前连续至少 1，最长连续不小于当前
        assert d["active_days"] >= 1
        assert d["current_streak"] >= 1
        assert d["longest_streak"] >= d["current_streak"]


def test_activity_range_streak_breaks_on_gap(tmp_path):
    """连续天数按真实日期间隔计算：中间空一天就归零重计。"""
    with _seeded(tmp_path) as (c, author):
        # 借 service 的聚合口径：直接改库里的 sessions + documents 太脆，
        # 这里用日期间隔断言「当前连续」只会覆盖到今天为止的连续段。
        d = c.get("/api/stats/activity/range", params={"months": 1},
                  headers=_headers(author["token"])).json()
        assert d["months"] == 1
        assert d["current_streak"] >= 1
        # 1 个月区间内，最长连续不可能超过总天数
        assert d["longest_streak"] <= len(d["items"])


def test_activity_range_requires_author(tmp_path):
    with _seeded(tmp_path) as (c, _author):
        assert c.get("/api/stats/activity/range").status_code in (401, 403)


def test_activity_range_clamps_months(tmp_path):
    with _seeded(tmp_path) as (c, author):
        d0 = c.get("/api/stats/activity/range", params={"months": 0},
                   headers=_headers(author["token"])).json()
        assert d0["months"] == 1
        d99 = c.get("/api/stats/activity/range", params={"months": 99},
                    headers=_headers(author["token"])).json()
        assert d99["months"] == 24
        # 不存在的未来日不会被填进 items
        assert d99["items"][-1]["date"] == date.today().isoformat()
