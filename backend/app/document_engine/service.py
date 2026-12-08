"""Document ingestion service.

Owns the upload lifecycle: validate → store encrypted original → record audit.
Parsing is a separate concern (see ``parsers``); this module only ensures bytes
are safely validated and persisted. Document content is written to the encrypted
blob store and never to SQLite.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit_engine.service import record_event
from app.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.document_engine.chunker import chunk_document
from app.document_engine.models import Document
from app.document_engine.parser_worker import (
    ParserTimeoutError,
    ParserWorkerError,
    run_parser_isolated,
)
from app.document_engine.parsers.base import DocumentParseError, ExtractedBlock, ExtractedText
from app.document_engine.validation import ValidatedUpload, validate_upload
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.contracts import report_blob_id, sanitized_blob_id
from app.provider_gateway.approval_models import approval_payload_blob_id
from app.provider_gateway.approval_service import revoke_for_document
from app.workspace.models import Workspace

logger = logging.getLogger(__name__)


def original_blob_id(document_id: str) -> str:
    """Deterministic blob identifier for a document's original bytes."""
    return f"document:{document_id}:original"


def extracted_blob_id(document_id: str) -> str:
    """Deterministic blob identifier for extracted text and provenance."""
    return f"document:{document_id}:extracted:v1"


def chunks_blob_id(document_id: str) -> str:
    """Deterministic blob identifier for the chunk index (metadata + text)."""
    return f"document:{document_id}:chunks:v1"


def _active(query):  # type: ignore[no-untyped-def]
    return query.where(Document.deleted_at.is_(None))


def _require_workspace(session: Session, workspace_id: str) -> Workspace:
    workspace = session.execute(
        select(Workspace).where(
            Workspace.id == workspace_id, Workspace.deleted_at.is_(None)
        )
    ).scalar_one_or_none()
    if workspace is None:
        raise NotFoundError("Workspace not found")
    return workspace


