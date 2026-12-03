"""Master key and local API token management.

Secrets live under ``<data_dir>/secrets``. On Windows the master key is wrapped
with DPAPI. On other platforms a plaintext-key fallback exists **only** when
explicitly enabled for development, and it is reported as a security event.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import sys
import tempfile
from pathlib import Path

from app.encrypted_storage.crypto import KEY_LEN

MASTER_KEY_FILE = "master.key.dpapi"
API_TOKEN_FILE = "api_token.dpapi"
_DEV_FALLBACK_KEY_FILE = "master.key.dev"


class KeyringError(Exception):
    """A required local secret could not be loaded or created."""


def _atomic_write(path: Path, data: bytes, *, private: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if private and os.name == "posix":
            os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


class Keyring:
    """Loads or creates the per-installation master key and API token."""

    def __init__(self, secrets_dir: Path, *, allow_file_fallback: bool = False) -> None:
        self._dir = secrets_dir
        self._allow_file_fallback = allow_file_fallback
        self._master_key: bytes | None = None

    # -- master key -----------------------------------------------------
    def master_key(self) -> bytes:
        if self._master_key is None:
            self._master_key = self._load_or_create_master_key()
        return self._master_key

    def _load_or_create_master_key(self) -> bytes:
        if sys.platform == "win32":
            from app.encrypted_storage import dpapi

            path = self._dir / MASTER_KEY_FILE
            if path.exists():
                try:
                    key = dpapi.unprotect(path.read_bytes())
                except Exception as exc:  # noqa: BLE001 - normalise to KeyringError
                    raise KeyringError(
                        "Master key exists but cannot be decrypted for this user"
                    ) from exc
                if len(key) != KEY_LEN:
                    raise KeyringError("Master key has an invalid length")
                return key

            key = os.urandom(KEY_LEN)
            _atomic_write(path, dpapi.protect(key, description="AEGIS master key"))
            return key

        # Non-Windows: development only.
        if not self._allow_file_fallback:
            raise KeyringError(
                "DPAPI is unavailable on this platform. Set AEGIS_ALLOW_FILE_KEY=1 "
                "for development only."
            )
        path = self._dir / _DEV_FALLBACK_KEY_FILE
        if path.exists():
            key = path.read_bytes()
            if len(key) != KEY_LEN:
                raise KeyringError("Development master key has an invalid length")
            return key
        key = os.urandom(KEY_LEN)
        _atomic_write(path, key)
        return key

    # -- API token ------------------------------------------------------
    def api_token(self) -> str:
        """Return the local API bearer token, creating it on first use."""
        if sys.platform == "win32":
            from app.encrypted_storage import dpapi

            path = self._dir / API_TOKEN_FILE
            if path.exists():
                try:
                    return dpapi.unprotect(path.read_bytes()).decode("ascii")
                except Exception as exc:  # noqa: BLE001
                    raise KeyringError("API token cannot be decrypted for this user") from exc
            token = secrets.token_urlsafe(32)
            _atomic_write(path, dpapi.protect(token.encode("ascii"), description="AEGIS API token"))
            return token

        if not self._allow_file_fallback:
            raise KeyringError("Secure API token storage is unavailable on this platform")
        path = self._dir / "api_token.dev"
        if path.exists():
            return path.read_text(encoding="ascii").strip()
        token = secrets.token_urlsafe(32)
        _atomic_write(path, token.encode("ascii"))
        return token
