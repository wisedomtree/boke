"""互动领域服务：评论（两层结构 + 状态机 + 屏蔽词）与文章点赞。

设计依据 docs/design/6-improvement/multi-user-and-polish-design_v0.3.md：
- 评论状态机 pending→published/rejected/hidden/deleted，默认先审后发（settings.comment_moderation）；
- post_id / user_id 为软引用，不建外键（documents 会被重建、users 可被删除，见 §4.1）；
- 屏蔽词归一化（NFKC + 去零宽 + 去分隔符）后子串匹配，flag 标待审 / block 直接拒绝；
- 点赞 actor_key 区分登录用户 u:<uid> 与访客 v:<vid>，复合主键天然幂等。

路由薄、服务厚：本模块只做领域校验与落库，错误以 HTTPException 表达（4xx 语义）。
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
import unicodedata
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from .. import ratelimit
from ..config import settings
from ..db import audit_log
from ..db import database as db
from . import personal_service

STATUSES = ("pending", "published", "rejected", "hidden", "deleted")
ACTIONS = ("approve", "reject", "hide", "restore", "delete")
PAGE_SIZE_MAX = 50
REPLY_PREVIEW = 3
BULK_MAX = 200

# 审核动作的合法状态流转（设计 §4.3 / §4.8）
_TRANSITIONS: dict[str, dict[str, str]] = {
    "approve": {"pending": "published"},
    "reject": {"pending": "rejected"},
    "hide": {"published": "hidden"},
    "restore": {"hidden": "published", "rejected": "pending"},
    "delete": {"pending": "deleted", "published": "deleted",
               "rejected": "deleted", "hidden": "deleted"},
}

_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_URL = re.compile(r"https?://[^\s]+", re.I)
_SEP = re.compile(r"[\s\*\.,\-_·•|/\\~`^+=]+")


# ---------- 基础工具 ----------

def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _age_seconds(created_at: str) -> float:
    try:
        return (datetime.now() - datetime.fromisoformat(created_at)).total_seconds()
    except (ValueError, TypeError):
        return 0.0


def clean_content(raw: str) -> str:
    """清洗评论正文：去控制/零宽字符、折叠空行、限长、限链接数。非法抛 400。"""
    text = _CTRL.sub("", raw or "")
    text = _ZERO_WIDTH.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise HTTPException(400, "评论内容不能为空")
    if len(text) > settings.comment_max_len:
        raise HTTPException(400, f"评论不能超过 {settings.comment_max_len} 字")
    if len(_URL.findall(text)) > settings.comment_link_max:
        raise HTTPException(400, f"评论中链接不能超过 {settings.comment_link_max} 个")
    return text


def _normalize(s: str) -> str:
    """屏蔽词匹配用归一化：NFKC（全角→半角）→ casefold → 去零宽 → 去分隔符。

    让「敏*感 词」「ＳＥＮＳＩＴＩＶＥ」这类绕过失效。
    """
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = _ZERO_WIDTH.sub("", s)
    return _SEP.sub("", s)


def _content_hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode("utf-8")).hexdigest()


def _assert_public_post(post_id: str) -> None:
    """只有公开文章可被评论 / 点赞；否则 404（防 id 枚举探测未公开文档）。"""
    doc = personal_service.get_doc(post_id, include_body=False)
    if doc is None or not doc.public:
        raise HTTPException(404, "文章不存在或未公开")


def _audit(user: dict, action: str, pk: str, changes: dict[str, Any]) -> None:
    audit_log.record(operator=user["id"], username=user.get("username"),
                     table="post_comments", pk=pk, action=action, changes=changes)


# ---------- 屏蔽词 ----------

_BW_TTL = 60.0
_bw_cache: dict[str, Any] = {"at": 0.0, "items": []}


def _banned_snapshot() -> list[tuple[str, str, str]]:
    """[(原始词, action, 归一化词)]，带 60s 内存缓存；写操作后失效。"""
    now = time.time()
    if now - _bw_cache["at"] > _BW_TTL:
        with db.db() as con:
            rows = con.execute("SELECT word, action FROM comment_banned_words").fetchall()
        _bw_cache["items"] = [(r["word"], r["action"], _normalize(r["word"])) for r in rows]
        _bw_cache["at"] = now
    return _bw_cache["items"]


def _invalidate_banned() -> None:
    _bw_cache["at"] = 0.0


def match_banned(text: str) -> tuple[list[str], bool]:
    """返回（命中词原始列表, 是否含 block 词）。空词库短路。"""
    items = _banned_snapshot()
    if not items:
        return [], False
    norm = _normalize(text)
    hits: list[str] = []
    blocked = False
    for raw, action, nword in items:
        if nword and nword in norm:
            hits.append(raw)
            if action == "block":
                blocked = True
    return hits, blocked


def list_banned_words() -> list[dict]:
    with db.db() as con:
        rows = con.execute("SELECT id,word,action,note,created_at FROM comment_banned_words"
                           " ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def _validate_word(word: str, action: str) -> tuple[str, str]:
    w = (word or "").strip()
    if not w:
        raise HTTPException(400, "屏蔽词不能为空")
    if len(w) > 60:
        raise HTTPException(400, "屏蔽词过长（≤60 字）")
    if action not in ("flag", "block"):
        raise HTTPException(400, "action 必须是 flag 或 block")
    return w, action


def add_banned_word(word: str, action: str = "flag", note: str = "") -> dict:
    w, action = _validate_word(word, action)
    wid, now = secrets.token_hex(8), _now()
    with db.db() as con:
        try:
            con.execute("INSERT INTO comment_banned_words(id,word,action,note,created_at)"
                        " VALUES(?,?,?,?,?)", (wid, w, action, note or "", now))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "该屏蔽词已存在")
    _invalidate_banned()
    return {"id": wid, "word": w, "action": action, "note": note or "", "created_at": now}


def update_banned_word(wid: str, word: str, action: str, note: str = "") -> dict:
    w, action = _validate_word(word, action)
    with db.db() as con:
        row = con.execute("SELECT id FROM comment_banned_words WHERE id=?", (wid,)).fetchone()
        if row is None:
            raise HTTPException(404, "屏蔽词不存在")
        try:
            con.execute("UPDATE comment_banned_words SET word=?,action=?,note=? WHERE id=?",
                        (w, action, note or "", wid))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "该屏蔽词已存在")
    _invalidate_banned()
    return {"id": wid, "word": w, "action": action, "note": note or ""}


def delete_banned_word(wid: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM comment_banned_words WHERE id=?", (wid,))
    _invalidate_banned()


# ---------- 行读取与序列化 ----------

_JOIN = """SELECT c.*, u.display_name AS u_display_name, u.username AS u_username,
                  u.avatar AS u_avatar, u.role AS u_role,
                  pu.display_name AS p_display_name, pu.username AS p_username
           FROM post_comments c
           LEFT JOIN users u ON u.id = c.user_id
           LEFT JOIN post_comments p ON p.id = c.parent_id
           LEFT JOIN users pu ON pu.id = p.user_id"""


def _get_row(cid: str):
    with db.db() as con:
        return con.execute(f"{_JOIN} WHERE c.id = ?", (cid,)).fetchone()


def _user_of(row) -> dict:
    name = row["u_display_name"] or row["u_username"]
    return {"id": row["user_id"], "name": name or "已注销用户",
            "avatar": row["u_avatar"] or "", "by_author": row["u_role"] == "author"}


def _ser(row, viewer_id: str | None, *, reply_to: bool = False) -> dict:
    """行 → 前端契约。非本人不可见 flag_words / review_note；deleted 不回正文。"""
    deleted = row["status"] == "deleted"
    mine = bool(viewer_id) and row["user_id"] == viewer_id
    item: dict[str, Any] = {
        "id": row["id"], "post_id": row["post_id"], "parent_id": row["parent_id"],
        "root_id": row["root_id"], "status": row["status"], "deleted": deleted,
        "content": None if deleted else row["content"],
        "user": _user_of(row), "mine": mine,
        "edited_at": row["edited_at"], "created_at": row["created_at"],
    }
    if mine:
        item["flagged"] = bool(row["flagged"])
        item["flag_words"] = json.loads(row["flag_words"] or "[]")
        item["review_note"] = row["review_note"]
    if reply_to:
        item["reply_to"] = (row["p_display_name"] or row["p_username"]) if row["parent_id"] else None
    return item


def _reply_visible(uid: str) -> str:
    return ("(c.status='published' OR (c.user_id=? AND"
            " c.status IN ('pending','rejected','hidden')))")


# ---------- 评论：写入 ----------

def _rate_limit_comment(user_id: str, ip: str) -> None:
    ratelimit.check(f"cmt:min:{user_id}", settings.comment_rate_per_min, 60,
                    "评论太频繁了，请稍后再试")
    ratelimit.check(f"cmt:day:{user_id}", settings.comment_rate_per_day, 86400,
                    "今日评论次数已达上限")
    if ip:
        ratelimit.check(f"cmt:ip:{ip}", settings.comment_rate_per_min * 3, 60,
                        "评论太频繁了，请稍后再试")


def _assert_not_duplicate(post_id: str, root_id: str, user_id: str, text: str) -> None:
    """同楼 60 秒内同用户同内容 → 409（防连点与重复粘贴）。"""
    cutoff = datetime.fromtimestamp(time.time() - 60).isoformat(timespec="seconds")
    h = _content_hash(text)
    with db.db() as con:
        if root_id:
            sql = ("SELECT 1 FROM post_comments WHERE root_id=? AND user_id=?"
                   " AND content_hash=? AND created_at>=? LIMIT 1")
            args = (root_id, user_id, h, cutoff)
        else:
            sql = ("SELECT 1 FROM post_comments WHERE post_id=? AND parent_id IS NULL"
                   " AND user_id=? AND content_hash=? AND created_at>=? LIMIT 1")
            args = (post_id, user_id, h, cutoff)
        if con.execute(sql, args).fetchone():
            raise HTTPException(409, "请勿重复提交相同内容")


def create_comment(post_id: str, user: dict, content: str,
                   parent_id: str | None = None, ip: str = "") -> dict:
    _assert_public_post(post_id)
    text = clean_content(content)
    _rate_limit_comment(user["id"], ip)

    root_id = ""
    if parent_id:
        parent = _get_row(parent_id)
        if parent is None or parent["post_id"] != post_id or parent["status"] == "deleted":
            raise HTTPException(404, "被回复的评论不存在")
        root_id = parent["root_id"]

    _assert_not_duplicate(post_id, root_id, user["id"], text)

    is_author = user.get("role") == "author"
    hits, blocked = ([], False) if is_author else match_banned(text)
    if is_author:
        status = "published"
    elif blocked:
        status = "rejected"
    elif settings.comment_moderation == "post":
        status = "published"
    else:
        status = "pending"

    cid, now = secrets.token_hex(12), _now()
    rid = root_id or cid
    with db.db() as con:
        con.execute(
            """INSERT INTO post_comments(id,post_id,user_id,parent_id,root_id,content,content_hash,
                   status,flagged,flag_words,reviewed_by,reviewed_at,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, post_id, user["id"], parent_id, rid, text, _content_hash(text),
             status, 1 if hits else 0, json.dumps(hits, ensure_ascii=False),
             user["id"] if is_author else None, now if is_author else None, now, now))
    return _ser(_get_row(cid), user["id"])


