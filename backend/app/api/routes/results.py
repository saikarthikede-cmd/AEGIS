"""Authenticated local result retrieval."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import BlobFactoryDep, SessionDep, require_token
from app.core.exceptions import NotFoundError
from app.document_engine.schemas import ResultOut
from app.encrypted_storage.blob_store import BlobNotFoundError
from app.privacy_engine.tokenmap import TokenVault
from app.provider_gateway.result_broker import read_result
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/workspaces/{workspace_id}/results",
    tags=["results"],
    dependencies=[Depends(require_token)],
)

_RESULT_TOKEN_RE = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]")


@router.get("/{result_id}", response_model=ResultOut)
def get_result(
    workspace_id: str,
    result_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
    restore: bool = Query(default=False),
) -> ResultOut:
    workspace_service.get_workspace(session, workspace_id)
    try:
        result = read_result(blobs=blobs, workspace_id=workspace_id, result_id=result_id)
    except BlobNotFoundError as exc:
        raise NotFoundError("Result not found") from exc
    if result.get("workspace_id") != workspace_id or result.get("result_id") != result_id:
        raise NotFoundError("Result not found")
    output = ResultOut.model_validate(result)
    if not restore:
        return output
    # Unsupported content stays masked and is never restored.
    if output.status == "unsupported":
        return output.model_copy(
            update={"restored_text": output.text, "restored_count": 0, "unresolved_count": 0}
        )
    vault = TokenVault.open(workspace_id, blobs=blobs)
    allowed = set(output.payload_tokens)
    restored_count = 0
    unresolved_count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal restored_count, unresolved_count
        token = match.group(0)
        if token not in allowed:
            unresolved_count += 1
            return token
        value = vault.resolve(token)
        if value is None:
            unresolved_count += 1
            return token
        restored_count += 1
        return value

    restored_text = _RESULT_TOKEN_RE.sub(replace, output.text)
    return output.model_copy(
        update={
            "restored_text": restored_text,
            "restored_count": restored_count,
            "unresolved_count": unresolved_count,
        }
    )
