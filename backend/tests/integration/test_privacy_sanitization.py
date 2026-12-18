"""Integration tests for redaction/tokenization endpoints and cleanup."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.encrypted_storage.blob_store import BlobNotFoundError
from app.privacy_engine.contracts import sanitized_blob_id, tokenmap_blob_id


def _upload_parse(client: TestClient, workspace_id: str, body: bytes) -> str:
    response = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": ("sensitive.txt", body, "text/plain")},
    )
    assert response.status_code == 201
    document_id = response.json()["id"]
    parsed = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}/parse"
    )
    assert parsed.json()["status"] == "parsed"
    return document_id


def test_sanitize_endpoint_redacts_secrets_and_tokenizes_email(
    client: TestClient, workspace
) -> None:
    body = b"Contact jane.doe@example.com. Key AKIAIOSFODNN7EXAMPLE"
    document_id = _upload_parse(client, workspace["id"], body)
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitize"
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert "jane.doe@example.com" not in result["text"]
    assert "[[AEGIS:TOKEN:" in result["text"]
    assert "AKIAIOSFODNN7EXAMPLE" not in result["text"]
    assert "[REDACTED:aws_access_key]" in result["text"]
    assert result["redacted_count"] == 1
    assert result["tokenized_count"] == 1
    assert "jane.doe@example.com" not in response.text
    assert "AKIAIOSFODNN7EXAMPLE" not in response.text

    report = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/report"
    )
    assert report.status_code == 200
    report_body = report.json()
    assert report_body["findings"][0]["action"] == "tokenized"
    assert report_body["finding_count"] == len(report_body["findings"])
    assert report_body["by_category"]["email"] == 1


def test_sanitized_content_persisted_encrypted_and_readable(
    client: TestClient, app, workspace
) -> None:
    email = "jane@example.com"
    document_id = _upload_parse(client, workspace["id"], f"email {email}".encode())
    client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitize"
    )

    store = app.state.blobs.for_workspace(workspace["id"])
    path = store._path(sanitized_blob_id(document_id))
    assert email.encode() not in path.read_bytes()
    sanitized = store.get(sanitized_blob_id(document_id))
    assert email.encode() not in sanitized

    fetched = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitized"
    )
    assert fetched.status_code == 200
    assert email not in fetched.text


def test_token_map_persisted_encrypted_and_workspace_scoped(
    client: TestClient, app, workspace
) -> None:
    other = client.post("/api/v1/workspaces", json={"name": "Other workspace"}).json()
    email = "private.person@example.com"
    doc = _upload_parse(client, workspace["id"], f"email {email}".encode())
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc}/privacy/sanitize"
    )
    assert response.status_code == 200

    first = app.state.blobs.for_workspace(workspace["id"])
    tokenmap_path = first._path(tokenmap_blob_id())
    assert email.encode() not in tokenmap_path.read_bytes()
    assert email.encode() in first.get(tokenmap_blob_id())

    second = app.state.blobs.for_workspace(other["id"])
    with pytest.raises(BlobNotFoundError):
        second.get(tokenmap_blob_id())


def test_document_delete_removes_sanitized_derivative_but_keeps_workspace_tokenmap(
    client: TestClient, app, workspace
) -> None:
    doc = _upload_parse(client, workspace["id"], b"email jane@example.com")
    client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc}/privacy/sanitize"
    )
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(sanitized_blob_id(doc))
    store.get(tokenmap_blob_id())

    response = client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{doc}")
    assert response.status_code == 204
    with pytest.raises(BlobNotFoundError):
        store.get(sanitized_blob_id(doc))
    # Token map is workspace-shared, so it remains until workspace deletion.
    assert store.get(tokenmap_blob_id())


def test_workspace_delete_removes_workspace_tokenmap(client: TestClient, app, workspace) -> None:
    doc = _upload_parse(client, workspace["id"], b"email jane@example.com")
    client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{doc}/privacy/sanitize"
    )
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(tokenmap_blob_id())
    response = client.delete(f"/api/v1/workspaces/{workspace['id']}")
    assert response.status_code == 204
    with pytest.raises(BlobNotFoundError):
        store.get(tokenmap_blob_id())


def test_masked_download_returns_redacted_text_as_attachment(
    client: TestClient, workspace
) -> None:
    body = b"Contact jane.doe@example.com. Key AKIAIOSFODNN7EXAMPLE"
    document_id = _upload_parse(client, workspace["id"], body)
    client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitize"
    )

    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/masked-download"
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "sensitive.masked.txt" in disposition
    # The body is the masked document: markers in, raw values out.
    text = response.content.decode("utf-8")
    assert "[REDACTED:aws_access_key]" in text
    assert "[[AEGIS:TOKEN:" in text
    assert "jane.doe@example.com" not in text
    assert "AKIAIOSFODNN7EXAMPLE" not in text
    # The raw sensitive bytes must not appear anywhere in the response headers.
    assert "jane.doe@example.com" not in response.headers.get("content-disposition", "")


def test_masked_download_is_byte_identical_to_stored_sanitized_text(
    client: TestClient, workspace
) -> None:
    document_id = _upload_parse(client, workspace["id"], b"email a@b.com key AKIAIOSFODNN7EXAMPLE")
    sanitized = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitize"
    ).json()
    download = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/masked-download"
    )
    assert download.content.decode("utf-8") == sanitized["text"]


def test_masked_download_requires_sanitize_first(client: TestClient, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], b"email a@b.com")
    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/masked-download"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "sanitized_content_not_found"


def test_masked_download_neutralises_header_injection_in_filename(
    client: TestClient, app, workspace
) -> None:
    # Upload with a hostile filename; the download header must stay safe.
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ('ev"il\r\nX-Evil: 1.txt', b"email a@b.com", "text/plain")},
    )
    document_id = response.json()["id"]
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/parse")
    client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/sanitize"
    )
    download = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/masked-download"
    )
    disposition = download.headers["content-disposition"]
    assert "\r" not in disposition and "\n" not in disposition
    assert disposition.endswith('.masked.txt"')
    # No injected header leaked into the response.
    assert "x-evil" not in {k.lower() for k in download.headers}


def test_sanitize_requires_parsed_document(client: TestClient, workspace) -> None:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("x.txt", b"email a@b.com", "text/plain")},
    ).json()
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/privacy/sanitize"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_not_parsed"


def test_masked_download_covers_vendor_review_fields(client: TestClient, workspace) -> None:
    body = (
        b"Atlas Payments uses the Orion billing platform. Contact was Jane Smith, "
        b"secondary contact, Joe Brown, from 2026-01-12 to 2026-02-27.\n"
        b"API key: [DEMO BILLING KEY]\nSlack: [DEMO SLACK TOKEN]"
    )
    doc = _upload_parse(client, workspace["id"], body)
    base = f"/api/v1/workspaces/{workspace['id']}/documents/{doc}/privacy"
    sanitized = client.post(base + "/sanitize")
    assert sanitized.status_code == 200
    download = client.get(base + "/masked-download")
    assert download.status_code == 200
    assert download.text == sanitized.json()["text"]
    assert download.text.count("[[AEGIS:TOKEN:") == 6
    assert download.text.count("[REDACTED:password_assignment]") == 2
    for value in ("Atlas", "Orion", "Smith", "Brown", "2026", "DEMO", "KEY]", "TOKEN]"):
        assert value not in download.text