def edit_comment(cid: str, user: dict, content: str) -> dict:
    row = _get_row(cid)
    if row is None or row["status"] == "deleted":
        raise HTTPException(404, "评论不存在")
    if row["user_id"] != user["id"]:
        raise HTTPException(403, "只能编辑自己的评论")
    if row["status"] != "pending":
        raise HTTPException(409, "已审核的评论不能编辑")
    if _age_seconds(row["created_at"]) > settings.comment_edit_window_sec:
        raise HTTPException(409, "已超过可编辑时间，请撤回后重新提交")
    text = clean_content(content)
    now = _now()
    with db.db() as con:
        con.execute("UPDATE post_comments SET content=?,content_hash=?,edited_at=?,updated_at=?"
                    " WHERE id=?", (text, _content_hash(text), now, now, cid))
    return _ser(_get_row(cid), user["id"])


def delete_comment(cid: str, user: dict) -> None:
    """软删除：本人或作者可删。"""
    row = _get_row(cid)
    if row is None:
        raise HTTPException(404, "评论不存在")
    is_author = user.get("role") == "author"
    if row["user_id"] != user["id"] and not is_author:
        raise HTTPException(403, "无权删除该评论")
    if row["status"] == "deleted":
        return
    with db.db() as con:
        con.execute("UPDATE post_comments SET status='deleted',updated_at=? WHERE id=?",
                    (_now(), cid))
    _audit(user, "delete", cid, {"status": {"old": row["status"], "new": "deleted"}})


