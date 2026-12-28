"""Approval/gateway API tests; all provider transport remains dormant or mocked."""

from __future__ import annotations

import base64
import hashlib
import math

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from app.api.routes import approvals
from app.local_intelligence.service import build_workspace_index


class FakeEmbedder:
    model_name = "test-embedder"
    dimension = 32

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            idx = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big") % self.dimension
            vector[idx] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _upload_parse(client: TestClient, workspace_id: str, content: bytes) -> str:
    uploaded = client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={"file": ("doc.txt", content, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["id"]
    parsed = client.post(f"/api/v1/workspaces/{workspace_id}/documents/{doc_id}/parse")
    assert parsed.json()["status"] == "parsed"
    return doc_id


def test_preview_is_exact_sanitized_and_pending_until_tauri_signature(
    client: TestClient, app, monkeypatch
) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={
            "name": "Approval Workspace",
            "mode": "controlled_external",
            "classification": "internal",
        },
    ).json()
    _upload_parse(
        client,
        workspace["id"],
        b"Database architecture uses PostgreSQL. Contact alice@example.com. "
        b"Test key AKIAIOSFODNN7EXAMPLE.",
    )
    session = app.state.db.session_factory()
    build_workspace_index(
        session,
        workspace["id"],
        blobs=app.state.blobs,
        embedder=FakeEmbedder(),
    )
    session.close()

    key = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    registered = client.post("/api/v1/approvals/desktop-key", json={"public_key": public_b64})
    assert registered.status_code == 204

    response = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "How is the database designed?",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "architecture review",
            "limit": 5,
            "max_tokens": 200,
        },
    )
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["approval_required"] is True
    assert preview["egress_enabled"] is False
    assert "alice@example.com" not in preview["payload"]
    assert "AKIAIOSFODNN7EXAMPLE" not in preview["payload"]
    assert "[[AEGIS:TOKEN:" in preview["payload"]
    assert preview["payload_hash"]
    assert preview["challenge_b64"]

    # Preview is pending, not silently approved.
    session = app.state.db.session_factory()
    from app.provider_gateway.approval_service import find_approval

    approval = find_approval(session, preview["approval_id"])
    assert approval.decision == "pending"
    assert approval.payload_hash == preview["payload_hash"]
    session.close()

    # Tauri-held private key signs the opaque challenge; backend verifies it.
    signature = base64.b64encode(key.sign(base64.b64decode(preview["challenge_b64"]))).decode()
    approved = client.post(
        f"/api/v1/approvals/{preview['approval_id']}/approve",
        json={"signature_b64": signature},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["decision"] == "approved"

    # This build is dormant: execution endpoint must fail before credential lookup/HTTP.
    executed = client.post(f"/api/v1/approvals/{preview['approval_id']}/execute")
    assert executed.status_code == 503
    assert executed.json()["error"]["code"] == "egress_blocked"

    # The monitor records the real blocked execution attempt without sending data.
    tasks = client.get(f"/api/v1/workspaces/{workspace['id']}/tasks")
    assert tasks.status_code == 200
    assert tasks.json()["total"] == 1
    assert tasks.json()["items"][0]["status"] == "blocked"
    assert tasks.json()["items"][0]["error_code"] == "external_egress_disabled"


def test_preview_items_and_extra_mask_are_value_free(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "D6 Items", "mode": "controlled_external", "classification": "internal"},
    ).json()
    _upload_parse(
        client,
        workspace["id"],
        b"Quarterly data is confidential. Contact alice@example.com for the review.",
    )
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()

    base = {
        "workspace_id": workspace["id"],
        "query": "Summarize Quarterly data",
        "provider": "groq",
        "agent": "architecture_analysis",
        "task": "review",
    }
    first = client.post("/api/v1/approvals/preview", json=base)
    assert first.status_code == 200, first.text
    response = client.post(
        "/api/v1/approvals/preview", json={**base, "extra_masks": ["Quarterly data"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"]
    required_keys = {"id", "category", "label", "action", "count", "can_unmask"}
    assert all(set(item) == required_keys for item in body["items"])
    marked = next(item for item in body["items"] if item["category"] == "user_marked")
    assert marked["action"] == "tokenized"
    assert "Quarterly data" not in str(body["items"])
    assert "[[AEGIS:TOKEN:" in body["payload"]
    assert "Quarterly data" not in body["payload"]
    assert "user_message" in body["review"] and "system_message" in body["review"]
    events = client.get(
        "/api/v1/audit/events", params={"event_type": "privacy.review_changed"}
    )
    assert events.status_code == 200
    assert "Quarterly data" not in events.text


def test_unmask_changes_exact_payload_and_rejects_previous_pending(
    client: TestClient, app, monkeypatch
) -> None:
    from app.provider_gateway.approval_models import Approval

    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "D6 Unmask", "mode": "controlled_external", "classification": "internal"},
    ).json()
    _upload_parse(
        client, workspace["id"], b"Contact alice@example.com about the architecture review."
    )
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()

    request = {
        "workspace_id": workspace["id"],
        "query": "Review the architecture",
        "provider": "groq",
        "agent": "architecture_analysis",
        "task": "review",
    }
    first = client.post("/api/v1/approvals/preview", json=request)
    assert first.status_code == 200, first.text
    first_body = first.json()
    email_item = next(item for item in first_body["items"] if item["category"] == "email")
    assert email_item["can_unmask"] is True

    second = client.post(
        "/api/v1/approvals/preview", json={**request, "unmask": [email_item["id"]]}
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert first_body["payload_hash"] != second_body["payload_hash"]
    assert "alice@example.com" in second_body["payload"]
    assert "alice@example.com" not in first_body["payload"]

    session = app.state.db.session_factory()
    try:
        previous = session.get(Approval, first_body["approval_id"])
        assert previous is not None and previous.decision == "rejected"
    finally:
        session.close()
    replaced = client.get(
        "/api/v1/audit/events", params={"event_type": "approval.preview_replaced"}
    )
    changed = client.get(
        "/api/v1/audit/events", params={"event_type": "privacy.review_changed"}
    )
    assert replaced.status_code == changed.status_code == 200
    assert replaced.json()["total"] >= 1 and changed.json()["total"] >= 1
    assert "alice@example.com" not in replaced.text + changed.text


def test_unmatched_extra_mask_is_reported_without_masking(
    client: TestClient, app, monkeypatch
) -> None:
    """A "Hide this" selection not present in the payload must be reported."""
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "D6 Unmatched", "mode": "controlled_external", "classification": "internal"},
    ).json()
    _upload_parse(
        client,
        workspace["id"],
        b"Quarterly data is confidential. Contact alice@example.com for the review.",
    )
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()

    base = {
        "workspace_id": workspace["id"],
        "query": "Summarize the review",
        "provider": "groq",
        "agent": "architecture_analysis",
        "task": "review",
    }
    # "Nowhere text" is not in the question or the sources.
    response = client.post(
        "/api/v1/approvals/preview",
        json={**base, "extra_masks": ["Nowhere text"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["unmatched_masks"] == ["Nowhere text"]
    assert not any(item["category"] == "user_marked" for item in body["items"])
    assert "Nowhere text" not in body["payload"]

    # A mask that is present is applied and not reported as unmatched.
    present = client.post(
        "/api/v1/approvals/preview",
        json={**base, "extra_masks": ["Quarterly data"]},
    ).json()
    assert present["unmatched_masks"] == []
    assert any(item["category"] == "user_marked" for item in present["items"])


def test_preview_rejects_protected_workspace_without_creating_approval(
    client: TestClient, app, monkeypatch
) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Protected", "mode": "controlled_external", "classification": "protected"},
    ).json()
    _upload_parse(client, workspace["id"], b"internal architecture details")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    response = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
        },
    )
    assert response.status_code == 200
    assert response.json()["approval_required"] is False
    assert response.json()["policy"]["reason"] == "protected_content_not_disclosable"
    assert response.json()["approval_id"] is None


