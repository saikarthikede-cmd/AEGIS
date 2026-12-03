"""Integration tests for the workspace REST API."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_is_public_and_reports_mode(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["operating_mode"] == "strict_local"
    assert body["checks"] == {"database": "ok", "keyring": "ok"}


def test_workspace_lifecycle(client: TestClient) -> None:
    created = client.post(
        "/api/v1/workspaces",
        json={"name": "Payment Review", "description": "PCI scope"},
    )
    assert created.status_code == 201
    workspace = created.json()
    assert workspace["name"] == "Payment Review"
    assert workspace["mode"] == "strict_local"
    assert workspace["id"]

    listed = client.get("/api/v1/workspaces")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    fetched = client.get(f"/api/v1/workspaces/{workspace['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["description"] == "PCI scope"

    renamed = client.patch(
        f"/api/v1/workspaces/{workspace['id']}", json={"name": "Payment Review v2"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Payment Review v2"

    deleted = client.delete(f"/api/v1/workspaces/{workspace['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/workspaces/{workspace['id']}").status_code == 404


def test_duplicate_active_name_is_rejected(client: TestClient) -> None:
    assert client.post("/api/v1/workspaces", json={"name": "Alpha"}).status_code == 201
    duplicate = client.post("/api/v1/workspaces", json={"name": "alpha"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_name_can_be_reused_after_deletion(client: TestClient) -> None:
    first = client.post("/api/v1/workspaces", json={"name": "Reusable"}).json()
    client.delete(f"/api/v1/workspaces/{first['id']}")
    assert client.post("/api/v1/workspaces", json={"name": "Reusable"}).status_code == 201


def test_blank_name_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/workspaces", json={"name": "   "})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_unknown_fields_are_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/workspaces", json={"name": "X", "is_admin": True}
    )
    assert response.status_code == 422


def test_missing_workspace_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/workspaces/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
