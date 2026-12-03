"""Security regression tests for local API access control."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.security


def test_workspaces_require_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/workspaces", headers={"X-AEGIS-Token": ""})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_wrong_token_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/workspaces", headers={"X-AEGIS-Token": "wrong-token"})
    assert response.status_code == 401


def test_bearer_token_is_accepted(client: TestClient, app) -> None:
    response = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {app.state.api_token}"},
    )
    assert response.status_code == 200


def test_security_headers_are_present(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]


def test_foreign_host_header_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Host": "attacker.example"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_host"


def test_disallowed_cors_origin_is_not_echoed(client: TestClient) -> None:
    response = client.options(
        "/api/v1/workspaces",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_allowed_origin_is_echoed(client: TestClient) -> None:
    response = client.options(
        "/api/v1/workspaces",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_token_is_never_exposed_by_health(client: TestClient, app) -> None:
    body = client.get("/api/v1/health").text
    assert app.state.api_token not in body


def test_oversized_declared_body_is_rejected(settings) -> None:
    small = Settings(
        environment="test",
        dev_mode=False,
        data_dir=settings.data_dir,
        max_upload_mb=1,
        log_level="WARNING",
        _env_file=None,
    )
    application = create_app(small)
    with TestClient(application) as test_client:
        payload = {"name": "x", "description": "y" * (1024 * 1024 + 100)}
        response = test_client.post(
            "/api/v1/workspaces",
            json=payload,
            headers={"X-AEGIS-Token": application.state.api_token},
        )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
