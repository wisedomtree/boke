"""音乐服务：music_tracks 表为曲目管理事实源，支持多首音乐的增删改查与播放。

数据与接口（第 19 轮 C2 + 第 30 轮外链音源）：
- GET /api/music            曲目清单（默认仅 visible=1，按 sort/created_at 排序；
                            表无记录时回退扫描 music_dir 兼容旧目录式用法；作者可带 ?all=1 看全量）；
- POST /api/music           新建曲目（作者；audio_path 为本地文件名或 http(s) 外链）；
- POST /api/music/from-url  从链接建曲目（作者）：download=true 拉取音源落盘 music_dir，
                            false 直接引用外链；lrc_url 由后端拉取歌词文本入库；
- PUT /api/music/{id}       更新曲目（作者，exclude_unset 仅更新提供字段，lrc_text 显式置 null 表纯音乐）；
- DELETE /api/music/{id}    删除曲目记录（作者；音频文件保留在 music_dir 不随记录删除）；
- POST /api/music/upload    上传音频（作者），落 music_dir，返回文件名供 audio_path 引用；
- GET /api/music/file/{fn}  本地音频/歌词静态播放，仅允许 music 目录直接子文件（防路径穿越）；
- GET /api/music/stream     账号歌单音源同源代理（第 44 轮）：服务端取上游直链 + Range 透传流式回传，
                            解决跨域/混合内容导致的静默无声与频谱失效（令牌经查询参数 t 传入）。

audio_path 语义扩展（零迁移）：以 http(s):// 开头视为外部音源链接（url 直接透传），
否则为 music_dir 内文件名（url 拼 /api/music/file/{fn}）。外链由作者自填 URL，
仅做协议白名单 + 限长 + 超时 + Content-Type 校验（本地优先个人应用，允许内网/局域网音源）。
"""
from __future__ import annotations

import logging
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..auth import current_user, require_author, require_author_qs
from ..config import settings
from ..db.database import db
from ..knowledge import music_account, music_import, music_platform
from ..knowledge._kugou import KugouError

router = APIRouter(prefix="/api/music", tags=["music"])
logger = logging.getLogger("boke.router.music")

_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a"}
_MAX_AUDIO = 50 * 1024 * 1024          # 音频 ≤50MB
_CHUNK = 64 * 1024                     # 流式读取块大小


# ---------- 模型 ----------
class TrackOut(BaseModel):
    id: str
    name: str
    url: str
    artist: str | None = None
    album: str | None = None
    lrc: str | None = None              # 歌词全文随清单返回，前端免二次请求
    sort: int = 0
    visible: bool = True


class MusicListOut(BaseModel):
    tracks: list[TrackOut]


class TrackIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    audio_path: str
    lrc_text: str | None = None
    artist: str | None = None
    album: str | None = None
    sort: int = 0
    visible: bool = True


class TrackUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    audio_path: str | None = None
    lrc_text: str | None = None
    artist: str | None = None
    album: str | None = None
    sort: int | None = None
    visible: bool | None = None


class FromUrlIn(BaseModel):
    """从链接建曲目（第 30 轮）：download=true 拉取音源落盘 music_dir，false 仅引用外链。"""
    url: str = Field(..., min_length=1, max_length=2048)
    name: str | None = Field(None, max_length=120)
    artist: str | None = Field(None, max_length=120)
    album: str | None = Field(None, max_length=120)
    lrc_url: str | None = Field(None, max_length=2048)
    download: bool = False
    visible: bool = True


class ImportPlaylistIn(BaseModel):
    """读取歌单（第 34 轮）：本地歌单文本（E1）或平台公开歌单链接（E2，优先酷狗）。

    commit=false（默认）仅解析预览、零副作用；true 才把具备音源的条目写入曲目表。
    """
    content: str | None = None
    filename: str | None = Field(None, max_length=200)
    url: str | None = Field(None, max_length=2048)
    commit: bool = False


class PlaylistRowOut(BaseModel):
    name: str
    artist: str | None = None
    album: str | None = None
    url: str | None = None              # 可播放地址：外链透传或本地 /api/music/file/*；无音源为 null
    playable: bool = False              # 是否具备可用音源（决定 commit 时能否入库）


