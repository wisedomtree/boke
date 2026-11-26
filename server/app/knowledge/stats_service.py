"""访问统计服务：埋点写入（去重 / bot 判定 / 隐私哈希）与看板聚合。

隐私优先（设计 §6.3）：只存 ip_hash 与粗粒度 device/os/browser，不存原始 IP、
完整 UA、完整 referrer；埋点「尽力而为」，任何失败都静默，绝不阻塞浏览。
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

from ..config import settings
from ..db import database as db
from . import interaction_service, personal_service

_BOT = re.compile(r"bot|spider|crawl|slurp|headless|curl|wget|python-requests|httpclient", re.I)
_SALT = settings.analytics_ip_salt or secrets.token_hex(16)

# 当前进程启动时刻（模块随应用装配被导入）。只用于「服务进程已运行」这类技术信息，
# 不代表站点上线时间——建站天数一律按最早公开文章的 created_at 计算。
PROCESS_STARTED_AT = time.time()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ip_hash(ip: str) -> str:
    if not ip:
        return ""
    return hashlib.sha256((_SALT + ip).encode("utf-8")).hexdigest()[:32]


def _parse_ua(ua: str) -> tuple[str, str, str]:
    """粗粒度识别设备 / 系统 / 浏览器（不引第三方 UA 库）。"""
    u = (ua or "").lower()
    if _BOT.search(u):
        return "bot", "", ""
    if "ipad" in u or "tablet" in u or ("android" in u and "mobile" not in u):
        device = "tablet"
    elif "mobi" in u or "iphone" in u or "android" in u:
        device = "mobile"
    else:
        device = "desktop"
    if "windows" in u:
        os_name = "Windows"
    elif "mac os" in u:
        os_name = "macOS"
    elif "iphone" in u or "ipad" in u:
        os_name = "iOS"
    elif "android" in u:
        os_name = "Android"
    elif "linux" in u:
        os_name = "Linux"
    else:
        os_name = "Other"
    if "edg" in u:
        browser = "Edge"
    elif "chrome" in u:
        browser = "Chrome"
    elif "firefox" in u:
        browser = "Firefox"
    elif "safari" in u:
        browser = "Safari"
    else:
        browser = "Other"
    return device, os_name, browser


def _referrer_host(ref: str) -> str:
    if not ref:
        return ""
    try:
        return (urlparse(ref).hostname or "")[:80]
    except (ValueError, TypeError):
        return ""


def _clean_page(page: str, post_id: str | None) -> str:
    if post_id:
        return "post:" + post_id[:40]
    p = re.sub(r"[\x00-\x1f\x7f]", "", page or "").strip()[:40]
    return p or "other"


def track(page: str = "", post_id: str | None = None, user_id: str | None = None,
          visitor_id: str | None = None, session_id: str | None = None,
          ip: str = "", ua: str = "", referrer: str = "") -> None:
    """落一条访问记录；同 session 同页 30 分钟内只记一次（PV 去重）。失败静默。"""
    if not settings.analytics_enabled:
        return
    try:
        pg = _clean_page(page, post_id)
        device, os_name, browser = _parse_ua(ua)
        cutoff = datetime.fromtimestamp(time.time() - 1800).isoformat(timespec="seconds")
        with db.db() as con:
            if session_id and device != "bot" and con.execute(
                    "SELECT 1 FROM page_views WHERE session_id=? AND page=? AND created_at>=?"
                    " LIMIT 1", (session_id, pg, cutoff)).fetchone():
                return
            con.execute(
                "INSERT INTO page_views(page,post_id,user_id,visitor_id,session_id,device,os,"
                "browser,referrer,ip_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (pg, post_id, user_id, visitor_id, session_id, device, os_name, browser,
                 _referrer_host(referrer), _ip_hash(ip), _now()))
    except Exception:  # noqa: BLE001 埋点绝不阻塞浏览
        pass


# ---------- 看板聚合 ----------

def _since(days: int) -> str:
    return (date.today() - timedelta(days=max(0, days - 1))).isoformat()


def _scalar(con, sql: str, args: tuple = ()) -> int:
    return con.execute(sql, args).fetchone()["n"]


def overview() -> dict:
    d1, d7, d30 = _since(1), _since(7), _since(30)
    with db.db() as con:
        pv = lambda s: _scalar(con, "SELECT COUNT(*) n FROM page_views WHERE created_at>=?", (s,))
        uv = lambda s: _scalar(con, "SELECT COUNT(DISTINCT COALESCE(user_id,visitor_id,ip_hash)) n"
                                    " FROM page_views WHERE created_at>=? AND device<>'bot'", (s,))
        total = _scalar(con, "SELECT COUNT(*) n FROM page_views")
        likes = _scalar(con, "SELECT COUNT(*) n FROM post_likes")
        data = {
            "pv_today": pv(d1), "uv_today": uv(d1),
            "pv_7d": pv(d7), "uv_7d": uv(d7),
            "pv_30d": pv(d30), "uv_30d": uv(d30),
            "pv_total": total, "likes": likes,
        }
    cs = interaction_service.comment_stats()
    data["comments"] = cs.get("published", 0)
    data["pending_comments"] = cs.get("pending", 0)
    data["analytics_enabled"] = settings.analytics_enabled
    # 「运行了多久」有三种语义：这里只给进程 uptime（重启归零）与建站天数（按最早公开文章），
    # 不再有前端的「本次会话时长」。
    pub = personal_service.public_stats()
    data["started_at"] = datetime.fromtimestamp(PROCESS_STARTED_AT).isoformat(timespec="seconds")
    data["uptime_seconds"] = max(0, int(time.time() - PROCESS_STARTED_AT))
    data["first_published_at"] = pub["first_published_at"]
    data["site_days"] = pub["site_days"]
    return data


def public_overview() -> dict:
    """访客可读的最小概览：仅总量数字 + 建站天数，不含来源/明细（侧栏 VisitWidget 用）。"""
    d1 = _since(1)
    pub = personal_service.public_stats()          # 复用 60s 缓存，不重复扫文件
    with db.db() as con:
        return {
            "pv_today": _scalar(con, "SELECT COUNT(*) n FROM page_views"
                                      " WHERE created_at>=? AND device<>'bot'", (d1,)),
            "uv_today": _scalar(con, "SELECT COUNT(DISTINCT COALESCE(user_id,visitor_id,ip_hash)) n"
                                     " FROM page_views WHERE created_at>=? AND device<>'bot'", (d1,)),
            "pv_total": _scalar(con, "SELECT COUNT(*) n FROM page_views WHERE device<>'bot'"),
            "site_days": pub["site_days"],
            "first_published_at": pub["first_published_at"],
        }


def trend(days: int = 30) -> dict:
    days = min(max(1, int(days)), 90)
    with db.db() as con:
        rows = con.execute(
            "SELECT substr(created_at,1,10) d, COUNT(*) pv,"
            " COUNT(DISTINCT COALESCE(user_id,visitor_id,ip_hash)) uv"
            " FROM page_views WHERE created_at>=? AND device<>'bot'"
            " GROUP BY d ORDER BY d", (_since(days),)).fetchall()
    got = {r["d"]: r for r in rows}
    out = []
    for i in range(days):
        d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
        r = got.get(d)
        out.append({"date": d, "pv": r["pv"] if r else 0, "uv": r["uv"] if r else 0})
    return {"days": days, "items": out}


def top_posts(limit: int = 10) -> dict:
    limit = min(max(1, int(limit)), 50)
    with db.db() as con:
        rows = con.execute(
            "SELECT post_id, COUNT(*) n FROM page_views"
            " WHERE post_id IS NOT NULL AND post_id<>'' AND device<>'bot'"
            " GROUP BY post_id ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
        ids = [r["post_id"] for r in rows]
        titles = {}
        if ids:
            ph = ",".join("?" * len(ids))
            titles = {r["id"]: r["title"] for r in con.execute(
                f"SELECT id,title FROM documents WHERE id IN ({ph})", ids).fetchall()}
    return {"items": [{"post_id": r["post_id"], "title": titles.get(r["post_id"], "（已删除）"),
                       "views": r["n"]} for r in rows]}


def post_views(ids: list[str]) -> dict:
    """按文章 ID 精确取阅读数（作者专属，Recent 预览用）。

    top_posts 只返回前 N 名，未上榜的文章会被误当成 0；这里对请求的每个 ID
    都返回真实计数（没有记录就是 0），最多 50 个，避免被当成批量扫描接口。
    """
    clean: list[str] = []
    for raw in ids or []:
        v = (raw or "").strip()[:40]
        if v and v not in clean:
            clean.append(v)
        if len(clean) >= 50:
            break
    if not clean:
        return {"items": []}
    ph = ",".join("?" * len(clean))
    with db.db() as con:
        rows = con.execute(
            f"SELECT post_id, COUNT(*) n FROM page_views WHERE post_id IN ({ph})"
            " AND device<>'bot' GROUP BY post_id", clean).fetchall()
    got = {r["post_id"]: r["n"] for r in rows}
    return {"items": [{"post_id": i, "views": got.get(i, 0)} for i in clean]}


def sources(limit: int = 10) -> dict:
    limit = min(max(1, int(limit)), 50)
    with db.db() as con:
        rows = con.execute(
            "SELECT referrer, COUNT(*) n FROM page_views"
            " WHERE referrer<>'' AND device<>'bot' GROUP BY referrer"
            " ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
    return {"items": [{"host": r["referrer"], "views": r["n"]} for r in rows]}


def devices() -> dict:
    with db.db() as con:
        rows = con.execute(
            "SELECT device, COUNT(*) n FROM page_views GROUP BY device ORDER BY n DESC").fetchall()
    return {"items": [{"device": r["device"] or "unknown", "views": r["n"]} for r in rows]}


def author_activity(user_id: str, month: str | None = None) -> dict:
    """作者个人活跃度（第48轮）：按天统计「公开发文数 + 本人登录数」。

    为什么单独聚合而不复用 trend：活跃度热力图看的是「我这一天做了什么」，
    需要按天把两个不同来源（documents.updated_at / sessions.created_at）合并；
    sessions.created_at 存 epoch 秒字符串，这里用本地时区的月边界换算，避免追加重列。
    登录数按 sessions 行数计（一次登录一条），只统计当前作者本人。
    """
    today = date.today()
    y, m = today.year, today.month
    if month:
        try:
            yy, mm = (int(x) for x in month.split("-", 1))
            if 2000 <= yy <= 2100 and 1 <= mm <= 12:
                y, m = yy, mm
        except (ValueError, TypeError):
            pass
    first = date(y, m, 1)
    nxt = date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
    days = (nxt - first).days
    lo_iso, hi_iso = first.isoformat(), nxt.isoformat()
    lo_ts = int(datetime(first.year, first.month, first.day).timestamp())
    hi_ts = int(datetime(nxt.year, nxt.month, nxt.day).timestamp())

    posts: dict[str, int] = {}
    logins: dict[str, int] = {}
    with db.db() as con:
        for r in con.execute(
                "SELECT substr(updated_at,1,10) d, COUNT(*) n FROM documents"
                " WHERE public=1 AND updated_at>=? AND updated_at<?"
                " GROUP BY d", (lo_iso, hi_iso)).fetchall():
            if r["d"]:
                posts[r["d"]] = r["n"]
        for r in con.execute(
                "SELECT created_at FROM sessions WHERE user_id=? AND created_at>=? AND created_at<?",
                (str(user_id), str(lo_ts), str(hi_ts))).fetchall():
            try:
                d = datetime.fromtimestamp(int(r["created_at"])).date().isoformat()
            except (ValueError, TypeError):
                continue
            logins[d] = logins.get(d, 0) + 1

    items = []
    for i in range(days):
        d = (first + timedelta(days=i)).isoformat()
        items.append({"date": d, "posts": posts.get(d, 0), "logins": logins.get(d, 0)})
    return {
        "month": f"{y:04d}-{m:02d}",
        "items": items,
        "total_posts": sum(posts.values()),
        "total_logins": sum(logins.values()),
    }


def author_activity_range(user_id: str, months: int = 12) -> dict:
    """近 N 个月逐日活跃（ADR-65）：在 author_activity 口径上扩到跨月区间。

    为什么不在前端循环调用 12 次月度接口：连续天数必须跨月计算，
    12 次请求还会放大延迟与失败面；这里一次查询 + 一次聚合即可。
    口径与月度接口完全一致：发文按 documents.updated_at（历史近似），登录按 sessions 行数。
    """
    months = max(1, min(24, int(months)))
    today = date.today()
    idx = today.year * 12 + (today.month - 1) - (months - 1)
    sy, sm = idx // 12, idx % 12 + 1
    first = date(sy, sm, 1)
    tomorrow = today + timedelta(days=1)
    lo_iso, hi_iso = first.isoformat(), tomorrow.isoformat()
    lo_ts = int(datetime(sy, sm, 1).timestamp())
    hi_ts = int(datetime(tomorrow.year, tomorrow.month, tomorrow.day).timestamp())

    posts: dict[str, int] = {}
    logins: dict[str, int] = {}
    with db.db() as con:
        for r in con.execute(
                "SELECT substr(updated_at,1,10) d, COUNT(*) n FROM documents"
                " WHERE public=1 AND updated_at>=? AND updated_at<?"
                " GROUP BY d", (lo_iso, hi_iso)).fetchall():
            if r["d"]:
                posts[r["d"]] = r["n"]
        for r in con.execute(
                "SELECT created_at FROM sessions WHERE user_id=? AND created_at>=? AND created_at<?",
                (str(user_id), str(lo_ts), str(hi_ts))).fetchall():
            try:
                d = datetime.fromtimestamp(int(r["created_at"])).date().isoformat()
            except (ValueError, TypeError):
                continue
            logins[d] = logins.get(d, 0) + 1

    items = []
    d = first
    today_iso = today.isoformat()
    while d <= today:
        iso = d.isoformat()
        items.append({"date": iso, "posts": posts.get(iso, 0), "logins": logins.get(iso, 0)})
        d += timedelta(days=1)

    active_days = 0
    longest = run = 0
    for it in items:
        if it["posts"] or it["logins"]:
            active_days += 1
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    # 当前连续：今天还没活跃不算断签（从昨天往前数），一旦遇到空白日即停止
    current = 0
    for it in reversed(items):
        if it["posts"] or it["logins"]:
            current += 1
        elif it["date"] == today_iso:
            continue
        else:
            break

    year_start = date(today.year, 1, 1).isoformat()
    return {
        "months": months,
        "since": first.isoformat(),
        "items": items,
        "active_days": active_days,
        "current_streak": current,
        "longest_streak": longest,
        "year_posts": sum(n for k, n in posts.items() if k >= year_start),
        "total_posts": sum(posts.values()),
        "total_logins": sum(logins.values()),
    }


def cleanup() -> int:
    """清理超过保留期的访问明细（启动时调用）。"""
    days = settings.analytics_retention_days
    if days <= 0:
        return 0
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    with db.db() as con:
        cur = con.execute("DELETE FROM page_views WHERE created_at < ?", (cutoff,))
        return cur.rowcount