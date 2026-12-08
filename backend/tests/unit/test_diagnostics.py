"""Tests for local-only structured logging and the diagnostics bundle."""

from __future__ import annotations

import json
import logging

from app.audit_engine.service import record_event
from app.core.diagnostics import BUNDLE_FORMAT_VERSION, collect_diagnostics
from app.core.logging import JsonLogFormatter, SecretRedactingFilter


def _make_record(message: str, **extra) -> logging.LogRecord:
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_json_formatter_emits_single_line_json() -> None:
    record = _make_record("hello world", request_id="abc123")
    SecretRedactingFilter().filter(record)
    line = JsonLogFormatter().format(record)
    assert "\n" not in line
    payload = json.loads(line)
    assert payload["message"] == "hello world"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["request_id"] == "abc123"


def test_json_formatter_never_leaks_credentials() -> None:
    record = _make_record("key=sk-proj-abcdefghijklmnopqrstuvwxyz0123456789")
    SecretRedactingFilter().filter(record)
    payload = json.loads(JsonLogFormatter().format(record))
    assert "sk-proj-" not in payload["message"]


def test_diagnostics_bundle_is_redacted_and_local(tmp_path) -> None:
    from app.config import Settings
    from app.core.database import Database
    from app.encrypted_storage.blob_store import BlobStoreFactory
    from app.workspace.schemas import WorkspaceCreate
    from app.workspace.service import create_workspace

    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        _env_file=None,
    )
    settings.ensure_directories()
    database = Database(settings.database_path)
    database.migrate()
    blobs = BlobStoreFactory(settings.blobs_dir, b"\x00" * 32)
    session = database.session_factory()
    try:
        create_workspace(
            session,
            WorkspaceCreate(name="Diag WS"),
            default_mode="strict_local",
            blobs=blobs,
        )
        record_event(session, "diagnostics.test", payload={"note": "safe"})
        session.commit()
        bundle = collect_diagnostics(settings, session)
    finally:
        session.close()
        database.dispose()

    assert bundle["bundle_format_version"] == BUNDLE_FORMAT_VERSION
    assert bundle["environment"]["version"]
    assert bundle["counts"]["workspaces_active"] == 1
    assert bundle["counts"]["audit_events"] >= 1
    assert bundle["audit_chain"]["ok"] is True
    # No filesystem paths or secrets are exposed by design.
    serialized = json.dumps(bundle)
    assert str(settings.data_dir) not in serialized
    assert "telemetry" in bundle
