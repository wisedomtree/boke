"""凭据加密封装（DPAPI）：音乐账号 token / 设备 cookie 落库前加密，避免明文落盘。

为什么用 DPAPI 而非自造密钥文件：
- 本地个人应用，无需跨机迁移凭据；DPAPI 的密文与「当前 Windows 用户 + 本机」绑定，
  即使数据库被复制到别处也无法解密，安全边界高于「密钥文件 + 数据库同盘存放」；
- 纯标准库（ctypes 调 crypt32/kernel32），零 pip 依赖，与「不引入运行时依赖」的项目约束一致。

非 Windows（或 DPAPI 调用失败）回退 `plain:` + base64（仅编码、可逆），保持功能可用，
但打印 WARNING 提示凭据未真正加密。读写对称，解密失败一律视为无效凭据（触发重新扫码）。
"""
from __future__ import annotations

import base64
import ctypes
import logging
from ctypes import wintypes

logger = logging.getLogger("boke.secret")

_DPAPI_PREFIX = "dpapi:"
_PLAIN_PREFIX = "plain:"


class _DataBlob(ctypes.Structure):
    """Windows DATA_BLOB：DPAPI 入参/出参结构。"""
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _is_windows() -> bool:
    import sys
    return sys.platform == "win32"


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    """构造 DATA_BLOB，并返回底层缓冲引用（必须与 blob 同生共死，防被 GC 回收）。"""
    buf = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def _dpapi_protect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32           # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32         # type: ignore[attr-defined]
    blob_in, _buf = _blob(data)
    blob_out = _DataBlob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise OSError("CryptProtectData 失败")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32           # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32         # type: ignore[attr-defined]
    blob_in, _buf = _blob(data)
    blob_out = _DataBlob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise OSError("CryptUnprotectData 失败")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def seal(text: str) -> str:
    """明文 → 密文（带前缀标记算法）。空串返回空串（表示「无此字段」）。"""
    if not text:
        return ""
    raw = text.encode("utf-8")
    if _is_windows():
        try:
            return _DPAPI_PREFIX + base64.b64encode(_dpapi_protect(raw)).decode("ascii")
        except Exception as exc:  # noqa: BLE001 DPAPI 失败不阻断功能，降级为编码
            logger.warning("DPAPI 加密不可用，凭据降级为编码存储：%s", exc)
    else:
        logger.warning("非 Windows 平台，凭据以 plain 编码存储（未加密）")
    return _PLAIN_PREFIX + base64.b64encode(raw).decode("ascii")


def unseal(blob: str) -> str:
    """密文 → 明文。识别前缀；解密失败抛 ValueError（调用方视为无效凭据）。"""
    if not blob:
        return ""
    if blob.startswith(_DPAPI_PREFIX):
        if not _is_windows():
            raise ValueError("非 Windows 平台无法解密 dpapi 密文")
        try:
            return _dpapi_unprotect(base64.b64decode(blob[len(_DPAPI_PREFIX):])).decode("utf-8")
        except Exception as exc:  # noqa: BLE001
            raise ValueError("凭据解密失败（可能已换机/换用户）") from exc
    if blob.startswith(_PLAIN_PREFIX):
        try:
            return base64.b64decode(blob[len(_PLAIN_PREFIX):]).decode("utf-8")
        except Exception as exc:  # noqa: BLE001
            raise ValueError("凭据解码失败") from exc
    # 无前缀：兼容早期明文（不应出现，但避免直接崩）
    return blob
