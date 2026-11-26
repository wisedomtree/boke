"""音乐账号绑定路由（REST）：扫码登录 / 歌单读取 / 播放地址解析。

门禁：本路由整体 ``require_author``（知识库管理者才能绑定并读取账号数据）。
错误映射：未绑定/凭据失效 → 409；上游网络或业务失败 → 502；参数非法 → 400。
安全：响应永不回传 token（store 只吐展示字段）；二维码生成与轮询复用登录同源限流。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from ..auth import check_login_throttle, require_author
from ..knowledge import music_account
from ..knowledge._kugou import KugouError

router = APIRouter(prefix="/api/music/account", tags=["music-account"],
                   dependencies=[Depends(require_author)])


def _upstream_guard(fn, *args, **kwargs):
    """统一上游异常 → HTTP 语义；集中一处，避免各端点重复 try/except。"""
    try:
        return fn(*args, **kwargs)
    except music_account.NotBoundError as exc:
        raise HTTPException(409, str(exc)) from exc
    except KugouError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/providers")
def providers() -> dict:
    """平台能力与绑定状态（前端据此渲染「绑定/解绑」入口）。"""
    return {"providers": music_account.list_providers()}


@router.post("/{provider}/qr")
def create_qr(provider: str, request: Request) -> dict:
    """生成登录二维码（含 base64 图片，上游已给，无需前端 QR 库）。"""
    check_login_throttle(request)                # 复用同源限流，防刷上游
    return _upstream_guard(music_account.start_qr, provider)


@router.get("/{provider}/qr/check")
def check_qr(provider: str, key: str, request: Request) -> dict:
    """轮询扫码状态：waiting|scanned|confirmed|expired；confirmed 附账号视图。"""
    check_login_throttle(request)
    if not key.strip():
        raise HTTPException(400, "缺少二维码 key")
    return _upstream_guard(music_account.check_qr, provider, key.strip())


@router.delete("/{provider}")
def unbind(provider: str) -> dict:
    """退出登录：清空该平台凭据。"""
    music_account.unbind(provider)
    return {"ok": True}


@router.get("/{provider}/playlists")
def playlists(provider: str) -> dict:
    """账号歌单列表（自建 + 收藏）。"""
    return {"playlists": _upstream_guard(music_account.playlists, provider)}


@router.get("/{provider}/playlists/{listid}/songs")
def playlist_songs(provider: str, listid: str, page: int = 1, pagesize: int = 300) -> dict:
    """歌单内歌曲元数据（含 hash/audio_id，供懒解析播放地址）。"""
    page = max(1, min(page, 100))
    pagesize = max(1, min(pagesize, 500))
    songs = _upstream_guard(music_account.playlist_songs, provider, listid, page, pagesize)
    return {"total": len(songs), "songs": songs}


@router.get("/{provider}/song-url")
def song_url(provider: str, hash: str = "", audio_id: str = "") -> dict:
    """懒解析播放地址；无可用地址（VIP/加密音源）返回 url=None，前端跳过该曲。"""
    if not hash.strip():
        raise HTTPException(400, "缺少歌曲 hash")
    return _upstream_guard(music_account.song_url, provider, hash.strip(), audio_id.strip())


@router.get("/{provider}/lyric")
def lyric(provider: str, hash: str = "", audio_id: str = "", duration: int = 0) -> dict:
    """懒取歌词 LRC 全文（当前曲切到时才请求）；无歌词/上游异常一律 lyric=null。

    与 song-url 的差别：歌词是**非关键**数据，故不做 409/502 上抛，前端据此回退律动占位。
    """
    if not hash.strip():
        raise HTTPException(400, "缺少歌曲 hash")
    text = music_account.lyric(provider, hash.strip(), audio_id.strip(), max(0, duration))
    return {"lyric": text}