def test_demo_file_preview_allows_internal_controlled_external(
    client: TestClient, app, monkeypatch
) -> None:
    from pathlib import Path

    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={
            "name": "Synthetic Vendor Review",
            "mode": "controlled_external",
            "classification": "internal",
        },
    ).json()
    demo = Path(__file__).parents[3] / "demo" / "synthetic_vendor_review.txt"
    _upload_parse(client, workspace["id"], demo.read_bytes())
    session = app.state.db.session_factory()
    build_workspace_index(
        session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder()
    )
    session.close()

    response = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "Which findings are rated High and what remediation is recommended?",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "synthetic vendor review",
            "limit": 8,
            "max_tokens": 512,
        },
    )
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["policy"]["decision"] == "allow"
    assert preview["approval_required"] is True
    assert preview["approval_id"] is not None


def test_preview_refuses_empty_context_without_creating_approval(
    client: TestClient, app, monkeypatch
) -> None:
    """A search with no usable hits must not produce an approvable empty payload."""
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Empty", "mode": "controlled_external", "classification": "internal"},
    ).json()
    # Build an index over a parsed document whose only chunk exceeds the context
    # budget, so assembly selects nothing.
    _upload_parse(client, workspace["id"], b"short architecture note")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()

    response = client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace["id"],
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
            "max_tokens": 1,
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "no_matching_content"
    # No approval was created.
    from app.provider_gateway.approval_models import Approval

    session = app.state.db.session_factory()
    assert session.query(Approval).count() == 0
    session.close()


