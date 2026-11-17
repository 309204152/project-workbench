"""本机凭据加密：用 Windows DPAPI 保护「记住的密码」。

DPAPI（CryptProtectData）的密钥由操作系统按「当前用户 + 当前电脑」派生，
加密结果拷到别的电脑或别的 Windows 账户上都解不开，因此比明文安全。
非 Windows 或调用失败时返回空串，调用方据此放弃保存密码。
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import sys

_PREFIX = "dpapi:"


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _to_blob(data: bytes) -> _DataBlob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _from_blob(blob: _DataBlob) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        try:
            ctypes.windll.kernel32.LocalFree(blob.pbData)
        except Exception:
            pass


def available() -> bool:
    return sys.platform == "win32"


def protect(text: str) -> str:
    """加密字符串，返回可直接写入 json 的文本；失败返回空串。"""
    if not text or not available():
        return ""
    try:
        crypt32 = ctypes.windll.crypt32
        blob_in = _to_blob(text.encode("utf-8"))
        blob_out = _DataBlob()
        ok = crypt32.CryptProtectData(
            ctypes.byref(blob_in), "pm-credential", None, None, None, 0,
            ctypes.byref(blob_out),
        )
        if not ok:
            return ""
        raw = _from_blob(blob_out)
        return _PREFIX + base64.b64encode(raw).decode("ascii")
    except Exception:
        return ""


def unprotect(token: str) -> str:
    """解密 protect() 的返回值；失败返回空串。"""
    if not token or not available() or not token.startswith(_PREFIX):
        return ""
    try:
        raw = base64.b64decode(token[len(_PREFIX):])
        crypt32 = ctypes.windll.crypt32
        blob_in = _to_blob(raw)
        blob_out = _DataBlob()
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out),
        )
        if not ok:
            return ""
        return _from_blob(blob_out).decode("utf-8", "ignore")
    except Exception:
        return ""
