"""通用滑动窗口限流（内存态，零依赖）。

本地优先应用不引入 Redis：单进程内存计数即可满足「防连点 / 防灌水」。
代价是重启清零、多进程不共享——对本站规模可接受（设计 §9.4）。
"""
from __future__ import annotations

import threading
import time

from fastapi import HTTPException

_lock = threading.Lock()
_hits: dict[str, list[float]] = {}
_MAX_KEYS = 5000  # 键（IP/用户）过多时清理过期窗口，避免内存无界增长


def allow(key: str, limit: int, window: float) -> bool:
    """窗口内是否还有配额；调用即计入一次。"""
    now = time.time()
    with _lock:
        if len(_hits) > _MAX_KEYS:
            _prune(now)
        arr = [t for t in _hits.get(key, ()) if now - t < window]
        if len(arr) >= limit:
            _hits[key] = arr
            return False
        arr.append(now)
        _hits[key] = arr
        return True


def check(key: str, limit: int, window: float,
          message: str = "操作过于频繁，请稍后再试") -> None:
    """配额不足时抛 429。"""
    if not allow(key, limit, window):
        raise HTTPException(status_code=429, detail=message)


def _prune(now: float) -> None:
    """丢弃已无有效时间戳的键（在持锁上下文中调用）。"""
    for k in [k for k, v in _hits.items() if not v or now - max(v) > 3600]:
        _hits.pop(k, None)


def reset() -> None:
    """清空全部计数（测试用）。"""
    with _lock:
        _hits.clear()