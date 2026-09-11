"""sqlite-vec 向量后端占位（M4 落地)。

设计（§2.1）已选定 sqlite-vec：与 boke.db 同一事务、由文件可重建、单文件运维。
M4 将把此占位替换为真实实现（扩展加载 + Vec0 表 + DROP/CREATE 原子重建），并保留 bruteforce 回退档。
"""
from __future__ import annotations

from typing import Any


class SqliteVecStorage:
    backend = "sqlite_vec"

    def __init__(self) -> None:
        raise NotImplementedError(
            "sqlite-vec 后端在 M4 落地；当前请使用 bruteforce（runtime_settings.vector_backend）。")