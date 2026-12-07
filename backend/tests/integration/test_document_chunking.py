"""Integration tests for chunking and duplicate handling."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.document_engine.service import chunks_blob_id
from app.encrypted_storage.blob_store import BlobNotFoundError


def _upload(
    client: TestClient,
    workspace_id: str,
    name: str = "notes.txt",
    content: bytes = b"alpha\n\nbeta\n",
    *,
    allow_duplicate: bool = False,
):
    data = {"allow_duplicate": "true"} if allow_duplicate else {}
    return client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": (name, content, "text/plain")},
        data=data,
    )


def _parse(client: TestClient, workspace_id: str, document_id: str):
    return client.post(f"/api/v1/workspaces/{workspace_id}/documents/{document_id}/parse")


def test_parse_produces_chunks_with_provenance(client: TestClient, workspace) -> None:
    doc = _upload(client, workspace["id"]).json()
    parsed = _parse(client, workspace["id"], doc["id"])
    assert parsed.json()["status"] == "parsed"
    assert parsed.json()["chunk_count"] >= 1

    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/chunks"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == body["chunk_count"]
    first = body["items"][0]
    assert first["chunk_id"].startswith("chunk:")
    assert first["char_end"] > first["char_start"]
    assert first["token_estimate"] >= 1


def test_chunks_before_parse_returns_conflict(client: TestClient, workspace) -> None:
    doc = _upload(client, workspace["id"]).json()
    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/chunks"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_not_parsed"


def test_duplicate_upload_is_rejected_by_default(client: TestClient, workspace) -> None:
    first = _upload(client, workspace["id"], content=b"same bytes")
    assert first.status_code == 201
    duplicate = _upload(client, workspace["id"], content=b"same bytes")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_duplicate_upload_allowed_when_requested(client: TestClient, workspace) -> None:
    assert _upload(client, workspace["id"], content=b"same bytes").status_code == 201
    second = _upload(
        client, workspace["id"], content=b"same bytes", allow_duplicate=True
    )
    assert second.status_code == 201
    listed = client.get(f"/api/v1/workspaces/{workspace['id']}/documents").json()
    assert listed["total"] == 2


def test_duplicate_reuse_of_name_after_delete(client: TestClient, workspace) -> None:
    first = _upload(client, workspace["id"], content=b"payload-1").json()
    client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{first['id']}")
    # Same content is now acceptable because the prior copy is soft-deleted.
    again = _upload(client, workspace["id"], content=b"payload-1")
    assert again.status_code == 201


def test_delete_removes_chunk_index(client: TestClient, app, workspace) -> None:
    doc = _upload(client, workspace["id"]).json()
    _parse(client, workspace["id"], doc["id"])
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(chunks_blob_id(doc["id"]))

    client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}")
    with pytest.raises(BlobNotFoundError):
        store.get(chunks_blob_id(doc["id"]))
