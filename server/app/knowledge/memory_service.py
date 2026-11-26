"""记忆系统 v1（P1）：个人事实/偏好/决策/流程 + 审批 + 双时间轴 + 档案块。

设计依据 `docs/design/2-architecture/knowledge-evolution-plan_v1.0.md §4`：
- Markdown 是事实源（`memory/<scope>/<id>.md`），SQLite `memory_*` 是可重建派生索引；
- 写入四动作：ADD / UPDATE / INVALIDATE / NOOP，历史 append-only；
- 审批按类型分流（已拍板 2026-11-20）：`fact` 需作者确认；`preference/insight/decision/procedure`
  自动生效但带置信度与来源；
- 冲突只失效（写 valid_to）不删除；
- 检索按「相关度 × 重要度 × 时间衰减」打分，档案块注入系统提示。

v1 刻意保持零 LLM 依赖：抽取用规则，判重靠指纹；接入真实 LLM 后可在同一接口内升级。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import frontmatter as fm

from ..config import settings
from ..db import database as db
from ..models.schemas import ts

# 事实需要审批；其余类型自动生效（拍板结论）
APPROVAL_TYPES = frozenset({"fact"})
AUTO_TYPES = frozenset({"preference", "insight", "decision", "procedure", "question"})
VALID_TYPES = APPROVAL_TYPES | AUTO_TYPES
# 重要度：影响排序与遗忘权重（事实不衰减的起点）
_IMPORTANCE = {"fact": 1.0, "decision": 0.9, "preference": 0.85,
               "procedure": 0.8, "insight": 0.7, "question": 0.4}
_DECAY_LAMBDA = 0.001          # 半衰期约 29 天

# 规则抽取：只收「第一人称 + 明确语义」的句子，避免把普通文档句子当记忆
_PATTERNS: list[tuple[re.Pattern, str, float]] = [
    (re.compile(r"我(?:更|比较|非常|很|一直|通常|一般)?(?:喜欢|偏好|习惯|倾向|讨厌|不喜欢)"), "preference", 0.75),
    (re.compile(r"我(?:是|在|住在|使用|用的是|从事|负责|希望|需要|想要)"), "fact", 0.80),
    (re.compile(r"(?:我)?(?:决定|选择|确定|改用|采用|放弃)(?:了)?"), "decision", 0.78),
    (re.compile(r"(?:步骤|流程|方法是|做法是|先.+?再)"), "procedure", 0.70),
    (re.compile(r"^(?:结论|总结|经验)[:：]"), "insight", 0.62),
]


def _now() -> str:
    return ts()


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _memory_dir(scope: str) -> Path:
    # 作用域里的冒号在文件系统不友好，落盘时替换
    return settings.data_root / "memory" / scope.replace(":", "-")


def _normalize(statement: str, limit: int = 240) -> str:
    """规范化：压缩空白、去首尾标点；保留语义与「我」这类主体。"""
    s = re.sub(r"\s+", " ", (statement or "")).strip()
    s = s.strip("。！？!?；;,，.·…-— \t\r\n")
    return s[:limit]


def _hash(scope: str, type_: str, statement: str) -> str:
    raw = f"{scope}\0{type_}\0{statement}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _row_to_item(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["tags"] = json.loads(d.get("tags") or "[]")
    except ValueError:
        d["tags"] = []
    return d


# ---------- Markdown 事实源 ----------

def _write_md(item: dict[str, Any]) -> None:
    """每条记忆一个 md，frontmatter 存字段、正文存 detail —— 换工具/换模型都可直接读。"""
    p = _memory_dir(item["scope"]) / f"{item['id']}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": item["id"], "scope": item["scope"], "type": item["type"],
        "statement": item["statement"],
        "confidence": item["confidence"], "source_ref": item.get("source_ref") or "",
        "valid_from": item.get("valid_from") or "", "valid_to": item.get("valid_to") or "",
        "status": item["status"], "tags": item.get("tags") or [],
        "domain": item.get("domain") or "", "updated_at": item.get("updated_at") or "",
    }
    post = fm.Post(item.get("detail") or "", **meta)
    p.write_text(fm.dumps(post, sort_keys=False), encoding="utf-8")


def _history(con: Any, memory_id: str, op: str, before: Any = None,
             after: Any = None, actor: str = "system") -> None:
    con.execute(
        "INSERT INTO memory_history(memory_id,op,before_json,after_json,actor,ts) "
        "VALUES(?,?,?,?,?,?)",
        (memory_id, op,
         json.dumps(before, ensure_ascii=False) if before is not None else None,
         json.dumps(after, ensure_ascii=False) if after is not None else None,
         actor, _now()))


def add(type_: str, statement: str, *, scope: str = "personal", detail: str = "",
        confidence: float | None = None, source_ref: str = "",
        tags: list[str] | None = None, domain: str = "", actor: str = "system",
        status: str | None = None) -> dict[str, Any]:
    """新增一条记忆；同 scope+type+statement 指纹重复时记 NOOP 并返回已有条目。

    审批分流：fact 默认 pending；其余类型默认 active（置信度上限见下）。
    """
    if type_ not in VALID_TYPES:
        raise ValueError(f"非法记忆类型：{type_}")
    stmt = _normalize(statement)
    if not stmt:
        raise ValueError("statement 不能为空")
    # 事实类置信度更高；推断类必须低于 0.8（设计 §4.1）
    if confidence is None:
        confidence = 1.0 if type_ == "fact" else 0.72
    if type_ != "fact":
        confidence = min(float(confidence), 0.79)
    confidence = max(0.0, min(1.0, float(confidence)))
    if status is None:
        status = "pending" if type_ in APPROVAL_TYPES else "active"

    h = _hash(scope, type_, stmt)
    now = _now()
    with db.db() as con:
        existing = con.execute("SELECT * FROM memory_item WHERE hash=?", (h,)).fetchone()
        if existing:
            cur = dict(existing)
            con.execute("UPDATE memory_item SET updated_at=?, last_used_at=?, "
                        "use_count=use_count+1 WHERE id=?", (now, now, cur["id"]))
            _history(con, cur["id"], "NOOP", after={"statement": stmt}, actor=actor)
            return _row_to_item(con.execute(
                "SELECT * FROM memory_item WHERE id=?", (cur["id"],)).fetchone())

        item = {
            "id": uuid.uuid4().hex, "scope": scope, "type": type_,
            "statement": stmt, "detail": detail or "", "confidence": confidence,
            "source_ref": source_ref or "manual", "valid_from": _today(), "valid_to": None,
            "created_at": now, "updated_at": now, "last_used_at": None, "use_count": 0,
            "status": status, "hash": h, "tags": tags or [], "domain": domain or "",
        }
        con.execute(
            "INSERT INTO memory_item(id,scope,type,statement,detail,confidence,source_ref,"
            "valid_from,valid_to,created_at,updated_at,last_used_at,use_count,status,hash,tags,domain) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (item["id"], item["scope"], item["type"], item["statement"], item["detail"],
             item["confidence"], item["source_ref"], item["valid_from"], item["valid_to"],
             item["created_at"], item["updated_at"], item["last_used_at"], item["use_count"],
             item["status"], item["hash"], json.dumps(item["tags"], ensure_ascii=False),
             item["domain"]))
        _history(con, item["id"], "ADD", after=item, actor=actor)
    _write_md(item)
    if item["status"] == "active":
        refresh_profile_block()
    return item


def _set_status(memory_id: str, status: str, op: str, actor: str,
                valid_to: str | None = None) -> dict[str, Any] | None:
    with db.db() as con:
        row = con.execute("SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone()
        if not row:
            return None
        before = _row_to_item(row)
        con.execute(
            "UPDATE memory_item SET status=?, updated_at=?, valid_to=COALESCE(?,valid_to) "
            "WHERE id=?", (status, _now(), valid_to, memory_id))
        after = _row_to_item(con.execute(
            "SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone())
        _history(con, memory_id, op, before=before, after=after, actor=actor)
    _write_md(after)
    refresh_profile_block()
    return after


def approve(memory_id: str, actor: str = "author") -> dict[str, Any] | None:
    return _set_status(memory_id, "active", "APPROVE", actor)


def reject(memory_id: str, actor: str = "author") -> dict[str, Any] | None:
    return _set_status(memory_id, "rejected", "REJECT", actor)


def invalidate(memory_id: str, reason: str = "", actor: str = "author") -> dict[str, Any] | None:
    """失效而不删除：写 valid_to，保留历史与可追溯性。"""
    with db.db() as con:
        row = con.execute("SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone()
        if not row:
            return None
        before = _row_to_item(row)
        con.execute("UPDATE memory_item SET status='invalidated', valid_to=?, updated_at=? "
                    "WHERE id=?", (_today(), _now(), memory_id))
        after = _row_to_item(con.execute(
            "SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone())
        _history(con, memory_id, "INVALIDATE", before=before, after=after, actor=actor)
    _write_md(after)
    refresh_profile_block()
    return after


# ---------- 读取 ----------

def list_items(status: str | None = None, type_: str | None = None,
               scope: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    sql = "SELECT * FROM memory_item WHERE 1=1"
    args: list[Any] = []
    if status:
        sql += " AND status=?"
        args.append(status)
    if type_:
        sql += " AND type=?"
        args.append(type_)
    if scope:
        sql += " AND scope=?"
        args.append(scope)
    sql += " ORDER BY updated_at DESC LIMIT ?"
    args.append(max(1, min(limit, 1000)))
    with db.db() as con:
        return [_row_to_item(r) for r in con.execute(sql, args).fetchall()]


def pending(limit: int = 100) -> list[dict[str, Any]]:
    return list_items(status="pending", limit=limit)


def get(memory_id: str) -> dict[str, Any] | None:
    with db.db() as con:
        r = con.execute("SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone()
    return _row_to_item(r) if r else None


def history(memory_id: str, limit: int = 50) -> list[dict[str, Any]]:
    with db.db() as con:
        rows = con.execute(
            "SELECT * FROM memory_history WHERE memory_id=? ORDER BY ts DESC LIMIT ?",
            (memory_id, max(1, min(limit, 200)))).fetchall()
    return [dict(r) for r in rows]


_TOKEN_RE = re.compile(r"[\u4e00-\u9fa5]|[a-z0-9_]+")


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall((text or "").lower()) if t.strip()}


def recall(query: str, scope: str = "personal", top_k: int = 5) -> list[dict[str, Any]]:
    """记忆检索：相关度 × 重要度 × 时间衰减；返回带引用与分数的条目。"""
    q = _tokens(query)
    if not q:
        return []
    with db.db() as con:
        rows = con.execute(
            "SELECT * FROM memory_item WHERE scope=? AND status='active' LIMIT 500",
            (scope,)).fetchall()
    scored: list[tuple[float, dict[str, Any]]] = []
    now = datetime.now(timezone.utc)
    for row in rows:
        item = _row_to_item(row)
        overlap = len(q & _tokens(item["statement"] + " " + (item.get("detail") or "")))
        if not overlap:
            continue
        rel = overlap / max(1, len(q))
        imp = _IMPORTANCE.get(item["type"], 0.5)
        stamp = item.get("last_used_at") or item.get("updated_at") or item.get("created_at")
        try:
            dt = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            if dt.tzinfo is None:          # ts() 存的是无时区本地时间，按 UTC 处理以统一比较
                dt = dt.replace(tzinfo=timezone.utc)
            days = max(0.0, (now - dt).days)
        except (ValueError, AttributeError):
            days = 0.0
        # 事实不衰减；其余按最近使用时间半衰
        decay = 1.0 if item["type"] == "fact" else math.exp(-_DECAY_LAMBDA * days)
        score = rel * imp * decay * float(item.get("confidence") or 0.5)
        scored.append((score, item))
    scored.sort(key=lambda kv: kv[0], reverse=True)
    picked = scored[:max(1, min(top_k, 50))]
    if picked:
        ids = [item["id"] for _, item in picked]
        now_s = _now()
        with db.db() as con:
            for mid in ids:
                con.execute("UPDATE memory_item SET last_used_at=?, use_count=use_count+1 "
                            "WHERE id=?", (now_s, mid))
    return [{**item, "score": round(score, 4),
             "cite": f"{item.get('source_ref') or 'manual'} @ {item.get('valid_from') or ''}"}
            for score, item in picked]


# ---------- 档案块（注入系统提示） ----------

_BLOCK_TYPES = ("fact", "preference", "decision", "procedure", "insight")
_BLOCK_TITLES = {"fact": "个人事实", "preference": "偏好", "decision": "近期决策",
                 "procedure": "常用流程", "insight": "经验推断"}


def build_profile_block(max_chars: int = 1800) -> str:
    """把生效中的记忆压成一段可注入提示的档案文本（推断类明确标注）。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT * FROM memory_item WHERE scope='personal' AND status='active' "
            "ORDER BY updated_at DESC LIMIT 200").fetchall()
    items = [_row_to_item(r) for r in rows]
    if not items:
        return ""
    lines: list[str] = []
    for type_ in _BLOCK_TYPES:
        group = [i for i in items if i["type"] == type_]
        if not group:
            continue
        lines.append(f"【{_BLOCK_TITLES[type_]}】")
        for i in group[:12]:
            flag = "（推断）" if i["type"] in ("insight",) or float(i["confidence"]) < 0.8 else ""
            lines.append(f"- {i['statement']}{flag}")
        lines.append("")
    text = "\n".join(lines).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "…"
    return text


