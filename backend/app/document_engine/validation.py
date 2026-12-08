"""Upload validation for untrusted documents.

This module is the first line of the untrusted-content boundary. It never trusts
the client-supplied filename or ``Content-Type``: the real type is determined
from file content (magic bytes), and the content must be internally consistent
with that type or the upload is rejected.

Validation happens *before* parsing. Rejected uploads never reach a parser.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from dataclasses import dataclass
from io import BytesIO

# Media type constants (canonical, server-decided).
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TXT = "text/plain"

# A client-declared content type is only a weak consistency hint: the real type is
# always sniffed from bytes. Browsers are unreliable here — many report an empty
# type (mapped to octet-stream) or platform/alias types (e.g. "text/csv",
# "text/x-markdown"). Treating those as a hard mismatch broke legitimate uploads.
# These are "no meaningful claim" and never trigger a mismatch.
_GENERIC_CLAIMS = frozenset(
    {"", "application/octet-stream", "binary/octet-stream", "application/binary"}
)
# Declared types that legitimately map to a sniffed type.
_TYPE_ALIASES: dict[str, str] = {
    # text/*
    "text/plain": TXT,
    "text/csv": TXT,
    "text/markdown": TXT,
    "text/x-markdown": TXT,
    "text/x-log": TXT,
    "application/csv": TXT,
    "application/json": TXT,  # sniffed as text; parsed as text
    # pdf
    "application/pdf": PDF,
    "application/x-pdf": PDF,
    # docx (OOXML)
    DOCX: DOCX,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DOCX,
}


def _normalise_claim(claimed_media_type: str | None) -> str | None:
    """Return a canonical claimed type, or ``None`` if the claim carries no signal.

    Strips parameters (``; charset=…``), lower-cases, and maps known aliases. Empty
    and generic binary claims return ``None`` so they never cause a spurious mismatch.
    """
    if not claimed_media_type:
        return None
    base = claimed_media_type.split(";", 1)[0].strip().lower()
    if base in _GENERIC_CLAIMS:
        return None
    return _TYPE_ALIASES.get(base, base)


_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"
_MAX_FILENAME_LEN = 255
_UNSAFE_FILENAME = re.compile(r"[\x00-\x1f\x7f]")


class UploadRejectedError(Exception):
    """Raised when an upload fails validation. Carries a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ValidatedUpload:
    """The result of validating an upload, before persistence."""

    media_type: str
    original_filename: str
    size_bytes: int
    sha256: str
    content: bytes


def sanitize_filename(raw: str | None) -> str:
    """Return a display-safe filename, never a path.

    Strips directory components, control characters and runaway length. The
    result is stored for display only; it is never used to build a filesystem
    path (blob IDs are hashed).
    """
    candidate = (raw or "").strip().replace("\\", "/")
    candidate = candidate.rsplit("/", 1)[-1]
    candidate = _UNSAFE_FILENAME.sub("", candidate).strip()
    if not candidate or candidate in {".", ".."}:
        return "unnamed"
    return candidate[:_MAX_FILENAME_LEN]


def detect_media_type(content: bytes) -> str | None:
    """Detect the real media type from content, or ``None`` if unsupported."""
    if content.startswith(_PDF_MAGIC):
        return PDF
    if content.startswith(_ZIP_MAGIC):
        # Distinguish DOCX (OOXML) from other zip archives.
        if _looks_like_docx(content):
            return DOCX
        return None
    if _looks_like_text(content):
        return TXT
    return None


def _looks_like_docx(content: bytes) -> bool:
    """A DOCX is a zip containing the OOXML word document part."""
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False
    return "[Content_Types].xml" in names and any(
        name == "word/document.xml" or name.startswith("word/") for name in names
    )


def _looks_like_text(content: bytes) -> bool:
    """Heuristic: decodable as UTF-8 and free of NUL bytes.

    This deliberately rejects binary payloads masquerading as text. It is a
    heuristic, not a guarantee, which is why parsed text is still treated as
    untrusted downstream.
    """
    if b"\x00" in content:
        return False
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def validate_upload(
    *,
    filename: str | None,
    content: bytes,
    max_bytes: int,
    claimed_media_type: str | None = None,
) -> ValidatedUpload:
    """Validate raw upload bytes and return normalised metadata.

    Raises:
        UploadRejectedError: with a stable ``code`` on any failure.
    """
    if not content:
        raise UploadRejectedError("empty_file", "Uploaded file is empty")

    if len(content) > max_bytes:
        raise UploadRejectedError(
            "payload_too_large",
            f"File exceeds the {max_bytes} byte limit",
        )

    detected = detect_media_type(content)
    if detected is None:
        raise UploadRejectedError(
            "unsupported_type",
            "Unsupported file type. Only PDF, DOCX and TXT are accepted.",
        )

    # The declared type is only a weak hint: the real type is sniffed from bytes.
    # Generic/empty claims are ignored; alias claims are normalised; only a genuine
    # specific conflict (e.g. "application/pdf" on a text file) is rejected.
    claimed = _normalise_claim(claimed_media_type)
    if claimed is not None and claimed != detected:
        raise UploadRejectedError(
            "type_mismatch",
            "Declared content type does not match the file contents.",
        )

    safe_name = sanitize_filename(filename)
    digest = hashlib.sha256(content).hexdigest()

    return ValidatedUpload(
        media_type=detected,
        original_filename=safe_name,
        size_bytes=len(content),
        sha256=digest,
        content=content,
    )
