"""Integration tests for encrypted workspace indexing and semantic search."""

from __future__ import annotations

import hashlib
import math

import pytest
from fastapi.testclient import TestClient

from app.encrypted_storage.blob_store import BlobNotFoundError
from app.local_intelligence.contracts import IndexIntegrityError
from app.local_intelligence.service import (
    INDEX_BLOB_ID,
    build_workspace_index,
    search_workspace,
)


class DeterministicEmbedder:
    model_name = "test-hash-embedder-v1"
    dimension = 32

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            slot = (
                int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big")
                % self.dimension
            )
            vector[slot] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _upload_parse(client: TestClient, workspace_id: str, name: str, body: bytes) -> str:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": (name, body, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    parsed = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}/parse"
    )
    assert parsed.status_code == 200 and parsed.json()["status"] == "parsed"
    return document_id


def test_workspace_index_build_search_and_ciphertext(client: TestClient, app, workspace) -> None:
    document_id = _upload_parse(
        client,
        workspace["id"],
        "architecture.txt",
        b"database architecture persistence\n\nfrontend interface rendering",
    )
    session = app.state.db.session_factory()
    embedder = DeterministicEmbedder()
    built = build_workspace_index(
        session, workspace["id"], blobs=app.state.blobs, embedder=embedder
    )
    assert built["chunk_count"] >= 1

    index_path = app.state.blobs.for_workspace(workspace["id"])._path(INDEX_BLOB_ID)
    raw_index = index_path.read_bytes()
    assert b"database architecture" not in raw_index

    hits = search_workspace(
        session,
        workspace["id"],
        "database architecture",
        blobs=app.state.blobs,
        embedder=embedder,
        limit=5,
    )
    assert hits
    assert hits[0].document_id == document_id
    assert hits[0].workspace_id == workspace["id"]
    assert hits[0].char_end > hits[0].char_start
    session.close()


def test_index_is_workspace_isolated(client: TestClient, app, workspace) -> None:
    other = client.post("/api/v1/workspaces", json={"name": "Second"}).json()
    _upload_parse(client, workspace["id"], "one.txt", b"private quartz database")
    _upload_parse(client, other["id"], "two.txt", b"public frontend styling")

    embedder = DeterministicEmbedder()
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=embedder)
    hits = search_workspace(
        session, workspace["id"], "frontend styling", blobs=app.state.blobs, embedder=embedder
    )
    assert all(hit.workspace_id == workspace["id"] for hit in hits)
    assert all("public" not in hit.text for hit in hits)
    session.close()


def test_search_rejects_stale_index_after_new_parsed_document(
    client: TestClient, app, workspace
) -> None:
    _upload_parse(client, workspace["id"], "one.txt", b"original source alpha")
    embedder = DeterministicEmbedder()
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=embedder)
    session.close()
    # The index build session is closed before another writer runs: with
    # BEGIN IMMEDIATE a held session reserves the write lock.
    _upload_parse(client, workspace["id"], "two.txt", b"new source beta")
    session = app.state.db.session_factory()
    with pytest.raises(IndexIntegrityError, match="workspace_index_stale"):
        search_workspace(
            session, workspace["id"], "source beta", blobs=app.state.blobs, embedder=embedder
        )
    session.close()


def test_deleted_document_index_must_be_rebuilt(client: TestClient, app, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], "one.txt", b"sensitive local architecture")
    embedder = DeterministicEmbedder()
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=embedder)
    session.close()
    client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}")
    session = app.state.db.session_factory()
    with pytest.raises(IndexIntegrityError, match="workspace_index_stale"):
        search_workspace(
            session,
            workspace["id"],
            "sensitive architecture",
            blobs=app.state.blobs,
            embedder=embedder,
        )
    session.close()


def test_index_route_rejects_encoded_backslash_traversal(client: TestClient, app) -> None:
    # Windows treats backslashes as path separators. The route must resolve a
    # real workspace before any workspace-scoped blob path is constructed.
    response = client.post(
        "/api/v1/workspaces/..%5c..%5cescape/intelligence/index"
    )
    assert response.status_code == 404
    assert not (app.state.settings.data_dir.parent / "escape").exists()


def test_workspace_delete_destroys_encrypted_index(client: TestClient, app, workspace) -> None:
    _upload_parse(client, workspace["id"], "one.txt", b"secret content for index")
    session = app.state.db.session_factory()
    build_workspace_index(
        session,
        workspace["id"],
        blobs=app.state.blobs,
        embedder=DeterministicEmbedder(),
    )
    session.close()
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(INDEX_BLOB_ID)

    response = client.delete(f"/api/v1/workspaces/{workspace['id']}")
    assert response.status_code == 204
    with pytest.raises(BlobNotFoundError):
        store.get(INDEX_BLOB_ID)
