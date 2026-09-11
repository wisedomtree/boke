"""Git 版本化服务（kb-framework-okf-git M2）。

职责：把数据根的「事实源」纳入整库一仓，派生索引/凭据/缓存剔除（OKF 可 clone 哲学）。
 - 用 GitPython（>=3.1.53）而非 subprocess 拼 shell，杜绝命令注入、不接受不可信 clone URL；
 - 凭据走系统凭据管理器/SSH，绝不写入库内或 settings.json；
 - 提交策略默认手动（前端按钮）；`git_auto_commit` 开启时导入/编译/删除后自动提交。

未启用（git_enabled=False）或依赖缺失时，本模块各函数安全空操作，绝不抛异常。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import settings

logger = logging.getLogger("boke.git")

# 派生索引/凭据/缓存：不入库（OKF 事实源才入库）
_IGNORE_LINES = [
    "# 派生索引与运行时（gitignore：仅事实源入库）",
    "boke.db",
    "*.db-wal",
    "*.db-shm",
    "settings.json",
    "images/",
    "avatars/",
    "__pycache__/",
    "*.pyc",
    ".venv/",
]


@dataclass
class GitStatus:
    enabled: bool
    repo: bool                     # 是否已是 git 仓库
    committed: int | None          # 已提交次数；非仓库为 0
    dirty: list[str]               # 未提交的清单（相对数据根）

    def as_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "repo": self.repo,
                "committed": self.committed or 0, "dirty": self.dirty}


def _git_enabled() -> bool:
    from .. import runtime_settings
    return bool(runtime_settings.get("git_enabled"))


def _auto_commit() -> bool:
    from .. import runtime_settings
    return bool(runtime_settings.get("git_auto_commit"))


def _repo() -> Any | None:
    """返回可用的 Repo 对象；禁用或依赖缺失返回 None（调用方做空操作）。"""
    if not _git_enabled():
        return None
    try:
        import git  # noqa: WPS433（可选依赖）
    except Exception:  # noqa: BLE001（未装 GitPython：安全降级为空操作）
        return None
    return git


def ensure_repo() -> bool:
    """数据根 git init（幂等）；未启用返回 False。"""
    gi = _repo()
    if gi is None:
        return False
    try:
        repo = _load_or_init(gi, settings.data_root)
        _ensure_gitignore(repo)
        return True
    except Exception:  # noqa: BLE001（git 环境异常：本次调用空操作）
        logger.exception("git_ensure_failed")
        return False


def _load_or_init(gi, root: Path):
    try:
        return gi.Repo(root)
    except gi.exc.InvalidGitRepositoryError:
        return gi.Repo.init(root)


def _ensure_gitignore(repo) -> None:
    """写入/补齐数据根 .gitignore（幂等，保留用户 ignore 规则 + 运行时 git_ignore 追加）。"""
    gi_path = Path(repo.working_dir) / ".gitignore"
    existing = gi_path.read_text(encoding="utf-8", errors="ignore") if gi_path.exists() else ""
    have = set(line for line in existing.splitlines() if line.strip())
    from .. import runtime_settings
    extra = (runtime_settings.get("git_ignore") or "").splitlines()
    new = [ln for ln in (_IGNORE_LINES + extra)
           if ln.strip() and ln.strip() not in have]
    if new:
        gi_path.write_text(existing.rstrip("\n") + "\n" + "\n".join(new) + "\n", encoding="utf-8")
        # .gitignore 本身也应入库
        try:
            repo.index.add([".gitignore"])
        except Exception:  # noqa: BLE001
            pass


def commit(message: str) -> bool:
    """提交全部事实源改动。自动识别需入库路径；无改动返回 False。"""
    gi = _repo()
    if gi is None:
        return False
    try:
        repo = _load_or_init(gi, settings.data_root)
        _ensure_gitignore(repo)
        _ensure_identity(repo)
        # 仅把事实源目录/文件加入索引（派生索引已 gitignore，不会误入）
        paths = [p for p in settings.factsource_roots() if p.is_dir() or p.is_file()]
        existing = [p for p in paths if p.exists()]
        for p in existing:
            try:
                repo.index.add([_rel(repo, p)])
            except Exception:  # noqa: BLE001（单个路径失败不阻塞整体）
                continue
        if not repo.is_dirty() and not _pending(repo):
            return False  # 无改动：不产生空提交
        repo.index.commit(message)
        return True
    except Exception:  # noqa: BLE001（git 操作异常：调用方已落盘文件，git 失败不影响业务）
        logger.exception("git_commit_failed")
        return False


def _ensure_identity(repo) -> None:
    """补齐本地 user.name/email，避免无全局 git 配置时提交失败。"""
    try:
        with repo.config_writer() as cfg:
            if not cfg.get_value("user", "name", default=None):
                cfg.set_value("user", "name", "boke")
            if not cfg.get_value("user", "email", default=None):
                cfg.set_value("user", "email", "boke@local")
    except Exception:  # noqa: BLE001
        pass


def _rel(repo, p: Path) -> str:
    try:
        return str(p.resolve().relative_to(Path(repo.working_dir).resolve())).replace("\\", "/")
    except ValueError:
        return p.name


def _pending(repo) -> bool:
    """是否有未跟踪文件（is_dirty 忽略 untracked，需显式检查）。"""
    return bool(repo.untracked_files)


def auto_commit(message: str) -> bool:
    """导入/编译/删除后的可选自动提交（git_auto_commit 门控）。"""
    if not _auto_commit():
        return False
    return commit(message)


def status() -> GitStatus:
    if not _git_enabled():
        return GitStatus(enabled=False, repo=False, committed=0, dirty=[])
    gi = _repo()
    if gi is None:
        return GitStatus(enabled=False, repo=False, committed=0, dirty=[])
    try:
        repo = gi.Repo(settings.data_root)
        committed = repo.git.rev_list("--count", "HEAD")  # 无提交时抛异常
        committed = int(committed) if committed.strip().isdigit() else 0
    except Exception:  # noqa: BLE001（非仓库或无 HEAD）
        return GitStatus(enabled=True, repo=False, committed=0, dirty=[])
    dirty: list[str] = []
    try:
        for it in repo.index.diff(None):
            dirty.append(_b(it.a_path) + " (M)")
        for f in repo.untracked_files:
            dirty.append(_b(f) + " (U)")
    except Exception:  # noqa: BLE001
        dirty = []
    return GitStatus(enabled=True, repo=True, committed=committed, dirty=sorted(dirty))


def _b(s: str | None) -> str:
    return s if isinstance(s, str) else str(s)


def log(limit: int = 20) -> list[dict[str, str]]:
    if _git_enabled() is False:
        return []
    gi = _repo()
    if gi is None:
        return []
    try:
        repo = gi.Repo(settings.data_root)
        out = []
        for c in repo.iter_commits(max_count=limit):
            out.append({"sha": c.hexsha[:8], "message": c.message.strip(),
                        "author": c.author.name, "when": c.committed_datetime.isoformat()})
        return out
    except Exception:  # noqa: BLE001
        return []