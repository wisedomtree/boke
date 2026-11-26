"""知识库健康度：随每次重建/检索实时聚合的可观测只读快照（零 LLM 成本）。"""
from __future__ import annotations

from typing import Any

from ... import runtime_settings
from ...db import database as db
from .. import rebuild
from ..storage.base import get_vector_storage


def health() -> dict[str, Any]:
    """健康度快照：索引代 / 分块 / 事实源覆盖 / FTS / 图谱 / Git / 重建历史。"""
    with db.db() as con:
        try:
            meta = con.execute("SELECT * FROM index_meta ORDER BY version DESC LIMIT 1").fetchone()
        except Exception:  # noqa: BLE001（旧库未迁移的场景兜底）
            meta = None
        counts = {
            r["kind"]: int(r["n"]) for r in con.execute(
                "SELECT kind, count(*) n FROM chunks GROUP BY kind")
        }
        manifest = int(con.execute("SELECT count(*) n FROM index_manifest").fetchone()["n"])
        fts_raw = int(con.execute("SELECT count(*) n FROM fts5_wiki_raw").fetchone()["n"])
        try:
            nodes = int(con.execute("SELECT count(*) n FROM graph_nodes").fetchone()["n"])
            edges = int(con.execute("SELECT count(*) n FROM graph_edges").fetchone()["n"])
        except Exception:  # noqa: BLE001
            nodes = edges = 0
        try:
            fails = int(con.execute(
                "SELECT count(*) n FROM rebuild_logs WHERE status='error'").fetchone()["n"])
        except Exception:  # noqa: BLE001
            fails = 0

    raw_files = manifest_scan_kind("raw")
    wiki_entries = manifest_scan_kind("wiki")
    coverage = round(wiki_entries / raw_files, 3) if raw_files else None

    st = rebuild.get_status()
    from .. import git_service

    return {
        "index": {
            "version": meta["version"] if meta else 0,
            "status": meta["status"] if meta else "idle",
            "scope": meta["scope"] if meta else "incremental",
            "updated_at": meta["finished_at"] if meta else None,
            "live_status": st["status"],
        },
        "vectors": {
            "backend": str(runtime_settings.get("vector_backend") or "bruteforce"),
            "total": int(sum(counts.values())),
            "compiled": counts.get("compiled", 0),
            "raw_cut": counts.get("raw_cut", 0),
            "other": counts.get("personal", 0),
        },
        "facts": {
            "manifest": manifest,
            "raw_files": raw_files,
            "wiki_entries": wiki_entries,
            "coverage": coverage,          # wiki/raw：编译词条覆盖率（None=无事实源）
        },
        "fts": {"wiki_raw": fts_raw},
        "graph": {"nodes": nodes, "edges": edges},
        "rebuild": {"failed_logs": fails},
        "git": git_service.status().as_dict(),
        "eval_set_path": str(runtime_settings.get("eval_set_path")),
    }


def manifest_scan_kind(kind: str) -> int:
    with db.db() as con:
        r = con.execute("SELECT count(*) n FROM index_manifest WHERE kind=?", (kind,)).fetchone()
        return int(r["n"])


def get_evaluator() -> Any:
    """返回一个实现 Evaluator Protocol 的默认评估器（M5 暂为函数式门面）。"""
    from ..protocols import Evaluator  # noqa: F401  仅用于契约自检（facade 形状对齐）
    from . import metrics as _metrics
    from . import quality as _quality

    class _Facade:
        def health(self) -> dict[str, Any]:
            return health()

        def metrics(self, eval_set: Any) -> dict[str, Any]:
            return _metrics.metrics(eval_set)

        def quality(self) -> dict[str, Any]:
            return _quality.quality()

    return _Facade()