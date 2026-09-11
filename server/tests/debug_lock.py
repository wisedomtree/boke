"""临时调试：定位 SQLite locked 的锁持有者（运行后删除）。"""
import os
import sys
import tempfile
import threading
import sqlite3
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["BOKE_LLM_KEY"] = ""
os.environ["BOKE_DATA_ROOT"] = tempfile.mkdtemp(prefix="dbg-")

# 在 import 前打补丁：记录每个连接打开/关闭的调用栈
import app.db.database as database_mod
_orig_connect = database_mod._connect
_OPEN = []


def _patched_connect(db_path):
    con = _orig_connect(db_path)
    st = "".join(
        f"{f.filename}:{f.lineno} {f.name}\n"
        for f in __import__("traceback").extract_stack()[-14:-3]
    )
    rec = {"con": con, "path": str(db_path), "stack": st}
    _OPEN.append(rec)
    return con


database_mod._connect = _patched_connect

from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def dump_open():
    print(f"=== open connections: {len(_OPEN)} ===")
    for r in _OPEN:
        try:
            jm = r["con"].execute("PRAGMA journal_mode").fetchone()
            locked = r["con"].execute("PRAGMA locking_status").fetchall()
        except Exception as e:
            print("conn dead:", e)
            continue
        print(f"--- {r['path']} journal={jm}")
        print(r["stack"])
        print(locked)


client = TestClient(app)
with client:
    # 不 sleep，立即注册，模拟 pytest 时序
    try:
        r = client.post("/api/auth/register", json={"username": "x", "password": "secret1"})
        print("register:", r.status_code, r.text[:200])
    except Exception:
        import traceback
        traceback.print_exc()
    time.sleep(0.2)
    dump_open()
