"""Integration test for the data-rollback path (docs/ROLLBACK.md).

Proves the runbook's data leg end-to-end: export an encrypted backup, restore it
into a fresh empty directory, then boot a real application against the restored
data and confirm health plus audit-chain integrity. Windows-only (DPAPI).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.audit_engine.service import verify_chain
from app.config import Settings
from app.encrypted_storage.backup import export_backup, restore_backup
from app.main import create_app

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="Backup/restore requires Windows DPAPI"
)

PASSPHRASE = "rollback integration passphrase"
FREE_PORT = 8794


def _seed_data(tmp_path: Path) -> Settings:
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        workspace = client.post("/api/v1/workspaces", json={"name": "Rollback WS"}).json()
        uploaded = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents",
            files={"file": ("notes.txt", b"rollback content secret 42", "text/plain")},
        ).json()
        assert (
            client.post(
                f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse"
            ).status_code
            == 200
        )
    return settings


def test_backup_restore_then_boot_is_healthy_and_chain_verifies(tmp_path) -> None:
    source = _seed_data(tmp_path)
    backup = tmp_path / "pre-upgrade.aegisbak"
    export_backup(source.data_dir, backup, PASSPHRASE, port=FREE_PORT)

    restored_dir = tmp_path / "restored"
    restored_dir.mkdir()
    restore_backup(backup, restored_dir, PASSPHRASE, port=FREE_PORT)

    # Boot the application against the restored data directory.
    restored_settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=restored_dir,
        log_level="ERROR",
        _env_file=None,
    )
    app = create_app(restored_settings)
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200, health.text
        body = health.json()
        assert body["status"] == "ok"
        assert body["checks"] == {"database": "ok", "keyring": "ok"}

        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        workspaces = client.get("/api/v1/workspaces").json()
        assert workspaces["total"] == 1

        # The restored audit chain must be intact.
        session = app.state.db.session_factory()
        try:
            ok, first_bad = verify_chain(session)
        finally:
            session.close()
        assert ok is True, f"audit chain broke at sequence {first_bad}"
