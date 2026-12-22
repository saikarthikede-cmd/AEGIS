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
    add_company_terms,
    import_company_terms_text,
    load_company_terms,
    remove_company_terms,
)

router = APIRouter(
    prefix="/company-terms",
    tags=["company-terms"],
    dependencies=[Depends(require_token)],
)


class CompanyTermsOut(BaseModel):
    terms: list[str]
    total: int
    limit: int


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


def _outcome(terms: list[str]) -> CompanyTermsOut:
    return CompanyTermsOut(terms=terms, total=len(terms), limit=MAX_COMPANY_TERMS)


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
        terms = add_company_terms(blobs, payload.terms)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    record_event(session, "company_terms.changed", payload={"total": len(terms)})
    session.commit()
    return _outcome(terms)


@router.post("/import", response_model=CompanyTermsOut)
def import_terms(
    payload: ImportTermsIn, blobs: BlobFactoryDep, session: SessionDep
) -> CompanyTermsOut:
    try:
        terms = import_company_terms_text(blobs, payload.text)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    record_event(session, "company_terms.changed", payload={"total": len(terms)})
    session.commit()
    return _outcome(terms)


@router.post("/remove", response_model=CompanyTermsOut)
def remove_terms(
    payload: RemoveTermsIn, blobs: BlobFactoryDep, session: SessionDep
) -> CompanyTermsOut:
    try:
        terms = remove_company_terms(blobs, payload.terms)
    except CompanyTermsError as exc:
        raise _invalid(str(exc)) from exc
    record_event(session, "company_terms.changed", payload={"total": len(terms)})
    session.commit()
    return _outcome(terms)
