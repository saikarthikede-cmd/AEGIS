"""Authenticated local result retrieval."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import BlobFactoryDep, SessionDep, require_token
from app.core.exceptions import NotFoundError
from app.document_engine.schemas import ResultOut
from app.encrypted_storage.blob_store import BlobNotFoundError
from app.provider_gateway.result_broker import read_result
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/workspaces/{workspace_id}/results",
    tags=["results"],
    dependencies=[Depends(require_token)],
)


@router.get("/{result_id}", response_model=ResultOut)
def get_result(
    workspace_id: str,
    result_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> ResultOut:
    workspace_service.get_workspace(session, workspace_id)
    try:
        result = read_result(blobs=blobs, workspace_id=workspace_id, result_id=result_id)
    except BlobNotFoundError as exc:
        raise NotFoundError("Result not found") from exc
    if result.get("workspace_id") != workspace_id or result.get("result_id") != result_id:
        raise NotFoundError("Result not found")
    return ResultOut.model_validate(result)