class ImportPlaylistOut(BaseModel):
    provider: str                       # 'file' | 'kugou'
    total: int                          # 解析/读取到的条目数
    playable: int                       # 具备音源的可入库条目数
    created: int                        # commit=true 时实际新建的曲目数
    rows: list[PlaylistRowOut]


class UploadOut(BaseModel):
    filename: str


# ---------- 辅助 ----------
def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _is_http_url(s: str) -> bool:
    """是否外部音源链接（http/https）。audio_path 以此开头的记录视为外链，url 直接透传。"""
    return isinstance(s, str) and s.startswith(("http://", "https://"))


def _track_out(row) -> TrackOut:
    """sqlite3.Row → TrackOut。audio_path 为外链时 url 透传原链接，否则拼本地播放地址。"""
    ap = row["audio_path"]
    url = ap if _is_http_url(ap) else f"/api/music/file/{ap}"
    return TrackOut(
        id=row["id"], name=row["name"], url=url,
        artist=row["artist"], album=row["album"], lrc=row["lrc_text"],
        sort=row["sort"], visible=bool(row["visible"]))


def _safe_music_path(filename: str) -> Path:
    """校验文件名并解析为 music 目录内的绝对路径；非法或越界一律 400。"""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(400, "非法文件名")
    music_dir = settings.music_dir
    target = (music_dir / filename).resolve()
    try:
        target.relative_to(music_dir.resolve())
    except ValueError:  # resolve 后越出 music 目录（符号链接等）
        raise HTTPException(400, "非法文件名")
    return target


def _check_audio_exists(audio_path: str) -> None:
    """写操作校验 audio_path 引用的音频可用：外链跳过本地校验，本地文件必须存在（防脏数据）。"""
    if _is_http_url(audio_path):
        return
    if not _safe_music_path(audio_path).is_file():
        raise HTTPException(400, f"音频文件不存在：{audio_path}")


def _scan_tracks() -> list[TrackOut]:
    """文件扫描回退：music_tracks 表无记录时按旧目录式协议返回（只读兼容）。"""
    music_dir = settings.music_dir
    out: list[TrackOut] = []
    if music_dir.is_dir():
        for p in sorted(music_dir.iterdir()):
            if not p.is_file() or p.suffix.lower() not in _AUDIO_EXTS:
                continue
            lrc = p.with_suffix(".lrc")
            has_lrc = lrc.is_file()
            out.append(TrackOut(
                id=p.stem, name=p.stem, url=f"/api/music/file/{p.name}",
                lrc=lrc.read_text(encoding="utf-8", errors="ignore") if has_lrc else None))
    return out


# ---------- 查询（公开） ----------
@router.get("", response_model=MusicListOut)
def list_music(request: Request, all: int = 0):
    """曲目清单：默认仅可见曲目；作者可带 ?all=1 获取全量（管理含隐藏曲）。表空时回退文件扫描。"""
    with db() as con:
        rows = con.execute("SELECT * FROM music_tracks ORDER BY sort, created_at").fetchall()
    if not rows:                        # 尚未入库任何曲目：回退目录扫描
        return MusicListOut(tracks=_scan_tracks())
    if all:
        user = current_user(request)
        if not (user and user["role"] == "author"):
            rows = [r for r in rows if r["visible"]]
    else:
        rows = [r for r in rows if r["visible"]]
    return MusicListOut(tracks=[_track_out(r) for r in rows])


# ---------- 写操作（作者） ----------
@router.post("", response_model=TrackOut)
def create_track(body: TrackIn, _author=Depends(require_author)):
    """新建曲目：audio_path 为本地文件名（须已存在于 music_dir）或 http(s) 外链。"""
    _check_audio_exists(body.audio_path)
    tid = uuid.uuid4().hex
    with db() as con:
        con.execute(
            "INSERT INTO music_tracks (id, name, audio_path, lrc_text, artist, album,"
            " sort, visible, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (tid, body.name.strip(), body.audio_path, body.lrc_text, body.artist,
             body.album, body.sort, int(body.visible), _now(), _now()))
        row = con.execute("SELECT * FROM music_tracks WHERE id=?", (tid,)).fetchone()
    return _track_out(row)


