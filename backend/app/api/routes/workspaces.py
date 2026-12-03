"""Workspace CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    BlobFactoryDep,
    SessionDep,
    SettingsDep,
    require_token,
)
from app.workspace import service
from app.workspace.schemas import (
    WorkspaceCreate,
    WorkspaceList,
    WorkspaceOut,
    WorkspaceUpdate,
)

router = APIRouter(
    prefix="/workspaces",
    tags=["workspaces"],
    dependencies=[Depends(require_token)],
)


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> WorkspaceOut:
    workspace = service.create_workspace(
        session, payload, default_mode=settings.operating_mode, blobs=blobs
    )
    return WorkspaceOut.model_validate(workspace)


@router.get("", response_model=WorkspaceList)
def list_workspaces(session: SessionDep) -> WorkspaceList:
    items = service.list_workspaces(session)
    return WorkspaceList(
        items=[WorkspaceOut.model_validate(item) for item in items],
        total=len(items),
    )


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(workspace_id: str, session: SessionDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(service.get_workspace(session, workspace_id))


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(
    workspace_id: str, payload: WorkspaceUpdate, session: SessionDep
) -> WorkspaceOut:
    return WorkspaceOut.model_validate(service.update_workspace(session, workspace_id, payload))


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: str, session: SessionDep, blobs: BlobFactoryDep
) -> Response:
    service.delete_workspace(session, workspace_id, blobs=blobs)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
