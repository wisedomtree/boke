"""重建编排：OKF 事实源 → 派生索引（kb-framework-okf-git M1）。

一致性模型（设计 §2.2）：
  - 影子表 index_manifest 记录「path → content_hash」；重建扫描事实源并与 manifest 比对，
    hash 未变则跳过（增量是优化），匹配不到/索引损坏则全量兜底；
  - manifest 本身就是断点续建的 checkpoint —— 已成功索引的文件写入 manifest，
    中断后下次运行按 hash 跳过，天然可续建；
  - 每文件独立事务（WAL），后台低优先级线程执行，不阻塞 UI。

行为约束（M1 验收 = 现有双轨行为不变）：
  - raw 文件复用 llmwiki_service.ingest_item（自带 body_hash 增量跳过）；已有 compiled 词条时其
    raw_cut 让位；
  - wiki 编译词条从 *文件内容* 确定性重建（不调 LLM），源码即事实源。
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

from ..db import database as db
from . import okf_io
from . import llmwiki_service as lws
from . import chunker, embedder
from .storage.base import get_vector_storage

KIND_RAW_CUT = lws.KIND_RAW_CUT
KIND_COMPILED = lws.KIND_COMPILED

# 向量写回收口统一走 storage Protocol（与 llmwiki_service 同构，可整体替换）。
_vector_storage = get_vector_storage()

_state_lock = threading.Lock()
_state: dict[str, Any] = {
    "status": "idle",        # idle|building|done|failed
    "scope": "incremental",  # incremental|full
    "version": 0,
    "scanned": 0,
    "processed": 0,
    "failed": 0,
    "started_at": None,
    "finished_at": None,
}


def get_status() -> dict[str, Any]:
    """重建状态快照（前端进度 / 自检用）。"""
    with _state_lock:
        return dict(_state)


def _set(**kw: Any) -> None:
    with _state_lock:
        _state.update(kw)


def start_rebuild(full: bool = False) -> dict[str, Any]:
    """后台线程启动一次重建；已有进行中则拒绝。返回状态快照。"""
    with _state_lock:
        if _state["status"] == "building":
            return dict(_state)
        _state.update({"status": "building", "scope": "full" if full else "incremental"})
    t = threading.Thread(target=_worker, kwargs={"full": full}, daemon=True)
    t.start()
    return get_status()


def _worker(full: bool) -> None:
    try:
        files = okf_io.scan_factsource()
    except Exception as e:  # noqa: BLE001
        _set(status="failed", failed=1)
        return
    file_map = {f.rel: f for f in files}
    try:
        wiki_doc_ids = set(_wiki_doc_id(f.path) for f in files if f.kind == "wiki")
        wiki_doc_ids.discard(None)

        with db.db() as con:
            version = manifest_create(con, "full" if full else "incremental")
            manifest_update(con, version, scanned=len(files))
            m = manifest_load(con)
        # 全量兜底：清空 llmwiki 派生索引（chunks/原文FTS/元数据），从事实源完整重建
        if full:
            with db.db() as con:
                con.execute("DELETE FROM chunks WHERE kind IN ('compiled','raw_cut')")
                con.execute("DELETE FROM fts5_wiki_raw")
                con.execute("DELETE FROM llmwiki_docs")
            added, deleted = list(files), []
        else:
            added = [f for f in files
                     if f.rel not in m or m[f.rel]["content_hash"] != f.content_hash]
            deleted = [rel for rel in m if rel not in file_map]
        _set(version=version, scanned=len(files), processed=0, failed=0, started_at=okf_io.ts_utcnow())

        processed = failed = 0
        # 先 raw 再 wiki：raw 重建 raw_cut，wiki 落 compiled 并让 raw_cut 让位（最终态正确）
        planning = sorted(added, key=lambda f: f.kind == "wiki")  # raw 在前
        for f in planning:
            try:
                _index_file(f, wiki_doc_ids, version)
            except Exception as e:  # noqa: BLE001（单文件失败不中断整库重建）
                failed += 1
                _log_rebuild(version, f.rel, "error", str(e))
            processed += 1
            _set(processed=processed, failed=failed)
            if processed % max(1, int(_configured_batch())) == 0:
                _flush_state(version, processed, failed)
        for rel in deleted:
            try:
                _delete_file(rel, m, version)
            except Exception as e:  # noqa: BLE001
                failed += 1
                _log_rebuild(version, rel, "error", str(e))
            processed += 1
            _set(processed=processed, failed=failed)

        _finish(version, processed, failed, files)
    except Exception as e:  # noqa: BLE001
        _set(status="failed", failed=1, finished_at=okf_io.ts_utcnow())
        try:
            with db.db() as con:
                v = (manifest_latest(con) or {}).get("version")
                _flush_state(v, 0, 1) if v else None
        except Exception:  # noqa: BLE001
            pass


def _index_file(f: okf_io.FactsFile, wiki_doc_ids: set[str], version: int) -> None:
    if f.kind == "raw":
        res = lws.ingest_item(f.path, copy=False)
        doc_id = res.get("id")
        # raw 内容变了但 compiled 词条未变 → 不让新 raw_cut 与 compiled 并存重复召回
        if doc_id and doc_id in wiki_doc_ids:
            _vector_storage.mark_superseded(doc_id, KIND_RAW_CUT)
            _mark_compiled(doc_id)
        if doc_id:
            _set_manifest(f.path, f.kind, doc_id, f.content_hash, version)
            _log_rebuild(version, f.rel, "ok")
    else:
        parsed = _parse_wiki(f.path)
        if parsed is None:
            raise ValueError("wiki 词条缺少 id frontmatter，无法关联")
        doc_id, title, body_text = parsed
        _rebuild_compiled(doc_id, title, body_text, f.rel, version)
        _set_manifest(f.path, f.kind, doc_id, f.content_hash, version)
        _log_rebuild(version, f.rel, "ok")


def _delete_file(rel: str, m: dict, version: int) -> None:
    row = m.get(rel) or {}
    doc_id = row.get("doc_id")
    kind = row.get("kind", "raw")
    if kind == "raw" and doc_id:
        _vector_storage.delete(doc_id)
        _delete_meta_and_fts(doc_id)
    elif kind == "wiki" and doc_id:
        # 词条文件删除：仅清 compiled 向量（raw 仍可独立直切）
        _vector_storage.delete_kind(doc_id, KIND_COMPILED)
    with db.db() as con:
        okf_manifest_delete(con, [rel])
    _log_rebuild(version, rel, "deleted")


def _rebuild_compiled(doc_id: str, title: str, body_text: str, src_rel: str, version: int) -> None:
    """从 wiki 词条文件内容确定性重建 compiled 向量块（不调 LLM，文件即事实源）。"""
    cs = int(_runtime("chunk_size"))
    ov = int(_runtime("chunk_overlap"))
    chunks = chunker.chunk_document(body_text, cs, ov)
    if not chunks:
        raise ValueError("词条正文为空")
    metas = [
        {"source_type": "llmwiki", "source_id": doc_id,
         "source_path": src_rel, "source_content": c.content,
         "source_chunk_id": c.seq, "title": title,
         "kind": KIND_COMPILED, "compiled": 1,
         "source_doc_id": doc_id, "source_file": src_rel}
        for c in chunks
    ]
    vecs = embedder.embed_batch([c.content for c in chunks])
    _vector_storage.delete_kind(doc_id, KIND_COMPILED)
    _vector_storage.add(doc_id, KIND_COMPILED,
                                 [(c.content, m, v) for c, m, v in zip(chunks, metas, vecs)])
    _vector_storage.mark_superseded(doc_id, KIND_RAW_CUT)
    _mark_compiled(doc_id, chunk_count=len(chunks), wiki_title=title)


def _mark_compiled(doc_id: str, chunk_count: int = 0, wiki_title: str = "") -> None:
    meta = _read_meta(doc_id) or {}
    _write_meta({
        "id": doc_id,
        "name": meta.get("name") or doc_id,
        "source_path": meta.get("source_path") or "",
        "format": meta.get("format") or "md",
        "status": "compiled", "compiled": 1,
        "body_hash": meta.get("body_hash"),
        "compiled_hash": meta.get("compiled_hash"),
        "chunk_count": chunk_count or meta.get("chunk_count") or 0,
        "wiki_title": wiki_title or meta.get("wiki_title") or doc_id,
        "error": None,
        "created_at": meta.get("created_at") or okf_io.ts_utcnow(),
    })


# ---------- wiki 词条 frontmatter 安全解析（纯文本正则，无 yaml 执行） ----------

def _parse_wiki(path: Path) -> tuple[str, str, str] | None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    fm = _parse_fm(text)
    doc_id = fm.get("id")
    if not doc_id:
        return None
    title = _strip_quotes(fm.get("title")) or path.stem
    body = _strip_fm(text)
    return doc_id, title, body


def _parse_fm(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}
    out: dict[str, str] = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if not line or ":" not in line or line.startswith("#"):
            continue
        k, _, v = line.partition(":")
        out[k.strip()] = _strip_quotes(v.strip())
    return out


def _strip_quotes(s: str) -> str:
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def _strip_fm(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def _wiki_doc_id(path: Path) -> str | None:
    try:
        return _parse_fm(path.read_text(encoding="utf-8", errors="ignore")).get("id")
    except Exception:  # noqa: BLE001（文件被占/损坏：该文件本轮按失败/跳过处理）
        return None


# ---------- 派生索引/元数据 复用 llmwiki 既有写入（单文件事务） ----------

def _read_meta(doc_id: str) -> dict[str, Any] | None:
    with db.db() as con:
        row = con.execute("SELECT * FROM llmwiki_docs WHERE id=?", (doc_id,)).fetchone()
        return dict(row) if row else None


def _write_meta(meta: dict[str, Any]) -> None:
    with db.db() as con:
        con.execute(
            """INSERT INTO llmwiki_docs
                 (id,name,source_path,format,status,compiled,compiled_hash,body_hash,chunk_count,wiki_title,error,created_at,updated_at)
               VALUES(:id,:name,:source_path,:format,:status,:compiled,:compiled_hash,:body_hash,:chunk_count,:wiki_title,:error,:created_at,:updated_at)
               ON CONFLICT(id) DO UPDATE SET status=excluded.status, compiled=excluded.compiled,
                 wiki_title=excluded.wiki_title, error=excluded.error,
                 chunk_count=excluded.chunk_count, updated_at=excluded.updated_at""",
            {**meta, "compiled": int(meta.get("compiled", 0)),
             "updated_at": okf_io.ts_utcnow()},
        )


def _delete_meta_and_fts(doc_id: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM llmwiki_docs WHERE id=?", (doc_id,))
        con.execute("DELETE FROM fts5_wiki_raw WHERE doc_id=?", (doc_id,))


# ---------- manifest / meta 事务封装（薄） ----------

def manifest_load(con) -> dict[str, dict[str, Any]]:
    from . import manifest as m
    return m.load_map(con)


def manifest_create(con, scope: str) -> int:
    from . import manifest as m
    return m.create_meta(con, scope)


def manifest_update(con, version: int, **kw: Any) -> None:
    from . import manifest as m
    m.update_meta(con, version, **kw)


def manifest_latest(con) -> dict[str, Any] | None:
    from . import manifest as m
    return m.latest_meta(con)


def _set_manifest(path: Path, kind: str, doc_id: str, content_hash: str, version: int) -> None:
    from . import manifest as m
    from ..config import settings
    with db.db() as con:
        m.set_entries(con, {okf_io.safe_rel(settings.data_root, path): {
            "content_hash": content_hash, "kind": kind, "doc_id": doc_id}})


def okf_manifest_delete(con, paths: list[str]) -> None:
    from . import manifest as m
    m.delete_entries(con, paths)


def _log_rebuild(version: int, path: str, status: str, error: str = "") -> None:
    with db.db() as con:
        con.execute("INSERT INTO rebuild_logs(version,path,status,error,created_at) VALUES(?,?,?,?,?)",
                    (version, path, status, error or "", okf_io.ts_utcnow()))


def _finish(version: int, processed: int, failed: int,
            files: list[okf_io.FactsFile]) -> None:
    with db.db() as con:
        _flush_state(version, processed, failed, status="done")
    try:
        labels = {}
        for f in files:
            if f.kind == "wiki":
                parsed = _parse_wiki(f.path)
                if parsed:
                    labels[f.rel] = parsed[1]
        okf_io.write_index_md(labels)
        okf_io.append_log("rebuild",
                          f"{'full' if get_status()['scope'] == 'full' else 'incremental'} 完成，"
                          f"处理 {processed}，失败 {failed}")
    except Exception:  # noqa: BLE001（index.md/log.md 失败不影响索引结果）
        pass
    _set(status="done", finished_at=okf_io.ts_utcnow())


def _flush_state(version: int, processed: int, failed: int, status: str = "building") -> None:
    with db.db() as con:
        manifest_update(con, version, status=status,
                        processed=processed, failed_count=failed,
                        **({"finished_at": okf_io.ts_utcnow()} if status == "done" else {}))


def _configured_batch() -> int:
    v = int(_runtime("rebuild_batch"))
    return max(50, min(500, v))


def _runtime(key: str):
    from .. import runtime_settings
    return runtime_settings.get(key)