"""Provider credential storage.

The project owner chose **Windows Credential Manager** for provider API keys.
Keys are never written to the repository, to config files, or to logs.

Non-Windows development falls back to an explicit, opt-in DPAPI-style file store
only when ``AEGIS_ALLOW_FILE_KEY`` is set; otherwise the store is unavailable and
the gateway fails closed.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Protocol

_CRED_TYPE_GENERIC = 0x01
_CRED_PERSIST_LOCAL_MACHINE = 0x02


class CredentialError(Exception):
    """A provider credential could not be read, written or removed."""


class CredentialStore(Protocol):
    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...

    def delete(self, name: str) -> None: ...


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class WindowsCredentialStore:
    """Thin wrapper over the Win32 Credential Manager (generic credentials)."""

    def __init__(self) -> None:
        if sys.platform != "win32":  # pragma: no cover - Windows is the target
            raise CredentialError("Windows Credential Manager is only available on Windows")
        self._advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        self._advapi.CredReadW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(_CREDENTIAL)),
        ]
        self._advapi.CredReadW.restype = wintypes.BOOL
        self._advapi.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIAL), wintypes.DWORD]
        self._advapi.CredWriteW.restype = wintypes.BOOL
        self._advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._advapi.CredDeleteW.restype = wintypes.BOOL
        self._advapi.CredFree.argtypes = [ctypes.c_void_p]

    def get(self, name: str) -> str | None:
        cred_ptr = ctypes.POINTER(_CREDENTIAL)()
        ok = self._advapi.CredReadW(name, _CRED_TYPE_GENERIC, 0, ctypes.byref(cred_ptr))
        if not ok:
            error = ctypes.get_last_error()
            if error == 1168:  # ERROR_NOT_FOUND
                return None
            raise CredentialError(f"CredReadW failed (winerror {error})")
        try:
            cred = cred_ptr.contents
            blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            # CredentialWrite stores UTF-16LE bytes.
            return blob.decode("utf-16-le")
        except (UnicodeDecodeError, ValueError) as exc:
            raise CredentialError("Stored credential is malformed") from exc
        finally:
            self._advapi.CredFree(cred_ptr)

    def set(self, name: str, value: str) -> None:
        blob = value.encode("utf-16-le")
        if len(blob) > 5120:
            raise CredentialError("Credential exceeds Windows Credential Manager size limit")
        buffer = ctypes.create_string_buffer(blob, len(blob))
        credential = _CREDENTIAL()
        credential.Type = _CRED_TYPE_GENERIC
        credential.TargetName = name
        credential.CredentialBlobSize = len(blob)
        credential.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))
        credential.Persist = _CRED_PERSIST_LOCAL_MACHINE
        credential.UserName = "aegis"
        ok = self._advapi.CredWriteW(ctypes.byref(credential), 0)
        if not ok:
            raise CredentialError(f"CredWriteW failed (winerror {ctypes.get_last_error()})")

    def delete(self, name: str) -> None:
        ok = self._advapi.CredDeleteW(name, _CRED_TYPE_GENERIC, 0)
        if not ok:
            error = ctypes.get_last_error()
            if error == 1168:  # ERROR_NOT_FOUND - already gone
                return
            raise CredentialError(f"CredDeleteW failed (winerror {error})")


class InMemoryCredentialStore:
    """Test/dev double. Never used in production paths."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self._data.get(name)

    def set(self, name: str, value: str) -> None:
        self._data[name] = value

    def delete(self, name: str) -> None:
        self._data.pop(name, None)


def default_credential_store() -> CredentialStore:
    """Return the platform-appropriate store, failing closed off-Windows.

    Non-Windows hosts must inject a store explicitly (tests use
    :class:`InMemoryCredentialStore`); there is no silent plaintext fallback.
    """
    if sys.platform == "win32":
        return WindowsCredentialStore()
    raise CredentialError(
        "No secure credential store is available on this platform. "
        "Provider credentials require Windows Credential Manager."
    )