def test_preview_enforces_cumulative_limit_before_creating_approval(
    client: TestClient, app, monkeypatch
) -> None:
    """R11 is applied at preview time, not only at send time."""
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Limit", "mode": "controlled_external", "classification": "internal"},
    ).json()
    _upload_parse(
        client,
        workspace["id"],
        b"architecture " * 200,
    )
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()

    # Shrink the workspace's cumulative limit so any payload exceeds it.
    app.state.settings.disclosure_cumulative_limit_bytes = 10
    try:
        response = client.post(
            "/api/v1/approvals/preview",
            json={
                "workspace_id": workspace["id"],
                "query": "architecture",
                "provider": "groq",
                "agent": "architecture_analysis",
                "task": "review",
                "max_tokens": 512,
            },
        )
    finally:
        app.state.settings.disclosure_cumulative_limit_bytes = 100_000
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["approval_required"] is False
    assert body["approval_id"] is None
    assert body["policy"]["reason"] == "cumulative_disclosure_limit_exceeded"


def test_approval_signature_replacement_key_is_rejected(client: TestClient) -> None:
    first = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    second = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert client.post(
        "/api/v1/approvals/desktop-key",
        json={"public_key": base64.b64encode(first).decode()},
    ).status_code == 204
    response = client.post(
        "/api/v1/approvals/desktop-key",
        json={"public_key": base64.b64encode(second).decode()},
    )
    assert response.status_code == 409


def test_forged_approval_signature_is_rejected(client: TestClient, app, monkeypatch) -> None:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Controlled", "mode": "controlled_external", "classification": "internal"},
    ).json()
    _upload_parse(client, workspace["id"], b"architecture details")
    session = app.state.db.session_factory()
    build_workspace_index(session, workspace["id"], blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    key = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    client.post("/api/v1/approvals/desktop-key", json={"public_key": public_b64})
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
    forged = base64.b64encode(b"not an ed25519 signature".ljust(64, b"x")).decode()
    response = client.post(
        f"/api/v1/approvals/{preview['approval_id']}/approve",
        json={"signature_b64": forged},
    )
    assert response.status_code == 403
    session = app.state.db.session_factory()
    from app.provider_gateway.approval_service import find_approval

    assert find_approval(session, preview["approval_id"]).decision == "pending"
    session.close()
