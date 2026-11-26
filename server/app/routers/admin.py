"""数据后台：白名单表的通用增删改查（元数据驱动）+ 写审计。

设计要点（方案已与用户对齐）：
- 元数据驱动：表结构取自 `db/table_registry.py`，路由只接受注册表中的表名/列名，
  值一律参数化绑定 —— 前端无法构造任意 SQL；
- 白名单：仅开放业务表（用户/曲目/文档/词条/图谱/日志/清单），sessions、chunks、
  fts5_* 等内部或涉凭据的表永不暴露；
- 写审计：每次 insert/update/delete 落一条 admin_audit_logs（谁/何时/哪表/哪行/改了哪些字段）；
- 权限：整路由要求 author（与 settings 路由同范式）；
- 安全护栏：users 表禁止删除/降级最后一个 author，禁止删除自己（防把自己锁在门外）。

接口：
- GET    /api/admin/tables                     表清单（含列元数据与行数）
- GET    /api/admin/tables/{t}?limit&offset&q  分页查询（q 为跨文本列模糊搜索）
- POST   /api/admin/tables/{t}                 新增（body: {row:{...}}）
- PUT    /api/admin/tables/{t}/{pk}            部分更新（body: {row:{...}}）
- DELETE /api/admin/tables/{t}/{pk}            删除
- GET    /api/admin/audit?limit&table          写审计记录
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth import require_author
from ..db import audit_log, table_registry
from ..db.database import db
from ..db.table_registry import Column, TableDef

router = APIRouter(prefix="/api/admin", tags=["admin"],
                   dependencies=[Depends(require_author)])
logger = logging.getLogger("boke.router.admin")

_MAX_LIMIT = 200
_MAX_TEXT = 20000                 # 单字段写入长度上限（防误粘超大文本撑爆行）


class RowIn(BaseModel):
    """通用写入体：字段集合由注册表校验，此处只保证是对象。"""
    row: dict[str, Any]


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


# ---------- 注册表查找 ----------
def _table_or_404(name: str) -> TableDef:
    t = table_registry.get(name)
    if t is None:
        raise HTTPException(404, "未知的数据表")
    return t


def _require_writable(t: TableDef) -> None:
    if not t.writable:
        raise HTTPException(403, f"{t.label}不支持后台写入")


# ---------- 值转换 ----------
def _to_db(col: Column, value: Any) -> Any:
    """前端 JSON 值 → SQLite 存储值：bool→0/1、json→字符串、text→限长字符串。"""
    if value is None:
        return None
    if col.type == "bool":
        return 1 if value in (True, 1, "1", "true", "True") else 0
    if col.type == "int":
        try:
            return int(value)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{col.label} 必须是整数")
    if col.type == "json":
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)[:_MAX_TEXT]
    return str(value)[:_MAX_TEXT]


def _from_db(col: Column, value: Any) -> Any:
    """SQLite 存储值 → 前端可用值：bool 还原、json 解析（坏值原样返回）。"""
    if value is None:
        return None
    if col.type == "bool":
        return bool(value)
    if col.type == "json" and isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value
    return value


def _row_out(t: TableDef, row: sqlite3.Row) -> dict[str, Any]:
    """数据库行 → 输出字典（仅注册列，隐藏列永不外泄）。"""
    return {c.name: _from_db(c, row[c.name]) for c in t.real_columns()}


def _extract(t: TableDef, payload: dict[str, Any], *, partial: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """按注册表切分写入体 → (真实列值, 虚拟列值)。未知列直接 400（不静默丢弃）。"""
    cmap = t.column_map
    real: dict[str, Any] = {}
    virtual: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        col = cmap.get(key)
        if col is None:
            raise HTTPException(400, f"不允许的字段：{key}")
        if not col.editable:
            raise HTTPException(400, f"{col.label} 不可编辑")
        if col.virtual:
            virtual[key] = value
        else:
            real[key] = _to_db(col, value)
    if partial and not real and not virtual:
        raise HTTPException(400, "未提供任何要更新的字段")
    return real, virtual


def _fill_required(t: TableDef, values: dict[str, Any]) -> None:
    """新增时校验必填（虚拟列由调用方自行处理）。"""
    for c in t.real_columns():
        if c.required and not str(values.get(c.name) or "").strip():
            raise HTTPException(400, f"{c.label} 不能为空")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _pk_text(t: TableDef, row: sqlite3.Row) -> str:
    return str(row[t.pk])


# ---------- 表清单 ----------
@router.get("/tables")
def list_tables() -> dict:
    out = []
    with db() as con:
        for t in table_registry.all_tables():
            count = con.execute(f"SELECT COUNT(*) AS c FROM {t.name}").fetchone()["c"]
            out.append({
                "name": t.name, "label": t.label, "pk": t.pk,
                "columns": [
                    {"name": c.name, "label": c.label, "type": c.type,
                     "editable": c.editable, "required": c.required, "virtual": c.virtual}
                    for c in t.columns
                ],
                "writable": t.writable, "derived": t.derived,
                "note": t.note, "count": count,
            })
    return {"tables": out}


# ---------- 查询 ----------
@router.get("/tables/{name}")
def list_rows(name: str, limit: int = 30, offset: int = 0, q: str = "") -> dict:
    t = _table_or_404(name)
    limit = max(1, min(int(limit), _MAX_LIMIT))
    offset = max(0, int(offset))
    where, args = "", []
    q = (q or "").strip()
    if q:
        cols = t.searchable()
        if cols:
            where = " WHERE " + " OR ".join(f"{c} LIKE ?" for c in cols)
            args = [f"%{q[:100]}%"] * len(cols)
    order = f" ORDER BY {t.order_by}" if t.order_by else ""
    with db() as con:
        total = con.execute(f"SELECT COUNT(*) AS c FROM {t.name}{where}", args).fetchone()["c"]
        rows = con.execute(
            f"SELECT * FROM {t.name}{where}{order} LIMIT ? OFFSET ?", (*args, limit, offset)
        ).fetchall()
    return {
        "table": name, "pk": t.pk, "total": total, "limit": limit, "offset": offset,
        "rows": [_row_out(t, r) for r in rows],
    }


# ---------- 新增 ----------
@router.post("/tables/{name}")
def create_row(name: str, body: RowIn, request: Request,
               user: dict = Depends(require_author)) -> dict:
    t = _table_or_404(name)
    _require_writable(t)
    values, virtual = _extract(t, body.row, partial=False)
    return _insert(t, values, virtual, user, request)


def _insert(t: TableDef, values: dict[str, Any], virtual: dict[str, Any],
            user: dict, request: Request) -> dict:
    now = _ts()
    cols = t.real_columns()
    names = {c.name for c in cols}
    # 主键：缺省则服务端生成
    if t.auto_pk and not values.get(t.pk):
        values[t.pk] = uuid.uuid4().hex
    if "created_at" in names and not values.get("created_at"):
        values["created_at"] = now
    if "updated_at" in names:
        values["updated_at"] = now
    # users 建号：虚拟列 password 必须提供（否则新用户无法登录，成为脏数据）
    if t.name == "users":
        pwd = str(virtual.get("password") or "")
        if len(pwd) < 6:
            raise HTTPException(400, "初始密码至少 6 位")
        from ..auth import _hash_password
        values["password_hash"] = _hash_password(pwd)
        if not values.get("role"):
            values["role"] = "reader"
        values.setdefault("display_name", str(values.get("username") or ""))
        values.setdefault("bio", "")
        values.setdefault("avatar", "")
        values.setdefault("avatar_style", "ring")
        values.setdefault("links", "[]")
        values.setdefault("settings", "{}")
    _fill_required(t, values)
    keys = list(values)
    with db() as con:
        try:
            con.execute(
                f"INSERT INTO {t.name} ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})",
                [values[k] for k in keys])
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, f"写入冲突：{exc}")
        row = con.execute(f"SELECT * FROM {t.name} WHERE {t.pk}=?", (values[t.pk],)).fetchone()
    out = _row_out(t, row)
    audit_log.record(operator=user["id"], username=user.get("username"), table=t.name,
                     pk=_pk_text(t, row), action="insert", changes=out, ip=_client_ip(request))
    return {"row": out}


# ---------- 更新 ----------
@router.put("/tables/{name}/{pk}")
def update_row(name: str, pk: str, body: RowIn, request: Request,
               user: dict = Depends(require_author)) -> dict:
    t = _table_or_404(name)
    _require_writable(t)
    values, virtual = _extract(t, body.row, partial=True)
    return _update(t, pk, values, virtual, user, request)


def _update(t: TableDef, pk: str, values: dict[str, Any], virtual: dict[str, Any],
            user: dict, request: Request) -> dict:
    cols = {c.name for c in t.real_columns()}
    if "updated_at" in cols:
        values["updated_at"] = _ts()
    if t.name == "users" and virtual.get("password"):
        pwd = str(virtual["password"])
        if len(pwd) < 6:
            raise HTTPException(400, "密码至少 6 位")
        from ..auth import _hash_password
        values["password_hash"] = _hash_password(pwd)
    with db() as con:
        old = con.execute(f"SELECT * FROM {t.name} WHERE {t.pk}=?", (pk,)).fetchone()
        if old is None:
            raise HTTPException(404, "记录不存在")
        _guard_users_write(t, old, values, user)
        if values:
            sets = ", ".join(f"{k}=?" for k in values)
            try:
                con.execute(f"UPDATE {t.name} SET {sets} WHERE {t.pk}=?",
                            (*values.values(), pk))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, f"更新冲突：{exc}")
        row = con.execute(f"SELECT * FROM {t.name} WHERE {t.pk}=?", (pk,)).fetchone()
    _audit_update(t, old, row, user, request, password_changed=bool(virtual.get("password")))
    return {"row": _row_out(t, row)}


def _audit_update(t: TableDef, old: sqlite3.Row, new: sqlite3.Row,
                  user: dict, request: Request, *, password_changed: bool = False) -> None:
    """仅登记真正变化的字段（old/new），避免审计噪声；密码列只登记"已改"不落明文。"""
    changes: dict[str, Any] = {}
    for c in t.real_columns():
        if c.name in (t.pk,):
            continue
        before, after = old[c.name], new[c.name]
        if before != after:
            changes[c.name] = {"old": _from_db(c, before), "new": _from_db(c, after)}
    if password_changed:
        changes["password"] = {"old": "***", "new": "***"}
    if not changes:
        return
    audit_log.record(operator=user["id"], username=user.get("username"), table=t.name,
                     pk=str(new[t.pk]), action="update", changes=changes, ip=_client_ip(request))


def _guard_users_write(t: TableDef, old: sqlite3.Row, values: dict[str, Any], user: dict) -> None:
    """users 表护栏：作者账号不可被降级，防把系统锁死在无 author 状态。"""
    if t.name != "users":
        return
    if old["role"] == "author" and values.get("role") not in (None, "author"):
        raise HTTPException(403, "不能降级作者账号的角色")
    if values.get("role") == "reader" and old["id"] == user.get("id"):
        raise HTTPException(403, "不能降级自己的角色")


# ---------- 删除 ----------
@router.delete("/tables/{name}/{pk}")
def delete_row(name: str, pk: str, request: Request,
               user: dict = Depends(require_author)) -> dict:
    t = _table_or_404(name)
    _require_writable(t)
    if t.name == "documents":
        return _delete_document(t, pk, user, request)
    with db() as con:
        old = con.execute(f"SELECT * FROM {t.name} WHERE {t.pk}=?", (pk,)).fetchone()
        if old is None:
            raise HTTPException(404, "记录不存在")
        _guard_users_delete(t, old, user)
        con.execute(f"DELETE FROM {t.name} WHERE {t.pk}=?", (pk,))
    audit_log.record(operator=user["id"], username=user.get("username"), table=t.name,
                     pk=pk, action="delete", changes=_row_out(t, old), ip=_client_ip(request))
    return {"ok": True}


def _guard_users_delete(t: TableDef, old: sqlite3.Row, user: dict) -> None:
    if t.name != "users":
        return
    if old["role"] == "author":
        raise HTTPException(403, "不能删除作者账号")
    if old["id"] == user.get("id"):
        raise HTTPException(403, "不能删除自己")


def _delete_document(t: TableDef, pk: str, user: dict, request: Request) -> dict:
    """documents 删除：复用 personal_service.delete_doc —— 行与磁盘 Markdown 文件同时删除，
    否则残留文件会在下次重建时把记录"复活"，破坏「Markdown 为事实源」的一致性。"""
    from ..knowledge import personal_service
    with db() as con:
        old = con.execute("SELECT * FROM documents WHERE id=?", (pk,)).fetchone()
        if old is None:
            raise HTTPException(404, "记录不存在")
    snapshot = _row_out(t, old)
    if not personal_service.delete_doc(pk):
        raise HTTPException(404, "记录不存在")
    audit_log.record(operator=user["id"], username=user.get("username"), table=t.name,
                     pk=pk, action="delete", changes=snapshot, ip=_client_ip(request))
    return {"ok": True, "file_removed": True}


# ---------- 写审计 ----------
@router.get("/audit")
def list_audit(limit: int = 50, table: str = "") -> dict:
    return {"logs": audit_log.list_logs(limit=limit, table=(table or None))}
