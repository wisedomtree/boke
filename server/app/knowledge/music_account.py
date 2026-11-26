"""音乐账号绑定（知识层）：账号事实源 + provider 编排。

职责：
- :class:`MusicAccountStore`：``music_accounts`` 表的读写，凭据/设备经 ``app._secret`` 加密落库；
- provider 抽象：``provider → 上游客户端工厂``，当前仅酷狗，后续接入新平台只需加一行注册；
- 编排：扫码登录、读取账号歌单与歌曲、懒解析播放地址。

约束：本模块【不依赖 FastAPI】；所有上游异常统一抛 :class:`KugouError` / :class:`AccountError`，
由路由层转 HTTP 语义（409 未绑定 / 502 上游失败）。响应**永不回传 token**。
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Callable

from .. import _secret
from ..db import database
from ._kugou import KugouClient, KugouError, new_device

logger = logging.getLogger("boke.music_account")


class NotBoundError(Exception):
    """未绑定账号即调用账号接口（路由层转 409 + 可读提示）。"""


# provider 注册表：id → (展示名, 客户端工厂)。新增平台只需在此加一行。
_PROVIDERS: dict[str, dict[str, Any]] = {
    "kugou": {"name": "酷狗音乐", "factory": KugouClient},
}

# 二维码等待期的设备指纹：上游 check 接口要求同一「设备」视角，故按 key 暂存（单进程本地应用）。
# 这里缓存的只是设备 cookie、不是 key 的有效性判定；前端始终自行持有并轮询 key（设计 §6）。
_PENDING: dict[str, tuple[str, dict[str, Any], float]] = {}   # provider -> (key, device, expire_at)
_PENDING_TTL = 180
_lock = threading.Lock()


# ---------- 账号事实源（凭据加密入库） ----------
def _row(provider: str):
    with database.db() as con:
        return con.execute("SELECT * FROM music_accounts WHERE provider=?", (provider,)).fetchone()


def _save(provider: str, userid: str, nickname: str, avatar: str,
          credential: dict[str, Any], device: dict[str, Any]) -> None:
    """写入/覆盖绑定（每 provider 单账号）。凭据与设备加密后落库。"""
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    cred_blob = _secret.seal(json.dumps(credential, ensure_ascii=False))
    dev_blob = _secret.seal(json.dumps(device, ensure_ascii=False))
    with database.db() as con:
        exists = con.execute("SELECT 1 FROM music_accounts WHERE provider=?", (provider,)).fetchone()
        if exists:
            con.execute(
                "UPDATE music_accounts SET userid=?, nickname=?, avatar=?, credential=?, "
                "device=?, status='active', updated_at=? WHERE provider=?",
                (userid, nickname, avatar, cred_blob, dev_blob, now, provider))
        else:
            con.execute(
                "INSERT INTO music_accounts(provider, userid, nickname, avatar, credential, "
                "device, status, created_at, updated_at) VALUES(?,?,?,?,?,?, 'active', ?, ?)",
                (provider, userid, nickname, avatar, cred_blob, dev_blob, now, now))
    logger.info("music_account_bound", extra={"extra": {"provider": provider, "userid": userid}})


def _delete(provider: str) -> None:
    with database.db() as con:
        con.execute("DELETE FROM music_accounts WHERE provider=?", (provider,))
    logger.info("music_account_unbound", extra={"extra": {"provider": provider}})


def _account_view(row) -> dict[str, Any]:
    """行 → 对外账号视图（只含展示字段，绝不含 token）。"""
    return {"userid": row["userid"], "nickname": row["nickname"] or "",
            "avatar": row["avatar"] or ""}


def client_for(provider: str) -> KugouClient:
    """构造已登录客户端：解密凭据与设备。未绑定/解密失败 → NotBoundError（触发重新扫码）。"""
    if provider not in _PROVIDERS:
        raise NotBoundError("暂不支持该音乐平台")
    row = _row(provider)
    if not row:
        raise NotBoundError("请先绑定音乐账号")
    try:
        cred = json.loads(_secret.unseal(row["credential"]) or "{}")
        device = json.loads(_secret.unseal(row["device"]) or "{}")
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("music_account_credential_invalid provider=%s: %s", provider, exc)
        raise NotBoundError("账号凭据已失效，请重新绑定") from exc
    factory: Callable[..., KugouClient] = _PROVIDERS[provider]["factory"]
    return factory(device=device or None, token=cred.get("token") or "",
                   userid=row["userid"] or 0)


# ---------- 对外能力 ----------
def list_providers() -> list[dict[str, Any]]:
    """平台能力与绑定状态（供前端渲染「绑定/解绑」入口）。"""
    out: list[dict[str, Any]] = []
    for pid, meta in _PROVIDERS.items():
        row = _row(pid)
        item: dict[str, Any] = {"id": pid, "name": meta["name"], "bound": bool(row)}
        if row:
            item["account"] = _account_view(row)
        out.append(item)
    return out


def start_qr(provider: str) -> dict[str, Any]:
    """生成登录二维码：新建设备指纹并暂存（供 check 复用），返回 key/image/url。"""
    if provider not in _PROVIDERS:
        raise KugouError("暂不支持该音乐平台")
    device = new_device()
    factory: Callable[..., KugouClient] = _PROVIDERS[provider]["factory"]
    data = factory(device=device).qrcode()
    with _lock:
        # 清理过期暂存，防字典无限增长
        now = time.time()
        for k in [k for k, v in _PENDING.items() if v[2] < now]:
            _PENDING.pop(k, None)
        _PENDING[provider] = (data["key"], device, now + _PENDING_TTL)
    return {**data, "expires_in": _PENDING_TTL}


def check_qr(provider: str, key: str) -> dict[str, Any]:
    """轮询扫码状态。confirmed 时落库绑定（凭据+设备加密）并返回账号视图。"""
    if provider not in _PROVIDERS:
        raise KugouError("暂不支持该音乐平台")
    with _lock:
        pend = _PENDING.get(provider)
    device = pend[1] if pend and pend[0] == key else None
    factory: Callable[..., KugouClient] = _PROVIDERS[provider]["factory"]
    client = factory(device=device or None)
    res = client.check_qrcode(key)
    if res.get("state") != "confirmed":
        return res
    token, userid = res.get("token") or "", res.get("userid") or ""
    if not token or not userid:
        return {"state": "waiting"}          # 上游未给全 token/userid，继续等
    client.token, client.userid = token, userid
    prof = client.profile()                  # best-effort：失败则降级为「仅登录态」
    nickname = prof.get("nickname") or ""
    avatar = prof.get("avatar") or ""
    _save(provider, str(userid), nickname, avatar, {"token": token}, client.device)
    with _lock:
        _PENDING.pop(provider, None)
    return {"state": "confirmed",
            "account": {"userid": str(userid), "nickname": nickname, "avatar": avatar}}


def unbind(provider: str) -> None:
    _delete(provider)


def playlists(provider: str) -> list[dict[str, Any]]:
    """账号歌单列表（自建 + 收藏）。未绑定 → NotBoundError。"""
    return client_for(provider).playlists()


def playlist_songs(provider: str, listid: str, page: int = 1,
                   pagesize: int = 300) -> list[dict[str, Any]]:
    """歌单内歌曲元数据（含 hash / audio_id，供后续懒解析播放地址）。"""
    return client_for(provider).playlist_songs(listid, page=page, pagesize=pagesize)


def song_url(provider: str, hash_: str, audio_id: str = "") -> dict[str, Any]:
    """懒解析播放地址。无可用地址（VIP/加密音源）返回 url=None，由前端跳过该曲。"""
    url = client_for(provider).song_url(hash_, audio_id)
    return {"url": url, "quality": "standard" if url else None}


def lyric(provider: str, hash_: str, audio_id: str = "", duration: int = 0) -> str | None:
    """懒取歌词 LRC 全文；无歌词或上游异常一律返回 None。

    为什么不抛：歌词缺失只影响歌词区展示（前端回退律动占位），不应阻断播放主链路，
    故这里把上游错误降级为「无歌词」，仅记 info 日志便于排查。
    """
    try:
        return client_for(provider).lyric(hash_, audio_id, duration)
    except (KugouError, NotBoundError) as exc:
        logger.info("歌词获取失败（%s / %s）：%s", provider, hash_, exc)
        return None
