"""Unit tests for the authenticated-encryption envelope."""

from __future__ import annotations

import os

import pytest

from app.encrypted_storage.crypto import (
    MAGIC,
    DecryptionError,
    decrypt,
    derive_key,
    encrypt,
)

MASTER = os.urandom(32)


def test_roundtrip() -> None:
    key = derive_key(MASTER, "workspace:abc")
    envelope = encrypt(key, b"hello aegis", aad=b"blob:abc:1")
    assert decrypt(key, envelope, aad=b"blob:abc:1") == b"hello aegis"


def test_envelope_is_versioned_and_unique_per_call() -> None:
    key = derive_key(MASTER, "storage")
    first = encrypt(key, b"same")
    second = encrypt(key, b"same")
    assert first.startswith(MAGIC)
    assert first != second  # fresh nonce


def test_tampered_ciphertext_is_rejected() -> None:
    key = derive_key(MASTER, "storage")
    envelope = bytearray(encrypt(key, b"confidential"))
    envelope[-1] ^= 0xFF
    with pytest.raises(DecryptionError):
        decrypt(key, bytes(envelope))


def test_wrong_key_is_rejected() -> None:
    envelope = encrypt(derive_key(MASTER, "a"), b"x")
    with pytest.raises(DecryptionError):
        decrypt(derive_key(MASTER, "b"), envelope)


def test_aad_mismatch_is_rejected() -> None:
    key = derive_key(MASTER, "storage")
    envelope = encrypt(key, b"x", aad=b"blob:one")
    with pytest.raises(DecryptionError):
        decrypt(key, envelope, aad=b"blob:two")


def test_truncated_envelope_is_rejected() -> None:
    with pytest.raises(DecryptionError):
        decrypt(derive_key(MASTER, "storage"), MAGIC + b"short")


def test_derivation_is_deterministic_and_separated() -> None:
    assert derive_key(MASTER, "a") == derive_key(MASTER, "a")
    assert derive_key(MASTER, "a") != derive_key(MASTER, "b")
