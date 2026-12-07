"""Workspace lifecycle service.

Workspace deletion is a security operation: metadata is soft-deleted for audit
continuity while encrypted blobs are destroyed immediately.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit_engine.service import record_event
from app.core.exceptions import ConflictError, NotFoundError
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.workspace.models import Workspace
from app.workspace.schemas import WorkspaceCreate, WorkspaceUpdate

logger = logging.getLogger(__name__)


def _active(query):  # type: ignore[no-untyped-def]
    return query.where(Workspace.deleted_at.is_(None))


def create_workspace(
    session: Session,
    data: WorkspaceCreate,
    *,
    default_mode: str,
    blobs: BlobStoreFactory,
) -> Workspace:
    existing = session.execute(
        _active(select(Workspace)).where(func.lower(Workspace.name) == data.name.lower())
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("A workspace with this name already exists")

    workspace = Workspace(
        name=data.name,
        description=data.description,
        mode=data.mode or default_mode,
        classification=data.classification,
    )
    session.add(workspace)
    session.flush()

    # Materialise the encrypted store directory so a future upload cannot
    # accidentally write into a different workspace namespace.
    blobs.for_workspace(workspace.id)

    record_event(
        session,
        "workspace.created",
        workspace_id=workspace.id,
        payload={"name": workspace.name, "mode": workspace.mode},
    )
    session.commit()
    session.refresh(workspace)
    logger.info("workspace created id=%s mode=%s", workspace.id, workspace.mode)
    return workspace


def list_workspaces(session: Session) -> list[Workspace]:
    return list(
        session.execute(_active(select(Workspace)).order_by(Workspace.created_at.desc()))
        .scalars()
        .all()
    )


def get_workspace(
    session: Session, workspace_id: str, *, include_deleted: bool = False
) -> Workspace:
    query = select(Workspace).where(Workspace.id == workspace_id)
    if not include_deleted:
        query = query.where(Workspace.deleted_at.is_(None))
    workspace = session.execute(query).scalar_one_or_none()
    if workspace is None:
        raise NotFoundError("Workspace not found")
    return workspace


def update_workspace(
    session: Session, workspace_id: str, data: WorkspaceUpdate
) -> Workspace:
    workspace = get_workspace(session, workspace_id)
    changed: dict[str, str] = {}

    if data.name is not None and data.name != workspace.name:
        clash = session.execute(
            _active(select(Workspace)).where(
                func.lower(Workspace.name) == data.name.lower(),
                Workspace.id != workspace.id,
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise ConflictError("A workspace with this name already exists")
        changed["name"] = data.name
        workspace.name = data.name

    if data.description is not None:
        changed["description"] = "updated"
        workspace.description = data.description

    if data.mode is not None and data.mode != workspace.mode:
        changed["mode"] = data.mode
        workspace.mode = data.mode

    if data.classification is not None and data.classification != workspace.classification:
        changed["classification"] = data.classification
        workspace.classification = data.classification

    if changed:
        workspace.updated_at = datetime.now(UTC)
        record_event(
            session,
            "workspace.updated",
            workspace_id=workspace.id,
            payload={"changed": changed},
        )
        session.commit()
        session.refresh(workspace)
    return workspace


def delete_workspace(
    session: Session, workspace_id: str, *, blobs: BlobStoreFactory
) -> None:
    workspace = get_workspace(session, workspace_id)
    workspace.deleted_at = datetime.now(UTC)
    workspace.updated_at = workspace.deleted_at
    removed = blobs.for_workspace(workspace.id).destroy()
    # Revoke any outstanding approvals before the workspace is gone so no stale
    # authorization survives (defence in depth alongside blob destruction).
    from app.provider_gateway.approval_service import revoke_for_workspace

    revoked = revoke_for_workspace(session, workspace.id)
    record_event(
        session,
        "workspace.deleted",
        workspace_id=workspace.id,
        payload={"blobs_destroyed": removed, "approvals_revoked": len(revoked)},
    )
    session.commit()
    logger.info("workspace deleted id=%s blobs_destroyed=%d", workspace.id, removed)
