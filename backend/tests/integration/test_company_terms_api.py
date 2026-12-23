"""Integration tests for the company word-list routes (v1.2 task D5)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.company_terms import MAX_COMPANY_TERM_LENGTH, MAX_COMPANY_TERMS

pytestmark = pytest.mark.integration


def _timed_match(text: str) -> float:
    from app.privacy_engine.company_terms import detect_company_terms

    started = time.perf_counter()
    detect_company_terms(text)
    return time.perf_counter() - started


def test_empty_list_by_default(client: TestClient) -> None:
    response = client.get("/api/v1/company-terms")
    assert response.status_code == 200
    body = response.json()
    assert body["terms"] == []
    assert body["total"] == 0
    assert body["limit"] == MAX_COMPANY_TERMS


def test_add_list_remove_round_trip(client: TestClient) -> None:
    added = client.post(
        "/api/v1/company-terms",
        json={"terms": ["Zentrix Logistics", "Project Kestrel", "zentrix logistics"]},
    )
    assert added.status_code == 200, added.text
    # Duplicates are ignored case-insensitively.
    assert added.json()["terms"] == ["Zentrix Logistics", "Project Kestrel"]

    listed = client.get("/api/v1/company-terms").json()
    assert listed["total"] == 2

    removed = client.post(
        "/api/v1/company-terms/remove", json={"terms": ["project kestrel"]}
    )
    assert removed.status_code == 200
    assert removed.json()["terms"] == ["Zentrix Logistics"]


def test_import_from_text(client: TestClient) -> None:
    response = client.post(
        "/api/v1/company-terms/import",
        json={"text": "Acme Corp\n\n  Bluepeak Insurance  \nAcme Corp\n"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["terms"] == ["Acme Corp", "Bluepeak Insurance"]
    assert body["added"] == 2
    # One blank line and one duplicate are accounted for, by reason only.
    assert body["skipped"] == 2
    assert body["skip_reasons"] == {"blank": 1, "duplicate": 1}


def test_import_reports_too_long_lines(client: TestClient) -> None:
    long_term = "X" * (MAX_COMPANY_TERM_LENGTH + 1)
    response = client.post(
        "/api/v1/company-terms/import",
        json={"text": f"Good Term\n{long_term}\n"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["terms"] == ["Good Term"]
    assert body["skip_reasons"] == {"too_long": 1}
    assert body["skipped"] == 1
    assert long_term not in response.text


def test_list_change_cancels_pending_approvals(client: TestClient, app) -> None:
    """Any list change cancels pending approvals and records a counts-only event."""
    from app.provider_gateway.approval_models import Approval
    from app.provider_gateway.approval_service import create_approval

    session = app.state.db.session_factory()
    try:
        workspace = client.post("/api/v1/workspaces", json={"name": "Terms WS"}).json()
        pending = create_approval(
            session,
            workspace_id=workspace["id"],
            workspace_mode="controlled_external",
            classification="internal",
            provider="groq",
            agent="architecture_analysis",
            task="review",
            policy_version="2",
            payload_hash="a" * 64,
        )
        session.commit()
        pending_id = pending.id
    finally:
        session.close()

    response = client.post("/api/v1/company-terms", json={"terms": ["Zentrix Logistics"]})
    assert response.status_code == 200, response.text
    assert response.json()["approvals_cancelled"] == 1

    session = app.state.db.session_factory()
    try:
        approval = session.get(Approval, pending_id)
        assert approval is not None and approval.decision == "revoked"
    finally:
        session.close()

    events = client.get(
        "/api/v1/audit/events", params={"event_type": "company_terms.changed"}
    )
    assert events.status_code == 200
    assert events.json()["total"] >= 1
    # The audit payload carries counts only, never term values.
    assert "Zentrix Logistics" not in events.text


def test_unchanged_list_does_not_cancel_or_audit(client: TestClient) -> None:
    """Adding a duplicate changes nothing: no cancellation, no audit event."""
    client.post("/api/v1/company-terms", json={"terms": ["Zentrix Logistics"]})
    before = client.get(
        "/api/v1/audit/events", params={"event_type": "company_terms.changed"}
    ).json()["total"]

    response = client.post(
        "/api/v1/company-terms/import", json={"text": "Zentrix Logistics\n\n"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["added"] == 0
    assert body["approvals_cancelled"] == 0

    after = client.get(
        "/api/v1/audit/events", params={"event_type": "company_terms.changed"}
    ).json()["total"]
    assert after == before


def test_overlong_term_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/company-terms", json={"terms": ["x" * (MAX_COMPANY_TERM_LENGTH + 1)]}
    )
    assert response.status_code == 422


def test_registering_terms_masks_them_in_detection(client: TestClient) -> None:
    client.post("/api/v1/company-terms", json={"terms": ["Zentrix Logistics"]})
    from app.privacy_engine.detectors import detect

    found = [f for f in detect("The client Zentrix Logistics signed.")]
    assert any(f.category.value == "company_term" for f in found)


def test_terms_are_encrypted_at_rest(client: TestClient, app) -> None:
    marker = "Sentinel Client Nine"
    client.post("/api/v1/company-terms", json={"terms": [marker]})
    # The company-terms blob must be ciphertext, not plaintext on disk.
    blobs: BlobStoreFactory = app.state.blobs
    store = blobs.for_purpose("company-terms")
    path = store.path_for("company-terms:v1")
    assert path.is_file()
    assert marker.encode() not in path.read_bytes()
    assert store.get("company-terms:v1")  # decrypts


def test_audit_event_carries_counts_not_values(client: TestClient) -> None:
    marker = "Secret Client Avocado"
    client.post("/api/v1/company-terms", json={"terms": [marker]})
    events = client.get("/api/v1/audit/events", params={"event_type": "company_terms.changed"})
    assert events.status_code == 200
    body = events.json()
    assert body["total"] >= 1
    assert marker not in events.text

def test_matching_is_fast_with_5000_terms(client: TestClient) -> None:
    # Build a large list, then confirm matching stays linear on 100 KB of text.
    terms = [f"Client {i} Ltd" for i in range(MAX_COMPANY_TERMS)]
    client.post("/api/v1/company-terms", json={"terms": terms})

    text = ("The quick brown fox jumps over the lazy dog. " * 2500)[:100_000]
    # Warm up (the first call pays import/cache costs), then take the best of
    # several runs. The trie makes matching ~0.07s here, while a first-word
    # bucket regression is ~11s, so a best-of-N bound well below the regression
    # still catches it without flaking on a loaded CI runner.
    _timed_match(text)
    elapsed = min(_timed_match(text) for _ in range(3))
    assert elapsed < 0.5, f"matching took {elapsed:.3f}s on 100 KB with 5000 terms"
