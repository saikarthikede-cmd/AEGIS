"""HTTP-level tests for intelligence endpoints (no real model required)."""

from __future__ import annotations

import hashlib
import math

from fastapi.testclient import TestClient

from app.api.routes import intelligence


class DeterministicEmbedder:
    model_name = "test-hash-embedder-v1"
    dimension = 32

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            slot = (
                int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big")
                % self.dimension
            )
            vector[slot] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _upload_parse(client: TestClient, workspace_id: str, name: str, body: bytes) -> str:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": (name, body, "text/plain")},
    )
    document_id = uploaded.json()["id"]
    client.post(f"/api/v1/workspaces/{workspace_id}/documents/{document_id}/parse")
    return document_id


def test_model_status_reports_unavailable_without_provisioning(
    client: TestClient, workspace
) -> None:
    response = client.get(f"/api/v1/workspaces/{workspace['id']}/intelligence/model")
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_index_and_search_flow_via_api(client: TestClient, monkeypatch, workspace) -> None:
    monkeypatch.setattr(intelligence, "_embedder", lambda settings: DeterministicEmbedder())
    _upload_parse(
        client,
        workspace["id"],
        "arch.txt",
        b"database architecture persistence layer",
    )

    built = client.post(f"/api/v1/workspaces/{workspace['id']}/intelligence/index")
    assert built.status_code == 200, built.text
    assert built.json()["chunk_count"] >= 1

    searched = client.post(
        f"/api/v1/workspaces/{workspace['id']}/intelligence/search",
        json={"query": "architecture", "limit": 5},
    )
    assert searched.status_code == 200
    hits = searched.json()["hits"]
    assert hits and hits[0]["workspace_id"] == workspace["id"]

    context = client.post(
        f"/api/v1/workspaces/{workspace['id']}/intelligence/context",
        json={"query": "architecture", "limit": 5, "max_tokens": 100},
    )
    assert context.status_code == 200
    assert context.json()["source_refs"]


def test_search_before_index_returns_conflict(client: TestClient, monkeypatch, workspace) -> None:
    monkeypatch.setattr(intelligence, "_embedder", lambda settings: DeterministicEmbedder())
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/intelligence/search",
        json={"query": "anything"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "workspace_index_unavailable"


def test_intelligence_requires_auth(client: TestClient, workspace) -> None:
    response = client.post(
        f"/api/v1/workspaces/{workspace['id']}/intelligence/search",
        json={"query": "x"},
        headers={"X-AEGIS-Token": ""},
    )
    assert response.status_code == 401
