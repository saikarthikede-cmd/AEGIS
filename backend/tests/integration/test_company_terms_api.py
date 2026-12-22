"""Integration tests for the company word-list routes (v1.2 task D5)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.company_terms import MAX_COMPANY_TERM_LENGTH, MAX_COMPANY_TERMS

pytestmark = pytest.mark.integration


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
    assert response.json()["terms"] == ["Acme Corp", "Bluepeak Insurance"]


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
    from app.privacy_engine.company_terms import detect_company_terms

    text = ("The quick brown fox jumps over the lazy dog. " * 2500)[:100_000]
    started = time.perf_counter()
    detect_company_terms(text)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2, f"matching took {elapsed:.3f}s on 100 KB with 5000 terms"