@router.post("/from-url", response_model=TrackOut)
def create_from_url(body: FromUrlIn, _author=Depends(require_author)):
    """从链接建曲目（第 30 轮）：
    - download=true  后端流式拉取音源落盘 music_dir（限长 50MB / 类型白名单 / 超时），走本地播放；
    - download=false 仅引用外链，audio_path 存 URL，前台 <audio> 直连（无 CORS 头时频谱律动静默）；
    - lrc_url        由后端拉取歌词文本入库（前台零改动）。
    曲目名缺省时取 URL path 尾段。"""
    url = _require_http_url(body.url, "音源")
    if body.download:
        raw, ctype = _download_remote(url)
        target = _infer_audio_target(url, ctype)
        target.write_bytes(raw)
        audio_path = target.name
        logger.info("音源下载落盘：%s（%d 字节）", target.name, len(raw))
    else:
        audio_path = url
    lrc = _fetch_lrc(body.lrc_url) if body.lrc_url else None
    name = (body.name or "").strip() or _name_from_url(url)
    tid = uuid.uuid4().hex
    with db() as con:
        con.execute(
            "INSERT INTO music_tracks (id, name, audio_path, lrc_text, artist, album,"
            " sort, visible, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (tid, name, audio_path, lrc, body.artist, body.album, 0,
             int(body.visible), _now(), _now()))
        row = con.execute("SELECT * FROM music_tracks WHERE id=?", (tid,)).fetchone()
    return _track_out(row)


def _name_from_url(url: str) -> str:
    """缺省歌名：URL path 尾段（去扩展名），清洗后兜底「外链曲目」。"""
    stem = Path(urllib.parse.urlparse(url).path).stem
    return re.sub(r"[^\w\u4e00-\u9fa5.\-]+", "-", stem).strip("-")[:60] or "外链曲目"


@router.post("/import-playlist", response_model=ImportPlaylistOut)
def import_playlist(body: ImportPlaylistIn, _author=Depends(require_author)):
    """读取歌单（第 34 轮）：
    - E1 本地歌单文件：content 传全文，filename 提示格式（m3u/m3u8/txt/csv/json）；
    - E2 平台公开歌单：url 传酷狗分享链接或 specialid（仅取元数据，不落地音源）。

    commit=false（默认）仅解析预览、零副作用；commit=true 把**具备可用音源**的条目写入
    music_tracks（按 audio_path 去重，重复者跳过）。平台元数据无音源、或本地条目引用的文件
    不在 music_dir，均标记 playable=false 且不建目，由前端提示补源。
    """
    if body.content and body.content.strip():
        provider = "file"
        entries = music_import.parse_playlist(body.content, body.filename)
    elif body.url and body.url.strip():
        try:
            provider, entries = music_platform.fetch_public_playlist(body.url.strip())
        except music_platform.PlaylistFetchError as exc:
            raise HTTPException(502, f"{exc}；可改用本地歌单文件导入")
    else:
        raise HTTPException(400, "请提供歌单内容（content）或平台歌单链接（url）")

    rows = [_playlist_row(e) for e in entries]

    created = 0
    if body.commit:
        with db() as con:                  # 按 audio_path 去重，避免重复导入同一音源
            existing = {r["audio_path"] for r in
                        con.execute("SELECT audio_path FROM music_tracks").fetchall()}
            for entry, row in zip(entries, rows):
                if not row.playable or not entry.ref or entry.ref in existing:
                    continue
                audio_path = entry.ref
                tid = uuid.uuid4().hex
                con.execute(
                    "INSERT INTO music_tracks (id, name, audio_path, lrc_text, artist, album,"
                    " sort, visible, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (tid, entry.name, audio_path, None, entry.artist, entry.album,
                     0, 1, _now(), _now()))
                existing.add(audio_path)
                created += 1

    return ImportPlaylistOut(
        provider=provider, total=len(rows),
        playable=sum(1 for r in rows if r.playable), created=created, rows=rows)


