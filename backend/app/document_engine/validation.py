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

SUPPORTED_MEDIA_TYPES: tuple[str, ...] = (PDF, DOCX, TXT)

# Extensions we accept per detected type. The extension is advisory only; the
# detected content type is authoritative.
_EXTENSIONS: dict[str, tuple[str, ...]] = {
    PDF: (".pdf",),
    DOCX: (".docx",),
    TXT: (".txt", ".text", ".md", ".log", ".csv"),
}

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

    # If the client declared a type, it must agree with what we detected. This
    # blocks trivially mislabelled uploads without trusting the client.
    if claimed_media_type and claimed_media_type != detected:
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
