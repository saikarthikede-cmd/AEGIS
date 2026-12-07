"""Integration tests for the read-only Audit Center API."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_audit_events_are_listed_newest_first(client: TestClient, workspace: dict) -> None:
    # Creating a workspace records an audit event; fetch the page.
    response = client.get("/api/v1/audit/events")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert body["items"]
    first = body["items"][0]
    assert {"seq", "event_type", "actor", "payload", "entry_hash", "prev_hash"} <= set(first)
    # Newest first: sequence numbers must be descending.
    seqs = [item["seq"] for item in body["items"]]
    assert seqs == sorted(seqs, reverse=True)


def test_audit_events_can_filter_by_workspace(client: TestClient, workspace: dict) -> None:
    response = client.get("/api/v1/audit/events", params={"workspace_id": workspace["id"]})
    assert response.status_code == 200
    for item in response.json()["items"]:
        assert item["workspace_id"] == workspace["id"]


def test_audit_pagination_reports_total_and_offset(client: TestClient, workspace: dict) -> None:
    response = client.get("/api/v1/audit/events", params={"limit": 1, "offset": 0})
    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert len(body["items"]) <= 1


def test_audit_chain_verifies(client: TestClient, workspace: dict) -> None:
    response = client.get("/api/v1/audit/verify")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["first_bad_seq"] is None
    assert body["event_count"] >= 1


def test_audit_requires_token(app) -> None:
    from fastapi.testclient import TestClient as _TestClient

    with _TestClient(app) as unauthenticated:
        assert unauthenticated.get("/api/v1/audit/events").status_code == 401
        assert unauthenticated.get("/api/v1/audit/verify").status_code == 401
