"""Document ingestion endpoints.

Uploads are validated server-side before persistence. The declared content type
is never trusted; the type is detected from bytes. Originals are stored
encrypted and never leave the machine.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from pydantic import BaseModel

from app.api.dependencies import (
    BlobFactoryDep,
    SessionDep,
    SettingsDep,
    require_token,
)
from app.core.exceptions import AegisError
from app.document_engine import service
from app.document_engine.schemas import (
    ChunkList,
    ChunkOut,
    DocumentList,
    DocumentOut,
)
from app.document_engine.validation import UploadRejectedError

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents",
    tags=["documents"],
    dependencies=[Depends(require_token)],
)

# Rejections that are the client's fault, mapped to their HTTP status.
_REJECTION_STATUS = {
    "payload_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "unsupported_type": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    "type_mismatch": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    "empty_file": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


class ExtractedContentOut(BaseModel):
    format_version: int
    text: str
    page_count: int | None
    provenance: list[dict[str, int | str]]


def _rejection_error(exc: UploadRejectedError) -> AegisError:
    error = AegisError(exc.message)
    error.code = exc.code
    error.status_code = _REJECTION_STATUS.get(exc.code, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return error


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    workspace_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    declared_media_type: Annotated[str | None, Form()] = None,
    allow_duplicate: Annotated[bool, Form()] = False,
) -> DocumentOut:
    # Enforce the size cap on the stream itself, not only the declared
    # Content-Length, then validate content before anything is persisted.
    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)

    try:
        document = service.ingest_document(
            session,
            workspace_id=workspace_id,
            filename=file.filename,
            content=content,
            claimed_media_type=declared_media_type,
            max_bytes=max_bytes,
            blobs=blobs,
            allow_duplicate=allow_duplicate,
        )
    except UploadRejectedError as exc:
        raise _rejection_error(exc) from exc

    return DocumentOut.model_validate(document)


@router.get("", response_model=DocumentList)
def list_documents(workspace_id: str, session: SessionDep) -> DocumentList:
    items = service.list_documents(session, workspace_id)
    return DocumentList(
        items=[DocumentOut.model_validate(item) for item in items],
        total=len(items),
    )


@router.post("/{document_id}/parse", response_model=DocumentOut)
def parse_document(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> DocumentOut:
    document = service.parse_document(
        session, workspace_id, document_id, blobs=blobs, settings=settings
    )
    return DocumentOut.model_validate(document)


@router.get("/{document_id}/content", response_model=ExtractedContentOut)
def get_extracted_content(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> ExtractedContentOut:
    try:
        content = service.read_extracted(
            session, workspace_id, document_id, blobs=blobs
        )
    except ValueError as exc:
        if str(exc) == "document_not_parsed":
            error = AegisError("Document has not been parsed")
            error.code = "document_not_parsed"
            error.status_code = status.HTTP_409_CONFLICT
            raise error from exc
        raise
    return ExtractedContentOut.model_validate(content)


@router.get("/{document_id}/chunks", response_model=ChunkList)
def get_chunks(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> ChunkList:
    try:
        data = service.read_chunks(session, workspace_id, document_id, blobs=blobs)
    except ValueError as exc:
        if str(exc) == "document_not_parsed":
            error = AegisError("Document has not been parsed")
            error.code = "document_not_parsed"
            error.status_code = status.HTTP_409_CONFLICT
            raise error from exc
        raise
    items = [ChunkOut.model_validate(item) for item in data["chunks"]]
    return ChunkList(
        document_id=str(data["document_id"]),
        chunk_count=int(data["chunk_count"]),
        items=items,
        total=len(items),
    )


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(workspace_id: str, document_id: str, session: SessionDep) -> DocumentOut:
    return DocumentOut.model_validate(service.get_document(session, workspace_id, document_id))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    workspace_id: str, document_id: str, session: SessionDep, blobs: BlobFactoryDep
) -> Response:
    service.delete_document(session, workspace_id, document_id, blobs=blobs)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