def _playlist_row(entry) -> PlaylistRowOut:
    """歌单条目 → 输出行：解析可播放地址（外链透传；本地文件须存在于 music_dir）。"""
    url: str | None = None
    ref = entry.ref or ""
    if _is_http_url(ref):
        url = ref
    elif ref:
        url = _local_play_url(ref)
    return PlaylistRowOut(name=entry.name, artist=entry.artist, album=entry.album,
                          url=url, playable=url is not None)


def _local_play_url(ref: str) -> str | None:
    """本地引用 → 播放地址：仅当 ref 为 music_dir 直接子文件（无路径分隔符）且存在时有效。"""
    if "/" in ref or "\\" in ref or ".." in ref:
        return None
    return f"/api/music/file/{ref}" if _safe_music_path(ref).is_file() else None


@router.put("/{track_id}", response_model=TrackOut)
def update_track(track_id: str, body: TrackUpdate, _author=Depends(require_author)):
    """更新曲目：exclude_unset 仅更新提供字段（显式传 lrc_text=null 可切为纯音乐）。"""
    updates = body.model_dump(exclude_unset=True)
    if "name" in updates and not updates["name"].strip():
        raise HTTPException(400, "曲目名不能为空")
    if "audio_path" in updates:
        _check_audio_exists(updates["audio_path"])
    with db() as con:
        if not con.execute("SELECT 1 FROM music_tracks WHERE id=?", (track_id,)).fetchone():
            raise HTTPException(404, "曲目不存在")
        if updates:
            sets = ", ".join(f"{k}=?" for k in updates)
            con.execute(f"UPDATE music_tracks SET {sets}, updated_at=? WHERE id=?",
                        (*updates.values(), _now(), track_id))
        row = con.execute("SELECT * FROM music_tracks WHERE id=?", (track_id,)).fetchone()
    return _track_out(row)


@router.delete("/{track_id}")
def delete_track(track_id: str, _author=Depends(require_author)):
    """删除曲目记录（音频文件保留在 music_dir，可再次建目引用）。"""
    with db() as con:
        if not con.execute("SELECT 1 FROM music_tracks WHERE id=?", (track_id,)).fetchone():
            raise HTTPException(404, "曲目不存在")
        con.execute("DELETE FROM music_tracks WHERE id=?", (track_id,))
    return {"ok": True}


