"""Integration tests for the document ingestion API."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _upload(client: TestClient, workspace_id: str, name: str, content: bytes):
    return client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": (name, content, "application/octet-stream")},
    )


def test_upload_text_document(client: TestClient, workspace) -> None:
    response = _upload(client, workspace["id"], "notes.txt", b"hello aegis")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "uploaded"
    assert body["media_type"] == "text/plain"
    assert body["original_filename"] == "notes.txt"
    assert body["size_bytes"] == len(b"hello aegis")
    assert len(body["sha256"]) == 64


def test_upload_detects_type_from_content_not_name(client: TestClient, workspace) -> None:
    # A .txt name with PDF bytes must be detected as PDF.
    response = _upload(client, workspace["id"], "misleading.txt", b"%PDF-1.7\nrest")
    assert response.status_code == 201
    assert response.json()["media_type"] == "application/pdf"


def test_upload_rejects_unsupported_content(client: TestClient, workspace) -> None:
    response = _upload(client, workspace["id"], "payload.bin", b"\x00\x01\x02\xff")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_type"


def test_upload_rejects_empty_file(client: TestClient, workspace) -> None:
    response = _upload(client, workspace["id"], "empty.txt", b"")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "empty_file"


def test_upload_accepts_browser_generic_declared_type(client: TestClient, workspace) -> None:
    # Regression: browsers send application/octet-stream (or text/csv, etc.) for
    # .md/.csv/.txt files. The server sniffs the real type, so a generic/alias
    # claim must not cause a 415. This reproduces the UI "Upload" failure.
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("notes.md", b"# Title\nSome text.", "application/octet-stream")},
        data={"declared_media_type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["media_type"] == "text/plain"


def test_upload_accepts_csv_alias_declared_type(client: TestClient, workspace) -> None:
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("data.csv", b"a,b,c\n1,2,3", "text/csv")},
        data={"declared_media_type": "text/csv"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["media_type"] == "text/plain"


def test_upload_rejects_specific_conflicting_declared_type(client: TestClient, workspace) -> None:
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("a.txt", b"plain text", "text/plain")},
        data={"declared_media_type": "application/pdf"},
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "type_mismatch"


def test_upload_to_unknown_workspace_returns_404(client: TestClient) -> None:
    response = _upload(
        client, "00000000-0000-0000-0000-000000000000", "a.txt", b"data"
    )
    assert response.status_code == 404


def test_list_and_get_document(client: TestClient, workspace) -> None:
    created = _upload(client, workspace["id"], "a.txt", b"content").json()

    listed = client.get(f"/api/v1/workspaces/{workspace['id']}/documents")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    fetched = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{created['id']}"
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created["id"]


def test_delete_document_removes_original(client: TestClient, app, workspace) -> None:
    created = _upload(client, workspace["id"], "a.txt", b"content").json()
    deleted = client.delete(
        f"/api/v1/workspaces/{workspace['id']}/documents/{created['id']}"
    )
    assert deleted.status_code == 204
    fetched = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{created['id']}"
    )
    assert fetched.status_code == 404


def test_upload_requires_auth(client: TestClient, workspace) -> None:
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("a.txt", b"data", "text/plain")},
        headers={"X-AEGIS-Token": ""},
    )
    assert response.status_code == 401


def test_documents_are_workspace_scoped(client: TestClient, workspace) -> None:
    other = client.post("/api/v1/workspaces", json={"name": "Other"}).json()
    created = _upload(client, workspace["id"], "a.txt", b"content").json()

    # The document must not be reachable through a different workspace.
    response = client.get(
        f"/api/v1/workspaces/{other['id']}/documents/{created['id']}"
    )
    assert response.status_code == 404
