"""Release checks (A2.4): a Protected workspace and a Local-only workspace are
refused at preview and cannot reach send, and sending is off on a fresh data
directory. These are the negative controls the v1.1 checklist depends on.
"""

from __future__ import annotations

import base64
import hashlib
import math

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from app.api.routes import approvals
from app.local_intelligence.service import build_workspace_index

pytestmark = pytest.mark.integration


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


def _ready_workspace(
    client: TestClient, app, monkeypatch, *, mode: str, classification: str
) -> str:
    monkeypatch.setattr(approvals, "_get_embedder", lambda _: FakeEmbedder())
    workspace = client.post(
        "/api/v1/workspaces",
        json={"name": f"{mode}-{classification}", "mode": mode, "classification": classification},
    ).json()
    wid = workspace["id"]
    uploaded = client.post(
        f"/api/v1/workspaces/{wid}/documents",
        files={
            "file": (
                "doc.txt",
                b"architecture notes about the queue and workers",
                "text/plain",
            )
        },
    ).json()
    client.post(f"/api/v1/workspaces/{wid}/documents/{uploaded['id']}/parse")
    session = app.state.db.session_factory()
    build_workspace_index(session, wid, blobs=app.state.blobs, embedder=FakeEmbedder())
    session.close()
    return wid


def _preview(client: TestClient, workspace_id: str) -> dict:
    return client.post(
        "/api/v1/approvals/preview",
        json={
            "workspace_id": workspace_id,
            "query": "architecture",
            "provider": "groq",
            "agent": "architecture_analysis",
            "task": "review",
        },
    ).json()


def test_sending_is_off_on_a_fresh_data_directory(client: TestClient) -> None:
    status = client.get("/api/v1/egress").json()
    assert status["enabled"] is False


def test_local_only_workspace_is_refused_at_preview(
    client: TestClient, app, monkeypatch
) -> None:
    wid = _ready_workspace(
        client, app, monkeypatch, mode="strict_local", classification="internal"
    )
    preview = _preview(client, wid)
    assert preview["approval_required"] is False
    assert preview["approval_id"] is None
    assert preview["policy"]["decision"] == "deny"
    assert "R1_strict_local" in preview["policy"]["matched_rules"]


def test_protected_workspace_is_refused_at_preview(client: TestClient, app, monkeypatch) -> None:
    wid = _ready_workspace(
        client, app, monkeypatch, mode="controlled_external", classification="protected"
    )
    preview = _preview(client, wid)
    assert preview["approval_required"] is False
    assert preview["approval_id"] is None
    assert preview["policy"]["reason"] == "protected_content_not_disclosable"
    assert "R5_protected" in preview["policy"]["matched_rules"]


def test_execute_is_blocked_while_sending_is_off(client: TestClient, app, monkeypatch) -> None:
    # A workspace that *is* eligible to send still cannot execute while the
    # sending switch is off: the gateway fails closed before any provider call.
    wid = _ready_workspace(
        client, app, monkeypatch, mode="controlled_external", classification="internal"
    )
    preview = _preview(client, wid)
    assert preview["approval_required"] is True
    assert preview["egress_enabled"] is False

    executed = client.post(f"/api/v1/approvals/{preview['approval_id']}/execute")
    assert executed.status_code == 503
    assert executed.json()["error"]["code"] == "egress_blocked"


@pytest.mark.parametrize(
    ("mode", "classification", "patch_body"),
    [
        ("strict_local", "internal", {"mode": "strict_local"}),
        (
            "controlled_external",
            "protected",
            {"classification": "protected"},
        ),
    ],
)
def test_workspace_becoming_ineligible_blocks_approved_send(
    client: TestClient,
    app,
    monkeypatch,
    mode: str,
    classification: str,
    patch_body: dict[str, str],
) -> None:
    """A previously valid approval cannot send after mode/classification tightens."""
    wid = _ready_workspace(
        client, app, monkeypatch, mode="controlled_external", classification="internal"
    )
    preview = _preview(client, wid)
    assert preview["approval_required"] is True

    signing_key = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        signing_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode("ascii")
    assert client.post(
        "/api/v1/approvals/desktop-key", json={"public_key": public_b64}
    ).status_code == 204
    signature = base64.b64encode(
        signing_key.sign(base64.b64decode(preview["challenge_b64"], validate=True))
    ).decode("ascii")
    approved = client.post(
        f"/api/v1/approvals/{preview['approval_id']}/approve",
        json={"signature_b64": signature},
    )
    assert approved.status_code == 200, approved.text

    changed = client.patch(f"/api/v1/workspaces/{wid}", json=patch_body)
    assert changed.status_code == 200, changed.text
    # Enable the config-backed gate for this isolated test so execution reaches
    # the policy recheck; no provider credential or transport is installed.
    app.state.settings.external_egress_enabled = True
    executed = client.post(f"/api/v1/approvals/{preview['approval_id']}/execute")
    assert executed.status_code == 403
    assert executed.json()["error"]["code"] == "egress_blocked"
