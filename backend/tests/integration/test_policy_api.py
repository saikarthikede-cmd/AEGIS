"""Integration tests for the policy API and workspace classification."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_workspace_defaults_to_protected(client: TestClient) -> None:
    workspace = client.post("/api/v1/workspaces", json={"name": "Default"}).json()
    assert workspace["classification"] == "protected"


def test_workspace_classification_can_be_set_and_updated(client: TestClient) -> None:
    created = client.post(
        "/api/v1/workspaces",
        json={"name": "Public One", "classification": "public"},
    ).json()
    assert created["classification"] == "public"
    updated = client.patch(
        f"/api/v1/workspaces/{created['id']}", json={"classification": "internal"}
    ).json()
    assert updated["classification"] == "internal"


def test_policy_info_is_publicly_consistent(client: TestClient) -> None:
    response = client.get("/api/v1/policies")
    assert response.status_code == 200
    body = response.json()
    assert body["default"] == "deny"
    assert "groq" in body["allowed_providers"]


def test_evaluate_strict_local_denies(client: TestClient, workspace) -> None:
    # Default workspace is strict_local.
    response = client.post(
        "/api/v1/policies/evaluate",
        json={
            "workspace_id": workspace["id"],
            "provider": "groq",
            "agent": "security_analysis",
            "task": "review",
            "payload": "hello",
            "sanitized": True,
            "residual_secrets": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "deny"
    assert "R1_strict_local" in response.json()["matched_rules"]


def test_evaluate_controlled_external_with_matching_approval_allows(
    client: TestClient, app
) -> None:
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Controlled", "mode": "controlled_external", "classification": "internal"},
    ).json()

    # First, get the payload hash the policy will compute.
    probe = client.post(
        "/api/v1/policies/evaluate",
        json={
            "workspace_id": workspace["id"],
            "provider": "groq",
            "agent": "security_analysis",
            "task": "review",
            "payload": "sanitized text",
            "sanitized": True,
            "residual_secrets": False,
        },
    ).json()
    assert probe["decision"] == "deny"  # no approval yet
    payload_hash = probe["payload_hash"]
    assert payload_hash

    approved = client.post(
        "/api/v1/policies/evaluate",
        json={
            "workspace_id": workspace["id"],
            "provider": "groq",
            "agent": "security_analysis",
            "task": "review",
            "payload": "sanitized text",
            "approval_hash": payload_hash,
            "sanitized": True,
            "residual_secrets": False,
        },
    ).json()
    assert approved["decision"] == "allow"
    assert approved["allowed"] is True


def test_evaluate_rejects_unknown_workspace(client: TestClient) -> None:
    response = client.post(
        "/api/v1/policies/evaluate",
        json={"workspace_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 404


def test_evaluate_requires_auth(client: TestClient, workspace) -> None:
    response = client.post(
        "/api/v1/policies/evaluate",
        json={"workspace_id": workspace["id"]},
        headers={"X-AEGIS-Token": ""},
    )
    assert response.status_code == 401
