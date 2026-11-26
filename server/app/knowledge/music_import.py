"""歌单文件解析（E1）：把常见歌单文件解析为与 music_tracks 对齐的归一化条目。

支持格式（按扩展名分派，缺失扩展名时按内容嗅探兜底）：
- ``.m3u`` / ``.m3u8``：``#EXTINF:<秒>,<歌手> - <歌名>`` 之后跟一行路径或外链；
- ``.txt``           ：一行一条，支持 ``歌手 - 歌名`` 与 ``#`` 注释；
- ``.csv``           ：有表头则按列名（name/title/artist/album/url/path）取列，否则按「名称,歌手,专辑,链接」定位；
- ``.json``          ：``[{...}]`` 或 ``{"tracks":[...]}``；键名兼容 name/title、artist/singer、album、url/path/ref。

设计约束：**纯函数、零副作用、不触网** —— 既便于单测，也让「解析」与「入库/取音源」解耦，
后续接入新来源时只需产出同一组 :class:`PlaylistEntry`。
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from io import StringIO
from pathlib import PurePosixPath, PureWindowsPath

# 与 routers/music.py 的字段上限保持一致（避免解析出超长脏值后在入库时 422）
_MAX_NAME = 120
_MAX_META = 120
_MAX_REF = 1024

# 常见音频扩展名：用于判断一行「看起来像音源引用」而非纯歌名
_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".ape"}


@dataclass
class PlaylistEntry:
    """归一化歌单条目。``ref`` 为原始引用：http(s) 外链、本地文件名或相对路径；无音源时为 None。"""
    name: str
    artist: str | None = None
    album: str | None = None
    ref: str | None = None


def _clean(v: object, limit: int) -> str:
    return str(v or "").strip()[:limit]


def _clean_opt(v: object, limit: int) -> str | None:
    s = _clean(v, limit)
    return s or None


def _is_http(ref: str) -> bool:
    return ref.startswith(("http://", "https://"))


def _looks_like_ref(line: str) -> bool:
    """一行是否更像「音源引用」而非纯歌名：外链、带音频扩展名、或含路径分隔符。"""
    if _is_http(line):
        return True
    if any(line.lower().endswith(ext) for ext in _AUDIO_EXTS):
        return True
    return "/" in line or "\\" in line


def _split_artist_title(meta: str) -> tuple[str | None, str]:
    """把 ``歌手 - 歌名`` 拆成 (歌手, 歌名)；无分隔符时整段视为歌名。"""
    if " - " in meta:
        artist, _, title = meta.partition(" - ")
        return _clean_opt(artist, _MAX_META), _clean(title, _MAX_NAME)
    return None, _clean(meta, _MAX_NAME)


def _name_from_ref(ref: str) -> str:
    """从路径/外链尾段推断歌名（去扩展名），兼容正/反斜杠。"""
    tail = ref.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    tail = re.sub(r"\.(mp3|wav|ogg|flac|m4a|aac|wma|ape)$", "", tail, flags=re.I)
    return _clean(tail, _MAX_NAME)


# ---------- 各格式解析 ----------

def _parse_m3u(text: str) -> list[PlaylistEntry]:
    """M3U/M3U8：``#EXTINF`` 提供歌手/歌名，其后首个非注释行提供引用。"""
    out: list[PlaylistEntry] = []
    artist: str | None = None
    title = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF:"):
            meta = line.split(",", 1)[1] if "," in line else ""
            artist, title = _split_artist_title(meta)
            continue
        if line.startswith("#"):
            continue
        # 引用行：优先用 EXTINF 的歌名，缺省则从引用尾段推断
        ref = _clean(line, _MAX_REF)
        name = title or _name_from_ref(ref)
        if name:
            out.append(PlaylistEntry(name=name, artist=artist, album=None, ref=ref))
        artist, title = None, ""
    return out


def _parse_txt(text: str) -> list[PlaylistEntry]:
    """TXT：一行一条；含路径分隔符/外链的行取为引用，其余视为纯歌名（无音源）。"""
    out: list[PlaylistEntry] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if _looks_like_ref(line):
            name = _name_from_ref(line)
            if name:
                out.append(PlaylistEntry(name=name, ref=_clean(line, _MAX_REF)))
            continue
        artist, title = _split_artist_title(line)
        if title:
            out.append(PlaylistEntry(name=title, artist=artist))
    return out