# ---------- 评论：读取 ----------

def list_comments(post_id: str, viewer_id: str | None, page: int = 1,
                  page_size: int = 20, sort: str = "new") -> dict:
    _assert_public_post(post_id)
    page = max(1, int(page))
    page_size = min(max(1, int(page_size)), PAGE_SIZE_MAX)
    order = "ASC" if sort == "old" else "DESC"
    uid = viewer_id or ""
    where = f"""c.post_id=? AND c.parent_id IS NULL AND (
        c.status='published'
        OR (c.status='deleted' AND EXISTS(SELECT 1 FROM post_comments r
              WHERE r.root_id=c.id AND r.id<>c.id AND r.status<>'deleted'))
        OR (c.user_id=? AND c.status IN ('pending','rejected','hidden')))"""
    with db.db() as con:
        total = con.execute(f"SELECT COUNT(*) n FROM post_comments c WHERE {where}",
                            (post_id, uid)).fetchone()["n"]
        rows = con.execute(
            f"""SELECT c.*, u.display_name AS u_display_name, u.username AS u_username,
                       u.avatar AS u_avatar, u.role AS u_role,
                       (SELECT COUNT(*) FROM post_comments r
                          WHERE r.root_id=c.id AND r.id<>c.id
                            AND r.status<>'deleted') AS reply_count
                FROM post_comments c LEFT JOIN users u ON u.id=c.user_id
                WHERE {where} ORDER BY c.created_at {order} LIMIT ? OFFSET ?""",
            (post_id, uid, page_size, (page - 1) * page_size)).fetchall()
        roots = [r["id"] for r in rows]
        previews = _replies_preview(con, roots, uid) if roots else {}
    items = []
    for r in rows:
        item = _ser(r, viewer_id)
        item["reply_count"] = r["reply_count"]
        item["replies"] = previews.get(r["id"], [])
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _replies_preview(con, roots: list[str], uid: str) -> dict[str, list[dict]]:
    """每楼取前 REPLY_PREVIEW 条回复（窗口函数一次取回，避免逐楼查询）。"""
    ph = ",".join("?" * len(roots))
    rows = con.execute(
        f"""SELECT * FROM (
              SELECT c.*, u.display_name AS u_display_name, u.username AS u_username,
                     u.avatar AS u_avatar, u.role AS u_role,
                     pu.display_name AS p_display_name, pu.username AS p_username,
                     ROW_NUMBER() OVER (PARTITION BY c.root_id ORDER BY c.created_at) AS rn
              FROM post_comments c
              LEFT JOIN users u ON u.id=c.user_id
              LEFT JOIN post_comments p ON p.id=c.parent_id
              LEFT JOIN users pu ON pu.id=p.user_id
              WHERE c.root_id IN ({ph}) AND c.id<>c.root_id AND {_reply_visible(uid)}
            ) WHERE rn <= ? ORDER BY root_id, created_at""",
        (*roots, uid, REPLY_PREVIEW)).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["root_id"], []).append(_ser(r, uid, reply_to=True))
    return out