@router.post("/upload", response_model=UploadOut)
def upload_audio(file: UploadFile = File(...), _author=Depends(require_author)):
    """音频上传：落 music_dir（重名自动加序号），返回文件名供 audio_path 引用。

    纯同步读块 + 写盘，用 `def` 走线程池，避免 50MB 以内上传卡住事件循环（P2-5）。
    """
    safe = _safe_audio_name(file.filename or "")
    parts: list[bytes] = []
    total = 0
    while True:                          # 分块流式读取，防超大文件一次读入内存
        chunk = file.file.read(_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > _MAX_AUDIO:
            raise HTTPException(413, "音频过大（≤50MB）")
        parts.append(chunk)
    raw = b"".join(parts)
    if not raw:
        raise HTTPException(400, "文件为空")
    music_dir = settings.music_dir
    music_dir.mkdir(parents=True, exist_ok=True)
    target = _unique_target(music_dir, safe)
    target.write_bytes(raw)
    logger.info("音频上传：%s（%d 字节）", target.name, total)
    return UploadOut(filename=target.name)


def _safe_audio_name(name: str) -> str:
    """清洗上传文件名：仅保留字母数字汉字与 .-_；扩展名必须在音频白名单内。"""
    base = Path(name).name
    safe = re.sub(r"[^\w\u4e00-\u9fa5.\-]", "-", base) or "audio"
    if Path(safe).suffix.lower() not in _AUDIO_EXTS:
        raise HTTPException(400, "仅支持音频格式（mp3/wav/ogg/flac/m4a）")
    return safe


def _unique_target(music_dir: Path, filename: str) -> Path:
    """同名录自增序号（song.mp3 → song-1.mp3），避免覆盖既有文件。"""
    target = music_dir / filename
    if not target.exists():
        return target
    stem, ext = target.stem, target.suffix
    for i in range(1, 1000):
        cand = music_dir / f"{stem}-{i}{ext}"
        if not cand.exists():
            return cand
    raise HTTPException(409, "文件名冲突过多")


# ---------- 外链音源（from-url）下载/歌词拉取 ----------
_AUDIO_EXT_BY_CTYPE = {
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3",
    "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/ogg": ".ogg", "application/ogg": ".ogg",
    "audio/flac": ".flac", "audio/x-flac": ".flac",
    "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/aac": ".m4a",
}
_MAX_LRC = 200 * 1024                      # 歌词 ≤200KB
_DL_TIMEOUT = 30                           # 音源下载超时（秒）
_USER_AGENT = "BokeMusic/1.0"


def _require_http_url(raw: str, what: str) -> str:
    """校验外链为 http/https 并返回去空白后的原样。"""
    url = (raw or "").strip()
    if not _is_http_url(url):
        raise HTTPException(400, f"{what}链接仅支持 http/https")
    return url


def _download_remote(url: str) -> tuple[bytes, str]:
    """流式拉取远程音源（限长 _MAX_AUDIO），返回 (bytes, content_type)。
    内容类型白名单：audio/* 或 octet-stream，防拉到网页/任意文件。"""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        resp = urllib.request.urlopen(req, timeout=_DL_TIMEOUT)
    except urllib.error.HTTPError as exc:
        raise HTTPException(502, f"音源链接返回 {exc.code}")
    except urllib.error.URLError as exc:
        raise HTTPException(502, f"音源链接不可达：{exc.reason}")
    with resp:
        ctype = resp.headers.get("Content-Type", "").lower().split(";")[0].strip()
        if ctype and ctype != "application/octet-stream" and not ctype.startswith("audio/"):
            raise HTTPException(400, f"音源链接返回的不是音频内容（Content-Type: {ctype or '未知'}）")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = resp.read(_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > _MAX_AUDIO:
                raise HTTPException(413, "音源过大（≤50MB）")
            chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(400, "音源内容为空")
    return raw, ctype


def _infer_audio_target(url: str, ctype: str) -> Path:
    """从 URL path 尾段推断文件名（Content-Type 兜底扩展名），落 music_dir 并避开重名。"""
    path = urllib.parse.urlparse(url).path
    stem = Path(path).stem or "audio"
    stem = re.sub(r"[^\w\u4e00-\u9fa5.\-]+", "-", stem).strip("-")[:60] or "audio"
    ext = Path(path).suffix.lower()
    if ext not in _AUDIO_EXTS:
        ext = _AUDIO_EXT_BY_CTYPE.get(ctype, ".mp3")
    music_dir = settings.music_dir
    music_dir.mkdir(parents=True, exist_ok=True)
    return _unique_target(music_dir, f"{stem}{ext}")


def _fetch_lrc(url: str | None) -> str | None:
    """拉取外链歌词文本（LRC）并限长。失败/非文本 400 提示（让作者知晓，避免静默丢歌词）。"""
    if not url:
        return None
    u = _require_http_url(url, "歌词")
    req = urllib.request.Request(u, headers={"User-Agent": _USER_AGENT})
    try:
        resp = urllib.request.urlopen(req, timeout=_DL_TIMEOUT)
    except urllib.error.HTTPError as exc:
        raise HTTPException(502, f"歌词链接返回 {exc.code}")
    except urllib.error.URLError as exc:
        raise HTTPException(502, f"歌词链接不可达：{exc.reason}")
    with resp:
        raw = resp.read(_MAX_LRC + 1)
    if len(raw) > _MAX_LRC:
        raise HTTPException(400, "歌词过大（≤200KB）")
    text = raw.decode("utf-8", errors="ignore").strip()
    if not text:
        raise HTTPException(400, "歌词链接内容为空")
    return text


# ---------- 账号音源同源代理（第 44 轮） ----------
# 为什么需要代理：账号歌单的播放地址由上游 CDN 返回（http 明文 + 无 CORS 头），浏览器 <audio> 直连会
# 因「混合内容 / 跨域」静默失败，且接入 Web Audio 会因 CORS 污染导致**完全静音**（频谱可视化失效）。
# 改为服务端取流、同源回传，一次解决 CORS、混合内容、频谱三个问题，并在上游失败时给出可读原因。
_STREAM_HOSTS = ("kugou.com", "kglink.com")     # 上游直链域名白名单（配合 SSRF 防护）
_STREAM_CTYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".flac": "audio/flac",
                  ".ogg": "audio/ogg", ".wav": "audio/wav", ".aac": "audio/aac", ".ape": "audio/x-ape"}


@router.get("/stream")
def stream_account_audio(provider: str, hash: str = "", audio_id: str = "",
                         request: Request = None, _author=Depends(require_author_qs)):
    """账号音源代理：解析上游直链后流式回传（<audio> 原生请求，故令牌经查询参数 t 传入）。

    - Range 透传 → 支持拖动进度；
    - Content-Type 归一为真实音频类型（外层响应带 nosniff，octet-stream 会被浏览器拒收解码）；
    - 上游无音源（VIP / 版权受限）返回 404 + 可读原因，前端据此跳过该曲并向用户提示。
    """
    file_hash = (hash or "").strip()
    if not file_hash:
        raise HTTPException(400, "缺少歌曲 hash")
    try:
        url = music_account.song_url(provider, file_hash, (audio_id or "").strip()).get("url")
    except music_account.NotBoundError as exc:
        raise HTTPException(409, str(exc)) from exc
    except KugouError as exc:
        raise HTTPException(502, str(exc)) from exc
    if not url:
        raise HTTPException(404, "该曲目暂无可用音源（可能为 VIP / 版权受限）")
    rng = request.headers.get("range") if request is not None else None
    return _proxy_audio(url, rng)


def _check_stream_target(url: str) -> None:
    """校验上游直链仅指向酷狗 CDN（防 SSRF：即便上游返回异常地址也绝不代取任意站点）。"""
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not any(
            host == h or host.endswith("." + h) for h in _STREAM_HOSTS):
        logger.warning("拒绝非白名单音源地址：%s", url)
        raise HTTPException(400, "非法的音源地址")


def _audio_ctype(url: str, upstream_ctype: str) -> str:
    """归一音频类型：上游多为 application/octet-stream，按直链扩展名映射，兜底 audio/mpeg。"""
    ct = (upstream_ctype or "").lower().split(";")[0].strip()
    if ct.startswith("audio/"):
        return ct
    ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    return _STREAM_CTYPES.get(ext, "audio/mpeg")


def _proxy_audio(url: str, range_header: str | None) -> StreamingResponse:
    """服务端取流并原样透传给浏览器（分块流式，不整段载入内存）。"""
    _check_stream_target(url)
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    if range_header:
        req.add_header("Range", range_header)     # 透传分段请求，浏览器得以 seek
    try:
        upstream = urllib.request.urlopen(req, timeout=_DL_TIMEOUT)
    except urllib.error.HTTPError as exc:
        raise HTTPException(502, f"音源返回 {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise HTTPException(502, f"音源不可达：{exc.reason}") from exc

    status = getattr(upstream, "status", 200) or 200
    headers = {
        "Accept-Ranges": upstream.headers.get("Accept-Ranges", "bytes"),
        "Content-Type": _audio_ctype(url, upstream.headers.get("Content-Type", "")),
    }
    for key in ("Content-Length", "Content-Range"):
        val = upstream.headers.get(key)
        if val:
            headers[key] = val

    def body():
        try:
            while True:
                chunk = upstream.read(_CHUNK)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    return StreamingResponse(body(), status_code=status, headers=headers)


# ---------- 静态播放（公开，保留） ----------
@router.get("/file/{filename}")
def music_file(filename: str):
    """音频/歌词静态播放：仅限 music 目录内文件（防路径穿越）。"""
    target = _safe_music_path(filename)
    if not target.is_file():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(target))
