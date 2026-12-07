"""Unit tests for encrypted workspace blob storage."""

from __future__ import annotations

import os

import pytest

from app.encrypted_storage.blob_store import (
    BlobNotFoundError,
    BlobStoreError,
    BlobStoreFactory,
)

MASTER = os.urandom(32)


@pytest.fixture
def factory(tmp_path):
    return BlobStoreFactory(tmp_path / "blobs", MASTER)


def test_put_get_delete(factory) -> None:
    store = factory.for_workspace("ws-1")
    store.put("doc-1", b"confidential text")
    assert store.get("doc-1") == b"confidential text"
    assert store.delete("doc-1") is True
    with pytest.raises(BlobNotFoundError):
        store.get("doc-1")


def test_missing_blob_raises(factory) -> None:
    with pytest.raises(BlobNotFoundError):
        factory.for_workspace("ws-1").get("nope")


def test_payload_on_disk_is_not_plaintext(factory) -> None:
    store = factory.for_workspace("ws-1")
    path = store.put("doc-1", b"SECRET-MARKER-VALUE")
    raw = path.read_bytes()
    assert b"SECRET-MARKER-VALUE" not in raw


def test_tampered_blob_is_rejected(factory) -> None:
    store = factory.for_workspace("ws-1")
    path = store.put("doc-1", b"payload")
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01
    path.write_bytes(bytes(data))
    with pytest.raises(BlobStoreError):
        store.get("doc-1")


def test_cross_workspace_copy_cannot_be_decrypted(factory) -> None:
    source = factory.for_workspace("ws-1")
    target = factory.for_workspace("ws-2")
    envelope = source.put("doc-1", b"workspace one secret").read_bytes()
    destination = target._path("doc-1")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(envelope)
    with pytest.raises(BlobStoreError):
        target.get("doc-1")


def test_blob_ids_cannot_escape_root(factory) -> None:
    store = factory.for_workspace("ws-1")
    path = store.put("../../etc/evil", b"x")
    assert ".." not in str(path)
    assert path.resolve().is_relative_to((factory._root / "ws-1").resolve())


def test_destroy_removes_workspace_data(factory) -> None:
    store = factory.for_workspace("ws-1")
    store.put("a", b"1")
    store.put("b", b"2")
    assert store.destroy() == 2
    with pytest.raises(BlobNotFoundError):
        store.get("a")
    assert not (factory._root / "ws-1").exists()


@pytest.mark.parametrize("workspace_id", ["..\\..\\escape", "../escape", "a/b", "a\\b", ""])
def test_workspace_id_cannot_escape_store_root(factory, workspace_id: str) -> None:
    with pytest.raises(ValueError, match="workspace_id"):
        factory.for_workspace(workspace_id)
