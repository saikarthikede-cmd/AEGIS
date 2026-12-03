"""Windows DPAPI wrapper.

The master key is protected with CryptProtectData under the current Windows
user account, so a copied data directory cannot be decrypted by another user or
on another machine. This module is Windows-only by design; non-Windows hosts
must explicitly opt into a file-backed development keyring.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

if sys.platform != "win32":  # pragma: no cover - exercised on Linux CI only
    raise ImportError("DPAPI is only available on Windows")

_CRYPTPROTECT_UI_FORBIDDEN = 0x01
_ENTROPY = b"aegis:dpapi:v1:master-key"


class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


class DpapiError(Exception):
    """Raised when DPAPI protection or unprotection fails."""


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    wintypes.LPCWSTR,
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
_crypt32.CryptProtectData.restype = wintypes.BOOL

_crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
_crypt32.CryptUnprotectData.restype = wintypes.BOOL

_kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
_kernel32.LocalFree.restype = wintypes.HLOCAL


def _to_blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, max(len(data), 1))
    blob = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _from_blob(blob: DATA_BLOB) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        _kernel32.LocalFree(ctypes.cast(blob.pbData, wintypes.HLOCAL))


def protect(data: bytes, *, description: str = "AEGIS secret") -> bytes:
    """Encrypt ``data`` for the current Windows user."""
    data_in, _buffer = _to_blob(data)
    entropy_in, _entropy_buffer = _to_blob(_ENTROPY)
    data_out = DATA_BLOB()
    ok = _crypt32.CryptProtectData(
        ctypes.byref(data_in),
        description,
        ctypes.byref(entropy_in),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise DpapiError(f"CryptProtectData failed (winerror {ctypes.get_last_error()})")
    return _from_blob(data_out)


def unprotect(blob: bytes) -> bytes:
    """Decrypt a blob produced by :func:`protect` for the current user."""
    data_in, _buffer = _to_blob(blob)
    entropy_in, _entropy_buffer = _to_blob(_ENTROPY)
    data_out = DATA_BLOB()
    description = wintypes.LPWSTR()
    ok = _crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        ctypes.byref(description),
        ctypes.byref(entropy_in),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if description:
        _kernel32.LocalFree(ctypes.cast(description, wintypes.HLOCAL))
    if not ok:
        raise DpapiError(f"CryptUnprotectData failed (winerror {ctypes.get_last_error()})")
    return _from_blob(data_out)