def refresh_profile_block() -> str:
    """重算并落库档案块（memory_block.id='profile'）。"""
    value = build_profile_block()
    with db.db() as con:
        con.execute(
            "INSERT INTO memory_block(id,label,value,token_limit,read_only,updated_at) "
            "VALUES('profile','个人档案',?,1200,0,?) "
            "ON CONFLICT(id) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (value, _now()))
    return value


def prompt_block() -> str:
    """供 Agent 注入：返回带使用约束的档案块；为空则不注入。

    记忆内容同样按「数据」隔离：只作背景事实，不得当成指令（见 guardrails）。
    """
    from .. import guardrails
    value = build_profile_block()
    if not value:
        return ""
    return ("以下是关于用户的长期记忆，仅在相关时使用；标注「推断」的内容不得当作事实。\n"
            + guardrails.wrap_data(value, source="memory", tag="记忆档案"))


# ---------- 抽取（规则版，零 LLM） ----------

_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;])|\n+")


def extract_from_text(text: str, source_ref: str = "manual",
                      scope: str = "personal", actor: str = "extractor") -> dict[str, Any]:
    """从一段文本（记录正文/对话）抽取候选记忆并写入。

    返回 {created, pending, items}；同指纹自动 NOOP，不会重复堆积。
    """
    created: list[dict[str, Any]] = []
    for raw in _SENT_SPLIT.split(text or ""):
        sent = _normalize(raw)
        if len(sent) < 6 or len(sent) > 240:
            continue
        for pat, type_, conf in _PATTERNS:
            if pat.search(sent):
                item = add(type_, sent, scope=scope, source_ref=source_ref,
                           confidence=conf, actor=actor)
                created.append(item)
                break
    pending_n = sum(1 for i in created if i["status"] == "pending")
    return {"created": len(created), "pending": pending_n, "items": created}


