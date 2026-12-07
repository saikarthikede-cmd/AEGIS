"""Tests for approval lifecycle revocation on document/workspace deletion."""

from __future__ import annotations

import hashlib
import math

import pytest
from fastapi.testclient import TestClient

from app.api.routes import approvals
from app.local_intelligence.service import build_workspace_index


class FakeEmbedder:
    model_name = "test-embedder"
    dimension = 16

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            slot = (
                int.from_bytes(hashlib.sha256(word.encode()).digest()[:2], "big")
                % self.dimension
            )
            vector[slot] += 1
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    def embed_passages(self, texts):  # type: ignore[no-untyped-def]
        return [self._embed(t) for t in texts]

    def embed_query(self, text):  # type: ignore[no-untyped-def]
        return self._embed(text)

    def count_tokens(self, text):  # type: ignore[no-untyped-def]
        return max(1, len(text.split()))


def _preview(client: TestClient, workspace_id: str) -> dict:
    response = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace_id,
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _setup_workspace(client: TestClient, app) -> tuple[dict, str]:
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Revoke", "mode": "controlled_external", "classification": "internal"},
    ).json()
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("a.txt", b"architecture details", "text/plain")},
    ).json()
    client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    return workspace, uploaded["id"]


def test_document_delete_revokes_approval_and_destroys_payload(
    client: TestClient, app, monkeypatch
) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace, document_id = _setup_workspace(client, app)
    preview = _preview(client, workspace["id"])
    assert preview["approval_id"]

    from app.encrypted_storage.blob_store import BlobNotFoundError
    from app.provider_gateway.approval_models import approval_payload_blob_id

    store = app.state.blobs.for_workspace(workspace["id"])
    store.get(approval_payload_blob_id(preview["approval_id"]))

    client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}")

    session = app.state.db.session_factory()
    from app.provider_gateway.approval_service import find_approval

    assert find_approval(session, preview["approval_id"]).decision == "revoked"
    session.close()
    with pytest.raises(BlobNotFoundError):
        store.get(approval_payload_blob_id(preview["approval_id"]))


def test_workspace_delete_revokes_approvals(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace, _ = _setup_workspace(client, app)
    preview = _preview(client, workspace["id"])
    client.delete(f"/api/v1/workspaces/{workspace['id']}")
    session = app.state.db.session_factory()
    from app.provider_gateway.approval_service import find_approval

    assert find_approval(session, preview["approval_id"]).decision == "revoked"
    session.close()
