"""Company / project word-list routes (v1.2 task D5).

Application-scoped: applies to all workspaces. Terms are stored encrypted (see
``privacy_engine.company_terms_service``) and never logged; audit events carry
counts only, never values.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import BlobFactoryDep, SessionDep, require_token
from app.audit_engine.service import record_event
from app.core.exceptions import AegisError
from app.privacy_engine.company_terms import MAX_COMPANY_TERM_LENGTH, MAX_COMPANY_TERMS
from app.privacy_engine.company_terms_service import (
    CompanyTermsError,
    TermsChange,
    add_company_terms,
    import_company_terms_text,
    load_company_terms,
    remove_company_terms,
)
from app.provider_gateway.approval_service import revoke_unconsumed

router = APIRouter(
    prefix="/company-terms",
    tags=["company-terms"],
    dependencies=[Depends(require_token)],
)


class CompanyTermsOut(BaseModel):
    terms: list[str]
    total: int
    limit: int
    # Import/add feedback: how many lines were skipped and why (counts only).
    added: int = 0
    removed: int = 0
    skipped: int = 0
    skip_reasons: dict[str, int] = Field(default_factory=dict)
    approvals_cancelled: int = 0


class AddTermsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    terms: list[str] = Field(default_factory=list, max_length=MAX_COMPANY_TERMS)


class RemoveTermsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    terms: list[str] = Field(default_factory=list, max_length=MAX_COMPANY_TERMS)


class ImportTermsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=2_000_000)


def _invalid(message: str) -> AegisError:
    error = AegisError(message)
    error.code = "invalid_company_terms"
    error.status_code = 422
    return error


def _outcome(
    terms: list[str], change: TermsChange | None = None, *, cancelled: int = 0
) -> CompanyTermsOut:
    change = change or TermsChange(terms=terms)
    return CompanyTermsOut(
        terms=terms,
        total=len(terms),
        limit=MAX_COMPANY_TERMS,
        added=change.added,
        removed=change.removed,
        skipped=change.skipped,
        skip_reasons=change.skip_reasons,
        approvals_cancelled=cancelled,
    )


def _apply_change(session: SessionDep, change: TermsChange) -> int:
    """Cancel stale approvals and record a counts-only audit event when the list moved."""
    if not change.changed:
        return 0
    cancelled = revoke_unconsumed(session, reason="company_terms_changed")
    record_event(
        session,
        "company_terms.changed",
        payload={
            "total": len(change.terms),
            "added": change.added,
            "removed": change.removed,
            "skipped": change.skipped,
            "skip_reasons": change.skip_reasons,
            "approvals_cancelled": len(cancelled),
        },
    )
    session.commit()
    return len(cancelled)


@router.get("", response_model=CompanyTermsOut)
def list_company_terms(blobs: BlobFactoryDep) -> CompanyTermsOut:
    try:
        return _outcome(load_company_terms(blobs))
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc


@router.post("", response_model=CompanyTermsOut)
def add_terms(payload: AddTermsIn, blobs: BlobFactoryDep, session: SessionDep) -> CompanyTermsOut:
    for term in payload.terms:
        if len(term) > MAX_COMPANY_TERM_LENGTH:
            raise _invalid(f"Each term must be at most {MAX_COMPANY_TERM_LENGTH} characters")
    try:
        change = add_company_terms(blobs, payload.terms)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    cancelled = _apply_change(session, change)
    return _outcome(change.terms, change, cancelled=cancelled)


@router.post("/import", response_model=CompanyTermsOut)
def import_terms(
    payload: ImportTermsIn, blobs: BlobFactoryDep, session: SessionDep
) -> CompanyTermsOut:
    try:
        change = import_company_terms_text(blobs, payload.text)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    cancelled = _apply_change(session, change)
    return _outcome(change.terms, change, cancelled=cancelled)


@router.post("/remove", response_model=CompanyTermsOut)
def remove_terms(
    payload: RemoveTermsIn, blobs: BlobFactoryDep, session: SessionDep
) -> CompanyTermsOut:
    try:
        change = remove_company_terms(blobs, payload.terms)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    cancelled = _apply_change(session, change)
    return _outcome(change.terms, change, cancelled=cancelled)
