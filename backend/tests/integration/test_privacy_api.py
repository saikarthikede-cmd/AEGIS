"""Integration tests for privacy scanning and encrypted, metadata-only reports."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.encrypted_storage.blob_store import BlobNotFoundError
from app.privacy_engine.contracts import report_blob_id


def test_name_detection_status_is_safe_and_authenticated(client: TestClient, monkeypatch) -> None:
    from app.privacy_engine import detectors, names

    monkeypatch.setattr(detectors, "name_detection_enabled", lambda: True)
    monkeypatch.setattr(names, "name_detection_status", lambda: "loading")
    response = client.get("/api/v1/privacy/name-detection-status")
    assert response.status_code == 200
    assert response.json() == {
        "status": "loading",
        "message": "Preparing name detection. This normally takes a few seconds.",
    }
    assert "path" not in response.text.lower()

    unauthenticated = client.get(
        "/api/v1/privacy/name-detection-status",
        headers={"X-AEGIS-Token": ""},
    )
    assert unauthenticated.status_code == 401


def test_name_detection_status_explains_unavailable_and_disabled(
    client: TestClient, monkeypatch
) -> None:
    from app.privacy_engine import detectors, names

    monkeypatch.setattr(detectors, "name_detection_enabled", lambda: True)
    monkeypatch.setattr(names, "name_detection_status", lambda: "unavailable")
    unavailable = client.get("/api/v1/privacy/name-detection-status").json()
    assert unavailable["status"] == "unavailable"
    assert "refused" in unavailable["message"].lower()

    monkeypatch.setattr(detectors, "name_detection_enabled", lambda: False)
    disabled = client.get("/api/v1/privacy/name-detection-status").json()
    assert disabled["status"] == "disabled"


def _upload_parse(
    client: TestClient, workspace_id: str, body: bytes, name: str = "notes.txt"
) -> str:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": (name, body, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    parsed = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}/parse"
    )
    assert parsed.status_code == 200
    return document_id


def test_scan_reports_findings_without_leaking_values(client: TestClient, workspace) -> None:
    body = (
        b"Contact jane.doe@example.com about the server at 10.0.0.5.\n"
        b"AWS key AKIAIOSFODNN7EXAMPLE is rotated.\n"
        b"password=SuperSecret123\n"
    )
    document_id = _upload_parse(client, workspace["id"], body)
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/scan"
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["finding_count"] >= 3
    assert report["has_secrets"] is True
    assert "AKIAIOSFODNN7EXAMPLE" not in response.text
    assert "SuperSecret123" not in response.text
    assert "jane.doe@example.com" not in response.text


def test_scan_rejects_unparsed_document(client: TestClient, workspace) -> None:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("a.txt", b"data", "text/plain")},
    ).json()
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/privacy/scan"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_not_parsed"


def test_report_is_encrypted_at_rest(client: TestClient, app, workspace) -> None:
    body = b"secret AKIAIOSFODNN7EXAMPLE here"
    document_id = _upload_parse(client, workspace["id"], body)
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/scan")

    path = app.state.blobs.for_workspace(workspace["id"])._path(report_blob_id(document_id))
    raw = path.read_bytes()
    assert b"AKIAIOSFODNN7EXAMPLE" not in raw
    assert b"email" not in raw


def test_get_report_before_scan_returns_conflict(client: TestClient, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], b"hello world")
    response = client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/report"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "report_not_found"


def test_scan_is_workspace_scoped(client: TestClient, workspace) -> None:
    other = client.post("/api/v1/workspaces", json={"name": "Other"}).json()
    document_id = _upload_parse(client, workspace["id"], b"data")
    response = client.post(
        f"/api/v1/workspaces/{other['id']}/documents/{document_id}/privacy/scan"
    )
    assert response.status_code == 404


def test_scan_requires_auth(client: TestClient, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], b"data")
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/scan",
        headers={"X-AEGIS-Token": ""},
    )
    assert response.status_code == 401


def test_report_corruption_fails_closed(client: TestClient, app, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], b"email jane@example.com")
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/scan")
    store = app.state.blobs.for_workspace(workspace["id"])
    store.put(report_blob_id(document_id), b"{not json")

    from app.privacy_engine.service import read_report

    session = app.state.db.session_factory()
    try:
        with pytest.raises(ValueError, match="report_corrupt"):
            read_report(session, workspace["id"], document_id, blobs=app.state.blobs)
    finally:
        session.close()


def test_delete_document_removes_privacy_report(client: TestClient, app, workspace) -> None:
    document_id = _upload_parse(client, workspace["id"], b"secret AKIAIOSFODNN7EXAMPLE")
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/privacy/scan")
    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(report_blob_id(document_id))
    response = client.delete(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}"
    )
    assert response.status_code == 204
    with pytest.raises(BlobNotFoundError):
        store.get(report_blob_id(document_id))