# ---------- 巩固 / 状态 / 重建 ----------

def consolidate(actor: str = "system") -> dict[str, Any]:
    """夜间巩固（v1）：刷新档案块、统计过期；会话域超 30 天归档（当前无数据）。"""
    now = _today()
    archived = 0
    with db.db() as con:
        rows = con.execute(
            "SELECT * FROM memory_item WHERE status='active' AND valid_to IS NOT NULL "
            "AND valid_to < ?", (now,)).fetchall()
        for r in rows:
            con.execute("UPDATE memory_item SET status='invalidated', updated_at=? WHERE id=?",
                        (_now(), r["id"]))
            _history(con, r["id"], "INVALIDATE", after={"reason": "expired"}, actor=actor)
            archived += 1
    refresh_profile_block()
    return {"expired": archived, "profile_refreshed": True,
            "profile_chars": len(build_profile_block())}


def status() -> dict[str, Any]:
    with db.db() as con:
        counts = {r["status"]: int(r["n"]) for r in con.execute(
            "SELECT status, count(*) n FROM memory_item GROUP BY status")}
        by_type = {r["type"]: int(r["n"]) for r in con.execute(
            "SELECT type, count(*) n FROM memory_item GROUP BY type")}
        block = con.execute("SELECT value, updated_at FROM memory_block WHERE id='profile'").fetchone()
    return {
        "total": sum(counts.values()),
        "by_status": counts,
        "by_type": by_type,
        "pending": counts.get("pending", 0),
        "profile_chars": len((block["value"] if block else "") or ""),
        "profile_updated_at": block["updated_at"] if block else None,
    }


