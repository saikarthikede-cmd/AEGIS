"""Integration tests for TXT parsing and encrypted extracted output."""

from __future__ import annotations

import io

import pytest
from docx import Document as WordDocument
from fastapi.testclient import TestClient

from app.document_engine.service import extracted_blob_id
from app.encrypted_storage.blob_store import BlobNotFoundError


def _upload(client: TestClient, workspace_id: str, content: bytes = b"alpha\n\nbeta\n"):
    return client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": ("notes.txt", content, "text/plain")},
    )


def test_parse_text_and_read_provenance(client: TestClient, app, workspace) -> None:
    uploaded = _upload(client, workspace["id"])
    assert uploaded.status_code == 201
    doc = uploaded.json()

    parsed = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/parse"
    )
    assert parsed.status_code == 200
    assert parsed.json()["status"] == "parsed"

    extracted = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/content"
    )
    assert extracted.status_code == 200
    body = extracted.json()
    assert body["text"] == "alpha\n\nbeta\n"
    assert body["page_count"] is None
    assert body["provenance"] == [
        {"line_start": 1, "line_end": 1, "char_start": 0, "char_end": 5},
        {"line_start": 3, "line_end": 3, "char_start": 7, "char_end": 11},
    ]

    # The extracted payload on disk is encrypted, not plaintext.
    path = app.state.blobs.for_workspace(workspace["id"])._path(
        extracted_blob_id(doc["id"])
    )
    assert b"alpha" not in path.read_bytes()
    assert app.state.blobs.for_workspace(workspace["id"]).get(
        extracted_blob_id(doc["id"])
    )


def test_content_before_parse_returns_conflict(client: TestClient, workspace) -> None:
    doc = _upload(client, workspace["id"]).json()
    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/content"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_not_parsed"


def test_docx_parser_is_available_and_parses(client: TestClient, workspace) -> None:
    output = io.BytesIO()
    document = WordDocument()
    document.add_paragraph("DOCX body")
    document.save(output)
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("notes.docx", output.getvalue(), "application/octet-stream")},
    )
    assert uploaded.status_code == 201
    doc = uploaded.json()
    parsed = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/parse"
    )
    assert parsed.json()["status"] == "parsed"
    content = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/content"
    ).json()
    assert content["text"] == "DOCX body"


def test_pdf_parser_handles_malformed_pdf(client: TestClient, workspace) -> None:
    doc = _upload(client, workspace["id"], b"%PDF-1.7\nfake").json()
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/parse"
    )
    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error_code"] == "invalid_pdf"


def test_delete_document_removes_extracted_content(client: TestClient, app, workspace) -> None:
    doc = _upload(client, workspace["id"]).json()
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}/parse")
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(extracted_blob_id(doc["id"]))

    response = client.delete(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc['id']}"
    )
    assert response.status_code == 204

    with pytest.raises(BlobNotFoundError):
        store.get(extracted_blob_id(doc["id"]))