def list_replies(root_id: str, viewer_id: str | None, page: int = 1,
                 page_size: int = 20) -> dict:
    page = max(1, int(page))
    page_size = min(max(1, int(page_size)), PAGE_SIZE_MAX)
    uid = viewer_id or ""
    with db.db() as con:
        if con.execute("SELECT 1 FROM post_comments WHERE id=?", (root_id,)).fetchone() is None:
            raise HTTPException(404, "评论不存在")
        total = con.execute(
            f"SELECT COUNT(*) n FROM post_comments c"
            f" WHERE c.root_id=? AND c.id<>c.root_id AND {_reply_visible(uid)}",
            (root_id, uid)).fetchone()["n"]
        rows = con.execute(
            f"{_JOIN} WHERE c.root_id=? AND c.id<>c.root_id AND {_reply_visible(uid)}"
            " ORDER BY c.created_at LIMIT ? OFFSET ?",
            (root_id, uid, page_size, (page - 1) * page_size)).fetchall()
    return {"items": [_ser(r, viewer_id, reply_to=True) for r in rows],
            "total": total, "page": page, "page_size": page_size}


def list_my_comments(viewer_id: str, page: int = 1, page_size: int = 20) -> dict:
    page = max(1, int(page))
    page_size = min(max(1, int(page_size)), PAGE_SIZE_MAX)
    with db.db() as con:
        total = con.execute("SELECT COUNT(*) n FROM post_comments WHERE user_id=?",
                            (viewer_id,)).fetchone()["n"]
        rows = con.execute(
            f"{_JOIN} WHERE c.user_id=? ORDER BY c.created_at DESC LIMIT ? OFFSET ?",
            (viewer_id, page_size, (page - 1) * page_size)).fetchall()
        titles = _post_titles(con, [r["post_id"] for r in rows])
    items = []
    for r in rows:
        item = _ser(r, viewer_id)
        item["post_title"] = titles.get(r["post_id"], "（文章已删除）")
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _post_titles(con, ids: list[str]) -> dict[str, str]:
    ids = [i for i in dict.fromkeys(ids) if i]
    if not ids:
        return {}
    ph = ",".join("?" * len(ids))
    rows = con.execute(f"SELECT id, title FROM documents WHERE id IN ({ph})", ids).fetchall()
    return {r["id"]: r["title"] for r in rows}


