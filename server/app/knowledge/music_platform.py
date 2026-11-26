"""平台公开歌单读取（E2）：按 provider 分派，**优先支持酷狗**公开歌单。

设计边界（与 `music_import.py` 一脉相承）：
- **纯读取、无登录态、零副作用**：只调用公开接口，不写库、不落盘、不解析音源直链；
- **只取元数据**：产出与本地歌单同构的 :class:`PlaylistEntry`，``ref`` 恒为 ``None``
  （公开接口不提供可用音源，且需尊重版权），音源由作者后续自行补充；
- **失败即抛** :class:`PlaylistFetchError`：知识层不依赖 FastAPI，由路由层统一转 502 并
  提示「可改用本地歌单文件导入」，从而把「网络不确定性」挡在业务层之外。

之所以只允许「解析 ID + 访问固定接口」而非「直接抓用户给的 URL」，既避免 SSRF，
也让上游接口地址集中一处，便于日后随平台改版单点修正。
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from .music_import import PlaylistEntry

# 酷狗移动端公开歌单接口：无需登录态，返回 JSON（with_res_tag=0 关闭 JSONP 包裹）
_KUGOU_API = "https://mobilecdn.kugou.com/api/v3/special/song"
_USER_AGENT = "Mozilla/5.0 (BokeMusic/1.0)"
_TIMEOUT = 8.0
_PAGE_SIZE = 100
_MAX_SONGS = 300
_MAX_PAGES = 5
_MAX_BODY = 2 * 1024 * 1024          # 单页响应体上限，防御异常大包

# 与 routers/music.py 的字段上限对齐，避免入库时被 422 拒绝
_MAX_NAME = 120
_MAX_META = 120


class PlaylistFetchError(Exception):
    """公开歌单读取失败（网络/格式/平台不支持）。路由层据此返回 502 与可读提示。"""


def detect_provider(raw: str) -> str | None:
    """识别歌单来源平台：目前仅 ``'kugou'``；无法识别返回 ``None``。

    判定依据：链接包含 ``kugou.com`` 域名，或本身就是纯数字歌单 ID。
    """
    s = (raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{3,}", s):        # 纯数字 → 视为酷狗 specialid
        return "kugou"
    if "kugou.com" in s.lower():
        return "kugou"
    return None


def extract_kugou_id(raw: str) -> str | None:
    """从酷狗分享链接或纯 ID 中提取歌单 specialid。

    兼容常见形态：``/special/single/<id>.html``、``/plist/list/<id>``、
    ``?specialid=<id>`` 以及纯数字 ID。
    """
    s = (raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{3,}", s):
        return s
    for pat in (r"/special/single/(\d+)", r"/plist/list/(\d+)", r"[?&]specialid=(\d+)"):
        m = re.search(pat, s, re.I)
        if m:
            return m.group(1)
    return None


def _kugou_page(special_id: str, page: int, timeout: float) -> dict:
    """拉取酷狗歌单第 page 页并返回 data 段；任何异常统一转 PlaylistFetchError。"""
    qs = urllib.parse.urlencode({
        "version": "9108", "specialid": special_id, "page": page,
        "pagesize": _PAGE_SIZE, "with_res_tag": "0",
    })
    req = urllib.request.Request(f"{_KUGOU_API}?{qs}", headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(_MAX_BODY)
    except urllib.error.HTTPError as exc:
        raise PlaylistFetchError(f"酷狗接口返回 {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise PlaylistFetchError(f"酷狗接口不可达：{exc.reason}") from exc
    except TimeoutError as exc:                       # 读超时与连接超时表现不同，单独兜底
        raise PlaylistFetchError("酷狗接口超时") from exc
    try:
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
    except json.JSONDecodeError as exc:
        raise PlaylistFetchError("酷狗接口返回内容无法解析") from exc
    if int(payload.get("status") or 0) != 1:
        raise PlaylistFetchError("酷狗歌单不存在或不可访问")
    return payload.get("data") or {}


def _kugou_entry(item: dict) -> PlaylistEntry | None:
    """单条酷狗歌曲 → PlaylistEntry。filename 常为「歌手 - 歌名」，需剥离前缀。"""
    if not isinstance(item, dict):
        return None
    filename = str(item.get("filename") or "").strip()
    artist = str(item.get("singername") or "").strip()
    name = filename
    if " - " in filename:
        head, _, tail = filename.partition(" - ")
        if tail.strip():                   # 仅在确能拆出歌名时才用拆解结果
            artist = head.strip() or artist
            name = tail.strip()
    name = name[:_MAX_NAME]
    if not name:
        return None
    return PlaylistEntry(
        name=name,
        artist=(artist[:_MAX_META] or None),
        album=(str(item.get("album_name") or "").strip()[:_MAX_META] or None),
        ref=None,                          # 公开接口不提供可用音源，仅取元数据
    )


def fetch_kugou_playlist(
    special_id: str, *, timeout: float = _TIMEOUT, max_songs: int = _MAX_SONGS,
) -> list[PlaylistEntry]:
    """分页读取酷狗公开歌单，去重后返回至多 max_songs 条元数据。"""
    out: list[PlaylistEntry] = []
    seen: set[tuple[str, str | None]] = set()
    page = 1
    while page <= _MAX_PAGES:
        data = _kugou_page(special_id, page, timeout)
        info = data.get("info") or []
        if not isinstance(info, list) or not info:
            break
        for item in info:
            entry = _kugou_entry(item)
            if entry is None:
                continue
            key = (entry.name, entry.artist)
            if key in seen:
                continue
            seen.add(key)
            out.append(entry)
            if len(out) >= max_songs:
                break
        if len(info) < _PAGE_SIZE or len(out) >= max_songs:
            break                          # 已到末页或已取满
        page += 1
    if not out:
        raise PlaylistFetchError("酷狗歌单为空或不存在")
    return out[:max_songs]


def fetch_public_playlist(
    raw: str, *, timeout: float = _TIMEOUT, max_songs: int = _MAX_SONGS,
) -> tuple[str, list[PlaylistEntry]]:
    """按 provider 分派读取公开歌单，返回 ``(provider, entries)``。

    仅支持酷狗：从链接提取 specialid 后访问固定接口（不接受任意 URL，规避 SSRF）。
    """
    provider = detect_provider(raw)
    if provider != "kugou":
        raise PlaylistFetchError("暂不支持该平台的公开歌单（当前优先支持酷狗）")
    special_id = extract_kugou_id(raw)
    if not special_id:
        raise PlaylistFetchError("无法从链接中解析出酷狗歌单 ID")
    return provider, fetch_kugou_playlist(special_id, timeout=timeout, max_songs=max_songs)