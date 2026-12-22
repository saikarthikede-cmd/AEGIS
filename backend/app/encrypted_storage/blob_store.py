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


class _EncryptedBlobStore:
    """Shared encrypted-blob logic for a single namespace (workspace or app)."""

    def __init__(self, root: Path, key: bytes, namespace: str, aad_prefix: bytes) -> None:
        if not namespace:
            raise ValueError("namespace is required")
        if not _SAFE_WORKSPACE_ID.fullmatch(namespace):
            raise ValueError("namespace contains unsupported characters")
        self._key = key
        self._namespace = namespace
        self._root = root / namespace
        self._aad_prefix = aad_prefix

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
            return decrypt(self._key, envelope, aad=self._aad_prefix + blob_id.encode("utf-8"))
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

    def iter_blob_paths(self) -> list[Path]:
        """Return every stored blob file path in this namespace.

        Blob IDs cannot be recovered from file names (they are hashed), so callers
        that need IDs (e.g. rotation, which must reproduce the GCM AAD) derive them
        from database metadata and combine them with these paths.
        """
        if not self._root.exists():
            return []
        return sorted(path for path in self._root.rglob("*.bin"))

    def relative_blob_path(self, path: str) -> str:
        """Return a blob file's path relative to this namespace root."""
        root = self._root.resolve()
        return Path(path).resolve().relative_to(root).as_posix()

    def path_for(self, blob_id: str) -> Path:
        """Return the on-disk path for ``blob_id`` (deterministic, hashed name)."""
        return self._path(blob_id)

    def has(self, blob_id: str) -> bool:
        """True if a blob file exists on disk (does not authenticate it)."""
        return self._path(blob_id).is_file()

    def copy_blob_from(self, source: _EncryptedBlobStore, blob_id: str) -> bool:
        """Read ``blob_id`` from ``source`` and re-encrypt it into this store.

        Returns ``False`` if the blob is absent in the source (a normal condition
        for optional artifacts). Used by master-key rotation so the plaintext never
        leaves the encrypted store layer.
        """
        try:
            plaintext = source.get(blob_id)
        except BlobNotFoundError:
            return False
        self.put(blob_id, plaintext)
        return True

    def destroy(self) -> int:
        """Delete every blob in the namespace. Returns the number removed."""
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


class WorkspaceBlobStore(_EncryptedBlobStore):
    """An encrypted store scoped to a single workspace."""

    def __init__(self, root: Path, master_key: bytes, workspace_id: str) -> None:
        if not workspace_id:
            raise ValueError("workspace_id is required")
        if not _SAFE_WORKSPACE_ID.fullmatch(workspace_id):
            raise ValueError("workspace_id contains unsupported characters")
        super().__init__(
            root,
            derive_key(master_key, f"workspace:{workspace_id}"),
            workspace_id,
            f"blob:{workspace_id}:".encode(),
        )


# Reserved namespace for application-level (not per-workspace) encrypted blobs,
# e.g. the company word list. It lives under the same ``blobs`` root so backup
# and rotation cover it like any other blob.
APP_NAMESPACE = "_app"


class PurposeBlobStore(_EncryptedBlobStore):
    """An application-level store for one purpose, key-bound to that purpose.

    Used for data that is not scoped to a workspace. Each purpose gets its own
    namespace directory (``<blobs>/_app_<purpose>/``) and its own derived key, so
    blobs for different purposes never share a directory or a key, and the
    associated data binds the purpose.
    """

    def __init__(self, root: Path, master_key: bytes, purpose: str) -> None:
        if not purpose:
            raise ValueError("purpose is required")
        if not _SAFE_WORKSPACE_ID.fullmatch(purpose):
            raise ValueError("purpose contains unsupported characters")
        super().__init__(
            root,
            derive_key(master_key, f"purpose:{purpose}"),
            f"{APP_NAMESPACE}_{purpose}",
            f"purpose:{purpose}:".encode(),
        )
        self.purpose = purpose


class BlobStoreFactory:
    """Creates workspace- and purpose-scoped stores from a single master key."""

    def __init__(self, root: Path, master_key: bytes) -> None:
        self._root = root
        self._master_key = master_key

    def for_workspace(self, workspace_id: str) -> WorkspaceBlobStore:
        return WorkspaceBlobStore(self._root, self._master_key, workspace_id)

    def for_purpose(self, purpose: str) -> PurposeBlobStore:
        """Application-level encrypted store bound to ``purpose``."""
        return PurposeBlobStore(self._root, self._master_key, purpose)

    def derive_purpose_key(self, purpose: str) -> bytes:
        """Derive a 32-byte sub-key bound to ``purpose`` from the master key.

        Used for purposes other than blob encryption (e.g. deterministic
        privacy tokens) without exposing the master key itself.
        """
        return derive_key(self._master_key, purpose)
