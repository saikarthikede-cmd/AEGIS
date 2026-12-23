"""Workspace-scoped reversible tokenization.

A :class:`TokenVault` turns a sensitive value into a stable, opaque token and
keeps an encrypted ``token -> value`` mapping locally. Tokens are deterministic
per (workspace, category, value) using an HMAC key derived from the master key, so
the same value maps to the same token within a workspace (enabling local
correlation) while revealing nothing without the encrypted map.

The map never leaves the machine and is never included in any outbound payload.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from threading import RLock

from app.encrypted_storage.blob_store import BlobNotFoundError, BlobStoreFactory
from app.privacy_engine.contracts import Category, tokenmap_blob_id

TOKENMAP_FORMAT_VERSION = 1
_TOKEN_PREFIX = "[[AEGIS:TOKEN:"
_DIGEST_LEN = 32  # 128-bit opaque token suffix
_TOKEN_RE = re.compile(r"^\[\[AEGIS:TOKEN:([0-9a-f]{32})\]\]$")
_LOCKS_GUARD = RLock()
_WORKSPACE_LOCKS: dict[str, RLock] = {}


def _workspace_lock(workspace_id: str) -> RLock:
    with _LOCKS_GUARD:
        return _WORKSPACE_LOCKS.setdefault(workspace_id, RLock())


class TokenVault:
    """Deterministic tokenizer with an encrypted, workspace-scoped reverse map."""

    def __init__(self, workspace_id: str, hmac_key: bytes, store) -> None:  # type: ignore[no-untyped-def]
        self._workspace_id = workspace_id
        self._hmac_key = hmac_key
        self._store = store
        self._lock = _workspace_lock(workspace_id)
        self._forward: dict[tuple[str, str], str] = {}
        self._reverse: dict[str, str] = {}
        self._loaded = False

    @contextmanager
    def transaction(self) -> Iterator[TokenVault]:
        """Serialize load/mutate/save operations for this workspace in-process."""
        with self._lock:
            yield self

    # -- construction ---------------------------------------------------
    @classmethod
    def open(cls, workspace_id: str, *, blobs: BlobStoreFactory) -> TokenVault:
        key = blobs.derive_purpose_key(f"privacy-token:{workspace_id}")
        return cls(workspace_id, key, blobs.for_workspace(workspace_id))

    # -- persistence ----------------------------------------------------
    def _load(self) -> None:
        if self._loaded:
            return
        companion_blob_id = tokenmap_blob_id()
        try:
            payload = self._store.get(companion_blob_id)
        except BlobNotFoundError:
            # Only absence is normal on first use. Authentication failures and
            # storage errors must fail closed, never reset the map silently.
            self._loaded = True
            return
        try:
            data = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("tokenmap_corrupt") from exc
        if not isinstance(data, dict) or data.get("format_version") != TOKENMAP_FORMAT_VERSION:
            raise ValueError("tokenmap_unsupported")
        entries = data.get("entries")
        if not isinstance(entries, dict):
            raise ValueError("tokenmap_corrupt")
        for token, value in entries.items():
            token_match = _TOKEN_RE.fullmatch(token) if isinstance(token, str) else None
            if token_match is None or not isinstance(value, str):
                raise ValueError("tokenmap_corrupt")
            self._reverse[token] = value
        self._loaded = True

    def _persist(self) -> None:
        payload = json.dumps(
            {
                "format_version": TOKENMAP_FORMAT_VERSION,
                "entries": self._reverse,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        self._store.put(tokenmap_blob_id(), payload)

    # -- operations -----------------------------------------------------
    def token_for(self, category: Category, value: str) -> str:
        """Return the stable token for ``value`` under ``category``."""
        self._load()
        key = (category.value, value)
        existing = self._forward.get(key)
        if existing is not None:
            return existing
        digest = hmac.new(
            self._hmac_key,
            f"{category.value}\x00{value}".encode(),
            hashlib.sha256,
        ).hexdigest()[:_DIGEST_LEN]
        token = f"{_TOKEN_PREFIX}{digest}]]"
        self._forward[key] = token
        self._reverse[token] = value
        return token

    def resolve(self, token: str) -> str | None:
        """Reverse a token locally, or ``None`` if unknown."""
        self._load()
        return self._reverse.get(token)

    def entries(self) -> list[tuple[str, str]]:
        """Return ``(token, value)`` pairs in the local map (never persisted raw)."""
        self._load()
        return list(self._reverse.items())

    def token_for_value(self, value: str) -> str | None:
        """Return an existing token by its exact value, without creating one."""
        self._load()
        return next((token for token, mapped in self._reverse.items() if mapped == value), None)

    def save(self) -> None:
        """Flush the encrypted map to the workspace store."""
        self._load()
        self._persist()

    @property
    def size(self) -> int:
        self._load()
        return len(self._reverse)
