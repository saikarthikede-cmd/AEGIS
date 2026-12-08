"""Tests for the cumulative disclosure ledger and policy rule R11 (anti-mosaic)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.audit_engine.ledger_service import (
    cumulative_summary,
    list_disclosures,
    record_disclosure,
    workspace_cumulative_bytes,
)
from app.config import Settings
from app.main import create_app
from app.policy_engine import engine
from app.policy_engine.contracts import Classification, Decision, DisclosureRequest


def _req(**overrides: object) -> DisclosureRequest:
    base = dict(
        mode="controlled_external",
        classification=Classification.INTERNAL,
        provider="groq",
        agent="security_analysis",
        task="review",
        payload_hash="a" * 64,
        approval_hash="a" * 64,
        policy_version=engine.POLICY_VERSION,
        sanitized=True,
        has_residual_secrets=False,
    )
    base.update(overrides)
    return DisclosureRequest(**base)  # type: ignore[arg-type]


def test_r11_allows_within_budget() -> None:
    decision = engine.evaluate(
        _req(payload_bytes=100, cumulative_bytes=0, cumulative_limit_bytes=1000)
    )
    assert decision.decision is Decision.ALLOW


def test_r11_denies_when_budget_would_be_exceeded() -> None:
    decision = engine.evaluate(
        _req(payload_bytes=600, cumulative_bytes=500, cumulative_limit_bytes=1000)
    )
    assert decision.decision is Decision.DENY
    assert "R11_cumulative" in decision.matched_rules


def test_r11_bound_disabled_allows_large() -> None:
    decision = engine.evaluate(
        _req(payload_bytes=10_000_000, cumulative_bytes=10_000_000, cumulative_limit_bytes=None)
    )
    assert decision.decision is Decision.ALLOW


def test_ledger_records_and_totals_only_allowed() -> None:
    import os
    import tempfile
    from pathlib import Path

    from app.core.database import Database
    from app.encrypted_storage.blob_store import BlobStoreFactory
    from app.workspace.schemas import WorkspaceCreate
    from app.workspace.service import create_workspace

    tmp = Path(tempfile.mkdtemp())
    settings = Settings(
        environment="test", dev_mode=False, data_dir=tmp / "data", log_level="ERROR",
        _env_file=None,
    )
    settings.ensure_directories()
    db = Database(settings.database_path)
    db.migrate()
    blobs = BlobStoreFactory(settings.blobs_dir, os.urandom(32))
    session = db.session_factory()
    try:
        ws = create_workspace(
            session, WorkspaceCreate(name="Ledger WS"), default_mode="strict_local", blobs=blobs
        )
        common = dict(
            workspace_id=ws.id, provider="groq", agent="security_analysis", task="review",
            payload_hash="h" * 64, policy_version="1",
        )
        record_disclosure(session, payload_bytes=100, decision="allowed", reason="ok", **common)
        record_disclosure(session, payload_bytes=50, decision="denied", reason="R3", **common)
        record_disclosure(session, payload_bytes=200, decision="allowed", reason="ok", **common)
        session.commit()

        records, total = list_disclosures(session, workspace_id=ws.id)
        assert total == 3
        summary = cumulative_summary(session, ws.id)
        assert summary["allowed_count"] == 2
        assert summary["denied_count"] == 1
        # Denied attempts never add to the cumulative allowed total.
        assert summary["cumulative_bytes"] == 300
        assert workspace_cumulative_bytes(session, ws.id) == 300
    finally:
        session.close()
        db.dispose()


def test_disclosures_endpoint_lists_and_summarises(tmp_path) -> None:
    settings = Settings(
        environment="test", dev_mode=False, data_dir=tmp_path / "data", log_level="ERROR",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        workspace = client.post("/api/v1/workspaces", json={"name": "W"}).json()
        response = client.get(
            "/api/v1/audit/disclosures", params={"workspace_id": workspace["id"]}
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["items"] == []
        assert body["summary"]["cumulative_bytes"] == 0
