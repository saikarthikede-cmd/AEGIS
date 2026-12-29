"""Name detection fails closed in the running app (v1.2 D4.1, rule 7).

When name detection is enabled but the model cannot be loaded, detection must
raise rather than silently skip names, so a preview or scan is refused instead of
producing an under-masked payload.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.privacy_engine import names
from app.privacy_engine.detectors import configure_name_detection, detect

pytestmark = pytest.mark.integration


def test_scan_is_refused_when_name_model_is_missing(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        operating_mode="strict_local",
        log_level="WARNING",
        name_detection_enabled=True,
        name_model_cache=tmp_path / "missing-model",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        workspace = client.post("/api/v1/workspaces", json={"name": "Fail Closed"}).json()
        uploaded = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents",
            files={"file": ("a.txt", b"Contact Asha Verma about the invoice.", "text/plain")},
        ).json()
        client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse"
        )
        response = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/privacy/scan"
        )
    # Detection fails closed: the scan does not silently succeed with names missing.
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "name_detection_unavailable"


def test_detect_raises_when_enabled_without_model(tmp_path: Path) -> None:
    names.reset_name_detector()
    configure_name_detection(enabled=True, model_dir=tmp_path / "absent")
    try:
        with pytest.raises(names.NameDetectionUnavailable):
            detect("Contact Asha Verma now.")
    finally:
        configure_name_detection(enabled=False, model_dir=None)
        names.reset_name_detector()


def test_detect_raises_when_enabled_with_no_model_dir() -> None:
    """Enabled but no model folder set must fail closed, not silently skip."""
    names.reset_name_detector()
    configure_name_detection(enabled=True, model_dir=None)
    try:
        with pytest.raises(names.NameDetectionUnavailable):
            detect("Contact Asha Verma now.")
    finally:
        configure_name_detection(enabled=False, model_dir=None)
        names.reset_name_detector()


def test_reveal_returns_only_workspace_token_value_without_audit(client: TestClient, app) -> None:
    from app.privacy_engine.contracts import Category
    from app.privacy_engine.tokenmap import TokenVault

    workspace = client.post("/api/v1/workspaces", json={"name": "Reveal"}).json()
    vault = TokenVault.open(workspace["id"], blobs=app.state.blobs)
    with vault.transaction():
        token = vault.token_for(Category.PERSON, "Asha Verma")
        vault.save()

    before = client.get("/api/v1/audit/events").json()["total"]
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/privacy/reveal",
        json={"token": token},
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"value": "Asha Verma"}
    after = client.get("/api/v1/audit/events").json()["total"]
    assert after == before

    unknown = client.post(
        f"/api/v1/workspaces/{workspace['id']}/privacy/reveal",
        json={"token": "[[AEGIS:TOKEN:" + "0" * 32 + "]]"},
    )
    assert unknown.status_code == 409
    assert unknown.json()["error"]["code"] == "token_not_revealable"


def test_reveal_does_not_cross_workspace(client: TestClient, app) -> None:
    from app.privacy_engine.contracts import Category
    from app.privacy_engine.tokenmap import TokenVault

    first = client.post("/api/v1/workspaces", json={"name": "Reveal One"}).json()
    second = client.post("/api/v1/workspaces", json={"name": "Reveal Two"}).json()
    vault = TokenVault.open(first["id"], blobs=app.state.blobs)
    with vault.transaction():
        token = vault.token_for(Category.PERSON, "Asha Verma")
        vault.save()
    response = client.post(
        f"/api/v1/workspaces/{second['id']}/privacy/reveal", json={"token": token}
    )
    assert response.status_code == 409
    assert "Asha Verma" not in response.text


def test_reveal_requires_the_access_token(client: TestClient, app) -> None:
    workspace = client.post("/api/v1/workspaces", json={"name": "Reveal Auth"}).json()
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/privacy/reveal",
        json={"token": "[[AEGIS:TOKEN:" + "0" * 32 + "]]"},
        headers={"X-AEGIS-Token": ""},
    )
    assert response.status_code == 401


def test_reveal_never_returns_a_secret(client: TestClient, app) -> None:
    """Secrets are redacted, not tokenized, so there is no token to reveal."""
    workspace = client.post("/api/v1/workspaces", json={"name": "Reveal Secret"}).json()
    # A secret marker is not a reversible token; the reveal route refuses it.
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/privacy/reveal",
        json={"token": "secret:api_key:1:2"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "token_not_revealable"


def test_reveal_writes_no_log_or_audit_value(client: TestClient, app, caplog) -> None:
    from app.privacy_engine.contracts import Category
    from app.privacy_engine.tokenmap import TokenVault

    workspace = client.post("/api/v1/workspaces", json={"name": "Reveal NoLog"}).json()
    vault = TokenVault.open(workspace["id"], blobs=app.state.blobs)
    with vault.transaction():
        token = vault.token_for(Category.EMAIL, "quiet.reveal@example.test")
        vault.save()
    import logging

    with caplog.at_level(logging.DEBUG):
        response = client.post(
            f"/api/v1/workspaces/{workspace['id']}/privacy/reveal", json={"token": token}
        )
    assert response.status_code == 200
    assert "quiet.reveal@example.test" not in caplog.text
    assert "quiet.reveal@example.test" not in client.get("/api/v1/audit/events").text

