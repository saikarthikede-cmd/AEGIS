"""Encrypted blob storage with per-workspace key isolation.

Blob identifiers are hashed before use as file names, so caller-supplied IDs can
never escape the store directory. Each blob is authenticated with associated
data binding the workspace namespace and blob ID: a ciphertext copied from one
workspace to another fails to decrypt.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import tempfile
from pathlib import Path

from app.encrypted_storage.crypto import decrypt, derive_key, encrypt


class BlobStoreError(Exception):
    """Blob storage failure (missing, tampered, or unwritable)."""


class BlobNotFoundError(BlobStoreError):
    pass


# A workspace id is used as a single path segment under the blob root. It must
# never contain path separators or traversal sequences: on Windows both "/" and
# "\" separate components, so an unvalidated id such as "..\\..\\escape" escapes
# the store root. Ids are UUID strings in practice; this is the allowlist.
_SAFE_WORKSPACE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _safe_name(namespace: str, blob_id: str) -> str:
    digest = hashlib.sha256(f"{namespace}\x00{blob_id}".encode()).hexdigest()
    return digest


class WorkspaceBlobStore:
    """An encrypted store scoped to a single workspace."""

    def __init__(self, root: Path, master_key: bytes, workspace_id: str) -> None:
        if not workspace_id:
            raise ValueError("workspace_id is required")
        if not _SAFE_WORKSPACE_ID.fullmatch(workspace_id):
            raise ValueError("workspace_id contains unsupported characters")
        self._namespace = workspace_id
        self._key = derive_key(master_key, f"workspace:{workspace_id}")
        self._root = root / workspace_id
        self._aad_prefix = f"blob:{workspace_id}:".encode()

    def _path(self, blob_id: str) -> Path:
        name = _safe_name(self._namespace, blob_id)
        return self._root / name[:2] / f"{name}.bin"

    def put(self, blob_id: str, data: bytes) -> Path:
        path = self._path(blob_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        envelope = encrypt(self._key, data, aad=self._aad_prefix + blob_id.encode("utf-8"))
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp.")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(envelope)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
        return path

    def get(self, blob_id: str) -> bytes:
        path = self._path(blob_id)
        if not path.is_file():
            raise BlobNotFoundError(blob_id)
        envelope = path.read_bytes()
        try:
            return decrypt(
                self._key, envelope, aad=self._aad_prefix + blob_id.encode("utf-8")
            )
        except Exception as exc:  # noqa: BLE001 - normalise tamper signal
            raise BlobStoreError(f"blob {blob_id!r} failed authentication") from exc

    def delete(self, blob_id: str) -> bool:
        path = self._path(blob_id)
        if not path.is_file():
            return False
        # Overwrite before unlink. This is best-effort: SSDs and copy-on-write
        # filesystems do not guarantee physical erasure (see KNOWN_LIMITATIONS).
        with contextlib.suppress(OSError):
            size = path.stat().st_size
            with path.open("r+b") as handle:
                handle.write(os.urandom(size))
                handle.flush()
                os.fsync(handle.fileno())
        path.unlink()
        return True

    def destroy(self) -> int:
        """Delete every blob in the workspace. Returns the number removed."""
        removed = 0
        if not self._root.exists():
            return 0
        for path in self._root.rglob("*.bin"):
            with contextlib.suppress(OSError):
                size = path.stat().st_size
                with path.open("r+b") as handle:
                    handle.write(os.urandom(size))
                    handle.flush()
                    os.fsync(handle.fileno())
            path.unlink(missing_ok=True)
            removed += 1
        for directory in sorted(self._root.rglob("*"), reverse=True):
            if directory.is_dir():
                with contextlib.suppress(OSError):
                    directory.rmdir()
        with contextlib.suppress(OSError):
            self._root.rmdir()
        return removed


class BlobStoreFactory:
    """Creates workspace-scoped stores from a single master key."""

    def __init__(self, root: Path, master_key: bytes) -> None:
        self._root = root
        self._master_key = master_key

    def for_workspace(self, workspace_id: str) -> WorkspaceBlobStore:
        return WorkspaceBlobStore(self._root, self._master_key, workspace_id)

    def derive_purpose_key(self, purpose: str) -> bytes:
        """Derive a 32-byte sub-key bound to ``purpose`` from the master key.

        Used for purposes other than blob encryption (e.g. deterministic
        privacy tokens) without exposing the master key itself.
        """
        return derive_key(self._master_key, purpose)
