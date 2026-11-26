"""酷狗上游客户端（纯 Python 标准库）：设备指纹 + MD5 签名 + 请求封装 + 账号相关接口。

为什么在 Python 里复刻而非引入 Node 边车（参考实现 folia 用 KuGouMusicApi）：
- 上游接口是普通 HTTP，鉴权靠【参数签名】而非 TLS 指纹，签名算法均为 MD5 拼接盐值，
  标准库 hashlib/urllib 足以复刻，无需 AES（register_dev 与本项目无关，dfid='-' 即可用）；
- 本服务已是 FastAPI 单体，引入 Node 侧车会额外引入进程编排、跨进程 IPC 与打包复杂度，
  与「零新增运行时依赖」的约束相悖。

边界：本模块【不依赖 FastAPI】；错误统一抛 :class:`KugouError`，由路由层转 HTTP 语义。
签名/端点集中在本文件单点维护，规避上游改版时多点散修。
"""
from __future__ import annotations

import hashlib
import json
import base64
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

# ---------- 常量（对齐 KuGouMusicApi util/config.json + helper.js） ----------
APPID = 1005                 # 标准版 appid
CLIENTVER = 20489            # 标准版 clientver
SRCAPPID = 2919
WEB_SALT = "NVPh5oo715z5DIWAeQlhMDsWXXQV4hwt"
ANDROID_SALT = "OIlwieks28dk2k092lksi2UIkp"
UA = "Android15-1070-11083-46-0-DiscoveryDRADProtocol-wifi"

LOGIN_BASE = "https://login-user.kugou.com"
GATEWAY_BASE = "https://gateway.kugou.com"
KRCS_BASE = "https://krcs.kugou.com"          # 歌词检索/下载（公开接口，无需签名）

# 歌词接口固定头（对齐参考实现 kugou-api.js 的 KUGOU_HEADERS：缺 Referer 会被拒）
_LYRIC_HEADERS = {
    "Referer": "https://www.kugou.com/",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
}

# 固定头（复刻 request.js；缺失会导致部分接口拒绝）
_FIXED_HEADERS = {
    "User-Agent": UA,
    "kg-rc": "1",
    "kg-thash": "5d816a0",
    "kg-rec": "1",
    "kg-rf": "B9EDA08A64250DEFFBCADDEE00F8F25F",
}

_TIMEOUT = 15.0
_MAX_BODY = 4 * 1024 * 1024          # 单次响应上限，防御异常大包


class KugouError(Exception):
    """上游调用失败（网络/解析/业务拒绝）。路由层据此返回 502。"""


def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


# ---------- 封面 ----------
def _cover_url(it: dict[str, Any], albuminfo: dict[str, Any] | None = None) -> str:
    """从上游条目里取封面地址，统一成可直接 <img src> 的绝对 URL。

    上游字段分散且会随版本漂移（实测优先 ``trans_param.union_cover``），这里按可靠度排序兜底。
    ``{size}`` 是上游的尺寸占位符（如 240 像素），不替换会得到 404。
    """
    candidates: list[Any] = []
    trans = it.get("trans_param")
    if isinstance(trans, dict):
        candidates.append(trans.get("union_cover"))
    candidates.extend([
        it.get("album_img"), it.get("album_cover"), it.get("sizable_cover"),
        it.get("img"), it.get("pic"), it.get("cover"),
    ])
    info = albuminfo if isinstance(albuminfo, dict) else it.get("albuminfo")
    if isinstance(info, dict):
        candidates.extend([info.get("img"), info.get("cover"), info.get("sizable_cover")])
    for raw in candidates:
        if not isinstance(raw, str) or not raw.strip():
            continue
        url = raw.strip().replace("{size}", "240")
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http://"):
            url = "https://" + url[len("http://"):]
        return url
    return ""


