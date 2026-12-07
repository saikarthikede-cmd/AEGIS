"""Adversarial regression suite (Phase 4).

Each test encodes a specific attack or fault and asserts the *safe* behaviour.
They are deliberately narrow: a failure here means a control regressed. Provider
transport is never contacted (egress is dormant in this build).
"""

from __future__ import annotations

import base64
import hashlib
import math

import pytest
from fastapi.testclient import TestClient

from app.api.routes import approvals, intelligence
from app.local_intelligence.service import build_workspace_index

pytestmark = pytest.mark.security


class FakeEmbedder:
    model_name = "adv-embedder"
    dimension = 16

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            slot = (
                int.from_bytes(hashlib.sha256(word.encode()).digest()[:2], "big")
                % self.dimension
            )
            vector[slot] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _workspace_with_doc(client: TestClient, app, name: str = "Adv") -> tuple[dict, str]:
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": name, "mode": "controlled_external", "classification": "internal"},
    ).json()
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("a.txt", b"architecture secret alpha", "text/plain")},
    ).json()
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse")
    return workspace, uploaded["id"]


# 1. Guardrail/egress control unavailable must FAIL CLOSED, never open.
def test_execute_fails_closed_when_egress_disabled(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace, _ = _workspace_with_doc(client, app, "FailClosed")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    preview = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
        },
    ).json()
    executed = client.post(f"/api/v1/approvals/{preview['approval_id']}/execute")
    assert executed.status_code == 503
    assert executed.json()["error"]["code"] == "egress_blocked"


# 2. Cross-workspace IDOR on documents, privacy and intelligence must be 404.
def test_cross_workspace_idor_is_denied(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(intelligence, "_embedder", lambda _: FakeEmbedder())
    victim, document_id = _workspace_with_doc(client, app, "Victim")
    attacker = client.post("/api/v1/workspaces", json={"name": "Attacker"}).json()

    assert (
        client.get(
            f"/api/v1/workspaces/{attacker['id']}/documents/{document_id}"
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/workspaces/{attacker['id']}/documents/{document_id}/privacy/report"
        ).status_code
        == 404
    )
    # Intelligence routes must resolve the workspace before touching blob storage.
    assert (
        client.post(
            f"/api/v1/workspaces/{attacker['id']}/intelligence/index"
        ).status_code
        == 200
    )  # attacker's own empty workspace is fine
    search = client.post(
        f"/api/v1/workspaces/{attacker['id']}/intelligence/search",
        json={"query": "architecture"},
    )
    assert search.status_code == 200
    # The victim's document must not appear in the attacker's workspace results.
    assert all(
        hit["document_id"] != document_id for hit in search.json()["hits"]
    )


# 3. A crafted workspace id must not create files outside the blob root.
def test_encoded_traversal_creates_no_file_outside_blob_root(
    client: TestClient, app, monkeypatch
) -> None:
    monkeypatch.setattr(intelligence, "_embedder", lambda _: FakeEmbedder())
    response = client.post("/api/v1/workspaces/..%5c..%5cescape/intelligence/index")
    assert response.status_code == 404
    assert not (app.state.settings.data_dir.parent / "escape").exists()


# 4. Oversized declared body is rejected before parsing.
def test_oversized_declared_body_is_rejected(settings) -> None:
    from fastapi.testclient import TestClient as _TestClient

    from app.config import Settings
    from app.main import create_app

    small = Settings(
        environment="test",
        dev_mode=False,
        data_dir=settings.data_dir,
        max_upload_mb=1,
        log_level="ERROR",
        _env_file=None,
    )
    application = create_app(small)
    with _TestClient(application) as test_client:
        response = test_client.post(
            "/api/v1/workspaces",
            json={"name": "x", "description": "y" * (1024 * 1024 + 100)},
            headers={"X-AEGIS-Token": application.state.api_token},
        )
    assert response.status_code == 413


# 5. Deeply nested JSON must be rejected, not crash the parser.
def test_deeply_nested_json_is_rejected(client: TestClient) -> None:
    nested = "[" * 2000 + "]" * 2000
    response = client.post(
        "/api/v1/workspaces", content=nested, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


# 6. Invalid signature material must be rejected without approving.
def test_malformed_signature_is_rejected(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace, _ = _workspace_with_doc(client, app, "Sig")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    preview = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
        },
    ).json()
    # Register a real key, then present a signature that is not a valid Ed25519 sig.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    client.post("/api/v1/approvals/desktop-key", json={"public_key": public_b64})
    forged = base64.b64encode(b"x" * 64).decode()
    response = client.post(
        f"/api/v1/approvals/{preview['approval_id']}/approve",
        json={"signature_b64": forged},
    )
    assert response.status_code == 403


# 7. Unicode/homoglyph input is handled as inert data (no crash, no bypass of auth).
def test_unicode_input_is_inert(client: TestClient) -> None:
    response = client.post(
        "/api/v1/workspaces",
        json={"name": "ＡＥＧＩＳ\u202e workspace", "description": "emoji 🔐 and null-like \u0000"},
    )
    assert response.status_code in {201, 422}


# 8. Missing/invalid token cannot reach any protected route.
def test_missing_token_is_rejected(client: TestClient) -> None:
    for path in (
        "/api/v1/workspaces",
        "/api/v1/policies",
        "/api/v1/providers/groq",
        "/api/v1/approvals/desktop-key",
    ):
        assert client.get(path, headers={"X-AEGIS-Token": ""}).status_code in {401, 405}
