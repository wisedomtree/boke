"""评测门禁（架构 v2.0 P1）：指标相对已登记基线下降即失败。

设计取舍：
- 基线落在评估集同目录的 `eval_baseline.json`（随数据根备份）；仓库内 `eval/eval_baseline.json`
  专供 CI：配合 `eval/set.json` 与临时数据根，从 seed 语料复现基线；
- 评估集缺失/为空 → `skipped`，不虚构指标，也不阻断本地或 CI；
- 只比较已显式登记的 (检索器, 指标)，新指标不会自动成为约束，避免锁死演进；
- 容差默认 0.02：吸收检索的随机性，但真实回退会被挡住。

用法：
    python -m app.cli eval-gate            # 与基线比较，失败退出码 1
    python -m app.cli eval-gate --update   # 把这轮结果写成新基线
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .metrics import metrics, resolve_eval_set

DEFAULT_RETRIEVER = "production"
DEFAULT_METRIC = "recall@5"
DEFAULT_TOLERANCE = 0.02
BASELINE_NAME = "eval_baseline.json"


def baseline_path() -> Path:
    """基线固定在评估集旁：换了评估集就换了基线，避免拿不同语料互相比较。"""
    return resolve_eval_set().parent / BASELINE_NAME


def load_baseline() -> dict[str, Any] | None:
    p = baseline_path()
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_baseline(payload: dict[str, Any]) -> None:
    p = baseline_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)  # 原子替换：CI 中断也不留半份基线


def run_gate(retriever: str = DEFAULT_RETRIEVER, metric: str = DEFAULT_METRIC,
             tolerance: float = DEFAULT_TOLERANCE, ks: list[int] | None = None,
             update: bool = False) -> dict[str, Any]:
    """跑一次评估并按需与基线比较；返回可直接打印/断言的结论文档。"""
    report = metrics(retrievers=[retriever], ks=ks)
    if not report.get("evaluated"):
        return {"status": "skipped", "retriever": retriever, "metric": metric,
                "reason": report.get("note") or "未配置评估集或评估集为空"}

    scores = (report.get("per_retriever") or {}).get(retriever) or {}
    current = scores.get(metric)
    if current is None:
        return {"status": "skipped", "retriever": retriever, "metric": metric,
                "reason": f"评估结果中没有指标 {metric}"}

    payload = {
        "retriever": retriever,
        "metric": metric,
        "value": current,
        "queries": report.get("queries", 0),
        "ks": report.get("ks", []),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    if update:
        _write_baseline(payload)
        return {"status": "baseline-updated", **payload, "path": str(baseline_path())}

    base = load_baseline()
    if base is None:
        return {"status": "skipped", "retriever": retriever, "metric": metric,
                "current": current, "reason": "尚未登记基线（先跑 --update 建立）"}

    baseline = float(base.get("value") or 0.0)
    floor = round(baseline - max(0.0, float(tolerance)), 4)
    passed = float(current) >= floor
    return {
        "status": "passed" if passed else "failed",
        "retriever": retriever,
        "metric": metric,
        "baseline": baseline,
        "current": current,
        "tolerance": tolerance,
        "floor": floor,
        "queries": report.get("queries", 0),
        "baseline_updated_at": base.get("updated_at"),
    }
