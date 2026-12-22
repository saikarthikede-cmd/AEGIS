"""Encrypted backup/restore and master-key rotation tests (Windows DPAPI)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.encrypted_storage.backup import (
    BackupError,
    export_backup,
    recover_rotation,
    restore_backup,
    rotate_master_key,
)
from app.encrypted_storage.blob_store import BlobStoreError, BlobStoreFactory
from app.main import create_app

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="Backup and rotation require Windows DPAPI"
)

PASSPHRASE = "correct horse battery staple"
# A port nothing is listening on, so the "backend stopped" guard passes.
FREE_PORT = 8791


def _build_app_with_data(tmp_path: Path) -> Settings:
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
        workspace = client.post("/api/v1/workspaces", json={"name": "Backup WS"}).json()
        uploaded = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents",
            files={"file": ("notes.txt", b"secret cron schedule at 03:00 UTC", "text/plain")},
        ).json()
        parsed = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse"
        )
        assert parsed.status_code == 200, parsed.text
        return settings


def test_export_then_restore_round_trips_data(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    destination = tmp_path / "snapshot.aegisbak"

    result = export_backup(settings.data_dir, destination, PASSPHRASE, port=FREE_PORT)
    assert result["blob_count"] >= 1
    assert destination.is_file()
    # The archive must be ciphertext, not a readable ZIP, and reveal no plaintext.
    raw = destination.read_bytes()
    assert raw.startswith(b"AEGISBK1")
    assert b"PK\x03\x04" not in raw
    assert b"secret cron schedule" not in raw

    restored = tmp_path / "restored"
    restored.mkdir()
    outcome = restore_backup(destination, restored, PASSPHRASE, port=FREE_PORT)
    assert outcome["workspace_count"] == 1
    assert outcome["blob_count"] >= 1
    assert (restored / "aegis.db").is_file()
    assert (restored / "secrets" / "master.key.dpapi").is_file()

    # The restored master key must decrypt the restored blobs.
    from app.encrypted_storage.keyring import Keyring

    master_key = Keyring(restored / "secrets").master_key()
    restored_blobs = BlobStoreFactory(restored / "blobs", master_key)
    stored = [path for path in (restored / "blobs").rglob("*.bin")]
    assert stored, "expected restored blobs"
    any_workspace = stored[0].relative_to(restored / "blobs").parts[0]
    assert restored_blobs.for_workspace(any_workspace).iter_blob_paths()


def test_wrong_passphrase_is_rejected(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    destination = tmp_path / "snapshot.aegisbak"
    export_backup(settings.data_dir, destination, PASSPHRASE, port=FREE_PORT)
    restored = tmp_path / "restored"
    restored.mkdir()
    with pytest.raises(BackupError):
        restore_backup(destination, restored, "a different passphrase entirely", port=FREE_PORT)
    # Nothing should be left behind in the destination after a failed restore.
    assert not any(restored.iterdir())


def test_tampered_backup_is_rejected(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    destination = tmp_path / "snapshot.aegisbak"
    export_backup(settings.data_dir, destination, PASSPHRASE, port=FREE_PORT)
    data = bytearray(destination.read_bytes())
    data[-20] ^= 0xFF  # corrupt ciphertext near the tag
    destination.write_bytes(bytes(data))
    restored = tmp_path / "restored"
    restored.mkdir()
    with pytest.raises(BackupError):
        restore_backup(destination, restored, PASSPHRASE, port=FREE_PORT)


def test_restore_refuses_non_empty_destination(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    destination = tmp_path / "snapshot.aegisbak"
    export_backup(settings.data_dir, destination, PASSPHRASE, port=FREE_PORT)
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "existing.txt").write_text("do not clobber")
    with pytest.raises(BackupError):
        restore_backup(destination, occupied, PASSPHRASE, port=FREE_PORT)
    assert (occupied / "existing.txt").read_text() == "do not clobber"


def test_export_refuses_when_backend_listening(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    destination = tmp_path / "snapshot.aegisbak"
    listener = __import__("socket").socket()
    listener.bind(("127.0.0.1", FREE_PORT))
    listener.listen(1)
    try:
        with pytest.raises(BackupError):
            export_backup(settings.data_dir, destination, PASSPHRASE, port=FREE_PORT)
    finally:
        listener.close()


def test_rotation_reencrypts_blobs_under_new_key(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    from app.core.database import Database
    from app.encrypted_storage.backup import collect_rotation_plan
    from app.encrypted_storage.keyring import Keyring

    old_key = Keyring(settings.secrets_dir).master_key()
    db = Database(settings.database_path)
    session = db.session_factory()
    try:
        plan = collect_rotation_plan(session)
    finally:
        session.close()
        db.dispose()
    result = rotate_master_key(settings.data_dir, plan, port=FREE_PORT)
    assert result["rotated_blobs"] >= 1
    new_key = Keyring(settings.secrets_dir).master_key()
    assert new_key != old_key

    workspace_id = next(settings.blobs_dir.iterdir()).name
    new_store = BlobStoreFactory(settings.blobs_dir, new_key).for_workspace(workspace_id)
    old_store = BlobStoreFactory(settings.blobs_dir, old_key).for_workspace(workspace_id)
    readable = [bid for bid in plan[workspace_id] if new_store.has(bid)]
    assert readable, "rotation produced no readable blobs under the new key"
    # The rotated ciphertext must authenticate under the new key and fail under the old.
    with pytest.raises(BlobStoreError):
        old_store.get(readable[0])
    assert new_store.get(readable[0])


def test_rotation_reencrypts_application_company_terms(tmp_path) -> None:
    settings = _build_app_with_data(tmp_path)
    from app.core.database import Database
    from app.encrypted_storage.backup import collect_rotation_plan
    from app.encrypted_storage.keyring import Keyring
    from app.privacy_engine.company_terms_service import (
        load_company_terms,
        save_company_terms,
    )

    app = create_app(settings)
    with TestClient(app):
        save_company_terms(app.state.blobs, ["Zentrix Logistics", "Project Kestrel"])

    old_key = Keyring(settings.secrets_dir).master_key()
    db = Database(settings.database_path)
    session = db.session_factory()
    try:
        plan = collect_rotation_plan(session)
    finally:
        session.close()
        db.dispose()

    rotate_master_key(settings.data_dir, plan, port=FREE_PORT)

    # After rotation the app-level blob must decrypt under the new key.
    new_key = Keyring(settings.secrets_dir).master_key()
    new_blobs = BlobStoreFactory(settings.blobs_dir, new_key)
    assert load_company_terms(new_blobs) == ["Zentrix Logistics", "Project Kestrel"]
    # And it must NOT decrypt under the old key.
    old_blobs = BlobStoreFactory(settings.blobs_dir, old_key)
    with pytest.raises(BlobStoreError):
        old_blobs.for_purpose("company-terms").get("company-terms:v1")


def test_recover_rotation_restores_previous_tree(tmp_path) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "secrets").mkdir(parents=True)
    (data_dir / "aegis.db").write_bytes(b"db")
    (data_dir / "secrets" / "master.key.dpapi").write_bytes(b"key")
    previous = tmp_path / "data.rotation-previous"
    staging = tmp_path / "data.rotating"
    import shutil

    shutil.copytree(data_dir, previous)
    shutil.copytree(data_dir, staging)
    # Simulate a crash after the first rename: live dir removed, previous present.
    shutil.rmtree(data_dir)
    recover_rotation(data_dir)
    assert (data_dir / "aegis.db").is_file()
    assert not previous.exists()
    assert not staging.exists()
