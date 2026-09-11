"""Git 版本化 API（M2）。写入操作需作者身份；git 未启用时优雅返回 enabled=false。"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends

from ..auth import require_author
from ..knowledge import git_service

router = APIRouter(prefix="/api/git", tags=["git"], dependencies=[Depends(require_author)])

# commit message 白名单字符：中文/英文/数字/下划线/连字符/空格/常用标点
_COMMIT_CHARS = re.compile(r"^[\w\u4e00-\u9fa5 .,:;-_!?()\[\]{}#@/+-]*$")


def _sanitize_commit_message(raw: str) -> str:
    """约束 commit message：限长 200、只留白名单字符、压平空白与换行，空则回退占位。"""
    s = (raw or "")[:200]
    s = re.sub(r"\s+", " ", s).strip()
    s = "".join(ch for ch in s if _COMMIT_CHARS.match(ch))
    return s or "update"


@router.get("/status")
def git_status():
    return git_service.status().as_dict()


@router.get("/log")
def git_log(limit: int = 20):
    return git_service.log(limit=min(max(limit, 1), 100))


@router.post("/commit")
def git_commit(message: str, _author=Depends(require_author)):
    """手动「提交版本」。未启用 git 返回 {committed: false, reason}。"""
    st = git_service.status()
    if not st.enabled:
        return {"committed": False, "enabled": False, "reason": "git 未启用"}
    ok = st.repo and git_service.commit(_sanitize_commit_message(message))  # 未 init 也能由 commit 惰性 init
    return {"committed": bool(ok or (not st.repo)), "enabled": True}