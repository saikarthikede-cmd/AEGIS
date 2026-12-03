"""Unit tests for keyring and DPAPI integration."""

from __future__ import annotations

import sys

import pytest

from app.encrypted_storage.keyring import Keyring, KeyringError

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


def test_master_key_is_created_and_persisted(tmp_path) -> None:
    keyring = Keyring(tmp_path / "secrets")
    key = keyring.master_key()
    assert len(key) == 32
    assert Keyring(tmp_path / "secrets").master_key() == key


def test_master_key_is_not_stored_in_plaintext(tmp_path) -> None:
    secrets = tmp_path / "secrets"
    keyring = Keyring(secrets)
    key = keyring.master_key()
    raw = (secrets / "master.key.dpapi").read_bytes()
    assert key not in raw
    assert raw != key


def test_api_token_is_stable_and_random(tmp_path) -> None:
    keyring = Keyring(tmp_path / "secrets")
    token = keyring.api_token()
    assert len(token) >= 32
    assert Keyring(tmp_path / "secrets").api_token() == token
    assert token != Keyring(tmp_path / "other").api_token()


def test_corrupt_master_key_fails_closed(tmp_path) -> None:
    secrets = tmp_path / "secrets"
    secrets.mkdir(parents=True)
    (secrets / "master.key.dpapi").write_bytes(b"not-a-dpapi-blob")
    with pytest.raises(KeyringError):
        Keyring(secrets).master_key()
