"""Privacy scanning service: detect, summarise, and persist an encrypted report.

Reports are metadata-only (category, detector, span, line, confidence); raw
matched values are never stored. Reports live encrypted in the workspace blob
store, scoped per document.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit_engine.service import record_event
from app.core.exceptions import NotFoundError
from app.document_engine.models import Document
from app.document_engine.service import read_extracted
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.contracts import (
    DetectionReport,
    Finding,
    report_blob_id,
    sanitized_blob_id,
)
from app.privacy_engine.detectors import detect
from app.privacy_engine.sanitizer import SanitizedResult, sanitize
from app.privacy_engine.tokenmap import TokenVault

logger = logging.getLogger(__name__)

REPORT_FORMAT_VERSION = 1
SANITIZED_FORMAT_VERSION = 1


def _active(query):  # type: ignore[no-untyped-def]
    return query.where(Document.deleted_at.is_(None))


def _get_document(session: Session, workspace_id: str, document_id: str) -> Document:
    document = session.execute(
        _active(select(Document)).where(
            Document.id == document_id, Document.workspace_id == workspace_id
        )
    ).scalar_one_or_none()
    if document is None:
        raise NotFoundError("Document not found")
    return document


def build_report(findings: list[Finding]) -> DetectionReport:
    counts: dict[str, int] = {}
    for finding in findings:
        counts[finding.category.value] = counts.get(finding.category.value, 0) + 1
    return DetectionReport(findings=tuple(findings), by_category=counts)


def scan_document(
    session: Session,
    workspace_id: str,
    document_id: str,
    *,
    blobs: BlobStoreFactory,
) -> DetectionReport:
    """Scan a parsed document's extracted text and store an encrypted report."""
    document = _get_document(session, workspace_id, document_id)
    if document.status != "parsed":
        raise ValueError("document_not_parsed")

    extracted = read_extracted(session, workspace_id, document_id, blobs=blobs)
    text = extracted.get("text")
    if not isinstance(text, str):
        raise ValueError("extracted_content_invalid")

    findings = detect(text)
    report = build_report(findings)

    # Persist metadata only; never the matched values.
    payload = json.dumps(
        {
            "format_version": REPORT_FORMAT_VERSION,
            "document_id": document_id,
            "scanned_at": datetime.now(UTC).isoformat(),
            "finding_count": len(findings),
            "by_category": report.by_category,
            "findings": [
                {
                    "category": f.category.value,
                    "start": f.start,
                    "end": f.end,
                    "detector": f.detector,
                    "confidence": f.confidence,
                    "line": f.line,
                }
                for f in findings
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    blobs.for_workspace(workspace_id).put(report_blob_id(document_id), payload)

    record_event(
        session,
        "privacy.scanned",
        workspace_id=workspace_id,
        payload={
            "document_id": document_id,
            "finding_count": len(findings),
            "by_category": report.by_category,
        },
    )
    session.commit()
    logger.info(
        "privacy scan workspace=%s document=%s findings=%d",
        workspace_id,
        document_id,
        len(findings),
    )
    return report


def sanitize_document(
    session: Session,
    workspace_id: str,
    document_id: str,
    *,
    blobs: BlobStoreFactory,
) -> SanitizedResult:
    """Detect and sanitize a parsed document; persist sanitized text encrypted.

    Original and extracted content are untouched. Only a sanitized derivative and
    metadata-only replacement report are stored. Token mappings are encrypted in
    a workspace-scoped blob and never included in this return value.
    """
    document = _get_document(session, workspace_id, document_id)
    if document.status != "parsed":
        raise ValueError("document_not_parsed")

    extracted = read_extracted(session, workspace_id, document_id, blobs=blobs)
    text = extracted.get("text")
    if not isinstance(text, str):
        raise ValueError("extracted_content_invalid")

    report = build_report(detect(text))
    vault = TokenVault.open(workspace_id, blobs=blobs)
    with vault.transaction():
        result = sanitize(text, report, vault=vault)
        vault.save()

    # Store sanitized content separately from the original/extracted text.
    sanitized_payload = json.dumps(
        {
            "format_version": SANITIZED_FORMAT_VERSION,
            "document_id": document_id,
            "text": result.text,
            "redacted_count": result.redacted_count,
            "tokenized_count": result.tokenized_count,
            "replacements": list(result.replacements),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    blobs.for_workspace(workspace_id).put(sanitized_blob_id(document_id), sanitized_payload)

    # Replace the scan report with action metadata only; still no matched values.
    sanitized_findings = [
        {
            "category": item["category"],
            "start": item["start"],
            "end": item["end"],
            "action": item["action"],
            "detector": item["detector"],
            "confidence": item["confidence"],
            "line": item["line"],
        }
        for item in result.replacements
    ]
    sanitized_by_category: dict[str, int] = {}
    for item in sanitized_findings:
        category = str(item["category"])
        sanitized_by_category[category] = sanitized_by_category.get(category, 0) + 1
    report_payload = json.dumps(
        {
            "format_version": REPORT_FORMAT_VERSION,
            "document_id": document_id,
            "scanned_at": datetime.now(UTC).isoformat(),
            "finding_count": len(sanitized_findings),
            "by_category": sanitized_by_category,
            "findings": sanitized_findings,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    blobs.for_workspace(workspace_id).put(report_blob_id(document_id), report_payload)

    record_event(
        session,
        "privacy.sanitized",
        workspace_id=workspace_id,
        payload={
            "document_id": document_id,
            "redacted_count": result.redacted_count,
            "tokenized_count": result.tokenized_count,
        },
    )
    session.commit()
    logger.info(
        "privacy sanitized workspace=%s document=%s redacted=%d tokenized=%d",
        workspace_id,
        document_id,
        result.redacted_count,
        result.tokenized_count,
    )
    return result


def read_sanitized(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> dict[str, object]:
    """Return the stored sanitized derivative; never returns token mappings."""
    _get_document(session, workspace_id, document_id)
    try:
        payload = blobs.for_workspace(workspace_id).get(sanitized_blob_id(document_id))
    except Exception as exc:  # noqa: BLE001 - normalise to safe signal
        raise ValueError("sanitized_content_not_found") from exc
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("sanitized_content_corrupt") from exc
    if not isinstance(decoded, dict) or decoded.get("format_version") != SANITIZED_FORMAT_VERSION:
        raise ValueError("sanitized_content_unsupported")
    return decoded


def masked_download_name(original_filename: str) -> str:
    """Return a safe download filename that flags the file as masked.

    Always ends in ``.txt``: the masked copy is the sanitized text, regardless of
    the source format. Any path components or control characters are stripped so
    the name can be used in a ``Content-Disposition`` header without escaping.
    """
    from app.document_engine.validation import sanitize_filename

    base = sanitize_filename(original_filename)
    if base.lower().endswith(".txt"):
        stem = base[: -len(".txt")]
    elif "." in base:
        stem = base.rsplit(".", 1)[0]
    else:
        stem = base
    stem = stem.strip() or "document"
    return f"{stem}.masked.txt"


def build_masked_download(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> tuple[str, bytes]:
    """Return ``(filename, bytes)`` for a masked copy of a sanitized document.

    The bytes are exactly the stored sanitized text (source format preserved as
    UTF-8 text), so they contain the AEGIS markers and no raw sensitive values.
    Requires the document to have been sanitized first.
    """
    document = _get_document(session, workspace_id, document_id)
    decoded = read_sanitized(session, workspace_id, document_id, blobs=blobs)
    text = decoded.get("text")
    if not isinstance(text, str):
        raise ValueError("sanitized_content_corrupt")
    return masked_download_name(document.original_filename), text.encode("utf-8")


def read_report(
    session: Session, workspace_id: str, document_id: str, *, blobs: BlobStoreFactory
) -> dict[str, object]:
    """Return the stored metadata-only report, or raise if not scanned."""
    _get_document(session, workspace_id, document_id)
    try:
        payload = blobs.for_workspace(workspace_id).get(report_blob_id(document_id))
    except Exception as exc:  # noqa: BLE001 - normalise to a safe signal
        raise ValueError("report_not_found") from exc
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("report_corrupt") from exc
    if not isinstance(decoded, dict) or decoded.get("format_version") != REPORT_FORMAT_VERSION:
        raise ValueError("report_unsupported")
    return decoded
