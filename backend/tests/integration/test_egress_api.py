"""Tests for user-controlled external egress (Settings switch).

Turning sending on requires a valid signature over a single-use challenge from
the desktop shell; turning it off needs no signature. Off by default.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient


def _register_key(client: TestClient) -> Ed25519PrivateKey:
    key = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    assert (
        client.post("/api/v1/approvals/desktop-key", json={"public_key": public_b64}).status_code
        == 204
    )
    return key


def _enable_user_controlled(app) -> None:
    app.state.settings = app.state.settings.model_copy(update={"egress_user_controlled": True})


def test_egress_off_by_default(client: TestClient) -> None:
    body = client.get("/api/v1/egress").json()
    assert body["enabled"] is False
    assert body["user_controlled"] is False


def test_enable_requires_valid_signature(client: TestClient, app) -> None:
    _enable_user_controlled(app)
    key = _register_key(client)
    challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]

    # A wrong signature is rejected; sending stays off.
    bad = base64.b64encode(b"not a signature".ljust(64, b"x")).decode()
    rejected = client.post("/api/v1/egress/enable", json={"signature_b64": bad})
    assert rejected.status_code == 403
    assert client.get("/api/v1/egress").json()["enabled"] is False

    # The right signature over the issued challenge turns it on.
    signature = base64.b64encode(key.sign(base64.b64decode(challenge))).decode()
    ok = client.post("/api/v1/egress/enable", json={"signature_b64": signature})
    assert ok.status_code == 200, ok.text
    assert ok.json()["enabled"] is True
    assert client.get("/api/v1/egress").json()["enabled"] is True


def test_challenge_cannot_be_replayed(client: TestClient, app) -> None:
    _enable_user_controlled(app)
    key = _register_key(client)
    challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]
    signature = base64.b64encode(key.sign(base64.b64decode(challenge))).decode()

    first = client.post("/api/v1/egress/enable", json={"signature_b64": signature})
    assert first.status_code == 200
    # Same signature again: the challenge was consumed.
    replay = client.post("/api/v1/egress/enable", json={"signature_b64": signature})
    assert replay.status_code == 409
    assert replay.json()["error"]["code"] == "egress_challenge_invalid"


def test_disable_needs_no_signature(client: TestClient, app) -> None:
    _enable_user_controlled(app)
    key = _register_key(client)
    challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]
    signature = base64.b64encode(key.sign(base64.b64decode(challenge))).decode()
    enabled = client.post("/api/v1/egress/enable", json={"signature_b64": signature})
    assert enabled.status_code == 200

    disabled = client.post("/api/v1/egress/disable")
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False


def test_not_user_controlled_blocks_changes(client: TestClient) -> None:
    # Default fixture has egress_user_controlled=False.
    assert client.post("/api/v1/egress/challenge").status_code == 409
    assert client.post("/api/v1/egress/disable").status_code == 409


def test_egress_change_is_audited_without_values(client: TestClient, app) -> None:
    _enable_user_controlled(app)
    key = _register_key(client)
    challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]
    signature = base64.b64encode(key.sign(base64.b64decode(challenge))).decode()
    client.post("/api/v1/egress/enable", json={"signature_b64": signature})
    client.post("/api/v1/egress/disable")

    events = client.get("/api/v1/audit/events?event_type=egress.enabled").json()
    assert events["total"] == 1
    # The audit payload carries no key, signature or value.
    payload = events["items"][0]["payload"]
    assert "signature" not in str(payload)
    assert set(payload) <= {"source"}