# ---------- 评论：审核（作者） ----------

def admin_list_comments(status: str | None = None, flagged: bool | None = None,
                        post_id: str | None = None, q: str | None = None,
                        page: int = 1, page_size: int = 20) -> dict:
    page = max(1, int(page))
    page_size = min(max(1, int(page_size)), PAGE_SIZE_MAX)
    clauses, args = [], []
    if status:
        if status not in STATUSES:
            raise HTTPException(400, "未知状态")
        clauses.append("c.status=?")
        args.append(status)
    if flagged is not None:
        clauses.append("c.flagged=?")
        args.append(1 if flagged else 0)
    if post_id:
        clauses.append("c.post_id=?")
        args.append(post_id)
    if q:
        clauses.append("c.content LIKE ?")
        args.append(f"%{q}%")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with db.db() as con:
        total = con.execute(f"SELECT COUNT(*) n FROM post_comments c{where}", args).fetchone()["n"]
        rows = con.execute(
            f"""{_JOIN}{where}
                ORDER BY c.flagged DESC, c.created_at DESC LIMIT ? OFFSET ?""",
            (*args, page_size, (page - 1) * page_size)).fetchall()
        titles = _post_titles(con, [r["post_id"] for r in rows])
    items = []
    for r in rows:
        item = _ser(r, None)
        item["flagged"] = bool(r["flagged"])
        item["flag_words"] = json.loads(r["flag_words"] or "[]")
        item["review_note"] = r["review_note"]
        item["post_title"] = titles.get(r["post_id"], "（文章已删除）")
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def comment_stats() -> dict:
    with db.db() as con:
        rows = con.execute("SELECT status, COUNT(*) n FROM post_comments GROUP BY status").fetchall()
        flagged = con.execute("SELECT COUNT(*) n FROM post_comments"
                              " WHERE status='pending' AND flagged=1").fetchone()["n"]
    out = {s: 0 for s in STATUSES}
    for r in rows:
        out[r["status"]] = r["n"]
    out["flagged_pending"] = flagged
    out["total"] = sum(out[s] for s in STATUSES)
    return out


def moderate(cid: str, author: dict, action: str, note: str = "") -> dict:
    if action not in _TRANSITIONS:
        raise HTTPException(400, "未知的审核动作")
    row = _get_row(cid)
    if row is None:
        raise HTTPException(404, "评论不存在")
    frm = row["status"]
    to = _TRANSITIONS[action].get(frm)
    if to is None:
        raise HTTPException(409, f"当前状态（{frm}）不支持该操作")
    now = _now()
    with db.db() as con:
        con.execute("UPDATE post_comments SET status=?,reviewed_by=?,reviewed_at=?,"
                    "review_note=?,updated_at=? WHERE id=?",
                    (to, author["id"], now, note or row["review_note"], now, cid))
    _audit(author, "delete" if action == "delete" else "update", cid,
           {"status": {"old": frm, "new": to}, "action": action})
    return _ser(_get_row(cid), None)


