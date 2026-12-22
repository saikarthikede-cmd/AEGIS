"""Company / project word list storage (v1.2 task D5).

The list is application-scoped: it applies to all workspaces. Terms are stored
encrypted in a single purpose-bound blob (never in SQLite, never in logs or audit
events). Matching logic lives in :mod:`app.privacy_engine.company_terms`; this
module owns validation, persistence and the in-process registry load.
"""

from __future__ import annotations

import json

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


class CompanyTermsError(Exception):
    """Safe operator-facing error; contains no term values."""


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


def add_company_terms(blobs: BlobStoreFactory, new_terms: list[str]) -> list[str]:
    """Append terms to the stored list (case-insensitive duplicates ignored)."""
    existing = load_company_terms(blobs)
    merged = _normalise_terms([*existing, *new_terms])
    return save_company_terms(blobs, merged)


def remove_company_terms(blobs: BlobStoreFactory, terms: list[str]) -> list[str]:
    """Remove terms case-insensitively; unknown terms are ignored."""
    existing = load_company_terms(blobs)
    drop = {t.strip().casefold() for t in terms if isinstance(t, str)}
    remaining = [t for t in existing if t.casefold() not in drop]
    return save_company_terms(blobs, remaining)


def import_company_terms_text(blobs: BlobStoreFactory, text: str) -> list[str]:
    """Import one term per line from a pasted/`.txt` list."""
    lines = [line.strip() for line in text.splitlines()]
    return add_company_terms(blobs, [line for line in lines if line])