def _parse_csv(text: str) -> list[PlaylistEntry]:
    """CSV：识别表头则按列名取列，否则按「名称,歌手,专辑,链接」固定列序。"""
    rows = list(csv.reader(StringIO(text)))
    rows = [r for r in rows if any((c or "").strip() for c in r)]
    if not rows:
        return []
    head = [(c or "").strip().lower() for c in rows[0]]
    known = {"name", "title", "artist", "singer", "album", "url", "ref", "path", "audio_path", "file"}
    out: list[PlaylistEntry] = []

    def pick(cells: list[str], keys: tuple[str, ...]) -> str | None:
        for k in keys:
            if k in head:
                i = head.index(k)
                if i < len(cells):
                    return cells[i]
        return None

    if known & set(head):
        for cells in rows[1:]:
            name = pick(cells, ("name", "title"))
            ref = pick(cells, ("url", "ref", "path", "audio_path", "file"))
            title = _clean(name, _MAX_NAME) or _name_from_ref(_clean(ref, _MAX_REF))
            if not title:
                continue
            out.append(PlaylistEntry(
                name=title,
                artist=_clean_opt(pick(cells, ("artist", "singer")), _MAX_META),
                album=_clean_opt(pick(cells, ("album",)), _MAX_META),
                ref=_clean_opt(ref, _MAX_REF)))
        return out

    for cells in rows:  # 无表头：名称,歌手,专辑,链接
        cells = [c.strip() for c in cells]
        name = _clean(cells[0] if cells else "", _MAX_NAME) or _name_from_ref(cells[3] if len(cells) > 3 else "")
        if not name:
            continue
        out.append(PlaylistEntry(
            name=name,
            artist=_clean_opt(cells[1] if len(cells) > 1 else "", _MAX_META),
            album=_clean_opt(cells[2] if len(cells) > 2 else "", _MAX_META),
            ref=_clean_opt(cells[3] if len(cells) > 3 else "", _MAX_REF)))
    return out


def _parse_json(text: str) -> list[PlaylistEntry]:
    """JSON：``[{...}]`` 或 ``{"tracks":[...]}``；键名做兼容映射。"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = data.get("tracks") or data.get("songs") or data.get("list") or []
    if not isinstance(data, list):
        return []
    out: list[PlaylistEntry] = []
    for it in data:
        if not isinstance(it, dict):
            continue
        ref = None
        for k in ("url", "ref", "path", "audio_path", "file", "src"):
            if it.get(k):
                ref = _clean(it[k], _MAX_REF)
                break
        name = None
        for k in ("name", "title", "song", "filename"):
            if it.get(k):
                name = _clean(it[k], _MAX_NAME)
                break
        if not name and ref:
            name = _name_from_ref(ref)
        if not name:
            continue
        artist = None
        for k in ("artist", "singer", "singername"):
            if it.get(k):
                artist = _clean(it[k], _MAX_META)
                break
        album = _clean_opt(it.get("album") or it.get("album_name"), _MAX_META)
        out.append(PlaylistEntry(name=name, artist=artist, album=album, ref=ref))
    return out


def _detect_ext(content: str, filename: str | None) -> str:
    """按扩展名分派；无扩展名时按内容嗅探（JSON/M3U/CSV 优先，其余落 TXT）。"""
    if filename:
        suffix = PureWindowsPath(PurePosixPath(filename).name).suffix.lower()
        if suffix in (".m3u", ".m3u8", ".txt", ".csv", ".json"):
            return suffix
    s = content.lstrip()
    if s.startswith(("[", "{")):
        return ".json"
    if s.upper().startswith("#EXTM3U") or "#EXTINF" in content.upper():
        return ".m3u"
    first = next((ln for ln in content.splitlines() if ln.strip()), "")
    if "," in first and re.search(r"[A-Za-z]", first):
        return ".csv"
    return ".txt"


def parse_playlist(content: str, filename: str | None = None) -> list[PlaylistEntry]:
    """解析歌单文本为归一化条目列表（保持原顺序，去除相邻重复）。

    Args:
        content: 歌单文件全文。
        filename: 原始文件名（用于按扩展名分派解析器）；可为 None → 按内容嗅探。
    """
    text = (content or "").replace("\ufeff", "")          # 去 BOM，避免首行键/注释识别失败
    if not text.strip():
        return []
    ext = _detect_ext(text, filename)
    if ext == ".m3u":
        entries = _parse_m3u(text)
    elif ext == ".csv":
        entries = _parse_csv(text)
    elif ext == ".json":
        entries = _parse_json(text)
    else:
        entries = _parse_txt(text)

    deduped: list[PlaylistEntry] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    for e in entries:
        key = (e.name, e.artist, e.ref)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(e)
    return deduped