def ingest_document(
    session: Session,
    *,
    workspace_id: str,
    filename: str | None,
    content: bytes,
    claimed_media_type: str | None,
    max_bytes: int,
    blobs: BlobStoreFactory,
    allow_duplicate: bool = False,
) -> Document:
    """Validate and store an uploaded document as an encrypted original.

    The original bytes are written to the workspace-scoped encrypted blob store.
    A ``Document`` metadata row is created with status ``uploaded``.

    If an active document with the same SHA-256 already exists in the workspace,
    the upload is rejected with :class:`ConflictError` unless ``allow_duplicate``
    is true. This prevents silent duplicate ingestion.

    Raises:
        NotFoundError: if the workspace does not exist or is deleted.
        ConflictError: if the content already exists and duplicates are not allowed.
        UploadRejectedError: if validation fails (the caller maps this to HTTP).
    """
    # Fail fast on a missing workspace before touching the blob store.
    _require_workspace(session, workspace_id)

    validated: ValidatedUpload = validate_upload(
        filename=filename,
        content=content,
        max_bytes=max_bytes,
        claimed_media_type=claimed_media_type,
    )

    if not allow_duplicate:
        existing = session.execute(
            _active(select(Document)).where(
                Document.workspace_id == workspace_id,
                Document.sha256 == validated.sha256,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                "An identical document already exists in this workspace"
            )

    document = Document(
        workspace_id=workspace_id,
        original_filename=validated.original_filename,
        media_type=validated.media_type,
        size_bytes=validated.size_bytes,
        sha256=validated.sha256,
        status="uploaded",
    )
    session.add(document)
    session.flush()

    # Store the original bytes encrypted under the workspace key. AAD binding
    # ties the ciphertext to this workspace and blob id.
    store = blobs.for_workspace(workspace_id)
    store.put(original_blob_id(document.id), validated.content)

    record_event(
        session,
        "document.uploaded",
        workspace_id=workspace_id,
        payload={
            "document_id": document.id,
            "media_type": document.media_type,
            "size_bytes": document.size_bytes,
            "sha256": document.sha256,
        },
    )
    session.commit()
    session.refresh(document)
    logger.info(
        "document ingested id=%s workspace=%s type=%s bytes=%d",
        document.id,
        workspace_id,
        document.media_type,
        document.size_bytes,
    )
    return document


def list_documents(session: Session, workspace_id: str) -> list[Document]:
    _require_workspace(session, workspace_id)
    return list(
        session.execute(
            _active(select(Document))
            .where(Document.workspace_id == workspace_id)
            .order_by(Document.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_document(session: Session, workspace_id: str, document_id: str) -> Document:
    document = session.execute(
        _active(select(Document)).where(
            Document.id == document_id, Document.workspace_id == workspace_id
        )
    ).scalar_one_or_none()
    if document is None:
        raise NotFoundError("Document not found")
    return document


def read_original(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> bytes:
    """Return the decrypted original bytes for a document."""
    document = get_document(session, workspace_id, document_id)
    return blobs.for_workspace(workspace_id).get(original_blob_id(document.id))


def _extract(media_type: str, content: bytes, *, settings: Settings | None) -> ExtractedText:
    """Return extracted content from the isolated worker.

    The timeout is configurable for slower machines; it is hard-capped to two
    minutes so an operator cannot accidentally disable isolation by setting a
    very large value.
    """
    from app.document_engine.parser_worker import DEFAULT_PARSE_TIMEOUT_SECONDS

    timeout = (
        settings.parser_timeout_seconds
        if settings is not None
        else DEFAULT_PARSE_TIMEOUT_SECONDS
    )
    timeout = min(max(float(timeout), 1.0), 120.0)
    try:
        parsed = run_parser_isolated(content, media_type, timeout_seconds=timeout)
    except ParserTimeoutError as exc:
        raise DocumentParseError("parser_timeout") from exc
    except ParserWorkerError as exc:
        raise DocumentParseError(exc.code) from exc
    blocks = [
        ExtractedBlock(
            text=str(item.get("text", "")),
            char_start=int(item.get("char_start", 0)),
            char_end=int(item.get("char_end", 0)),
            page=item.get("page"),
            heading_level=int(item.get("heading_level", 0)),
            kind=str(item.get("kind", "paragraph")),
        )
        for item in parsed.blocks
        if isinstance(item, dict)
    ]
    return ExtractedText(
        text=parsed.text,
        page_count=parsed.page_count,
        provenance=parsed.provenance,
        blocks=blocks,
    )


def parse_document(
    session: Session,
    workspace_id: str,
    document_id: str,
    *,
    blobs: BlobStoreFactory,
    settings: Settings | None = None,
) -> Document:
    """Parse a supported document and persist extracted text encrypted.

    Parsing runs in an isolated child process with a hard timeout (see
    ``parser_worker``), so a pathological file cannot hang the main process.
    Parser output and provenance are always encrypted.
    """
    document = get_document(session, workspace_id, document_id)
    if document.status not in {"uploaded", "failed"}:
        raise ValueError("invalid_document_state")

    document.status = "parsing"
    document.error_code = None
    document.chunk_count = None
    document.updated_at = datetime.now(UTC)
    session.commit()

    try:
        original = blobs.for_workspace(workspace_id).get(original_blob_id(document_id))
        extracted = _extract(document.media_type, original, settings=settings)
        payload = json.dumps(
            {
                "format_version": 1,
                "text": extracted.text,
                "page_count": extracted.page_count,
                "provenance": extracted.provenance,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        store = blobs.for_workspace(workspace_id)
        store.put(extracted_blob_id(document_id), payload)

        chunks = chunk_document(document_id, extracted)
        chunk_payload = json.dumps(
            {
                "format_version": 1,
                "document_id": document_id,
                "chunk_count": len(chunks),
                "chunks": [{**c.to_dict(), "text": c.text} for c in chunks],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        store.put(chunks_blob_id(document_id), chunk_payload)

        document.status = "parsed"
        document.page_count = extracted.page_count
        document.chunk_count = len(chunks)
        document.error_code = None
        event_payload = {
            "document_id": document.id,
            "status": "parsed",
            "extracted_bytes": len(extracted.text.encode("utf-8")),
            "provenance_items": len(extracted.provenance),
            "chunk_count": len(chunks),
        }
    except (DocumentParseError, ValueError) as exc:
        # Never return parser internals or source content to clients/logs.
        code = exc.code if isinstance(exc, DocumentParseError) else str(exc)
        document.status = "failed"
        document.error_code = code[:64]
        event_payload = {
            "document_id": document.id,
            "status": "failed",
            "error_code": document.error_code,
        }
    except Exception:
        logger.exception("document parsing failed id=%s", document_id)
        document.status = "failed"
        document.error_code = "parse_failed"
        event_payload = {
            "document_id": document.id,
            "status": "failed",
            "error_code": document.error_code,
        }

    document.updated_at = datetime.now(UTC)
    record_event(
        session,
        "document.status_changed",
        workspace_id=workspace_id,
        payload=event_payload,
    )
    session.commit()
    session.refresh(document)
    return document


def read_extracted(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> dict[str, object]:
    """Read extracted text and provenance from encrypted blob storage."""
    document = get_document(session, workspace_id, document_id)
    if document.status != "parsed":
        raise ValueError("document_not_parsed")
    payload = blobs.for_workspace(workspace_id).get(extracted_blob_id(document.id))
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("extracted_content_corrupt") from exc
    if not isinstance(decoded, dict) or decoded.get("format_version") != 1:
        raise ValueError("extracted_content_unsupported")
    return decoded


def read_chunks(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> dict[str, object]:
    """Read the chunk index (metadata + chunk text) from encrypted storage."""
    document = get_document(session, workspace_id, document_id)
    if document.status != "parsed":
        raise ValueError("document_not_parsed")
    payload = blobs.for_workspace(workspace_id).get(chunks_blob_id(document.id))
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("chunk_index_corrupt") from exc
    if not isinstance(decoded, dict) or decoded.get("format_version") != 1:
        raise ValueError("chunk_index_unsupported")
    return decoded


def set_status(
    session: Session,
    workspace_id: str,
    document_id: str,
    *,
    status: str,
    page_count: int | None = None,
    error_code: str | None = None,
) -> Document:
    """Update a document's processing status (used by the parsing pipeline)."""
    document = get_document(session, workspace_id, document_id)
    document.status = status
    if page_count is not None:
        document.page_count = page_count
    document.error_code = error_code
    document.updated_at = datetime.now(UTC)
    record_event(
        session,
        "document.status_changed",
        workspace_id=workspace_id,
        payload={"document_id": document.id, "status": status, "error_code": error_code},
    )
    session.commit()
    session.refresh(document)
    return document


def delete_document(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> None:
    """Soft-delete metadata and destroy the encrypted original immediately."""
    document = get_document(session, workspace_id, document_id)
    document.deleted_at = datetime.now(UTC)
    document.updated_at = document.deleted_at
    removed = blobs.for_workspace(workspace_id).delete(original_blob_id(document.id))
    blobs.for_workspace(workspace_id).delete(extracted_blob_id(document.id))
    blobs.for_workspace(workspace_id).delete(chunks_blob_id(document.id))
    # Privacy reports are metadata-only but still derived data; destroy them too.
    blobs.for_workspace(workspace_id).delete(report_blob_id(document.id))
    blobs.for_workspace(workspace_id).delete(sanitized_blob_id(document.id))
    # Revoke approvals whose preview included this document, and destroy their
    # encrypted preview payloads so no stale authorization or copy survives.
    revoked = revoke_for_document(session, document.id)
    for approval_id in revoked:
        blobs.for_workspace(workspace_id).delete(approval_payload_blob_id(approval_id))
    record_event(
        session,
        "document.deleted",
        workspace_id=workspace_id,
        payload={
            "document_id": document.id,
            "original_removed": removed,
            "approvals_revoked": len(revoked),
        },
    )
    session.commit()
    logger.info("document deleted id=%s workspace=%s", document.id, workspace_id)
