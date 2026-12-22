"""Company / project word list storage (v1.2 task D5).

The list is application-scoped: it applies to all workspaces. Terms are stored
encrypted in a single purpose-bound blob (never in SQLite, never in logs or audit
events). Matching logic lives in :mod:`app.privacy_engine.company_terms`; this
module owns validation, persistence and the in-process registry load.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.encrypted_storage.app_blobs import app_store
from app.encrypted_storage.blob_store import BlobNotFoundError, BlobStoreError, BlobStoreFactory
from app.privacy_engine.company_terms import (
    MAX_COMPANY_TERM_LENGTH,
    MAX_COMPANY_TERMS,
    set_company_terms,
)

PURPOSE = "company-terms"
COMPANY_TERMS_BLOB_ID = "company-terms:v1"
FORMAT_VERSION = 1

# Reasons a candidate term is not added. Reported by count only; never the value.
SKIP_BLANK = "blank"
SKIP_DUPLICATE = "duplicate"
SKIP_TOO_LONG = "too_long"


class CompanyTermsError(Exception):
    """Safe operator-facing error; contains no term values."""


@dataclass(frozen=True)
class TermsChange:
    """Outcome of a list mutation: the new list plus counts, never values."""

    terms: list[str]
    added: int = 0
    removed: int = 0
    skipped: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        """True when the stored list actually differs from before."""
        return self.added > 0 or self.removed > 0


def _normalise_terms(terms: list[str]) -> list[str]:
    """Trim, drop blanks, cap length and de-duplicate (case-insensitively)."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in terms:
        term = (raw or "").strip()
        if not term or len(term) > MAX_COMPANY_TERM_LENGTH:
            continue
        key = term.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(term)
    if len(result) > MAX_COMPANY_TERMS:
        raise CompanyTermsError(f"At most {MAX_COMPANY_TERMS} terms are allowed")
    return result


def _classify(raw: object, seen: set[str]) -> tuple[str | None, str | None]:
    """Return ``(clean_term, None)`` or ``(None, skip_reason)`` for one candidate."""
    term = (raw or "").strip() if isinstance(raw, str) else ""
    if not term:
        return None, SKIP_BLANK
    if len(term) > MAX_COMPANY_TERM_LENGTH:
        return None, SKIP_TOO_LONG
    key = term.casefold()
    if key in seen:
        return None, SKIP_DUPLICATE
    seen.add(key)
    return term, None


def _merge_candidates(existing: list[str], candidates: list[object]) -> TermsChange:
    """Append new terms to ``existing``; count and classify every skip."""
    seen = {term.casefold() for term in existing}
    merged = list(existing)
    added = 0
    reasons: dict[str, int] = {}
    for raw in candidates:
        term, reason = _classify(raw, seen)
        if reason is not None:
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        assert term is not None
        merged.append(term)
        added += 1
    if len(merged) > MAX_COMPANY_TERMS:
        raise CompanyTermsError(f"At most {MAX_COMPANY_TERMS} terms are allowed")
    return TermsChange(
        terms=merged,
        added=added,
        skipped=sum(reasons.values()),
        skip_reasons=reasons,
    )


def load_company_terms(blobs: BlobStoreFactory) -> list[str]:
    """Read and register the stored company terms; returns them (empty if none)."""
    store = app_store(blobs, PURPOSE)
    try:
        payload = store.get(COMPANY_TERMS_BLOB_ID)
    except BlobNotFoundError:
        set_company_terms([])
        return []
    except BlobStoreError as exc:
        raise CompanyTermsError("Company terms blob could not be authenticated") from exc
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompanyTermsError("Company terms blob is corrupt") from exc
    if not isinstance(decoded, dict) or decoded.get("format_version") != FORMAT_VERSION:
        raise CompanyTermsError("Company terms blob is unsupported")
    terms = decoded.get("terms")
    if not isinstance(terms, list) or not all(isinstance(t, str) for t in terms):
        raise CompanyTermsError("Company terms blob is malformed")
    set_company_terms(terms)
    return list(terms)


def save_company_terms(blobs: BlobStoreFactory, terms: list[str]) -> list[str]:
    """Persist ``terms`` encrypted and register them in-process."""
    cleaned = _normalise_terms(terms)
    payload = json.dumps(
        {"format_version": FORMAT_VERSION, "terms": cleaned},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    store = app_store(blobs, PURPOSE)
    store.put(COMPANY_TERMS_BLOB_ID, payload)
    set_company_terms(cleaned)
    return cleaned


def add_company_terms(blobs: BlobStoreFactory, new_terms: list[str]) -> TermsChange:
    """Append terms to the stored list (case-insensitive duplicates ignored)."""
    existing = load_company_terms(blobs)
    change = _merge_candidates(existing, list(new_terms))
    if change.added:
        save_company_terms(blobs, change.terms)
    return change


def remove_company_terms(blobs: BlobStoreFactory, terms: list[str]) -> TermsChange:
    """Remove terms case-insensitively; unknown terms are ignored."""
    existing = load_company_terms(blobs)
    drop = {t.strip().casefold() for t in terms if isinstance(t, str)}
    remaining = [t for t in existing if t.casefold() not in drop]
    removed = len(existing) - len(remaining)
    if removed:
        save_company_terms(blobs, remaining)
    return TermsChange(terms=remaining, removed=removed)


def import_company_terms_text(blobs: BlobStoreFactory, text: str) -> TermsChange:
    """Import one term per line from a pasted/`.txt` list.

    Every line is accounted for: added terms, plus a skip count per reason
    (blank, duplicate, too long). Reasons carry no term values.
    """
    lines = text.splitlines()
    existing = load_company_terms(blobs)
    change = _merge_candidates(existing, lines)
    if change.added:
        save_company_terms(blobs, change.terms)
    return change
