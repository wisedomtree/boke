"""一致性影子表读写（kb-framework-okf-git M1）。

`index_manifest`：path → content_hash + kind + doc_id，是增量重建的比对基准；
`index_meta`：索引代（version/scope/status）状态机持久化，供读写并发读单一版本。

所有函数都接收显式连接，便于 rebuild 在一个事务内处理一页（checkpoint 断点）。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .okf_io import ts_utcnow


def _row_to_dict(r: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(r) if r else None


def load_map(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """读取全量 manifest → {path: row}。"""
    return {r["path"]: dict(r) for r in con.execute("SELECT * FROM index_manifest")}


def set_entries(con: sqlite3.Connection, entries: dict[str, dict[str, Any]]) -> None:
    """批量 upsert manifest。entries: {path: {content_hash, kind, doc_id}}。"""
    now = ts_utcnow()
    con.executemany(
        """INSERT INTO index_manifest(path,content_hash,kind,doc_id,indexed_at)
           VALUES(:path,:content_hash,:kind,:doc_id,:indexed_at)
           ON CONFLICT(path) DO UPDATE SET
             content_hash=excluded.content_hash, kind=excluded.kind,
             doc_id=excluded.doc_id, indexed_at=excluded.indexed_at""",
        [{"path": p, "content_hash": e["content_hash"], "kind": e["kind"],
          "doc_id": e.get("doc_id"), "indexed_at": now}
         for p, e in entries.items()],
    )


def delete_entries(con: sqlite3.Connection, paths: list[str]) -> None:
    if not paths:
        return
    con.executemany("DELETE FROM index_manifest WHERE path=?", [(p,) for p in paths])


def create_meta(con: sqlite3.Connection, scope: str) -> int:
    """开启一个新索引代（version 单调递增），返回 version。"""
    row = con.execute("SELECT MAX(version) AS v FROM index_meta").fetchone()
    version = (row["v"] or 0) + 1
    con.execute(
        "INSERT INTO index_meta(version,status,scope,started_at,scanned,processed,failed_count)"
        " VALUES(?,?,?,?,0,0,0)",
        (version, "building", scope, ts_utcnow()),
    )
    return version


# index_meta 可被 update_meta 写回的字段白名单（收口调用方 **kw，防任意列注入）
_META_WRITABLE = {"status", "scope", "started_at", "finished_at", "scanned",
                  "processed", "failed_count"}


def update_meta(con: sqlite3.Connection, version: int, **kw: Any) -> None:
    cols = []
    vals: list[Any] = []
    for k, v in kw.items():
        if k not in _META_WRITABLE:
            raise ValueError(f"index_meta 不可写字段: {k}")
        cols.append(f"{k}=?")
        vals.append(v)
    if not cols:
        return
    con.execute(f"UPDATE index_meta SET {', '.join(cols)} WHERE version=?", (*vals, version))


def latest_meta(con: sqlite3.Connection) -> dict[str, Any] | None:
    return _row_to_dict(
        con.execute("SELECT * FROM index_meta ORDER BY version DESC LIMIT 1").fetchone())


def ensure_idle(con: sqlite3.Connection) -> int:
    """确保存在一个 idle 基代（迁移后还没重建过）。无则建 version=1 idle。"""
    if latest_meta(con) is None:
        con.execute(
            "INSERT INTO index_meta(version,status,scope,started_at,processed,failed_count)"
            " VALUES(1,'idle','incremental',?,0,0)", (ts_utcnow(),))
    return latest_meta(con)["version"]