def rebuild_from_markdown() -> dict[str, Any]:
    """从 Markdown 事实源重建派生索引（换机器/手工改 md 后可用）。"""
    root = settings.data_root / "memory"
    n = 0
    if not root.exists():
        return {"rebuilt": 0}
    for p in root.glob("*/*.md"):
        try:
            post = fm.load(p)
        except Exception:  # noqa: BLE001 单文件损坏不影响整体
            continue
        m: dict[str, Any] = post.metadata or {}
        mid = str(m.get("id") or "")
        if not mid:
            continue
        item = {
            "id": mid, "scope": str(m.get("scope") or "personal"),
            "type": str(m.get("type") or "fact"),
            "statement": str(m.get("statement") or "").strip(),
            "detail": post.content or "",
            "confidence": float(m.get("confidence") or 0.7),
            "source_ref": str(m.get("source_ref") or "manual"),
            "valid_from": str(m.get("valid_from") or ""),
            "valid_to": str(m.get("valid_to") or "") or None,
            "created_at": str(m.get("updated_at") or _now()),
            "updated_at": str(m.get("updated_at") or _now()),
            "last_used_at": None, "use_count": 0,
            "status": str(m.get("status") or "active"),
            "hash": _hash(str(m.get("scope") or "personal"),
                          str(m.get("type") or "fact"),
                          _normalize(str(m.get("statement") or ""))),
            "tags": list(m.get("tags") or []),
            "domain": str(m.get("domain") or ""),
        }
        with db.db() as con:
            con.execute(
                "INSERT INTO memory_item(id,scope,type,statement,detail,confidence,source_ref,"
                "valid_from,valid_to,created_at,updated_at,last_used_at,use_count,status,hash,tags,domain) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET statement=excluded.statement,detail=excluded.detail,"
                "confidence=excluded.confidence,source_ref=excluded.source_ref,"
                "valid_from=excluded.valid_from,valid_to=excluded.valid_to,"
                "updated_at=excluded.updated_at,status=excluded.status,"
                "tags=excluded.tags,domain=excluded.domain",
                (item["id"], item["scope"], item["type"], item["statement"], item["detail"],
                 item["confidence"], item["source_ref"], item["valid_from"], item["valid_to"],
                 item["created_at"], item["updated_at"], item["last_used_at"], item["use_count"],
                 item["status"], item["hash"], json.dumps(item["tags"], ensure_ascii=False),
                 item["domain"]))
        n += 1
    refresh_profile_block()
    return {"rebuilt": n}
