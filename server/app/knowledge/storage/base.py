"""VectorStorage 默认实现档（M3）：重导出 Protocol 形状 + 无扩展依赖的全量余弦适配器。"""
from __future__ import annotations

import logging

from ..protocols import Hit, VectorStorage  # noqa: F401 （base 作为 Protocol 形状唯一出处）

logger = logging.getLogger("boke.storage")

_BRUTEFORCE = "bruteforce"
_SQLITE_VEC = "sqlite_vec"


def get_vector_storage() -> "VectorStorage":
    """按 vector_backend 给出现有可用的存储实现。

    sqlite-vec 在 M4 才落地；此时被选中则回退 bruteforce 并告警（绝不抛异常中断业务）。
    """
    from ... import runtime_settings
    from .sqlite_bruteforce import SqliteBruteforceStorage

    backend = str(runtime_settings.get("vector_backend") or _BRUTEFORCE)
    if backend != _BRUTEFORCE:
        logger.warning("vector_backend=%s 尚未落地，回退 %s", backend, _BRUTEFORCE)
    return SqliteBruteforceStorage()


__all__ = ["Hit", "VectorStorage", "get_vector_storage"]