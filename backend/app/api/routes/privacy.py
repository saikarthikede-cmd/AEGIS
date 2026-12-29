"""Privacy engine endpoints: local scanning of parsed document content."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import BlobFactoryDep, SessionDep, require_token
from app.core.exceptions import AegisError
from app.privacy_engine import names as name_detection
from app.privacy_engine import service
from app.privacy_engine.contracts import SECRET_CATEGORIES
from app.privacy_engine.schemas import FindingOut, PrivacyReportOut, SanitizedContentOut
from app.privacy_engine.tokenmap import TokenVault

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents/{document_id}/privacy",
    tags=["privacy"],
    dependencies=[Depends(require_token)],
)

# Reveal uses a workspace route without a document id; it is mounted separately
# below so it does not widen the document-scoped privacy route.
reveal_router = APIRouter(
    prefix="/workspaces/{workspace_id}/privacy",
    tags=["privacy"],
    dependencies=[Depends(require_token)],
)

status_router = APIRouter(
    prefix="/privacy",
    tags=["privacy"],
    dependencies=[Depends(require_token)],
)


class RevealRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1, max_length=64)


class RevealResponse(BaseModel):
    value: str


class NameDetectionStatusOut(BaseModel):
    status: str  # loading | ready | unavailable | disabled
    message: str


@status_router.get("/name-detection-status", response_model=NameDetectionStatusOut)
def get_name_detection_status() -> NameDetectionStatusOut:
    """Safe status only; does not wait for model loading or expose paths."""
    from app.privacy_engine.detectors import name_detection_enabled

    if not name_detection_enabled():
        return NameDetectionStatusOut(status="disabled", message="Name detection is disabled")
    status_value = name_detection.name_detection_status()
    messages = {
        "loading": "Preparing name detection. This normally takes a few seconds.",
        "ready": "Name detection is ready and runs offline.",
        "unavailable": (
            "Name detection is unavailable. Preview and scanning are refused until it is repaired."
        ),
        "idle": "Preparing name detection.",
    }
    return NameDetectionStatusOut(
        status=status_value,
        message=messages.get(status_value, "Name detection status unavailable"),
    )


# Content-Disposition needs an ASCII-safe token; anything else is dropped so a
# crafted filename cannot inject header content. The body is still the exact
# UTF-8 sanitized text.
_HEADER_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]")


def _safe_header_filename(name: str) -> str:
    cleaned = _HEADER_UNSAFE.sub("_", name).strip() or "document.masked.txt"
    return cleaned[:120]


def _conflict(code: str, message: str) -> AegisError:
    error = AegisError(message)
    error.code = code
    error.status_code = status.HTTP_409_CONFLICT
    return error


@reveal_router.post("/reveal", response_model=RevealResponse)
def reveal_value(
    workspace_id: str,
    payload: RevealRequest,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> RevealResponse:
    """Reveal one reversible token from this workspace in this response only.

    Secret categories are irreversibly redacted and have no token, so they can
    never be revealed. This handler intentionally emits no log or audit event.
    """
    from app.workspace import service as workspace_service

    workspace_service.get_workspace(session, workspace_id)
    vault = TokenVault.open(workspace_id, blobs=blobs)
    value = vault.resolve(payload.token)
    if value is None:
        raise _conflict("token_not_revealable", "This item cannot be revealed")
    return RevealResponse(value=value)


@router.post("/scan", response_model=PrivacyReportOut)
def scan_document(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> PrivacyReportOut:
    try:
        report = service.scan_document(session, workspace_id, document_id, blobs=blobs)
    except ValueError as exc:
        if str(exc) == "document_not_parsed":
            raise _conflict("document_not_parsed", "Document has not been parsed") from exc
        raise
    return _to_out(document_id, report)


@router.post("/sanitize", response_model=SanitizedContentOut)
def sanitize_document(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> SanitizedContentOut:
    try:
        result = service.sanitize_document(session, workspace_id, document_id, blobs=blobs)
    except ValueError as exc:
        if str(exc) == "document_not_parsed":
            raise _conflict("document_not_parsed", "Document has not been parsed") from exc
        raise
    return SanitizedContentOut(
        document_id=document_id,
        text=result.text,
        redacted_count=result.redacted_count,
        tokenized_count=result.tokenized_count,
        replacements=list(result.replacements),
    )


@router.get("/sanitized", response_model=SanitizedContentOut)
def get_sanitized(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> SanitizedContentOut:
    try:
        data = service.read_sanitized(session, workspace_id, document_id, blobs=blobs)
    except ValueError as exc:
        if str(exc) == "sanitized_content_not_found":
            raise _conflict(
                "sanitized_content_not_found", "Document has not been sanitized"
            ) from exc
        raise
    return SanitizedContentOut.model_validate(data)


@router.get("/masked-download")
def download_masked(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> Response:
    """Return the sanitized document as a downloadable masked ``.txt`` copy.

    The bytes are the stored sanitized text: secrets are ``[REDACTED:…]`` and
    reversible PII is ``[[AEGIS:TOKEN:…]]``. This is a local export; nothing is
    transmitted. Requires the document to have been sanitized first.
    """
    try:
        filename, payload = service.build_masked_download(
            session, workspace_id, document_id, blobs=blobs
        )
    except ValueError as exc:
        if str(exc) == "sanitized_content_not_found":
            raise _conflict(
                "sanitized_content_not_found",
                "Document has not been sanitized; run sanitize before downloading.",
            ) from exc
        raise
    return Response(
        content=payload,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{_safe_header_filename(filename)}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/report", response_model=PrivacyReportOut)
def get_report(
    workspace_id: str,
    document_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
) -> PrivacyReportOut:
    try:
        data = service.read_report(session, workspace_id, document_id, blobs=blobs)
    except ValueError as exc:
        if str(exc) == "report_not_found":
            raise _conflict("report_not_found", "Document has not been scanned") from exc
        raise
    findings = [
        FindingOut.model_validate(item)
        for item in data.get("findings", [])
        if isinstance(item, dict)
    ]
    has_secrets = any(
        item.category in {c.value for c in SECRET_CATEGORIES} for item in findings
    )
    return PrivacyReportOut(
        document_id=document_id,
        finding_count=int(data.get("finding_count", 0)),
        by_category=dict(data.get("by_category", {})),
        findings=findings,
        has_secrets=has_secrets,
    )


def _to_out(document_id: str, report) -> PrivacyReportOut:  # type: ignore[no-untyped-def]
    return PrivacyReportOut(
        document_id=document_id,
        finding_count=len(report.findings),
        by_category=report.by_category,
        findings=[
            FindingOut(
                category=f.category.value,
                start=f.start,
                end=f.end,
                detector=f.detector,
                confidence=f.confidence,
                line=f.line,
            )
            for f in report.findings
        ],
        has_secrets=any(f.category in SECRET_CATEGORIES for f in report.findings),
    )