def bulk_moderate(ids: list[str], author: dict, action: str, note: str = "") -> dict:
    ok, failed = 0, []
    for cid in list(dict.fromkeys(ids))[:BULK_MAX]:
        try:
            moderate(cid, author, action, note)
            ok += 1
        except HTTPException:
            failed.append(cid)
    return {"ok": ok, "failed": failed}


# ---------- 点赞（文章级，访客可参与） ----------

def like(post_id: str, actor_key: str, user_id: str | None, ip: str = "") -> dict:
    _assert_public_post(post_id)
    if ip:
        ratelimit.check(f"like:ip:{ip}", 30, 60, "操作过于频繁，请稍后再试")
    with db.db() as con:
        con.execute("INSERT OR IGNORE INTO post_likes(post_id,actor_key,user_id,created_at)"
                    " VALUES(?,?,?,?)", (post_id, actor_key, user_id, _now()))
        n = con.execute("SELECT COUNT(*) n FROM post_likes WHERE post_id=?",
                        (post_id,)).fetchone()["n"]
    return {"likes": n, "liked": True}


def unlike(post_id: str, actor_key: str) -> dict:
    _assert_public_post(post_id)
    with db.db() as con:
        con.execute("DELETE FROM post_likes WHERE post_id=? AND actor_key=?", (post_id, actor_key))
        n = con.execute("SELECT COUNT(*) n FROM post_likes WHERE post_id=?",
                        (post_id,)).fetchone()["n"]
    return {"likes": n, "liked": False}


def interactions(post_id: str, actor_key: str | None = None) -> dict:
    _assert_public_post(post_id)
    with db.db() as con:
        likes = con.execute("SELECT COUNT(*) n FROM post_likes WHERE post_id=?",
                            (post_id,)).fetchone()["n"]
        comments = con.execute("SELECT COUNT(*) n FROM post_comments WHERE post_id=?"
                               " AND status='published'", (post_id,)).fetchone()["n"]
        liked = bool(actor_key) and con.execute(
            "SELECT 1 FROM post_likes WHERE post_id=? AND actor_key=?",
            (post_id, actor_key)).fetchone() is not None
    return {"likes": likes, "comments": comments, "liked": liked}


def interactions_batch(ids: list[str], actor_key: str | None = None) -> dict:
    """批量互动计数（列表页一次取回，防 N+1）。非公开/已删 id 返回零值，不报错。"""
    ids = [i for i in dict.fromkeys(ids) if i][:PAGE_SIZE_MAX]
    out = {i: {"likes": 0, "comments": 0, "liked": False} for i in ids}
    if not ids:
        return {"items": out}
    ph = ",".join("?" * len(ids))
    with db.db() as con:
        for r in con.execute(f"SELECT post_id,COUNT(*) n FROM post_likes"
                             f" WHERE post_id IN ({ph}) GROUP BY post_id", ids):
            out[r["post_id"]]["likes"] = r["n"]
        for r in con.execute(f"SELECT post_id,COUNT(*) n FROM post_comments"
                             f" WHERE post_id IN ({ph}) AND status='published' GROUP BY post_id",
                             ids):
            out[r["post_id"]]["comments"] = r["n"]
        if actor_key:
            for r in con.execute(f"SELECT post_id FROM post_likes WHERE post_id IN ({ph})"
                                 f" AND actor_key=?", (*ids, actor_key)):
                out[r["post_id"]]["liked"] = True
    return {"items": out}


def purge_post(post_id: str) -> None:
    """删除文章时顺带清理其评论与点赞（软引用的生命周期收尾，设计 §11）。"""
    with db.db() as con:
        con.execute("DELETE FROM post_comments WHERE post_id=?", (post_id,))
        con.execute("DELETE FROM post_likes WHERE post_id=?", (post_id,))