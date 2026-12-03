"""Integration tests for workspace service behaviour and audit side effects."""

from __future__ import annotations

import pytest

from app.audit_engine.service import verify_chain
from app.core.exceptions import ConflictError, NotFoundError
from app.encrypted_storage.blob_store import BlobNotFoundError
from app.workspace import service
from app.workspace.schemas import WorkspaceCreate, WorkspaceUpdate


def _session(app):
    return app.state.db.session_factory()


def test_create_and_list(client, app) -> None:
    session = _session(app)
    created = service.create_workspace(
        session,
        WorkspaceCreate(name="Alpha", description="first"),
        default_mode="strict_local",
        blobs=app.state.blobs,
    )
    assert created.mode == "strict_local"
    assert [w.id for w in service.list_workspaces(session)] == [created.id]
    session.close()


def test_duplicate_names_are_case_insensitive(client, app) -> None:
    session = _session(app)
    service.create_workspace(
        session, WorkspaceCreate(name="Alpha"), default_mode="strict_local", blobs=app.state.blobs
    )
    with pytest.raises(ConflictError):
        service.create_workspace(
            session,
            WorkspaceCreate(name="ALPHA"),
            default_mode="strict_local",
            blobs=app.state.blobs,
        )
    session.close()


def test_update_and_audit_chain(client, app) -> None:
    session = _session(app)
    workspace = service.create_workspace(
        session, WorkspaceCreate(name="Alpha"), default_mode="strict_local", blobs=app.state.blobs
    )
    service.update_workspace(session, workspace.id, WorkspaceUpdate(mode="controlled_external"))
    assert service.get_workspace(session, workspace.id).mode == "controlled_external"
    ok, bad_seq = verify_chain(session)
    assert ok is True and bad_seq is None
    session.close()


def test_delete_soft_deletes_and_destroys_blobs(client, app) -> None:
    session = _session(app)
    workspace = service.create_workspace(
        session, WorkspaceCreate(name="Alpha"), default_mode="strict_local", blobs=app.state.blobs
    )
    store = app.state.blobs.for_workspace(workspace.id)
    store.put("doc", b"secret")

    service.delete_workspace(session, workspace.id, blobs=app.state.blobs)

    with pytest.raises(NotFoundError):
        service.get_workspace(session, workspace.id)
    with pytest.raises(BlobNotFoundError):
        store.get("doc")
    session.close()


def test_audit_payloads_are_redacted(client, app) -> None:
    from app.audit_engine.service import record_event

    session = _session(app)
    event = record_event(
        session, "test.event", payload={"password": "hunter2-SECRET", "note": "ok"}
    )
    session.commit()
    assert "hunter2-SECRET" not in event.payload_json
    session.close()
