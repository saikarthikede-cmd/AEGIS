"""Authenticated encryption primitives.

AEGIS never invents cryptography. This module wraps AES-256-GCM (from the
maintained ``cryptography`` package) behind a small envelope format and derives
independent sub-keys from the master key with HKDF-SHA256.

Envelope layout (version 1)::

    magic (2 bytes: 0xA6 0x01) | nonce (12 bytes) | ciphertext || tag (16 bytes)

The magic bytes are also fed to AES-GCM as associated data so downgrade or
cross-purpose substitution fails authentication.
"""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"\xa6\x01"
NONCE_LEN = 12
KEY_LEN = 32

_PURPOSE_PREFIX = "aegis:v1:"


class DecryptionError(Exception):
    """Raised when ciphertext is malformed, tampered with, or uses the wrong key."""


def derive_key(master_key: bytes, purpose: str) -> bytes:
    """Derive a 32-byte sub-key bound to ``purpose`` (e.g. ``workspace:<id>``)."""
    if len(master_key) < KEY_LEN:
        raise ValueError("master key must be at least 32 bytes")
    if not purpose:
        raise ValueError("purpose must not be empty")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=None,
        info=(_PURPOSE_PREFIX + purpose).encode("utf-8"),
    ).derive(master_key)


def encrypt(key: bytes, plaintext: bytes, *, aad: bytes = b"") -> bytes:
    """Encrypt ``plaintext`` and return a versioned envelope."""
    if len(key) != KEY_LEN:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    nonce = os.urandom(NONCE_LEN)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, MAGIC + aad)
    return MAGIC + nonce + ciphertext


def decrypt(key: bytes, envelope: bytes, *, aad: bytes = b"") -> bytes:
    """Decrypt an envelope, raising :class:`DecryptionError` on any failure."""
    if len(key) != KEY_LEN:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    if len(envelope) < len(MAGIC) + NONCE_LEN + 16:
        raise DecryptionError("envelope is truncated")
    if not envelope.startswith(MAGIC):
        raise DecryptionError("unsupported envelope version")
    nonce = envelope[len(MAGIC) : len(MAGIC) + NONCE_LEN]
    ciphertext = envelope[len(MAGIC) + NONCE_LEN :]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, MAGIC + aad)
    except InvalidTag as exc:
        raise DecryptionError("authentication failed") from exc