# ---------- 设备指纹（本地生成一次，随账号持久化复用，保证同一设备视角） ----------
def new_device() -> dict[str, Any]:
    """生成一套设备 cookie。dfid='-' 可用（探测已验证，无需 register_dev/AES）。"""
    guid = md5(str(uuid.uuid4()))
    mid = str(int(md5(guid), 16))          # mid = 十进制(md5(guid))
    dev = "".join(secrets.choice("1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(10))
    return {"dfid": "-", "guid": guid, "mid": mid, "dev": dev, "mac": "02:00:00:00:00:00"}


# ---------- 签名 ----------
def _val(v: Any) -> str:
    """值转字符串：对象先 JSON.stringify（对齐 helper.js 模板串语义）。"""
    if isinstance(v, (dict, list)):
        return json.dumps(v, separators=(",", ":"), ensure_ascii=False)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def sign_web(params: dict[str, Any], data: str = "") -> str:
    """web 签名：md5(salt + Σ(排序后 k=v) + body + salt)。"""
    pstr = "".join(f"{k}={_val(v)}" for k, v in sorted(params.items()))
    return md5(WEB_SALT + pstr + (data or "") + WEB_SALT)


def sign_android(params: dict[str, Any], data: str = "") -> str:
    """android（标准版）签名：同式，盐值不同。"""
    pstr = "".join(f"{k}={_val(params[k])}" for k in sorted(params.keys()))
    return md5(ANDROID_SALT + pstr + (data or "") + ANDROID_SALT)


def url_sign_key(hash_: str, mid: str, userid: str) -> str:
    """播放地址接口的 key（该接口 notSign=true，仅此 key，不参与 signature）。"""
    return md5(hash_ + "57ae12eb6890223e355ccfcb74edf70d" + str(APPID) + mid + str(userid))


# ---------- 响应判定 ----------
def _success(payload: Any) -> bool:
    """账号/业务接口成功判定：status!=0 且 error_code==0 且带 data。"""
    if not isinstance(payload, dict):
        return False
    if payload.get("status") in (0, "0"):
        return False
    ec = payload.get("error_code")
    if ec not in (None, 0, "0"):
        return False
    return "data" in payload


def qr_state(status: Any) -> str:
    """二维码 data.status → 归一化状态（0 过期 / 1 等待 / 2 待确认 / 4 成功）。

    缺字段（None/""）按「等待」处理：避免上游偶发缺字段被误判为过期而让前端频繁重取二维码。
    """
    try:
        code = int(status)
    except (TypeError, ValueError):
        code = 1
    return {0: "expired", 1: "waiting", 2: "scanned", 4: "confirmed"}.get(code, "waiting")


def decode_lyric(content: Any) -> str | None:
    """歌词 content（base64 文本）→ LRC 全文；无有效歌词返回 None。

    base64 解码失败或解出的内容不含时间标签/中文时回退原文（对齐参考实现 decodeKugouLyricContent）；
    最终无 ``[`` 时间标签视为无歌词——纯音乐与检索失败都走这条路径，前端回退律动占位。
    """
    raw = str(content or "").strip()
    if not raw:
        return None
    text = raw
    try:
        decoded = base64.b64decode(raw).decode("utf-8", errors="ignore").lstrip("\ufeff")
        if decoded and ("[" in decoded or re.search(r"[\u4e00-\u9fa5]", decoded)):
            text = decoded
    except ValueError:                    # binascii.Error 亦为 ValueError 子类
        text = raw
    return text if "[" in text else None


class KugouClient:
    """酷狗账号客户端。device 为持久化设备字典；token/userid 登录后由调用方注入。"""

    def __init__(self, device: dict[str, Any] | None = None,
                 token: str = "", userid: str | int = 0):
        self.device = device or new_device()
        self.token = token or ""
        self.userid = userid or 0

    # ---- 请求封装（复刻 request.js 默认行为） ----
    def _request(self, base: str, path: str, method: str, *,
                 module_params: dict[str, Any] | None = None,
                 module_data: Any = None,
                 encrypt: str = "android",
                 extra_headers: dict[str, str] | None = None) -> Any:
        ts = int(time.time())
        mid = str(self.device.get("mid") or "")
        dfid = str(self.device.get("dfid") or "-")
        params: dict[str, Any] = {
            "dfid": dfid, "mid": mid, "uuid": "-",
            "appid": APPID, "clientver": CLIENTVER, "clienttime": ts,
        }
        if self.token:
            params["token"] = self.token
        if self.userid and str(self.userid) != "0":
            params["userid"] = self.userid
        params.update(module_params or {})      # 模块参数覆盖默认

        if module_data is None:
            data_str = ""
        elif isinstance(module_data, (dict, list)):
            data_str = json.dumps(module_data, separators=(",", ":"), ensure_ascii=False)
        else:
            data_str = str(module_data)

        params["signature"] = (sign_web(params, data_str) if encrypt == "web"
                               else sign_android(params, data_str))

        headers = dict(_FIXED_HEADERS)
        headers.update({"dfid": dfid, "clienttime": str(ts), "mid": mid})
        if extra_headers:
            headers.update(extra_headers)

        url = f"{base}{path}?{urllib.parse.urlencode(params)}"
        body = None
        req = None
        if method.upper() == "POST":
            body = data_str.encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                raw = resp.read(_MAX_BODY)
        except urllib.error.HTTPError as exc:
            raise KugouError(f"酷狗接口返回 {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise KugouError(f"酷狗接口不可达：{exc.reason}") from exc
        except TimeoutError as exc:
            raise KugouError("酷狗接口超时") from exc
        try:
            return json.loads(raw.decode("utf-8", errors="ignore"))
        except json.JSONDecodeError as exc:
            raise KugouError("酷狗接口返回内容无法解析") from exc

    def _request_ok(self, *args: Any, **kw: Any) -> dict[str, Any]:
        """带业务判定的请求：失败抛 KugouError（附上游 error_code，便于定位「未登录」等）。"""
        payload = self._request(*args, **kw)
        if not _success(payload):
            code = payload.get("error_code") if isinstance(payload, dict) else None
            raise KugouError(f"酷狗接口业务失败{'' if code is None else f'（error_code={code}）'}")
        return payload.get("data") or {}

    # ---- 1) 二维码 key ----
    def qrcode(self) -> dict[str, Any]:
        """取登录二维码：返回 {key, image, url}。image 为上游给的 base64 PNG（无需 QR 库）。"""
        params = {
            "appid": 1001, "type": 1, "plat": 4,
            "qrcode_txt": f"https://h5.kugou.com/apps/loginQRCode/html/index.html?appid={APPID}&",
            "srcappid": SRCAPPID,
        }
        payload = self._request(LOGIN_BASE, "/v2/qrcode", "GET",
                                module_params=params, encrypt="web")
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict) or not data.get("qrcode"):
            raise KugouError("酷狗二维码获取失败")
        return {"key": str(data["qrcode"]),
                "image": str(data.get("qrcode_img") or ""),
                "url": str(data.get("qrcode_txt") or "")}

    # ---- 2) 二维码状态 ----
    def check_qrcode(self, key: str) -> dict[str, Any]:
        """轮询扫码状态。state：0 过期 / 1 等待 / 2 待确认 / 4 成功（附 token、userid）。"""
        params = {"plat": 4, "appid": APPID, "srcappid": SRCAPPID,
                  "qrcode": key, "dev": str(self.device.get("dev") or "")}
        payload = self._request(LOGIN_BASE, "/v2/get_userinfo_qrcode", "GET",
                                module_params=params, encrypt="web")
        data = payload.get("data") if isinstance(payload, dict) else {}
        status = (data or {}).get("status")
        state = qr_state(status)
        out: dict[str, Any] = {"state": state}
        if state == "confirmed":
            out["token"] = str(data.get("token") or "")
            out["userid"] = str(data.get("userid") or "")
        return out

    # ---- 3) 账号歌单 ----
    def playlists(self, page: int = 1, pagesize: int = 30) -> list[dict[str, Any]]:
        data = self._request_ok(
            GATEWAY_BASE, "/v7/get_all_list", "POST",
            module_data={"userid": self.userid, "token": self.token, "total_ver": 979,
                         "type": 2, "page": page, "pagesize": pagesize},
            extra_headers={"x-router": "cloudlist.service.kugou.com"})
        out: list[dict[str, Any]] = []
        for it in (data.get("info") or []):
            if not isinstance(it, dict):
                continue
            lid = it.get("listid") or it.get("global_collection_id") or it.get("specialid")
            if lid is None:
                continue
            # 字段名实测：数量为 count / m_count（无 songcount），创建人为 list_create_username
            count = it.get("count") or it.get("songcount") or it.get("song_count") or it.get("m_count") or 0
            out.append({
                "id": str(lid),
                "name": str(it.get("name") or it.get("listname") or "未命名歌单"),
                "cover": str(it.get("pic") or it.get("cover") or ""),
                "song_count": int(count or 0),
                "creator": str(it.get("list_create_username") or it.get("nickname") or ""),
            })
        return out

    # ---- 4) 歌单歌曲 ----
    def playlist_songs(self, listid: str, page: int = 1, pagesize: int = 300) -> list[dict[str, Any]]:
        data = self._request_ok(
            GATEWAY_BASE, "/v4/get_list_all_file_v3", "POST",
            module_data={"listid": listid, "userid": str(self.userid), "type": 0,
                         "page": page, "pagesize": pagesize,
                         "area_code": 1, "allplatform": 1, "show_cover": 1,
                         "token": self.token or "0"},
            extra_headers={"x-router": "cloudlist.service.kugou.com"})
        out: list[dict[str, Any]] = []
        for it in (data.get("info") or []):
            if not isinstance(it, dict):
                continue
            out.append(self._song_meta(it))
        return out

    @staticmethod
    def _song_meta(it: dict[str, Any]) -> dict[str, Any]:
        """歌单条目 → 归一化元数据。

        字段名以【实测】上游为准（与旧文档/探测脚本不一致，集中在此单点适配）：
        - 歌名：``name``（形如「歌手 - 歌名.mp3」），需去扩展名再拆分隔符；
        - 歌手：``singerinfo`` 数组（最可靠），回退 ``singername``；
        - 专辑：``albuminfo.album_name`` / ``albuminfo.name``；
        - 时长：``timelen`` 为【毫秒】，转秒；回退 ``duration``（按秒）；
        - 可用标识：``hash``（播放地址要用）与 ``mixsongid``（即 album_audio_id，raw 中 audio_id 恒为 0）。
        """
        filename = str(it.get("filename") or it.get("name") or "").strip()
        base = re.sub(r"\.(mp3|flac|ogg|m4a|wav|ape|aac)$", "", filename, flags=re.I)
        name = base
        # 歌手优先取结构化 singerinfo
        artist = ""
        singers = it.get("singerinfo")
        if isinstance(singers, list):
            names = [str(s.get("name") or "").strip() for s in singers if isinstance(s, dict)]
            artist = "、".join([n for n in names if n])
        if not artist:
            artist = str(it.get("singername") or it.get("singer_name") or "").strip()
        if " - " in base:
            head, _, tail = base.partition(" - ")
            if tail.strip():
                artist = artist or head.strip()
                name = tail.strip()
        album_name = ""
        albuminfo = it.get("albuminfo")
        if isinstance(albuminfo, dict):
            album_name = str(albuminfo.get("album_name") or albuminfo.get("name") or "").strip()
        if not album_name:
            album_name = str(it.get("album_name") or "").strip()
        # 封面：上游字段很分散（trans_param.union_cover 最稳，其余为历史字段），统一收敛在此。
        # 为什么必须取：前端歌单/队列此前只有文字封面，用户实测反馈「专辑封面没有获取到」。
        cover = _cover_url(it, albuminfo)
        # 时长：timelen 为毫秒
        if it.get("timelen"):
            try:
                duration = int(it["timelen"]) // 1000
            except (TypeError, ValueError):
                duration = 0
        else:
            try:
                duration = int(it.get("duration") or 0)
            except (TypeError, ValueError):
                duration = 0
        hash_ = str(it.get("hash") or it.get("320hash") or it.get("hash_128") or "")
        # album_audio_id 用 mixsongid（raw 的 audio_id 恒为 0，不可用）
        audio_id = it.get("mixsongid") or it.get("audio_id") or it.get("album_audio_id")
        return {
            "name": name or filename or "未知曲目",
            "artist": artist or None,
            "album": album_name or None,
            "cover": cover or None,
            "duration": duration,
            "hash": hash_,
            "audio_id": str(audio_id) if audio_id else "",
        }

    # ---- 5) 播放地址（免签名，仅 key） ----
    def song_url(self, hash_: str, audio_id: str = "", quality: int = 128) -> str | None:
        """解析播放地址直链；无可用地址（VIP/加密音源）返回 None。

        实测必需参数：缺 ``pidversion`` 上游报 "illegal pid or pidversion"、缺 ``behavior`` 报
        "illegal behavior"（status==0 且无 url）——两个都必须带，否则对任何曲目都取不到直链。
        """
        if not hash_:
            return None
        params = {
            "hash": hash_, "album_audio_id": audio_id or "",
            "quality": quality, "pid": 2, "cmd": 26,
            "pidversion": 3001, "behavior": "play", "area_code": 1,
            "key": url_sign_key(hash_, str(self.device.get("mid") or ""), str(self.userid)),
        }
        payload = self._request(GATEWAY_BASE, "/v5/url", "GET",
                                module_params=params,
                                extra_headers={"x-router": "trackercdn.kugou.com"})
        if not isinstance(payload, dict):
            return None
        for key in ("url", "backupUrl", "backup_url"):
            val = payload.get(key)
            if isinstance(val, list) and val:
                return str(val[0])
            if isinstance(val, str) and val:
                return val
        data = payload.get("data")
        if isinstance(data, dict):
            for key in ("url", "backupUrl"):
                val = data.get(key)
                if isinstance(val, list) and val:
                    return str(val[0])
                if isinstance(val, str) and val:
                    return val
        return None

    # ---- 5b) 歌词（公开接口，无需签名；失败抛 KugouError，由调用方降级为 None） ----
    def _request_plain(self, url: str) -> Any:
        """无签名 GET（歌词等公开接口）：仅需 UA / Referer，不带账号参数与 signature。"""
        req = urllib.request.Request(url, headers=_LYRIC_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                raw = resp.read(_MAX_BODY)
        except urllib.error.HTTPError as exc:
            raise KugouError(f"酷狗歌词接口返回 {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise KugouError(f"酷狗歌词接口不可达：{exc.reason}") from exc
        try:
            return json.loads(raw.decode("utf-8", errors="ignore"))
        except json.JSONDecodeError as exc:
            raise KugouError("酷狗歌词接口返回内容无法解析") from exc

    def lyric(self, hash_: str, audio_id: str = "", duration: int = 0) -> str | None:
        """取歌词 LRC 全文：krcs 检索候选 → 下载 content(base64) 解码。无歌词返回 None。

        端点/参数对齐参考实现 kugou-api.js（``krcs.kugou.com/search`` + ``/download``）：
        用 hash + album_audio_id 定位候选，再按 candidate 的 id/accesskey 下载 LRC。
        """
        if not hash_:
            return None
        search = {"ver": 1, "man": "yes", "client": "pc", "keyword": "",
                  "duration": max(0, int(duration or 0)), "hash": hash_}
        if audio_id:
            search["album_audio_id"] = audio_id
        payload = self._request_plain(f"{KRCS_BASE}/search?{urllib.parse.urlencode(search)}")
        candidates = payload.get("candidates") if isinstance(payload, dict) else None
        candidate = candidates[0] if isinstance(candidates, list) and candidates else None
        if not isinstance(candidate, dict) or not candidate.get("id"):
            return None
        download = {"ver": 1, "client": "pc", "fmt": "lrc", "charset": "utf8",
                    "id": str(candidate["id"]), "accesskey": str(candidate.get("accesskey") or "")}
        payload = self._request_plain(f"{KRCS_BASE}/download?{urllib.parse.urlencode(download)}")
        content = payload.get("content") if isinstance(payload, dict) else None
        return decode_lyric(content)

    # ---- 6) 账号资料（best-effort：缺 RSA `p` 可能被拒，则静默返回空，不影响主链路） ----
    def profile(self) -> dict[str, Any]:
        """读取昵称/头像。失败或字段缺失一律返回空 dict（由调用方降级为「仅登录态」）。"""
        try:
            data = self._request_ok(
                GATEWAY_BASE, "/v3/get_my_info", "POST",
                module_data={"visit_time": int(time.time()), "usertype": 1, "userid": self.userid},
                extra_headers={"x-router": "usercenter.kugou.com"})
        except KugouError:
            return {}
        if not isinstance(data, dict):
            return {}
        return {"nickname": str(data.get("nickname") or ""),
                "avatar": str(data.get("pic") or data.get("avatar") or "")}
